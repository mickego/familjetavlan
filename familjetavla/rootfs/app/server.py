#!/usr/bin/env python3
"""Familjetavlan - family board server for Home Assistant (add-on).

Single process: aiohttp web server + JSON file storage in /data.
Serves the web UI, a small REST API, live sync (SSE), ICS calendar sync,
weather proxy and a bridge to Home Assistant (sensors, notifications, entities).
"""
import asyncio
import email.utils
import gzip
import hashlib
import hmac
import html as htmllib
import io
import json
import logging
import os
import re
import secrets
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiohttp import ClientSession, ClientTimeout, WSMsgType, web

log = logging.getLogger("familjetavla")

DATA = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "8765"))
HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
PHOTOS = os.path.join(DATA, "photos")
STATE_FILE = os.path.join(DATA, "familjetavla.json")
SUP_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = os.environ.get("HA_API", "http://supervisor/core/api")
INGRESS_IP = "172.30.32.2"

try:
    with open(os.path.join(DATA, "options.json"), encoding="utf-8") as f:
        OPTS = json.load(f)
except Exception:
    OPTS = {}

PIN = str(OPTS.get("pin") or os.environ.get("PIN", "") or "").strip()
NOTIFY = [s.strip() for s in str(OPTS.get("notify_service", "") or "").split(",") if s.strip()]
REPEAT_MIN = max(1, int(OPTS.get("repeat_minutes", 10) or 10))
PUBLISH = bool(OPTS.get("publish_sensors", True))


def _tz(name):
    try:
        return ZoneInfo(name)
    except Exception:
        return None


LOCAL = _tz(OPTS.get("timezone") or os.environ.get("TZ") or "") or _tz("Europe/Stockholm") or timezone.utc
HA_CFG = {}


def now():
    return datetime.now(LOCAL)


def today():
    return now().date()


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------
SRV_TXT = {
    "sv": {"from": "Från", "ack": "Uppfattat", "none": "Inget", "nomeal": "Ej planerad", "n_shop": "Familjetavlan inköp", "n_chores": "Familjetavlan sysslor kvar idag", "n_msgs": "Familjetavlan obekräftade meddelanden", "n_next": "Familjetavlan nästa händelse", "n_meal": "Familjetavlan middag idag", "n_last": "Familjetavlan senast utförd syssla", "rem_a": "Startar om", "rem_b": "min", "done_a": "Klar av", "done_b": "kl", "btn_done": "✅ Klar", "btn_will": "👍 Fixar det"},
    "en": {"from": "From", "ack": "Noted", "none": "None", "nomeal": "Not planned", "n_shop": "Family Board shopping", "n_chores": "Family Board chores left today", "n_msgs": "Family Board unacknowledged messages", "n_next": "Family Board next event", "n_meal": "Family Board dinner today", "n_last": "Family Board last completed chore", "rem_a": "Starts in", "rem_b": "min", "done_a": "Done by", "done_b": "at", "btn_done": "✅ Done", "btn_will": "👍 On it"},
    "fi": {"from": "Lähettäjä", "ack": "Huomattu", "none": "Ei mitään", "nomeal": "Ei suunniteltu", "n_shop": "Perhetaulu ostokset", "n_chores": "Perhetaulu askareita jäljellä tänään", "n_msgs": "Perhetaulu kuittaamattomat viestit", "n_next": "Perhetaulu seuraava tapahtuma", "n_meal": "Perhetaulu illallinen tänään", "n_last": "Perhetaulu viimeksi tehty askare", "rem_a": "Alkaa", "rem_b": "min kuluttua", "done_a": "Tehnyt", "done_b": "klo", "btn_done": "✅ Valmis", "btn_will": "👍 Hoidan sen"},
    "nb": {"from": "Fra", "ack": "Notert", "none": "Ingenting", "nomeal": "Ikke planlagt", "n_shop": "Familietavlen handling", "n_chores": "Familietavlen oppgaver igjen i dag", "n_msgs": "Familietavlen ukvitterte meldinger", "n_next": "Familietavlen neste hendelse", "n_meal": "Familietavlen middag i dag", "n_last": "Familietavlen sist utførte oppgave", "rem_a": "Starter om", "rem_b": "min", "done_a": "Utført av", "done_b": "kl.", "btn_done": "✅ Ferdig", "btn_will": "👍 Jeg fikser det"},
    "da": {"from": "Fra", "ack": "Noteret", "none": "Intet", "nomeal": "Ikke planlagt", "n_shop": "Familietavlen indkøb", "n_chores": "Familietavlen pligter tilbage i dag", "n_msgs": "Familietavlen ukvitterede beskeder", "n_next": "Familietavlen næste begivenhed", "n_meal": "Familietavlen aftensmad i dag", "n_last": "Familietavlen senest udførte pligt", "rem_a": "Starter om", "rem_b": "min", "done_a": "Udført af", "done_b": "kl.", "btn_done": "✅ Færdig", "btn_will": "👍 Jeg klarer det"},
    "de": {"from": "Von", "ack": "Gelesen", "none": "Nichts", "nomeal": "Nicht geplant", "n_shop": "Familientafel Einkauf", "n_chores": "Familientafel Aufgaben heute übrig", "n_msgs": "Familientafel unquittierte Nachrichten", "n_next": "Familientafel nächstes Ereignis", "n_meal": "Familientafel Abendessen heute", "n_last": "Familientafel zuletzt erledigte Aufgabe", "rem_a": "Startet in", "rem_b": "Min.", "done_a": "Erledigt von", "done_b": "um", "btn_done": "✅ Erledigt", "btn_will": "👍 Mach ich"},
}


def T(k):
    return SRV_TXT.get(S["settings"].get("lang") or "sv", SRV_TXT["sv"])[k]


AISLES = ["Frukt & grönt", "Bröd", "Mejeri", "Kött & fisk", "Skafferi", "Frys", "Dryck", "Hushåll", "Hygien", "Övrigt"]
DEFAULT_CARDS = ["clock", "chores", "events", "shopping", "meals", "coins", "habits", "countdown", "ha", "lists", "numbers", "notes"]

COLLS = ["people", "shopping", "chores", "rewards", "events", "calendars", "recipes", "habits",
         "messages", "lists", "countdowns", "numbers"]


def default_state():
    d = {c: [] for c in COLLS}
    d["ledger"] = []
    d["meals"] = {}
    d["settings"] = {
        "title": "Familjetavlan", "lat": None, "lon": None, "city": "", "lang": "sv", "coinValue": 1, "currency": "kr",
        "sleepMinutes": 5, "darkFrom": "22:00", "darkTo": "06:00", "clockFace": "digital",
        "cards": DEFAULT_CARDS, "haEntities": [], "aisles": AISLES, "wheel": ["Pizza", "Pasta", "Tacos", "Soppa"],
        "photoSeconds": 12, "widgets": [],
    }
    return d


S = default_state()
VER = 1
SUBS = set()
DIRTY_SENSORS = True
ICS = {}          # calendar id -> {"events": [...], "status": {...}}
CACHE = {}        # misc cached values


def load_state():
    global S
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(PHOTOS, exist_ok=True)
    base = default_state()
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            loaded = json.load(f)
        for k, v in loaded.items():
            if k == "settings":
                base["settings"].update(v)
            else:
                base[k] = v
    except FileNotFoundError:
        pass
    except Exception:
        log.exception("could not read state file, starting fresh (old file kept as .bad)")
        try:
            os.replace(STATE_FILE, STATE_FILE + ".bad")
        except Exception:
            pass
    S = base
    for c in S["chores"]:
        try:
            normalize_chore(c)
        except Exception:
            pass


def save():
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(S, f, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)


def bump():
    global VER, DIRTY_SENSORS
    VER += 1
    DIRTY_SENSORS = True
    save()
    for q in list(SUBS):
        try:
            q.put_nowait(VER)
        except Exception:
            pass


def newid():
    return uuid.uuid4().hex[:10]


def find(coll, iid):
    for x in S[coll]:
        if x.get("id") == iid:
            return x
    return None


def person(pid):
    return find("people", pid) if pid else None


def ledger(pid, delta, reason):
    S["ledger"].append({"id": newid(), "ts": int(time.time()), "person": pid, "delta": delta, "reason": reason})
    S["ledger"] = S["ledger"][-300:]


def add_coins(pid, delta, reason):
    p = person(pid)
    if p and delta:
        p["coins"] = max(0, int(p.get("coins", 0)) + int(delta))
        ledger(pid, int(delta), reason)


# --------------------------------------------------------------------------
# Shopping helpers
# --------------------------------------------------------------------------
KEYWORDS = {
    "Frukt & grönt": "äpple banan apelsin citron lime päron druv melon bär jordgubb blåbär hallon avokado tomat gurka sallad sallat paprika lök vitlök potatis morot broccoli blomkål spenat svamp champinjon zucchini aubergine kål ingefära persilja basilika dill koriander mynta frukt grönsak purjo selleri majs ananas mango kiwi",
    "Bröd": "bröd limpa fralla frallor baguette tortilla naan pitabröd korvbröd hamburgerbröd kex knäckebröd toast bulle",
    "Mejeri": "mjölk fil yoghurt yogurt smör ost grädde créme creme kvarg ägg matlagningsgrädde margarin lätta havredryck oatly skyr keso mozzarella parmesan fetaost cheddar kefir",
    "Kött & fisk": "kyckling kött nöt fläsk bacon skinka korv salami köttfärs färs lax torsk fisk räkor tonfisk biff fläskfilé entrecote filé lamm kalkon leverpastej pålägg",
    "Skafferi": "pasta ris mjöl socker salt peppar olja olivolja ketchup senap majonnäs sås konserv krossade tomater bönor linser kikärtor müsli flingor havre gryn nötter kaffe honung sylt marmelad nutella buljong kryddor krydda vinäger kokosmjölk tacosås tacokrydda nudlar bakpulver vaniljsocker choklad chips godis",
    "Frys": "fryst glass frysta pizza pommes ärtor fiskpinnar",
    "Dryck": "juice läsk vatten öl vin cider saft mineralvatten kolsyrat energidryck",
    "Hushåll": "diskmedel tvättmedel toalettpapper hushållspapper påsar soppåsar folie bakplåtspapper batteri glödlampa ljus tändstickor skurmedel sköljmedel maskindisk tvätt",
    "Hygien": "tandkräm tandborste schampo balsam tvål deodorant bomull bindor tamponger blöjor våtservetter hudkräm rakhyvel duschtvål",
}


ORDER = ["Frys", "Kött & fisk", "Mejeri", "Frukt & grönt", "Bröd", "Skafferi", "Dryck", "Hushåll", "Hygien"]


def classify(text):
    t = text.lower()
    toks = re.findall(r"[a-zåäöé]+", t)
    for aisle in ORDER:
        for kw in KEYWORDS[aisle].split():
            for tok in toks:
                if tok == kw or (len(kw) >= 3 and tok.endswith(kw)) or (tok.startswith(kw) and len(tok) - len(kw) <= 3):
                    return aisle
    for aisle in ORDER:
        for kw in KEYWORDS[aisle].split():
            if len(kw) >= 5 and kw in t:
                return aisle
    return "Övrigt"


def add_shopping(text, aisle=None):
    text = re.sub(r"\s+", " ", str(text)).strip()
    if not text:
        return None
    key = text.lower()
    for it in S["shopping"]:
        if not it.get("done") and it["text"].lower() == key:
            it["n"] = int(it.get("n", 1)) + 1
            return it
    it = {"id": newid(), "text": text, "n": 1, "done": False, "aisle": aisle or classify(text), "ts": int(time.time())}
    S["shopping"].append(it)
    return it


# --------------------------------------------------------------------------
# Chores
# --------------------------------------------------------------------------
def chore_due(c, d):
    r = c.get("repeat") or {"type": "daily"}
    t = r.get("type", "daily")
    if r.get("start") and t != "interval" and d.isoformat() < r["start"]:
        return False
    if t in ("daily", "anytime"):
        return True
    if t == "weekly":
        return ((d.weekday() + 1) % 7) in [int(x) for x in r.get("days", [])]
    if t == "monthly":
        return d.day == int(r.get("day", 1))
    if t == "once":
        return r.get("date") == d.isoformat()
    if t == "interval":
        try:
            start = date.fromisoformat(r.get("start") or d.isoformat())
        except ValueError:
            return False
        n = max(1, int(r.get("every", 1)))
        return d >= start and (d - start).days % n == 0
    return False


def assignees(c, d):
    pids = {p["id"] for p in S["people"]}
    ids = [i for i in c.get("people", []) if i in pids]
    mode = c.get("assign", "anyone")
    if not ids or mode == "anyone":
        return []
    if mode == "all":
        return ids
    if mode == "rotate-daily":
        return [ids[(d.toordinal() + int(c.get("offset", 0))) % len(ids)]]
    if mode == "rotate-weekly":
        return [ids[((d.toordinal() - 1) // 7 + int(c.get("offset", 0))) % len(ids)]]
    return ids[:1]


def parse_nd(v):
    """nextDue string -> (naive datetime, has_time) or (None, False)"""
    if not v:
        return None, False
    try:
        if "T" in v:
            return datetime.strptime(v[:16], "%Y-%m-%dT%H:%M"), True
        return datetime.strptime(v[:10], "%Y-%m-%d"), False
    except ValueError:
        return None, False


def add_interval(dt_, every, unit):
    import calendar as pycal
    every = max(1, int(every or 1))
    if unit == "min":
        return dt_ + timedelta(minutes=every)
    if unit == "h":
        return dt_ + timedelta(hours=every)
    if unit == "w":
        return dt_ + timedelta(weeks=every)
    if unit == "mo":
        m = dt_.month - 1 + every
        y = dt_.year + m // 12
        m = m % 12 + 1
        return dt_.replace(year=y, month=m, day=min(dt_.day, pycal.monthrange(y, m)[1]))
    return dt_ + timedelta(days=every)


def naive_now():
    return now().replace(tzinfo=None)


def chore_times(c):
    out = set()
    for t in c.get("times") or []:
        m = re.match(r"^(\d{1,2}):(\d{2})$", str(t).strip())
        if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
            out.add(f"{int(m.group(1)):02d}:{m.group(2)}")
    return sorted(out)


def ensure_next(c):
    """Interval-after-done chores keep a 'nextDue' (date or date+time)."""
    r = c.get("repeat") or {}
    if r.get("type") != "after":
        c.pop("nextDue", None)
        return
    nd, _ = parse_nd(c.get("nextDue"))
    if nd is not None:
        return
    st, has = parse_nd(r.get("start"))
    if st is None:
        st = naive_now()
        has = r.get("unit") in ("min", "h")
    c["nextDue"] = st.strftime("%Y-%m-%dT%H:%M") if has else st.date().isoformat()


def normalize_chore(c):
    c["times"] = chore_times(c)
    try:
        c["dur"] = max(5, min(600, int(c.get("dur") or 30)))
    except (TypeError, ValueError):
        c["dur"] = 30
    ensure_next(c)


def next_after(c, done_dt):
    """Next due time after a chore with repeat.type == 'after' has been done at done_dt."""
    r = c.get("repeat") or {}
    unit = r.get("unit", "d")
    every = r.get("every", 1)
    nd, _ = parse_nd(c.get("nextDue"))
    base = done_dt if (r.get("from", "done") == "done" or nd is None) else nd
    nxt = add_interval(base, every, unit)
    if r.get("from") == "due":
        guard = 0
        while nxt <= done_dt and guard < 2000:
            nxt = add_interval(nxt, every, unit)
            guard += 1
    if unit in ("min", "h"):
        return nxt.strftime("%Y-%m-%dT%H:%M")
    tm = (chore_times(c) or [""])[0]
    if tm:
        return f"{nxt.date().isoformat()}T{tm}"
    return nxt.date().isoformat()


def _base_chores_for_day(d):
    out = []
    ds = d.isoformat()
    t0 = today()
    nowhm = now().strftime("%H:%M")
    for c in S["chores"]:
        if c.get("paused"):
            continue
        r = c.get("repeat") or {}
        t = r.get("type", "daily")
        done = (c.get("done") or {}).get(ds, [])
        base = {"chore": c["id"], "dur": int(c.get("dur") or 30)}
        if t == "anytime":
            out.append({**base, "person": None, "done": False, "anytime": True, "slot": "", "time": "",
                        "count": len(done), "by": [x["by"] for x in done]})
            continue
        if t == "after":
            asg = assignees(c, d)
            for e in done:
                out.append({**base, "person": asg[0] if asg else None, "done": True, "by": e["by"],
                            "slot": e.get("slot", ""), "time": e.get("slot", ""), "after": True})
            nd, has = parse_nd(c.get("nextDue"))
            if nd is not None:
                pd = nd.date()
                if (d == t0 and pd <= t0) or (d > t0 and pd == d):
                    slot = nd.strftime("%H:%M") if has else ""
                    over = pd < t0
                    late = over or (pd == t0 and bool(slot) and slot < nowhm)
                    out.append({**base, "person": asg[0] if asg else None, "done": False, "by": None, "slot": slot,
                                "time": slot, "after": True, "overdue": over, "late": late, "due": c.get("nextDue")})
            continue
        if not chore_due(c, d):
            continue
        for slot in (chore_times(c) or [""]):
            sd = [x for x in done if x.get("slot", "") == slot]
            late = False
            if not sd and slot and (d < t0 or (d == t0 and slot < nowhm)):
                late = True
            if c.get("assign") == "all":
                for pid in assignees(c, d):
                    ent = [x for x in sd if x["by"] == pid]
                    out.append({**base, "person": pid, "done": bool(ent), "by": pid if ent else None, "slot": slot,
                                "time": slot, "late": late and not ent})
            else:
                a = assignees(c, d)
                out.append({**base, "person": a[0] if a else None, "done": bool(sd),
                            "by": sd[-1]["by"] if sd else None, "slot": slot, "time": slot, "late": late})
    out.sort(key=lambda x: (x["done"], bool(x.get("anytime")), not x.get("overdue", False), x.get("time") or "99:99"))
    return out


def chores_for_day(d):
    out = _base_chores_for_day(d)
    ds = d.isoformat()
    t0 = today()
    nowhm = now().strftime("%H:%M")
    for c in S["chores"]:
        mv = c.get("moves") or []
        if not mv or c.get("paused"):
            continue
        anyt = (c.get("repeat") or {}).get("type") == "anytime"
        for m in mv:
            if m.get("from") == ds:
                out = [x for x in out if not (x["chore"] == c["id"] and (bool(x.get("anytime")) == anyt) and x.get("slot", "") == m.get("slot", ""))]
            if m.get("to") == ds:
                tmpls = [x for x in _base_chores_for_day(date.fromisoformat(m["from"]))
                         if x["chore"] == c["id"] and (x.get("anytime") or x.get("slot", "") == m.get("slot", ""))] or [{"person": None}]
                if anyt:
                    out = [x for x in out if not (x["chore"] == c["id"] and x.get("anytime"))]
                out = [x for x in out if not (x["chore"] == c["id"] and x.get("slot", "") == m["time"] and not x.get("anytime"))]
                dn = [e for e in (c.get("done") or {}).get(ds, []) if e.get("slot", "") == m["time"]]
                for tp in tmpls:
                    pid = tp.get("person")
                    mine = [e for e in dn if e["by"] == pid] if c.get("assign") == "all" and pid else dn
                    late = (not mine) and (d < t0 or (d == t0 and m["time"] < nowhm))
                    out.append({"chore": c["id"], "dur": int(c.get("dur") or 30), "person": pid,
                                "done": bool(mine), "by": mine[-1]["by"] if mine else None, "slot": m["time"],
                                "time": m["time"], "late": late, "moved": True})
    for c in S["chores"]:
        for k in c.get("promised") or []:
            if k.get("date") == ds:
                for x in out:
                    if x["chore"] == c["id"] and x.get("slot", "") == k.get("slot", "") and not x["done"] \
                            and (c.get("assign") != "all" or x.get("person") == k.get("by")):
                        x["promised"] = (person(k.get("by")) or {}).get("name", "")
    for c in S["chores"]:
        sk = [k for k in (c.get("skips") or []) if k.get("date") == ds]
        if sk:
            out = [x for x in out if not (x["chore"] == c["id"] and not x["done"]
                                          and any(k.get("slot", "") == x.get("slot", "") for k in sk))]
    out.sort(key=lambda x: (x["done"], bool(x.get("anytime")), not x.get("overdue", False), x.get("time") or "99:99"))
    return out

# --------------------------------------------------------------------------
# Calendar: ICS parsing + recurrence expansion
# --------------------------------------------------------------------------
WIN_TZ = {
    "W. Europe Standard Time": "Europe/Stockholm", "Central Europe Standard Time": "Europe/Budapest",
    "Romance Standard Time": "Europe/Paris", "GMT Standard Time": "Europe/London",
    "Eastern Standard Time": "America/New_York", "Pacific Standard Time": "America/Los_Angeles",
    "Central Standard Time": "America/Chicago", "FLE Standard Time": "Europe/Helsinki", "UTC": "UTC",
    "Central European Standard Time": "Europe/Warsaw", "E. Europe Standard Time": "Europe/Bucharest",
}
WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def unfold(text):
    lines = []
    for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if ln[:1] in (" ", "\t") and lines:
            lines[-1] += ln[1:]
        else:
            lines.append(ln)
    return lines


def unesc(v):
    return v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def parse_prop(line):
    if ":" not in line:
        return None
    head, val = line.split(":", 1)
    parts = head.split(";")
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.upper()] = v.strip('"')
    return parts[0].upper(), params, val


def parse_dt(val, params):
    """-> (date|datetime(naive wall time), tzinfo|None, allday)"""
    val = val.strip()
    if params.get("VALUE") == "DATE" or (len(val) == 8 and val.isdigit()):
        return datetime.strptime(val[:8], "%Y%m%d").date(), None, True
    z = val.endswith("Z")
    dtv = datetime.strptime(val.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if z:
        return dtv, timezone.utc, False
    tzid = params.get("TZID")
    tz = _tz(WIN_TZ.get(tzid, tzid)) if tzid else None
    return dtv, tz or LOCAL, False


def parse_rrule(s):
    r = {}
    for part in s.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.upper()
        if k == "FREQ":
            r["freq"] = v.upper()
        elif k == "INTERVAL":
            r["interval"] = max(1, int(v))
        elif k == "COUNT":
            r["count"] = int(v)
        elif k == "UNTIL":
            try:
                u, _, _ = parse_dt(v, {})
                r["until"] = u.date() if isinstance(u, datetime) else u
            except Exception:
                pass
        elif k == "BYDAY":
            lst = []
            for tok in v.split(","):
                m = re.match(r"^([+-]?\d+)?([A-Z]{2})$", tok.strip().upper())
                if m and m.group(2) in WD:
                    lst.append((int(m.group(1) or 0), WD[m.group(2)]))
            r["byday"] = lst
        elif k == "BYMONTHDAY":
            r["bymonthday"] = [int(x) for x in v.split(",") if x.lstrip("-").isdigit()]
        elif k == "BYMONTH":
            r["bymonth"] = [int(x) for x in v.split(",") if x.isdigit()]
    return r if r.get("freq") in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") else None


def month_days(y, m, rule, d0):
    import calendar as pycal
    last = pycal.monthrange(y, m)[1]
    days = set()
    if rule.get("bymonthday"):
        for x in rule["bymonthday"]:
            x = last + 1 + x if x < 0 else x
            if 1 <= x <= last:
                days.add(x)
    elif rule.get("byday"):
        for o, wd in rule["byday"]:
            cand = [x for x in range(1, last + 1) if date(y, m, x).weekday() == wd]
            if o == 0:
                days.update(cand)
            elif o > 0 and len(cand) >= o:
                days.add(cand[o - 1])
            elif o < 0 and len(cand) >= -o:
                days.add(cand[o])
    else:
        if d0.day <= last:
            days.add(d0.day)
    return sorted(date(y, m, x) for x in days)


def gen_dates(d0, rule):
    freq = rule["freq"]
    iv = rule.get("interval", 1)
    if freq == "DAILY":
        d = d0
        while True:
            yield d
            d += timedelta(days=iv)
    elif freq == "WEEKLY":
        ws = d0 - timedelta(days=d0.weekday())
        wds = sorted({wd for _, wd in rule.get("byday", [])} or {d0.weekday()})
        while True:
            for wd in wds:
                d = ws + timedelta(days=wd)
                if d >= d0:
                    yield d
            ws += timedelta(days=7 * iv)
    elif freq == "MONTHLY":
        y, m = d0.year, d0.month
        while True:
            for d in month_days(y, m, rule, d0):
                if d >= d0:
                    yield d
            m += iv
            y += (m - 1) // 12
            m = (m - 1) % 12 + 1
    else:  # YEARLY
        y = d0.year
        while True:
            for m in sorted(rule.get("bymonth") or [d0.month]):
                for d in month_days(y, m, rule, d0):
                    if d >= d0:
                        yield d
            y += iv


def expand_rule(start, rule, ws, we, ex=()):
    """start: naive datetime or date. Returns list of occurrence starts within [ws, we] (event's own tz dates)."""
    is_dt = isinstance(start, datetime)
    d0 = start.date() if is_dt else start
    t = start.time() if is_dt else None
    out = []

    def mk(d):
        return datetime.combine(d, t) if is_dt else d

    if not rule:
        if ws <= d0 <= we and d0 not in ex:
            out.append(start)
        return out
    until = rule.get("until")
    count = rule.get("count")
    hard_end = min(we, until) if until else we
    n = 0
    for d in gen_dates(d0, rule):
        if d > hard_end:
            break
        n += 1
        if count and n > count:
            break
        if d >= ws and d not in ex:
            out.append(mk(d))
        if n > 20000:
            break
    return out


def parse_ics(text):
    """Return list of masters + overrides."""
    lines = unfold(text)
    events, cur = [], None
    for ln in lines:
        u = ln.strip().upper()
        if u == "BEGIN:VEVENT":
            cur = []
        elif u == "END:VEVENT":
            if cur is not None:
                ev = build_event(cur)
                if ev:
                    events.append(ev)
            cur = None
        elif cur is not None:
            p = parse_prop(ln)
            if p:
                cur.append(p)
    return events


def build_event(props):
    ev = {"summary": "", "location": "", "uid": "", "rule": None, "ex": set(), "rid": None, "dur": None}
    start = end = None
    for name, params, val in props:
        try:
            if name == "SUMMARY":
                ev["summary"] = unesc(val)
            elif name == "LOCATION":
                ev["location"] = unesc(val)
            elif name == "UID":
                ev["uid"] = val.strip()
            elif name == "DTSTART":
                start = parse_dt(val, params)
            elif name == "DTEND":
                end = parse_dt(val, params)
            elif name == "DURATION":
                m = re.match(r"^P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", val.strip())
                if m:
                    w, d_, h, mi, s = [int(x or 0) for x in m.groups()]
                    ev["dur"] = timedelta(weeks=w, days=d_, hours=h, minutes=mi, seconds=s)
            elif name == "RRULE":
                ev["rule"] = parse_rrule(val)
            elif name == "EXDATE":
                for v in val.split(","):
                    x, _, _ = parse_dt(v, params)
                    ev["ex"].add(x.date() if isinstance(x, datetime) else x)
            elif name == "RECURRENCE-ID":
                x, _, _ = parse_dt(val, params)
                ev["rid"] = x
            elif name == "STATUS" and val.strip().upper() == "CANCELLED":
                ev["cancelled"] = True
        except Exception:
            continue
    if not start or ev.get("cancelled"):
        return None
    ev["start"], ev["tz"], ev["allday"] = start
    if ev["dur"] is None:
        if end:
            ev["dur"] = end[0] - start[0]
        else:
            ev["dur"] = timedelta(days=1) if ev["allday"] else timedelta(0)
    return ev


def to_local(naive_dt, tz):
    if tz is None or tz is LOCAL:
        return naive_dt.replace(tzinfo=LOCAL)
    return naive_dt.replace(tzinfo=tz).astimezone(LOCAL)


def emit(ev, occ, cal):
    if ev["allday"]:
        s = occ
        e = occ + ev["dur"]
        sd, ed = s.isoformat(), e.isoformat()
        sdate, edate = s, e
        item = {"start": sd, "end": ed, "allDay": True}
    else:
        s = to_local(occ, ev["tz"])
        e = s + ev["dur"]
        item = {"start": s.strftime("%Y-%m-%dT%H:%M"), "end": e.strftime("%Y-%m-%dT%H:%M"), "allDay": False}
    item.update({"id": f"{cal['id']}:{ev['uid']}:{item['start']}", "title": ev["summary"] or "(utan titel)",
                 "place": ev["location"], "cal": cal["id"], "color": cal.get("color", ""), "person": cal.get("person", "")})
    return item


def expand_ics(ev_list, cal, ws, we):
    out = []
    overrides = {}
    for ev in ev_list:
        if ev["rid"] is not None:
            overrides.setdefault(ev["uid"], set()).add(ev["rid"])
    pad_s, pad_e = ws - timedelta(days=2), we + timedelta(days=1)
    for ev in ev_list:
        dur_days = ev["dur"].days + 1
        lo = pad_s - timedelta(days=dur_days)
        if ev["rid"] is not None or not ev["rule"]:
            occs = expand_rule(ev["start"], None, lo, pad_e)
        else:
            occs = expand_rule(ev["start"], ev["rule"], lo, pad_e, ev["ex"])
            ov = overrides.get(ev["uid"], set())
            if ov:
                occs = [o for o in occs if o not in ov and (o.date() if isinstance(o, datetime) else o) not in
                        {(x.date() if isinstance(x, datetime) else x) for x in ov}]
        for o in occs:
            it = emit(ev, o, cal)
            sdate = it["start"][:10]
            edate = it["end"][:10]
            last = (date.fromisoformat(edate) - timedelta(days=1)) if (it["allDay"] and edate > sdate) else date.fromisoformat(edate)
            if date.fromisoformat(sdate) <= we and last >= ws:
                out.append(it)
    return out


def local_rule(ev):
    r = ev.get("repeat") or {}
    t = r.get("type", "none")
    if t == "none":
        return None
    rule = {"freq": t.upper(), "interval": max(1, int(r.get("every", 1) or 1))}
    if r.get("until"):
        try:
            rule["until"] = date.fromisoformat(r["until"])
        except ValueError:
            pass
    return rule


def expand_local(ev, ws, we):
    try:
        d = date.fromisoformat(ev["date"])
    except Exception:
        return []
    tm = (ev.get("time") or "").strip()
    allday = not tm
    if allday:
        start = d
        dur = timedelta(days=1)
    else:
        start = datetime.combine(d, datetime.strptime(tm, "%H:%M").time())
        et = (ev.get("endTime") or "").strip()
        dur = timedelta(hours=1)
        if et:
            try:
                e = datetime.combine(d, datetime.strptime(et, "%H:%M").time())
                if e > start:
                    dur = e - start
            except ValueError:
                pass
    fake = {"summary": ev.get("title", ""), "location": ev.get("place", ""), "uid": ev["id"], "tz": LOCAL,
            "allday": allday, "dur": dur}
    cal = {"id": "local", "color": "", "person": ev.get("person", "")}
    occs = expand_rule(start, local_rule(ev), ws - timedelta(days=2), we + timedelta(days=1))
    out = []
    for o in occs:
        it = emit(fake, o, cal)
        it["id"] = f"local:{ev['id']}:{it['start']}"
        it["src"] = ev["id"]
        sd = date.fromisoformat(it["start"][:10])
        if ws <= sd <= we:
            out.append(it)
    return out


HACAL = {"key": None, "ts": 0, "items": []}


def _ha_dt(v):
    if not v:
        return None, True
    if "dateTime" in v:
        dt = datetime.fromisoformat(v["dateTime"].replace("Z", "+00:00"))
        if dt.tzinfo:
            dt = dt.astimezone(LOCAL).replace(tzinfo=None)
        return dt, False
    return datetime.strptime(v["date"][:10], "%Y-%m-%d"), True


async def refresh_ha_cal(ws, we):
    eid = (S["settings"].get("remindersCalendar") or "").strip()
    if not eid or not SUP_TOKEN:
        HACAL.update(key=None, items=[])
        return
    key = (eid, ws, we)
    if HACAL["key"] == key and time.time() - HACAL["ts"] < 120:
        return
    HACAL["ts"] = time.time()
    HACAL["key"] = key
    try:
        a = (datetime.combine(ws, datetime.min.time()) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        z = (datetime.combine(we, datetime.min.time()) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")
        # lokal tid -> UTC för HA
        au = datetime.fromisoformat(a).replace(tzinfo=LOCAL).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        zu = datetime.fromisoformat(z).replace(tzinfo=LOCAL).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        data = await ha_call("GET", f"/calendars/{eid}?start={au}&end={zu}")
        items = []
        for e in data or []:
            s0, ad = _ha_dt(e.get("start"))
            e0, _ = _ha_dt(e.get("end"))
            if not s0:
                continue
            if ad:
                st, en = s0.date().isoformat(), (e0 or s0 + timedelta(days=1)).date().isoformat()
            else:
                st = s0.strftime("%Y-%m-%dT%H:%M")
                en = (e0 or s0 + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
            items.append({"id": f"harem:{e.get('uid') or e.get('summary')}:{st}", "start": st, "end": en, "allDay": ad,
                          "title": e.get("summary") or "(påminnelse)", "place": e.get("location") or "",
                          "cal": "harem", "color": S["settings"].get("remindersColor") or "#8e6cf0", "person": "", "reminder": True})
        HACAL["items"] = items
    except Exception as ex:
        log.warning("HA-kalender %s: %s", eid, ex)
        HACAL["items"] = []


def all_events(ws, we):
    pass_items = list(HACAL['items'])
    out = []
    for ev in S["events"]:
        out.extend(expand_local(ev, ws, we))
    for cal in S["calendars"]:
        data = ICS.get(cal["id"])
        if data and data.get("events"):
            try:
                out.extend(expand_ics(data["events"], cal, ws, we))
            except Exception:
                log.exception("expand failed for %s", cal.get("name"))
    out.extend(pass_items)
    # keep only those that touch window
    res = []
    for it in out:
        sd = date.fromisoformat(it["start"][:10])
        ed = date.fromisoformat(it["end"][:10])
        if it["allDay"] and ed > sd:
            ed -= timedelta(days=1)
        if sd <= we and ed >= ws:
            res.append(it)
    res.sort(key=lambda x: (x["start"][:10], not x["allDay"], x["start"]))
    return res


async def sync_calendar(cal):
    url = (cal.get("url") or "").strip()
    st = {"ok": False, "last": int(time.time()), "error": "", "count": 0}
    if not url:
        st["error"] = "ingen adress"
        ICS[cal["id"]] = {"events": [], "status": st}
        return st
    url = re.sub(r"^webcals?://", "https://", url, flags=re.I)
    try:
        async with ClientSession(timeout=ClientTimeout(total=30), headers={"User-Agent": "Familjetavlan/1.0"}) as ses:
            async with ses.get(url, allow_redirects=True) as r:
                if r.status != 200:
                    raise RuntimeError(f"HTTP {r.status}")
                text = await r.text(errors="replace")
        if "BEGIN:VCALENDAR" not in text:
            raise RuntimeError("inte en ICS-kalender")
        evs = parse_ics(text)
        ICS[cal["id"]] = {"events": evs, "status": st}
        st.update(ok=True, count=len(evs))
        try:
            with open(os.path.join(DATA, f"ics_{cal['id']}.ics"), "w", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass
    except Exception as e:
        st["error"] = str(e)[:200]
        prev = ICS.get(cal["id"], {})
        ICS[cal["id"]] = {"events": prev.get("events", []), "status": st}
        log.warning("calendar sync failed (%s): %s", cal.get("name"), e)
    return st


def load_ics_cache():
    for cal in S["calendars"]:
        p = os.path.join(DATA, f"ics_{cal['id']}.ics")
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    ICS[cal["id"]] = {"events": parse_ics(f.read()),
                                      "status": {"ok": True, "last": int(os.path.getmtime(p)), "error": "", "count": 0}}
            except Exception:
                pass


async def ics_loop():
    await asyncio.sleep(3)
    while True:
        for cal in list(S["calendars"]):
            await sync_calendar(cal)
        global DIRTY_SENSORS
        DIRTY_SENSORS = True
        notify_subs()
        await asyncio.sleep(1800)


def notify_subs():
    for q in list(SUBS):
        try:
            q.put_nowait(VER)
        except Exception:
            pass


# --------------------------------------------------------------------------
# Home Assistant bridge
# --------------------------------------------------------------------------
async def ha_call(method, path, payload=None, timeout=15):
    if not SUP_TOKEN:
        raise RuntimeError("Home Assistant är inte tillgängligt (ingen SUPERVISOR_TOKEN)")
    async with ClientSession(timeout=ClientTimeout(total=timeout), headers={"Authorization": f"Bearer {SUP_TOKEN}"}) as ses:
        async with ses.request(method, HA_API + path, json=payload) as r:
            txt = await r.text()
            if r.status >= 400:
                raise RuntimeError(f"HA {r.status}: {txt[:200]}")
            try:
                return json.loads(txt) if txt else None
            except Exception:
                return txt


async def ha_init():
    global LOCAL
    for _ in range(12):
        try:
            cfg = await ha_call("GET", "/config")
            HA_CFG.update(cfg or {})
            tz = _tz(HA_CFG.get("time_zone", ""))
            if tz and not OPTS.get("timezone"):
                LOCAL = tz
            st = S["settings"]
            if st.get("lat") in (None, "") and HA_CFG.get("latitude") is not None:
                st["lat"], st["lon"] = HA_CFG.get("latitude"), HA_CFG.get("longitude")
                st["city"] = st.get("city") or HA_CFG.get("location_name", "")
                bump()
            log.info("Connected to Home Assistant (%s)", HA_CFG.get("location_name"))
            return
        except Exception as e:
            log.debug("HA not ready: %s", e)
            await asyncio.sleep(5)


def slug(s):
    s = s.lower().replace("å", "a").replace("ä", "a").replace("ö", "o")
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "x"


def last_done(limit=5):
    """Senast utförda sysslor (nyast först) ur done-historiken; ångrade finns inte kvar."""
    rows = []
    pn = {p["id"]: p.get("name", "") for p in S["people"]}
    for c in S["chores"]:
        for ds, lst in (c.get("done") or {}).items():
            for e in lst:
                if e.get("ts"):
                    rows.append((e["ts"], c, e, pn.get(e.get("by"), "")))
    rows.sort(key=lambda r: r[0], reverse=True)
    out = []
    for ts, c, e, who in rows[:limit]:
        out.append({"chore": c.get("title", ""), "by": who, "slot": e.get("slot", ""),
                    "at": datetime.fromtimestamp(ts, LOCAL).strftime("%Y-%m-%dT%H:%M:%S%z"), "coins": int(c.get("coins", 0) or 0)})
    return out


async def publish_sensors():
    if not (SUP_TOKEN and PUBLISH):
        return
    d = today()
    open_items = [i for i in S["shopping"] if not i.get("done")]
    ch = [c for c in chores_for_day(d) if not c["done"] and not c.get("anytime")]
    names = {c["id"]: c.get("title", "") for c in S["chores"]}
    unacked = [m for m in S["messages"] if m.get("kind") == "urgent" and not msg_acked(m)]
    evs = [e for e in all_events(d, d + timedelta(days=30)) if e["start"] >= now().strftime("%Y-%m-%dT%H:%M") or e["allDay"]]
    nxt = evs[0] if evs else None
    meal = (S["meals"].get(d.isoformat()) or {}).get("dinner", "")
    ld = last_done()
    sensors = {
        "sensor.familjetavla_senaste_syssla": (ld[0]["chore"] if ld else T("none"), {
            "friendly_name": T("n_last"), "icon": "mdi:check-circle-outline",
            "by": ld[0]["by"] if ld else "", "at": ld[0]["at"] if ld else "", "coins": ld[0]["coins"] if ld else 0,
            "recent": ld}),
        "sensor.familjetavla_inkopslista": (len(open_items), {"friendly_name": T("n_shop"), "icon": "mdi:cart",
                                                                "items": [i["text"] for i in open_items], "unit_of_measurement": "st"}),
        "sensor.familjetavla_sysslor_kvar": (len(ch), {"friendly_name": T("n_chores"), "icon": "mdi:broom",
                                                       "chores": [names.get(c["chore"], "") for c in ch], "unit_of_measurement": "st"}),
        "sensor.familjetavla_meddelanden": (len(unacked), {"friendly_name": T("n_msgs"),
                                                           "icon": "mdi:message-alert", "unit_of_measurement": "st"}),
        "sensor.familjetavla_nasta_handelse": (nxt["title"] if nxt else T("none"), {
            "friendly_name": T("n_next"), "icon": "mdi:calendar-clock",
            "start": nxt["start"] if nxt else "", "place": nxt["place"] if nxt else ""}),
        "sensor.familjetavla_middag_idag": (meal or T("nomeal"), {"friendly_name": T("n_meal"), "icon": "mdi:silverware-fork-knife"}),
    }
    for p in S["people"]:
        sensors[f"sensor.familjetavla_{slug(p.get('name', 'x'))}_mynt"] = (
            int(p.get("coins", 0)), {"friendly_name": f"{p.get('name', '')} mynt", "icon": "mdi:star-circle", "unit_of_measurement": "mynt"})
    for eid, (state, attrs) in sensors.items():
        try:
            await ha_call("POST", f"/states/{eid}", {"state": str(state)[:250], "attributes": attrs})
        except Exception as e:
            log.debug("sensor publish failed %s: %s", eid, e)
            return


async def sensors_loop():
    global DIRTY_SENSORS
    last = 0
    while True:
        await asyncio.sleep(5)
        if (DIRTY_SENSORS and time.time() - last > 5) or time.time() - last > 120:
            DIRTY_SENSORS = False
            last = time.time()
            try:
                await publish_sensors()
            except Exception:
                log.exception("sensor loop")


def msg_acked(m):
    ack = {a.get("by") for a in m.get("ack", [])}
    to = m.get("to") or []
    if to:
        return all(t in ack for t in to)
    return bool(ack)


# --------------------------------------------------------------------------
# App-push: egen kanal till Android-appen (utan Home Assistant-appen).
# --------------------------------------------------------------------------
PUSH_LOG = []          # senaste notiserna (i minnet), nyast sist
PUSH_SEQ = 0
PUSH_SUBS = {}         # person-id -> set(asyncio.Queue)
PUSH_SEEN = {}         # person-id -> senast uppkopplad (epoch)


def push_ha(p):
    """Ska den här personen få notis via Home Assistant? (standard: ja)"""
    return (p or {}).get("push", "ha") in ("ha", "both")


def push_app(p):
    return (p or {}).get("push", "ha") in ("app", "both")


def app_push(pid, title, message, tag="", actions=None):
    global PUSH_SEQ
    PUSH_SEQ += 1
    e = {"id": PUSH_SEQ, "ts": int(time.time()), "person": pid, "title": title, "message": message,
         "tag": tag or f"ft{PUSH_SEQ}", "actions": [{"a": a, "t": t} for a, t in (actions or [])]}
    PUSH_LOG.append(e)
    del PUSH_LOG[:-200]
    for q in list(PUSH_SUBS.get(pid, ())):
        q.put_nowait(e)


async def push_stream(req):
    """Långlivad ström (SSE) med notiser till en person. ?person=ID&since=N"""
    pid = req.query.get("person", "")
    if not person(pid):
        raise web.HTTPNotFound(text="okänd person")
    since = int(req.query.get("since") or 0)
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    await resp.prepare(req)
    q = asyncio.Queue()
    PUSH_SUBS.setdefault(pid, set()).add(q)
    PUSH_SEEN[pid] = time.time()
    try:
        cutoff = time.time() - 6 * 3600
        for e in [e for e in PUSH_LOG if e["person"] == pid and e["id"] > since and e["ts"] >= cutoff]:
            await resp.write(f"data: {json.dumps(e)}\n\n".encode())
        await resp.write(b": ok\n\n")
        while True:
            try:
                e = await asyncio.wait_for(q.get(), 25)
                await resp.write(f"data: {json.dumps(e)}\n\n".encode())
            except asyncio.TimeoutError:
                PUSH_SEEN[pid] = time.time()
                await resp.write(b": ping\n\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        PUSH_SUBS.get(pid, set()).discard(q)
    return resp


async def push_action(req):
    """Knapptryck i en app-notis (Klar / Fixar det / Uppfattat)."""
    b = await req.json()
    pid, act = b.get("person", ""), str(b.get("action", ""))
    if not person(pid):
        raise web.HTTPNotFound()
    if act.startswith("FT_ACK_"):
        m = find("messages", act[7:])
        if m and not msg_acked(m):
            if not any(a.get("by") == pid for a in m.setdefault("ack", [])):
                m["ack"].append({"by": pid, "ts": int(time.time()), "via": "app"})
            bump()
    elif act.startswith(("FT_DONE|", "FT_WILL|")):
        await chore_action_from_notification(act)
    return web.json_response({"ok": True})


async def push_status(req):
    return web.json_response({pid: {"lastSeen": int(t), "online": time.time() - t < 60} for pid, t in PUSH_SEEN.items()})


async def notify_message(m, repeat=False):
    to = [p for p in (person(i) for i in (m.get("to") or [])) if p]
    frm = person(m.get("from"))
    title = ("⚠️ " if m.get("kind") == "urgent" else "") + (f"{T('from')} {frm['name']}" if frm else S["settings"].get("title") or "Familjetavlan")
    # App-kanalen: mottagarna (eller alla om meddelandet är till alla) som valt app/båda
    app_to = [p for p in (to or S["people"]) if push_app(p)]
    for p in app_to:
        if m.get("kind") == "urgent" or not repeat:
            app_push(p["id"], title, m.get("text", ""), "ft_" + m["id"], [("FT_ACK_" + m["id"], T("ack"))] if m.get("kind") == "urgent" else [])
    if not SUP_TOKEN:
        return
    services = []
    for p in to:
        if push_ha(p) and p.get("notify"):
            services += [s.strip() for s in p["notify"].split(",") if s.strip()]
    if not services and not app_to:
        services = list(NOTIFY)
    if not services:
        return
    for svc in dict.fromkeys(services):
        if "." not in svc:
            svc = "notify." + svc
        dom, name = svc.split(".", 1)
        data = {"message": m.get("text", ""), "title": title,
                "data": {"tag": "ft_" + m["id"], "ttl": 0, "priority": "high", "importance": "high",
                         "actions": [{"action": "FT_ACK_" + m["id"], "title": T("ack")}]}}
        try:
            await ha_call("POST", f"/services/{dom}/{name}", data)
        except Exception as e:
            log.warning("notify %s failed: %s", svc, e)


async def notify_loop():
    while True:
        await asyncio.sleep(30)
        try:
            t = time.time()
            for m in S["messages"]:
                if m.get("kind") == "urgent" and not msg_acked(m):
                    if t - m.get("notified", 0) >= REPEAT_MIN * 60:
                        m["notified"] = t
                        await notify_message(m, True)
            # expire old non-urgent notes (24h) and acked urgent (3 days)
            keep = []
            changed = False
            for m in S["messages"]:
                age = t - m.get("ts", t)
                if (m.get("kind") != "urgent" and age > 86400 * 2) or (m.get("kind") == "urgent" and msg_acked(m) and age > 86400 * 3):
                    changed = True
                    continue
                keep.append(m)
            if changed:
                S["messages"] = keep
                bump()
        except Exception:
            log.exception("notify loop")


async def ack_from_notification(mid):
    m = find("messages", mid)
    if not m or msg_acked(m):
        return
    for t in (m.get("to") or ["anon"]):
        if not any(a.get("by") == t for a in m.setdefault("ack", [])):
            m["ack"].append({"by": t, "ts": int(time.time()), "via": "notis"})
    bump()
    log.info("Message %s acknowledged from phone notification", mid)


async def chore_action_from_notification(act):
    """Knappar i startnotisen: 'Klar' kvitterar sysslan, 'Fixar det' markerar att personen tar den."""
    try:
        kind, cid, ds, slot, pid = act.split("|", 4)
    except ValueError:
        return
    c = find("chores", cid)
    if not c or not person(pid):
        return
    if kind == "FT_DONE":
        r = complete_chore(c, ds, pid, slot)
        log.info("Chore %s done from notification by %s: %s", cid, pid, r)
    else:
        pr = [k for k in (c.get("promised") or []) if not (k.get("date") == ds and k.get("slot", "") == slot)]
        pr.append({"date": ds, "slot": slot, "by": pid, "ts": int(time.time())})
        cut = (today() - timedelta(days=7)).isoformat()
        c["promised"] = [k for k in pr if k.get("date", "") >= cut]
        bump()


async def ha_ws_loop():
    """Listen for the 'Uppfattat' action button on mobile notifications."""
    if not SUP_TOKEN:
        return
    url = HA_API.rsplit("/api", 1)[0].replace("http", "ws", 1) + "/websocket"
    while True:
        try:
            async with ClientSession() as ses:
                async with ses.ws_connect(url, heartbeat=30) as ws:
                    await ws.receive_json()
                    await ws.send_json({"type": "auth", "access_token": SUP_TOKEN})
                    if (await ws.receive_json()).get("type") != "auth_ok":
                        raise RuntimeError("websocket auth failed")
                    await ws.send_json({"id": 1, "type": "subscribe_events", "event_type": "mobile_app_notification_action"})
                    async for m in ws:
                        if m.type != WSMsgType.TEXT:
                            continue
                        d = json.loads(m.data)
                        if d.get("type") == "event":
                            act = ((d.get("event") or {}).get("data") or {}).get("action", "")
                            if str(act).startswith("FT_ACK_"):
                                await ack_from_notification(str(act)[7:])
                            elif str(act).startswith(("FT_DONE|", "FT_WILL|")):
                                await chore_action_from_notification(str(act))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.debug("HA websocket: %s", e)
        await asyncio.sleep(15)


TOGGLE = {"switch", "light", "input_boolean", "fan", "siren", "humidifier", "automation", "group"}


async def ha_toggle(eid):
    dom = eid.split(".")[0]
    if dom in ("scene", "script"):
        await ha_call("POST", f"/services/{dom}/turn_on", {"entity_id": eid})
    elif dom == "button" or dom == "input_button":
        await ha_call("POST", f"/services/{dom}/press", {"entity_id": eid})
    elif dom == "lock":
        st = await ha_call("GET", f"/states/{eid}")
        await ha_call("POST", f"/services/lock/{'unlock' if st.get('state') == 'locked' else 'lock'}", {"entity_id": eid})
    elif dom == "cover":
        await ha_call("POST", "/services/cover/toggle", {"entity_id": eid})
    else:
        await ha_call("POST", f"/services/{dom}/toggle", {"entity_id": eid})


# --------------------------------------------------------------------------
# Auth middleware
# --------------------------------------------------------------------------
SECRET_FILE = os.path.join(DATA, "secret")


def get_secret():
    os.makedirs(DATA, exist_ok=True)
    try:
        return open(SECRET_FILE).read().strip()
    except Exception:
        s = secrets.token_hex(16)
        with open(SECRET_FILE, "w") as f:
            f.write(s)
        return s


def token_for(pin):
    return hmac.new(get_secret().encode(), pin.encode(), hashlib.sha256).hexdigest()


def pin_ok(candidate):
    return bool(PIN) and hmac.compare_digest(str(candidate), PIN)


@web.middleware
async def auth_mw(req, handler):
    if not PIN or req.remote == INGRESS_IP or req.path == "/api/health":
        return await handler(req)
    ck = req.cookies.get("ft_auth", "")
    if ck and hmac.compare_digest(ck, token_for(PIN)):
        return await handler(req)
    hdr = req.headers.get("X-Pin") or req.headers.get("Authorization", "").replace("Bearer ", "")
    q = req.query.get("pin")
    cand = hdr or q
    if cand and pin_ok(cand):
        resp = await handler(req)
        if q and req.method == "GET" and not req.path.startswith("/api/") and not req.path.startswith("/photos/"):
            resp = web.HTTPFound(req.path)
        try:
            resp.set_cookie("ft_auth", token_for(PIN), max_age=86400 * 365, httponly=True, samesite="Lax")
        except Exception:
            pass
        return resp
    if req.path in ("/", "/index.html", "/api/login", "/favicon.ico"):
        return await handler(req)
    return web.json_response({"error": "pin"}, status=401)


@web.middleware
async def error_mw(req, handler):
    try:
        return await handler(req)
    except web.HTTPException:
        raise
    except Exception as e:
        log.exception("handler error")
        return web.json_response({"error": str(e)}, status=500)


# --------------------------------------------------------------------------
# HTTP handlers
# --------------------------------------------------------------------------
async def index(req):
    with open(os.path.join(STATIC, "index.html"), "rb") as f:
        body = f.read()
    return web.Response(body=body, content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-cache"})


async def login(req):
    b = await req.json()
    if not PIN:
        return web.json_response({"ok": True})
    if not pin_ok(b.get("pin", "")):
        return web.json_response({"error": "fel PIN"}, status=403)
    r = web.json_response({"ok": True})
    r.set_cookie("ft_auth", token_for(PIN), max_age=86400 * 365, httponly=True, samesite="Lax")
    return r


def photo_list():
    try:
        return sorted(f for f in os.listdir(PHOTOS) if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
    except Exception:
        return []


async def get_state(req):
    d = today()
    return web.json_response({
        "ver": VER, "state": S, "today": {"date": d.isoformat(), "chores": chores_for_day(d)},
        "calStatus": {k: v["status"] for k, v in ICS.items()}, "photos": photo_list(),
        "ha": bool(SUP_TOKEN), "now": now().strftime("%Y-%m-%dT%H:%M:%S"), "pin": bool(PIN),
        "notifyConfigured": bool(NOTIFY),
    })


async def sse(req):
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache",
                                       "X-Accel-Buffering": "no"})
    await resp.prepare(req)
    q = asyncio.Queue()
    SUBS.add(q)
    try:
        await resp.write(f"data: {json.dumps({'ver': VER})}\n\n".encode())
        while True:
            try:
                v = await asyncio.wait_for(q.get(), 20)
                await resp.write(f"data: {json.dumps({'ver': v})}\n\n".encode())
            except asyncio.TimeoutError:
                await resp.write(b": ping\n\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        SUBS.discard(q)
    return resp


def clean_item(body):
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="objekt förväntades")
    return {k: v for k, v in body.items() if k != "id"}


async def coll_list(req):
    name = req.match_info["coll"]
    if name not in COLLS:
        raise web.HTTPNotFound()
    return web.json_response(S[name])


async def coll_create(req):
    name = req.match_info["coll"]
    if name not in COLLS:
        raise web.HTTPNotFound()
    item = clean_item(await req.json())
    item["id"] = newid()
    if name == "shopping":
        it = add_shopping(item.get("text", ""), item.get("aisle"))
        if not it:
            raise web.HTTPBadRequest(text="text saknas")
        bump()
        return web.json_response(it)
    if name == "chores":
        normalize_chore(item)
    if name == "people":
        item.setdefault("coins", 0)
        item.setdefault("color", "#4f8cff")
        item.setdefault("emoji", "🙂")
    if name == "messages":
        item["ts"] = int(time.time())
        item.setdefault("kind", "note")
        item["ack"] = []
        item["notified"] = time.time()
    S[name].append(item)
    bump()
    if name == "messages" and item.get("kind") == "urgent":
        asyncio.create_task(notify_message(item))
    if name == "calendars":
        asyncio.create_task(_sync_and_bump(item))
    return web.json_response(item)


async def _sync_and_bump(cal):
    await sync_calendar(cal)
    bump()


async def coll_patch(req):
    name, iid = req.match_info["coll"], req.match_info["id"]
    if name not in COLLS:
        raise web.HTTPNotFound()
    it = find(name, iid)
    if not it:
        raise web.HTTPNotFound()
    body = clean_item(await req.json())
    it.update(body)
    if name == "chores":
        normalize_chore(it)
    bump()
    if name == "calendars" and "url" in body:
        asyncio.create_task(_sync_and_bump(it))
    return web.json_response(it)


async def coll_delete(req):
    name, iid = req.match_info["coll"], req.match_info["id"]
    if name not in COLLS:
        raise web.HTTPNotFound()
    S[name] = [x for x in S[name] if x.get("id") != iid]
    if name == "calendars":
        ICS.pop(iid, None)
    bump()
    return web.json_response({"ok": True})


async def settings_put(req):
    S["settings"].update(clean_item(await req.json()))
    bump()
    return web.json_response(S["settings"])


async def shopping_bulk(req):
    b = await req.json()
    n = 0
    for t in b.get("items", []):
        if add_shopping(t):
            n += 1
    bump()
    return web.json_response({"added": n})


async def shopping_clear(req):
    S["shopping"] = [i for i in S["shopping"] if not i.get("done")]
    bump()
    return web.json_response({"ok": True})


async def chore_day(req):
    try:
        d = date.fromisoformat(req.query.get("date", today().isoformat()))
    except ValueError:
        raise web.HTTPBadRequest(text="datum")
    return web.json_response({"date": d.isoformat(), "chores": chores_for_day(d)})


async def chore_done(req):
    c = find("chores", req.match_info["id"])
    if not c:
        raise web.HTTPNotFound()
    b = await req.json()
    return web.json_response(complete_chore(c, b.get("date") or today().isoformat(), b.get("by") or "", b.get("slot") or ""))


def complete_chore(c, ds, by, slot):
    t = (c.get("repeat") or {}).get("type", "daily")
    done = c.setdefault("done", {})
    entry = {"by": by, "ts": int(time.time()), "slot": slot}
    if t == "after":
        ds = today().isoformat()
        lst = done.setdefault(ds, [])
        if lst and time.time() - lst[-1].get("ts", 0) < 3:
            return {"ok": True, "dup": True}
        entry["prev"] = c.get("nextDue", "")
        c["nextDue"] = next_after(c, naive_now())
    else:
        lst = done.setdefault(ds, [])
        if t != "anytime":
            if c.get("assign") == "all":
                if any(x["by"] == by and x.get("slot", "") == slot for x in lst):
                    return {"ok": True, "dup": True}
            elif any(x.get("slot", "") == slot for x in lst):
                return {"ok": True, "dup": True}
    lst.append(entry)
    for k in sorted(done.keys())[:-60]:
        done.pop(k, None)
    add_coins(by, int(c.get("coins", 0)), f"Klar: {c.get('title', '')}")
    bump()
    asyncio.create_task(notify_done(c, entry, ds, slot))
    return {"ok": True, "nextDue": c.get("nextDue")}


def rem_enabled(c, ds, slot, kind="start"):
    """Notis före start (kind=start) resp. vid utförd (kind=done): sysslans standard, med överstyrning per tillfälle."""
    pre, base = ("rem", "reminder") if kind == "start" else ("dn", "donenotify")
    if any(k.get("date") == ds and k.get("slot", "") == slot for k in c.get(pre + "_off") or []):
        return False
    if any(k.get("date") == ds and k.get("slot", "") == slot for k in c.get(pre + "_on") or []):
        return True
    return bool((c.get(base) or {}).get("on"))


async def notify_done(c, entry, ds, slot):
    """Notis när en syssla blivit utförd: vilken syssla, när, av vem."""
    if not rem_enabled(c, ds, slot, "done"):
        return
    r = c.get("donenotify") or {}
    by = entry.get("by") or ""
    who = r.get("who", "all")
    if who == "pick":
        ids = list(r.get("persons") or [])
    elif who == "assigned":
        ids = list(c.get("people") or [])
    else:
        ids = [p["id"] for p in S["people"]]
    svcs, app_ids = [], []
    for pid in ids:
        if pid == by:
            continue
        p = person(pid)
        if push_app(p):
            app_ids.append(pid)
        if push_ha(p) and p.get("notify"):
            svcs += [v.strip() for v in p["notify"].split(",") if v.strip()]
    svcs = list(dict.fromkeys(svcs)) or ([] if app_ids else list(NOTIFY))
    nm = (person(by) or {}).get("name") or "?"
    hhmm = datetime.fromtimestamp(entry.get("ts") or time.time(), LOCAL).strftime("%H:%M")
    title = f"✅ {c.get('emoji') or '🧹'} {c.get('title', '')}"
    msg = f"{T('done_a')} {nm} {T('done_b')} {hhmm}"
    for pid in app_ids:
        app_push(pid, title, msg, f"ftdone_{c['id']}_{ds}_{slot}")
    if not SUP_TOKEN:
        return
    for svc in svcs:
        if "." not in svc:
            svc = "notify." + svc
        dom, name = svc.split(".", 1)
        try:
            await ha_call("POST", f"/services/{dom}/{name}", {"message": msg, "title": title, "data": {"tag": f"ftdone_{c['id']}_{ds}_{slot}"}})
        except Exception as e:
            log.warning("done notify %s failed: %s", svc, e)


def rem_targets(c, x):
    """Startnotisens mottagare: ([(person_id, HA-tjänst)], [person_id för app-push])."""
    r = c.get("reminder") or {}
    who = r.get("who", "assigned")
    if who == "all":
        ids = [p["id"] for p in S["people"]]
    elif who == "pick":
        ids = [i for i in r.get("persons") or []]
    else:
        ids = [x["person"]] if x.get("person") else [i for i in (c.get("people") or [])]
    out, seen, app = [], set(), []
    for pid in ids:
        p = person(pid)
        if not p:
            continue
        if push_app(p):
            app.append(pid)
        if push_ha(p) and p.get("notify"):
            for v in p["notify"].split(","):
                v = v.strip()
                if v and v not in seen:
                    seen.add(v)
                    out.append((pid, v))
    if not out and not app:
        pid = x.get("person") or ""
        out = [(pid, v) for v in NOTIFY]
    return out, app


async def chore_reminders():
    n = naive_now()
    ds = n.date().isoformat()
    sent = S.setdefault("remsent", {})
    changed = False
    cutoff = time.time() - 3 * 86400
    for k in [k for k, v in sent.items() if v < cutoff]:
        sent.pop(k, None)
        changed = True
    by_id = {c["id"]: c for c in S["chores"]}
    for x in chores_for_day(n.date()):
        c = by_id.get(x["chore"])
        slot = x.get("slot") or ""
        if not c or x.get("done") or x.get("anytime") or not slot or c.get("paused"):
            continue
        if not rem_enabled(c, ds, slot):
            continue
        before = int((c.get("reminder") or {}).get("before") or 15)
        try:
            start = datetime.strptime(ds + " " + slot, "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if not (start - timedelta(minutes=before) <= n < start):
            continue
        key = f"{c['id']}|{ds}|{slot}|" + ((x.get("person") or "") if (c.get("reminder") or {}).get("who", "assigned") == "assigned" else "")
        if key in sent:
            continue
        sent[key] = time.time()
        changed = True
        left = max(1, int((start - n).total_seconds() // 60 + 0.5))
        title = f"{c.get('emoji') or '🧹'} {c.get('title', '')}"
        msg = f"{slot} · {T('rem_a')} {left} {T('rem_b')}"
        ha_t, app_t = rem_targets(c, x)
        for pid in app_t:
            base = f"{c['id']}|{ds}|{slot}|{pid}"
            app_push(pid, title, msg, "ftrem_" + key, [("FT_DONE|" + base, T("btn_done")), ("FT_WILL|" + base, T("btn_will"))])
        for pid, svc in ha_t:
            if not SUP_TOKEN:
                break
            if "." not in svc:
                svc = "notify." + svc
            dom, name = svc.split(".", 1)
            data = {"tag": "ftrem_" + key, "priority": "high", "importance": "high"}
            if pid:
                base = f"{c['id']}|{ds}|{slot}|{pid}"
                data["actions"] = [{"action": "FT_DONE|" + base, "title": T("btn_done")},
                                   {"action": "FT_WILL|" + base, "title": T("btn_will")}]
            try:
                await ha_call("POST", f"/services/{dom}/{name}", {"message": msg, "title": title, "data": data})
            except Exception as e:
                log.warning("chore reminder %s failed: %s", svc, e)
    if changed:
        save()


async def reminder_loop():
    while True:
        await asyncio.sleep(20)
        try:
            await chore_reminders()
        except Exception:
            log.exception("reminder loop")


async def chore_rem(req):
    """Slå på/av påminnelsen för ETT tillfälle (datum+klockslag). mode: on | off | default."""
    c = find("chores", req.match_info["id"])
    if not c:
        raise web.HTTPNotFound()
    b = await req.json()
    ds, slot, mode = b.get("date"), b.get("slot") or "", b.get("mode", "default")
    pre = "dn" if b.get("kind") == "done" else "rem"
    if not ds:
        raise web.HTTPBadRequest(text="date saknas")
    keep = lambda lst: [k for k in (lst or []) if not (k.get("date") == ds and k.get("slot", "") == slot)]
    c[pre + "_off"], c[pre + "_on"] = keep(c.get(pre + "_off")), keep(c.get(pre + "_on"))
    if mode == "off":
        c[pre + "_off"].append({"date": ds, "slot": slot})
    elif mode == "on":
        c[pre + "_on"].append({"date": ds, "slot": slot})
    cut = (today() - timedelta(days=30)).isoformat()
    c[pre + "_off"] = [k for k in c[pre + "_off"] if k.get("date", "") >= cut]
    c[pre + "_on"] = [k for k in c[pre + "_on"] if k.get("date", "") >= cut]
    bump()
    return web.json_response({"ok": True})


async def chore_skip(req):
    """Ta bort EN förekomst (datum + klockslag) av en syssla utan att röra resten av serien."""
    c = find("chores", req.match_info["id"])
    if not c:
        raise web.HTTPNotFound()
    b = await req.json()
    ds = b.get("date") or today().isoformat()
    slot = b.get("slot") or ""
    t = (c.get("repeat") or {}).get("type", "daily")
    if t == "after":
        # nästa förfallodag hoppas över: räkna om från nu
        c["nextDue"] = next_after(c, naive_now())
    else:
        sk = c.setdefault("skips", [])
        if not any(k.get("date") == ds and k.get("slot", "") == slot for k in sk):
            sk.append({"date": ds, "slot": slot})
        cutoff = (today() - timedelta(days=60)).isoformat()
        c["skips"] = [k for k in sk if k.get("date", "") >= cutoff]
    bump()
    return web.json_response({"ok": True, "nextDue": c.get("nextDue")})


async def chore_undo(req):
    c = find("chores", req.match_info["id"])
    if not c:
        raise web.HTTPNotFound()
    b = await req.json()
    ds = b.get("date") or today().isoformat()
    by = b.get("by")
    slot = b.get("slot")
    lst = (c.get("done") or {}).get(ds, [])
    for i in range(len(lst) - 1, -1, -1):
        if (by is None or lst[i]["by"] == by) and (slot is None or lst[i].get("slot", "") == slot):
            ent = lst.pop(i)
            if ent.get("prev"):
                c["nextDue"] = ent["prev"]
            add_coins(ent["by"], -int(c.get("coins", 0)), f"Ångrad: {c.get('title', '')}")
            break
    bump()
    return web.json_response({"ok": True})


def _shift_weekday(days, frm, to):
    out = sorted({(to if d == frm else d) for d in days})
    return out


async def chore_move(req):
    c = find("chores", req.match_info["id"])
    if not c:
        raise web.HTTPNotFound()
    b = await req.json()
    try:
        frm = date.fromisoformat(b["from"])
        to = date.fromisoformat(b["to"])
        tm = datetime.strptime(b["time"], "%H:%M").strftime("%H:%M")
    except Exception:
        raise web.HTTPBadRequest(text="from/to/time")
    slot = b.get("slot") or ""
    scope = b.get("scope", "once")
    r = c.setdefault("repeat", {"type": "daily"})
    t = r.get("type", "daily")
    note = ""
    if t == "after":
        c["nextDue"] = f"{to.isoformat()}T{tm}"
        c["moves"] = []
    elif scope == "always" and t != "anytime":
        mv0 = c.get("moves") or []
        # drar man ett redan flyttat tillfälle ska schemat ändras från dess ursprung, inte få en ny tid
        orig = next((m for m in mv0 if m.get("to") == frm.isoformat() and m.get("time", "") == slot), None)
        if orig:
            mv0.remove(orig)
            slot = orig.get("slot", "")
            frm = date.fromisoformat(orig["from"])
        times = chore_times(c)
        if slot and slot in times:
            times = [tm if x == slot else x for x in times]
        elif not times:
            times = [tm]
        else:
            times = times + [tm]
        c["times"] = sorted(set(times))
        # andra engångsflyttar för den gamla tiden följer med den nya
        for m in mv0:
            if m.get("slot", "") == slot:
                m["slot"] = tm
        if to != frm:
            if t == "weekly":
                r["days"] = _shift_weekday(r.get("days", []), (frm.weekday() + 1) % 7, (to.weekday() + 1) % 7)
            elif t == "monthly":
                r["day"] = to.day
            elif t == "once":
                r["date"] = to.isoformat()
            else:
                note = "Bara klockslaget ändrades (dagen följer schemat)"
        c["moves"] = [m for m in mv0 if m.get("from") != frm.isoformat()]
    else:
        mv = c.setdefault("moves", [])
        # flytt av redan flyttat tillfälle: uppdatera ursprunget
        orig = None
        for m in mv:
            if m.get("to") == frm.isoformat() and m.get("time", "") == slot:
                orig = m
                break
        if orig:
            mv.remove(orig)
            ofrom, oslot = orig["from"], orig.get("slot", "")
        else:
            ofrom, oslot = frm.isoformat(), slot
        mv[:] = [m for m in mv if not (m.get("from") == ofrom and m.get("slot", "") == oslot)]
        if not (ofrom == to.isoformat() and oslot == tm and t != "anytime"):
            mv.append({"from": ofrom, "slot": oslot, "to": to.isoformat(), "time": tm})
        c["moves"] = mv[-80:]
    normalize_chore(c)
    bump()
    return web.json_response({"ok": True, "note": note})


async def chore_week(req):
    try:
        st = date.fromisoformat(req.query["start"]) if req.query.get("start") else today() - timedelta(days=today().weekday())
    except ValueError:
        raise web.HTTPBadRequest(text="datum")
    days = [{"date": (st + timedelta(days=i)).isoformat(), "chores": chores_for_day(st + timedelta(days=i))} for i in range(7)]
    return web.json_response({"start": st.isoformat(), "days": days})


async def reward_redeem(req):
    r = find("rewards", req.match_info["id"])
    b = await req.json()
    p = person(b.get("person"))
    if not r or not p:
        raise web.HTTPNotFound()
    cost = int(r.get("cost", 0))
    if int(p.get("coins", 0)) < cost:
        return web.json_response({"error": "för få mynt"}, status=400)
    add_coins(p["id"], -cost, f"Belöning: {r.get('title', '')}")
    bump()
    return web.json_response({"ok": True})


async def person_payout(req):
    p = person(req.match_info["id"])
    if not p:
        raise web.HTTPNotFound()
    b = await req.json()
    n = min(int(b.get("coins", 0)), int(p.get("coins", 0)))
    if n <= 0:
        return web.json_response({"error": "inga mynt"}, status=400)
    add_coins(p["id"], -n, b.get("note") or "Utbetalning")
    bump()
    return web.json_response({"ok": True, "coins": n})


async def person_adjust(req):
    p = person(req.match_info["id"])
    if not p:
        raise web.HTTPNotFound()
    b = await req.json()
    add_coins(p["id"], int(b.get("delta", 0)), b.get("note") or "Justering")
    bump()
    return web.json_response({"ok": True})


async def habit_log(req):
    h = find("habits", req.match_info["id"])
    if not h:
        raise web.HTTPNotFound()
    b = await req.json()
    ds = b.get("date") or today().isoformat()
    log_ = h.setdefault("log", {})
    before = int(log_.get(ds, 0))
    after = max(0, before + int(b.get("delta", 1)))
    log_[ds] = after
    for k in sorted(log_.keys())[:-60]:
        log_.pop(k, None)
    tgt = max(1, int(h.get("target", 1)))
    coins = int(h.get("coins", 0))
    if coins and h.get("person"):
        if before < tgt <= after:
            add_coins(h["person"], coins, f"Vana: {h.get('title', '')}")
        elif after < tgt <= before:
            add_coins(h["person"], -coins, f"Ångrad vana: {h.get('title', '')}")
    bump()
    return web.json_response({"ok": True, "count": after})


async def msg_ack(req):
    m = find("messages", req.match_info["id"])
    if not m:
        raise web.HTTPNotFound()
    b = await req.json()
    by = b.get("by") or "anon"
    if not any(a.get("by") == by for a in m.setdefault("ack", [])):
        m["ack"].append({"by": by, "ts": int(time.time())})
    bump()
    if SUP_TOKEN:
        try:
            await ha_call("POST", "/events/familjetavla_message_acked", {"id": m["id"], "text": m.get("text", ""), "by": by})
        except Exception:
            pass
    return web.json_response({"ok": True})


async def meal_put(req):
    ds = req.match_info["date"]
    b = clean_item(await req.json())
    cur = S["meals"].setdefault(ds, {})
    cur.update(b)
    if not any(v for v in cur.values()):
        S["meals"].pop(ds, None)
    for k in sorted(S["meals"].keys())[:-400]:
        S["meals"].pop(k, None)
    bump()
    return web.json_response(cur)


async def meal_shop(req):
    ds = req.match_info["date"]
    m = S["meals"].get(ds) or {}
    r = find("recipes", m.get("recipe", ""))
    n = 0
    if r:
        for ing in r.get("ingredients", []):
            if add_shopping(ing):
                n += 1
    bump()
    return web.json_response({"added": n})


async def recipe_import(req):
    b = await req.json()
    url = (b.get("url") or "").strip()
    if not url.startswith("http"):
        raise web.HTTPBadRequest(text="ogiltig adress")
    async with ClientSession(timeout=ClientTimeout(total=25), headers={"User-Agent": "Mozilla/5.0 Familjetavlan"}) as ses:
        async with ses.get(url, allow_redirects=True) as r:
            txt = await r.text(errors="replace")
    found = None

    def walk(o):
        nonlocal found
        if found:
            return
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            t = o.get("@type")
            if t == "Recipe" or (isinstance(t, list) and "Recipe" in t):
                found = o
                return
            for v in o.values():
                if isinstance(v, (list, dict)):
                    walk(v)

    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', txt, re.S | re.I):
        try:
            walk(json.loads(m.group(1).strip()))
        except Exception:
            continue
        if found:
            break
    if not found:
        raise web.HTTPNotFound(text="Hittade inget recept på sidan")

    def steps(x):
        if isinstance(x, str):
            return [htmllib.unescape(re.sub(r"<[^>]+>", "", x)).strip()]
        out = []
        if isinstance(x, list):
            for y in x:
                out += steps(y)
        elif isinstance(x, dict):
            if "itemListElement" in x:
                out += steps(x["itemListElement"])
            elif x.get("text"):
                out += steps(x["text"])
        return [s for s in out if s]

    img = found.get("image")
    if isinstance(img, list):
        img = img[0] if img else ""
    if isinstance(img, dict):
        img = img.get("url", "")
    ing = [htmllib.unescape(str(i)).strip() for i in found.get("recipeIngredient", []) if str(i).strip()]
    rec = {"id": newid(), "title": htmllib.unescape(str(found.get("name", "Recept"))), "ingredients": ing,
           "method": "\n".join(steps(found.get("recipeInstructions", []))), "image": img if isinstance(img, str) else "",
           "source": url, "servings": str(found.get("recipeYield", "") if not isinstance(found.get("recipeYield"), list) else found["recipeYield"][0])}
    S["recipes"].append(rec)
    bump()
    return web.json_response(rec)


async def calendar_range(req):
    try:
        ws = date.fromisoformat(req.query.get("from", today().isoformat()))
        we = date.fromisoformat(req.query.get("to", (today() + timedelta(days=45)).isoformat()))
    except ValueError:
        raise web.HTTPBadRequest(text="datum")
    if (we - ws).days > 400:
        we = ws + timedelta(days=400)
    await refresh_ha_cal(ws, we)
    return web.json_response(all_events(ws, we))


async def calendars_sync(req):
    res = {}
    for cal in list(S["calendars"]):
        res[cal["id"]] = await sync_calendar(cal)
    bump()
    return web.json_response(res)


WEATHER_NAMES = {}


async def weather(req):
    st = S["settings"]
    lat, lon = st.get("lat"), st.get("lon")
    if lat in (None, "") or lon in (None, ""):
        return web.json_response({"error": "ingen plats"})
    key = ("w", lat, lon)
    c = CACHE.get(key)
    if c and time.time() - c[0] < 900:
        return web.json_response(c[1])
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,weather_code,wind_speed_10m,is_day,apparent_temperature"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_probability_max"
           "&timezone=auto&forecast_days=5&wind_speed_unit=ms")
    try:
        async with ClientSession(timeout=ClientTimeout(total=15)) as ses:
            async with ses.get(url) as r:
                data = await r.json()
        CACHE[key] = (time.time(), data)
        return web.json_response(data)
    except Exception as e:
        if c:
            return web.json_response(c[1])
        return web.json_response({"error": str(e)})


async def ha_entities(req):
    if not SUP_TOKEN:
        return web.json_response([])
    sts = await ha_call("GET", "/states")
    doms = {"switch", "light", "input_boolean", "scene", "script", "lock", "cover", "sensor", "binary_sensor", "climate",
            "automation", "fan", "button", "input_button", "person", "weather", "media_player", "input_number", "number"}
    out = []
    for s in sts:
        eid = s["entity_id"]
        if eid.split(".")[0] in doms and not eid.startswith("sensor.familjetavla_"):
            out.append({"id": eid, "name": s.get("attributes", {}).get("friendly_name", eid), "state": s.get("state")})
    return web.json_response(out)


async def ha_states(req):
    ids = [i for i in req.query.get("ids", "").split(",") if i]
    if not SUP_TOKEN or not ids:
        return web.json_response([])
    sts = await ha_call("GET", "/states")
    want = set(ids)
    res = {}
    for s in sts:
        if s["entity_id"] in want:
            a = s.get("attributes", {})
            res[s["entity_id"]] = {"id": s["entity_id"], "name": a.get("friendly_name", s["entity_id"]), "state": s["state"],
                                   "unit": a.get("unit_of_measurement", ""), "icon": a.get("icon", "")}
    return web.json_response([res[i] for i in ids if i in res])


async def ha_toggle_h(req):
    b = await req.json()
    eid = b.get("entity_id", "")
    if not re.match(r"^[a-z_]+\.[a-z0-9_]+$", eid):
        raise web.HTTPBadRequest(text="ogiltig entitet")
    await ha_toggle(eid)
    return web.json_response({"ok": True})


async def photo_upload(req):
    if len(photo_list()) >= 40:
        return web.json_response({"error": "max 40 bilder"}, status=400)
    data = await req.read()
    if len(data) > 6 * 1024 * 1024 or len(data) < 100:
        return web.json_response({"error": "ogiltig bildstorlek"}, status=400)
    ct = req.content_type
    ext = ".png" if "png" in ct else ".webp" if "webp" in ct else ".jpg"
    name = f"{int(time.time())}_{newid()}{ext}"
    with open(os.path.join(PHOTOS, name), "wb") as f:
        f.write(data)
    bump()
    return web.json_response({"name": name})


async def photo_get(req):
    name = os.path.basename(req.match_info["name"])
    p = os.path.join(PHOTOS, name)
    if not os.path.isfile(p):
        raise web.HTTPNotFound()
    return web.FileResponse(p, headers={"Cache-Control": "max-age=86400"})


async def photo_delete(req):
    name = os.path.basename(req.match_info["name"])
    p = os.path.join(PHOTOS, name)
    if os.path.isfile(p):
        os.remove(p)
    bump()
    return web.json_response({"ok": True})


async def backup(req):
    return web.Response(text=json.dumps(S, ensure_ascii=False, indent=1), content_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="familjetavlan-backup.json"'})


async def restore(req):
    global S
    b = await req.json()
    base = default_state()
    for k, v in b.items():
        if k == "settings" and isinstance(v, dict):
            base["settings"].update(v)
        elif k in base:
            base[k] = v
    S = base
    bump()
    return web.json_response({"ok": True})


async def favicon(req):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text y=".9em" font-size="90">🏠</text></svg>'
    return web.Response(text=svg, content_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})


async def health(req):
    return web.json_response({"ok": True, "ver": VER})


# --------------------------------------------------------------------------
# Widgets: RSS, TV guide (XMLTV), day info
# --------------------------------------------------------------------------
def ln(e):
    return e.tag.split("}")[-1] if isinstance(e.tag, str) else ""


def strip_html(x):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", x or ""))).strip()


def ts_any(x):
    if not x:
        return 0
    x = x.strip()
    try:
        d = email.utils.parsedate_to_datetime(x)
    except Exception:
        try:
            d = datetime.fromisoformat(x.replace("Z", "+00:00"))
        except Exception:
            return 0
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return int(d.timestamp())


def parse_feed(data, url):
    if b"<!ENTITY" in data:
        raise ValueError("ogiltig feed")
    root = ET.fromstring(data)
    name = ""
    for ch in root.iter():
        if ln(ch) in ("channel", "feed"):
            for t in ch:
                if ln(t) == "title":
                    name = strip_html(t.text)
                    break
            break
    items = []
    for it in root.iter():
        if ln(it) not in ("item", "entry"):
            continue
        d = {"title": "", "link": "", "summary": "", "ts": 0, "image": ""}
        html_body = ""
        for ch in it:
            k = ln(ch)
            if k == "title":
                d["title"] = strip_html(ch.text)
            elif k == "link":
                href = ch.get("href")
                if href:
                    if ch.get("rel") in (None, "alternate") and not d["link"]:
                        d["link"] = href
                elif ch.text and not d["link"]:
                    d["link"] = ch.text.strip()
            elif k in ("description", "summary", "encoded"):
                html_body = html_body or (ch.text or "")
            elif k == "content":
                if ch.get("url"):
                    if not d["image"] and (ch.get("medium") == "image" or str(ch.get("type", "")).startswith("image") or not ch.get("type")):
                        d["image"] = ch.get("url")
                else:
                    html_body = html_body or (ch.text or "")
            elif k in ("pubDate", "published", "updated", "date"):
                d["ts"] = d["ts"] or ts_any(ch.text)
            elif k == "enclosure" and str(ch.get("type", "")).startswith("image"):
                d["image"] = d["image"] or ch.get("url", "")
            elif k == "thumbnail" and ch.get("url"):
                d["image"] = d["image"] or ch.get("url")
        if not d["image"]:
            m = re.search(r'<img[^>]+src=["\']([^"\']+)', html_body or "")
            if m:
                d["image"] = htmllib.unescape(m.group(1))
        d["summary"] = strip_html(html_body)[:240]
        d["source"] = name or re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        if d["title"]:
            items.append(d)
    return name, items


RSS_CACHE = {}


async def fetch_feed(url, ttl=600):
    c = RSS_CACHE.get(url)
    if c and time.time() - c[0] < ttl:
        return c[1], c[2]
    url2 = re.sub(r"^feed://", "https://", url.strip(), flags=re.I)
    async with ClientSession(timeout=ClientTimeout(total=15), headers={"User-Agent": "Mozilla/5.0 Familjetavlan"}) as ses:
        async with ses.get(url2, allow_redirects=True) as r:
            if r.status != 200:
                raise RuntimeError(f"HTTP {r.status}")
            data = await r.read()
    name, items = parse_feed(data, url2)
    RSS_CACHE[url] = (time.time(), name, items)
    return name, items


async def collect_feeds(urls):
    urls = [u.strip() for u in urls if u and u.strip()][:12]
    res = await asyncio.gather(*[fetch_feed(u) for u in urls], return_exceptions=True)
    items, errors = [], []
    for u, r in zip(urls, res):
        if isinstance(r, Exception):
            errors.append({"url": u, "error": str(r)[:120]})
        else:
            items.extend(r[1])
    items.sort(key=lambda x: x["ts"], reverse=True)
    return items[:80], errors


def widget(wid, typ=None):
    for w in S["settings"].get("widgets", []) or []:
        if w.get("id") == wid and (typ is None or w.get("type") == typ):
            return w
    return None


async def rss_widget(req):
    w = widget(req.match_info["wid"], "rss")
    if not w:
        raise web.HTTPNotFound()
    items, errors = await collect_feeds(w.get("urls", []))
    return web.json_response({"items": items, "errors": errors})


async def rss_test(req):
    b = await req.json()
    items, errors = await collect_feeds(b.get("urls", []))
    return web.json_response({"items": items[:5], "errors": errors, "count": len(items)})


# ---- XMLTV ----
TV_CACHE = {}
TV_CH = {}


def xmltv_time(sv):
    sv = (sv or "").strip()
    d = datetime.strptime(sv[:14], "%Y%m%d%H%M%S")
    rest = sv[14:].strip()
    tz = timezone.utc
    m = re.match(r"^([+-])(\d{2}):?(\d{2})$", rest)
    if m:
        off = timedelta(hours=int(m.group(2)), minutes=int(m.group(3)))
        tz = timezone(off if m.group(1) == "+" else -off)
    return d.replace(tzinfo=tz).astimezone(LOCAL)


def parse_xmltv(data, wanted, t_from, t_to):
    src = gzip.GzipFile(fileobj=io.BytesIO(data)) if data[:2] == b"\x1f\x8b" else io.BytesIO(data)
    chans, progs = {}, {}
    for _, el in ET.iterparse(src, events=("end",)):
        if el.tag == "channel":
            cid = el.get("id")
            icon = el.find("icon")
            chans[cid] = {"id": cid, "name": (el.findtext("display-name") or cid).strip(), "icon": icon.get("src") if icon is not None else ""}
            el.clear()
        elif el.tag == "programme":
            cid = el.get("channel")
            if cid in wanted:
                try:
                    st, en = xmltv_time(el.get("start")), xmltv_time(el.get("stop") or el.get("start"))
                    if en >= t_from and st <= t_to:
                        cat = el.findtext("category") or ""
                        progs.setdefault(cid, []).append({
                            "s": st.strftime("%Y-%m-%dT%H:%M"), "e": en.strftime("%Y-%m-%dT%H:%M"),
                            "t": (el.findtext("title") or "").strip(), "d": (el.findtext("desc") or "").strip()[:200], "c": cat.strip()})
                except Exception:
                    pass
            el.clear()
    return chans, progs


async def xmltv_load(url, wanted):
    key = (url, tuple(sorted(wanted)))
    c = TV_CACHE.get(key)
    if c and time.time() - c[0] < 1800:
        return c[1]
    async with ClientSession(timeout=ClientTimeout(total=120), headers={"User-Agent": "Familjetavlan/1.0"}) as ses:
        async with ses.get(url, allow_redirects=True) as r:
            if r.status != 200:
                raise RuntimeError(f"HTTP {r.status}")
            if int(r.headers.get("Content-Length", "0") or 0) > 200 * 1024 * 1024:
                raise RuntimeError("filen är för stor")
            data = await r.read()
    t0 = now()
    chans, progs = await asyncio.get_event_loop().run_in_executor(None, parse_xmltv, data, set(wanted), t0 - timedelta(hours=6), t0 + timedelta(hours=40))
    TV_CH[url] = (time.time(), sorted(chans.values(), key=lambda x: x["name"].lower()))
    res = (chans, progs)
    TV_CACHE[key] = (time.time(), res)
    return res


async def tv_widget(req):
    w = widget(req.match_info["wid"], "tv")
    if not w:
        raise web.HTTPNotFound()
    url = (w.get("url") or "").strip()
    wanted = [c for c in (w.get("channels") or []) if c]
    if not url or not wanted:
        return web.json_response({"error": "välj adress och kanaler i kortets inställningar", "channels": []})
    try:
        chans, progs = await xmltv_load(url, wanted)
    except Exception as e:
        return web.json_response({"error": str(e)[:160], "channels": []})
    out = []
    for cid in wanted:
        ps = sorted(progs.get(cid, []), key=lambda x: x["s"])
        out.append({"id": cid, "name": (chans.get(cid) or {}).get("name", cid), "icon": (chans.get(cid) or {}).get("icon", ""), "programs": ps})
    return web.json_response({"channels": out, "now": now().strftime("%Y-%m-%dT%H:%M")})


async def tv_channels(req):
    url = (req.query.get("url") or "").strip()
    if not url.startswith("http"):
        raise web.HTTPBadRequest(text="ogiltig adress")
    c = TV_CH.get(url)
    if not c or time.time() - c[0] > 6 * 3600:
        try:
            await xmltv_load(url, [])
        except Exception as e:
            return web.json_response({"error": str(e)[:160], "channels": []})
        c = TV_CH.get(url)
    return web.json_response({"channels": c[1] if c else []})


# ---- Day info (namnsdag, helgdag) ----
DAYINFO = {}


async def dayinfo(req):
    d = req.query.get("date") or today().isoformat()
    try:
        dd = date.fromisoformat(d)
    except ValueError:
        raise web.HTTPBadRequest(text="datum")
    if d in DAYINFO:
        return web.json_response(DAYINFO[d])
    out = {"date": d, "namnsdag": [], "helgdag": "", "flaggdag": "", "vecka": dd.isocalendar()[1]}
    try:
        async with ClientSession(timeout=ClientTimeout(total=10)) as ses:
            async with ses.get(f"https://sholiday.faboul.se/dagar/v2.1/{dd.year}/{dd.month}/{dd.day}") as r:
                j = await r.json(content_type=None)
        x = (j.get("dagar") or [{}])[0]
        out["namnsdag"] = x.get("namnsdag") or []
        out["helgdag"] = x.get("helgdag") or ""
        out["flaggdag"] = x.get("flaggdag") or ""
        out["rod"] = (x.get("röd dag") or "") == "Ja"
        DAYINFO[d] = out
        if len(DAYINFO) > 20:
            DAYINFO.pop(next(iter(DAYINFO)))
    except Exception as e:
        out["error"] = str(e)[:100]
    return web.json_response(out)


async def on_start(app):
    load_state()
    load_ics_cache()
    app["tasks"] = [asyncio.create_task(f()) for f in (ics_loop, notify_loop, reminder_loop, sensors_loop, ha_init, ha_ws_loop)]


async def on_stop(app):
    for t in app.get("tasks", []):
        t.cancel()


def make_app():
    app = web.Application(middlewares=[error_mw, auth_mw], client_max_size=8 * 1024 * 1024)
    r = app.router
    r.add_get("/", index)
    r.add_get("/index.html", index)
    r.add_get("/api/health", health)
    r.add_get("/favicon.ico", favicon)
    r.add_post("/api/login", login)
    r.add_get("/api/state", get_state)
    r.add_get("/api/events", sse)
    r.add_get("/api/push/stream", push_stream)
    r.add_post("/api/push/action", push_action)
    r.add_get("/api/push/status", push_status)
    r.add_put("/api/settings", settings_put)
    r.add_post("/api/shopping/bulk", shopping_bulk)
    r.add_post("/api/shopping/clear_done", shopping_clear)
    r.add_get("/api/chores/day", chore_day)
    r.add_get("/api/chores/week", chore_week)
    r.add_post("/api/chores/{id}/done", chore_done)
    r.add_post("/api/chores/{id}/undo", chore_undo)
    r.add_post("/api/chores/{id}/move", chore_move)
    r.add_post("/api/chores/{id}/skip", chore_skip)
    r.add_post("/api/chores/{id}/rem", chore_rem)
    r.add_post("/api/rewards/{id}/redeem", reward_redeem)
    r.add_post("/api/people/{id}/payout", person_payout)
    r.add_post("/api/people/{id}/adjust", person_adjust)
    r.add_post("/api/habits/{id}/log", habit_log)
    r.add_post("/api/messages/{id}/ack", msg_ack)
    r.add_put("/api/meals/{date}", meal_put)
    r.add_post("/api/meals/{date}/shop", meal_shop)
    r.add_post("/api/recipes/import", recipe_import)
    r.add_get("/api/calendar", calendar_range)
    r.add_post("/api/calendars/sync", calendars_sync)
    r.add_get("/api/weather", weather)
    r.add_get("/api/rss/{wid}", rss_widget)
    r.add_post("/api/rss_test", rss_test)
    r.add_get("/api/tv/channels", tv_channels)
    r.add_get("/api/tv/{wid}", tv_widget)
    r.add_get("/api/dayinfo", dayinfo)
    r.add_get("/api/ha/entities", ha_entities)
    r.add_get("/api/ha/states", ha_states)
    r.add_post("/api/ha/toggle", ha_toggle_h)
    r.add_post("/api/photos", photo_upload)
    r.add_delete("/api/photos/{name}", photo_delete)
    r.add_get("/photos/{name}", photo_get)
    r.add_get("/api/backup", backup)
    r.add_post("/api/restore", restore)
    r.add_get("/api/{coll}", coll_list)
    r.add_post("/api/{coll}", coll_create)
    r.add_patch("/api/{coll}/{id}", coll_patch)
    r.add_delete("/api/{coll}/{id}", coll_delete)
    app.on_startup.append(on_start)
    app.on_cleanup.append(on_stop)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=getattr(logging, str(OPTS.get("log_level", "info")).upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s")
    log.info("Familjetavlan starting on port %s (PIN %s)", PORT, "on" if PIN else "off")
    web.run_app(make_app(), host="0.0.0.0", port=PORT, print=None)
