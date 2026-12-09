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
    "sv": {"from": "Från", "ack": "Uppfattat", "none": "Inget", "nomeal": "Ej planerad", "n_shop": "Familjetavlan inköp", "n_chores": "Familjetavlan sysslor kvar idag", "n_msgs": "Familjetavlan obekräftade meddelanden", "n_next": "Familjetavlan nästa händelse", "n_meal": "Familjetavlan middag idag", "n_last": "Familjetavlan senast utförd syssla", "rem_a": "Startar om", "rem_b": "min", "done_a": "Klar av", "done_b": "kl", "btn_done": "✅ Klar", "btn_will": "👍 Fixar det", "mkt_new": "Nya träffar"},
    "en": {"from": "From", "ack": "Noted", "none": "None", "nomeal": "Not planned", "n_shop": "Family Board shopping", "n_chores": "Family Board chores left today", "n_msgs": "Family Board unacknowledged messages", "n_next": "Family Board next event", "n_meal": "Family Board dinner today", "n_last": "Family Board last completed chore", "rem_a": "Starts in", "rem_b": "min", "done_a": "Done by", "done_b": "at", "btn_done": "✅ Done", "btn_will": "👍 On it", "mkt_new": "New matches"},
    "fi": {"from": "Lähettäjä", "ack": "Huomattu", "none": "Ei mitään", "nomeal": "Ei suunniteltu", "n_shop": "Perhetaulu ostokset", "n_chores": "Perhetaulu askareita jäljellä tänään", "n_msgs": "Perhetaulu kuittaamattomat viestit", "n_next": "Perhetaulu seuraava tapahtuma", "n_meal": "Perhetaulu illallinen tänään", "n_last": "Perhetaulu viimeksi tehty askare", "rem_a": "Alkaa", "rem_b": "min kuluttua", "done_a": "Tehnyt", "done_b": "klo", "btn_done": "✅ Valmis", "btn_will": "👍 Hoidan sen", "mkt_new": "Uusia osumia"},
    "nb": {"from": "Fra", "ack": "Notert", "none": "Ingenting", "nomeal": "Ikke planlagt", "n_shop": "Familietavlen handling", "n_chores": "Familietavlen oppgaver igjen i dag", "n_msgs": "Familietavlen ukvitterte meldinger", "n_next": "Familietavlen neste hendelse", "n_meal": "Familietavlen middag i dag", "n_last": "Familietavlen sist utførte oppgave", "rem_a": "Starter om", "rem_b": "min", "done_a": "Utført av", "done_b": "kl.", "btn_done": "✅ Ferdig", "btn_will": "👍 Jeg fikser det", "mkt_new": "Nye treff"},
    "da": {"from": "Fra", "ack": "Noteret", "none": "Intet", "nomeal": "Ikke planlagt", "n_shop": "Familietavlen indkøb", "n_chores": "Familietavlen pligter tilbage i dag", "n_msgs": "Familietavlen ukvitterede beskeder", "n_next": "Familietavlen næste begivenhed", "n_meal": "Familietavlen aftensmad i dag", "n_last": "Familietavlen senest udførte pligt", "rem_a": "Starter om", "rem_b": "min", "done_a": "Udført af", "done_b": "kl.", "btn_done": "✅ Færdig", "btn_will": "👍 Jeg klarer det", "mkt_new": "Nye hits"},
    "de": {"from": "Von", "ack": "Gelesen", "none": "Nichts", "nomeal": "Nicht geplant", "n_shop": "Familientafel Einkauf", "n_chores": "Familientafel Aufgaben heute übrig", "n_msgs": "Familientafel unquittierte Nachrichten", "n_next": "Familientafel nächstes Ereignis", "n_meal": "Familientafel Abendessen heute", "n_last": "Familientafel zuletzt erledigte Aufgabe", "rem_a": "Startet in", "rem_b": "Min.", "done_a": "Erledigt von", "done_b": "um", "btn_done": "✅ Erledigt", "btn_will": "👍 Mach ich", "mkt_new": "Neue Treffer"},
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
    cc = cast_cfg()
    now_t = time.time()
    tabs = S["settings"].get("tabs") or []
    cur = next((t.get("name", "") for t in tabs if t.get("id") == cc["tab"]), "") if cc["tab"] else ""
    sensors["sensor.familjetavlan_cast"] = ("på" if cc["on"] else "av", {
        "friendly_name": "Familjetavlan cast", "icon": "mdi:cast", "flik": cur or "Hela tavlan", "skarmar": cc["targets"],
        "senaste_fel": next((v.get("err") for v in CAST_ST.values() if v.get("err")), ""),
        "senaste_forsok": max([v.get("t", 0) for v in CAST_ST.values()] or [0])})
    sensors["sensor.familjetavlan_flikar"] = (len(tabs), {"friendly_name": "Familjetavlan flikar", "icon": "mdi:tab",
                                                          "flikar": [t.get("name", "") for t in tabs], "unit_of_measurement": "st"})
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
                    await ws.send_json({"id": 2, "type": "subscribe_events", "event_type": "familjetavla_cast"})
                    await ws.send_json({"id": 3, "type": "subscribe_events", "event_type": "familjetavla_cast_stop"})
                    async for m in ws:
                        if m.type != WSMsgType.TEXT:
                            continue
                        d = json.loads(m.data)
                        if d.get("type") == "event" and (d.get("event") or {}).get("event_type") in ("familjetavla_cast", "familjetavla_cast_stop"):
                            ev = d["event"]
                            ed = ev.get("data") or {}
                            try:
                                if ev["event_type"] == "familjetavla_cast":
                                    body = {k: ed[k] for k in ("entity", "tab") if k in ed}
                                    r, _st = await cast_start_core(body)
                                    log.info("Cast via HA-händelse: %s", r)
                                else:
                                    await cast_stop_core({k: ed[k] for k in ("entity",) if k in ed})
                            except Exception:
                                log.exception("cast-händelse")
                        elif d.get("type") == "event":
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
            tq = req.query.get("tab", "")
            resp = web.HTTPFound(req.path + ("?tab=" + tq if re.match(r"^[\w-]{1,40}$", tq) else ""))
        try:
            resp.set_cookie("ft_auth", token_for(PIN), max_age=86400 * 365, httponly=True, samesite="Lax")
        except Exception:
            pass
        return resp
    if req.path in ("/", "/index.html", "/cast", "/api/login", "/favicon.ico", "/navet-player-card.js"):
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
        "notifyConfigured": bool(NOTIFY), "gemini": bool(gemini_key()), "tradera": bool(all(tradera_creds())), "genBusy": GEN["busy"],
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


# ---------- Gemini: AI-genererade recept ----------
GEMINI_BASE = os.environ.get("GEMINI_BASE", "https://generativelanguage.googleapis.com")
GEMINI_FILE = os.path.join(DATA, "gemini.key")
GEN = {"busy": 0, "done": 0, "failed": 0, "last": ""}
LANG_NAME = {"sv": "svenska", "en": "English", "fi": "suomi", "nb": "norsk bokmål", "da": "dansk", "de": "Deutsch"}


def gemini_key():
    try:
        with open(GEMINI_FILE) as f:
            k = f.read().strip()
        if k:
            return k
    except OSError:
        pass
    return str(OPTS.get("gemini_key") or os.environ.get("GEMINI_KEY", "") or "").strip()


def gemini_model():
    return (S["settings"].get("geminiModel") or "gemini-2.5-flash").strip()


async def gemini_json(prompt, key=None):
    key = key or gemini_key()
    if not key:
        raise web.HTTPBadRequest(text="Ingen Gemini-nyckel sparad")
    url = f"{GEMINI_BASE}/v1beta/models/{gemini_model()}:generateContent"
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}}
    async with ClientSession(timeout=ClientTimeout(total=60)) as ses:
        async with ses.post(url, json=body, headers={"x-goog-api-key": key}) as r:
            txt = await r.text()
            if r.status != 200:
                try:
                    msg = json.loads(txt)["error"]["message"]
                except Exception:
                    msg = txt[:200]
                raise web.HTTPBadGateway(text=f"Gemini {r.status}: {msg}")
    try:
        parts = json.loads(txt)["candidates"][0]["content"]["parts"]
        out = "".join(p.get("text", "") for p in parts).strip()
        out = re.sub(r"^```(?:json)?\s*|\s*```$", "", out)
        return json.loads(out)
    except Exception:
        raise web.HTTPBadGateway(text="Gemini gav inget läsbart svar")


async def gemini_recipe(dish, servings=4):
    """Skapar (eller återanvänder) ett recept i receptboken. Returnerar receptet."""
    dish = dish.strip()
    for r in S["recipes"]:
        if r.get("title", "").strip().lower() == dish.lower():
            return r
    lang = LANG_NAME.get(S["settings"].get("lang") or "sv", "svenska")
    prompt = (f"Skriv ett vanligt, praktiskt hemmalagat recept på: {dish}. För {servings} portioner. Språk: {lang}. "
              'Svara ENDAST med JSON: {"title": str, "servings": str, "ingredients": [str med mängd och enhet, t.ex. "400 g pasta"], '
              '"method": str med numrerade steg separerade med radbrytning}. Ingen text utanför JSON.')
    d = await gemini_json(prompt)
    ing = [str(i).strip() for i in d.get("ingredients", []) if str(i).strip()]
    if not ing:
        raise web.HTTPBadGateway(text="Receptet saknade ingredienser")
    m = d.get("method", "")
    if isinstance(m, list):
        m = "\n".join(str(x) for x in m)
    rec = {"id": newid(), "title": dish, "ingredients": ing, "method": str(m).strip(), "image": "",
           "source": "Gemini AI", "servings": str(d.get("servings") or servings)}
    S["recipes"].append(rec)
    bump()
    return rec


async def gemini_plan_task(items, servings):
    for dt, dish in items:
        try:
            rec = await gemini_recipe(dish, servings)
            cur = S["meals"].setdefault(dt, {})
            if cur.get("dinner") == dish:
                cur["recipe"] = rec["id"]
                bump()
            GEN["done"] += 1
        except Exception as e:
            GEN["failed"] += 1
            GEN["last"] = str(getattr(e, "text", None) or e)[:160]
            log.warning("gemini: %s", GEN["last"])
        GEN["busy"] -= 1
        bump()
        await asyncio.sleep(0.5)
    bump()


async def gemini_plan(req):
    b = await req.json()
    items = [(i["date"], i["dish"]) for i in b.get("items", []) if i.get("date") and i.get("dish")][:60]
    if not gemini_key():
        raise web.HTTPBadRequest(text="Ingen Gemini-nyckel sparad")
    GEN.update({"done": 0, "failed": 0, "last": "", "busy": GEN["busy"] + len(items)})
    asyncio.create_task(gemini_plan_task(items, int(b.get("servings") or 4)))
    return web.json_response({"queued": len(items)})


async def gemini_one(req):
    b = await req.json()
    dish = (b.get("dish") or "").strip()
    if not dish:
        raise web.HTTPBadRequest(text="Ange en maträtt")
    rec = await gemini_recipe(dish, int(b.get("servings") or 4))
    return web.json_response(rec)


async def gemini_set(req):
    b = await req.json()
    if "key" in b:
        k = (b.get("key") or "").strip()
        if k:
            with open(GEMINI_FILE, "w") as f:
                f.write(k)
            try:
                os.chmod(GEMINI_FILE, 0o600)
            except OSError:
                pass
        else:
            try:
                os.remove(GEMINI_FILE)
            except OSError:
                pass
    if b.get("model"):
        S["settings"]["geminiModel"] = str(b["model"]).strip()
    bump()
    return web.json_response({"on": bool(gemini_key())})


async def gemini_test(req):
    d = await gemini_json('Svara med JSON: {"ok": true}')
    return web.json_response({"ok": bool(d)})


async def gemini_status(req):
    return web.json_response({"on": bool(gemini_key()), **GEN})


async def shopping_clear_all(req):
    n = len(S["shopping"])
    S["shopping"] = []
    bump()
    return web.json_response({"removed": n})


async def recipes_delete(req):
    """{ids:[...]} eller {all:true}. Kopplingar från måltider tas bort."""
    b = await req.json()
    ids = {r["id"] for r in S["recipes"]} if b.get("all") else set(b.get("ids") or [])
    n = len([r for r in S["recipes"] if r["id"] in ids])
    S["recipes"] = [r for r in S["recipes"] if r["id"] not in ids]
    for m in S["meals"].values():
        if m.get("recipe") in ids:
            m["recipe"] = ""
    bump()
    return web.json_response({"removed": n})


async def meals_clear(req):
    """{dates:[...]} eller {random:true}; recipes:true tar även bort kopplade recept som inte används av andra dagar."""
    b = await req.json()
    if b.get("random"):
        dates = [k for k, m in S["meals"].items() if m.get("rnd")]
    else:
        dates = [d for d in (b.get("dates") or []) if d in S["meals"]]
    rids = set()
    for k in dates:
        m = S["meals"][k]
        if m.get("recipe"):
            rids.add(m["recipe"])
        m["dinner"], m["recipe"], m["rnd"] = "", "", False
        if not any(v for v in m.values()):
            S["meals"].pop(k, None)
    removed = 0
    if b.get("recipes"):
        used = {m.get("recipe") for m in S["meals"].values()}
        gone = {r for r in rids if r not in used}
        removed = len([r for r in S["recipes"] if r["id"] in gone])
        S["recipes"] = [r for r in S["recipes"] if r["id"] not in gone]
    bump()
    return web.json_response({"days": len(dates), "recipes": removed})


# ---------- Bevakning: Tradera + Blocket ----------
TRADERA_BASE = os.environ.get("TRADERA_BASE", "https://api.tradera.com")
TRADERA_FILE = os.path.join(DATA, "tradera.key")
MKT = {}
MKT_LOCK = {}
MKT_TYPES = ("tradera", "blocket")
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def tradera_creds():
    try:
        with open(TRADERA_FILE) as f:
            d = json.load(f)
        if d.get("id") and d.get("key"):
            return str(d["id"]).strip(), str(d["key"]).strip()
    except (OSError, ValueError):
        pass
    return str(OPTS.get("tradera_app_id") or os.environ.get("TRADERA_APP_ID", "") or "").strip(), \
        str(OPTS.get("tradera_app_key") or os.environ.get("TRADERA_APP_KEY", "") or "").strip()


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def parse_ts(v):
    if v in (None, ""):
        return 0
    if isinstance(v, (int, float)):
        return int(v / 1000) if v > 1e11 else int(v)
    try:
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


async def fetch_tradera(w):
    aid, key = tradera_creds()
    if not aid or not key:
        raise RuntimeError("Tradera AppId/AppKey saknas (Inställningar → Tradera)")
    q = (w.get("query") or "").strip()
    if not q:
        raise RuntimeError("Ange ett sökord")
    params = {"query": q, "pageNumber": "0"}
    if _int(w.get("category")):
        params["categoryId"] = str(_int(w["category"]))
    async with ClientSession(timeout=ClientTimeout(total=25), headers={"X-App-Id": aid, "X-App-Key": key, "Accept": "application/json"}) as ses:
        async with ses.get(f"{TRADERA_BASE}/v4/search", params=params) as r:
            txt = await r.text()
            if r.status in (401, 403):
                raise RuntimeError(f"Tradera nekade nyckeln (HTTP {r.status})")
            if r.status != 200:
                raise RuntimeError(f"Tradera svarade HTTP {r.status}")
    d = json.loads(txt)
    if d.get("errors"):
        raise RuntimeError("Tradera: " + str((d["errors"][0] or {}).get("message", "fel"))[:120])
    out = []
    for it in d.get("items") or []:
        if it.get("isEnded"):
            continue
        bids = _int(it.get("bidCount")) or 0
        mb, nb, bn = _int(it.get("maxBid")), _int(it.get("nextBid")), _int(it.get("buyItNowPrice"))
        if bids and mb:
            price, label = mb, "bid"
        elif nb is not None and (it.get("itemType") or "").lower() != "purebuyitnow":
            price, label = nb, "start"
        else:
            price, label = bn, "bin"
        img = it.get("thumbnailLink") or next((x.get("url") for x in (it.get("imageLinks") or []) if x.get("url")), "")
        url = it.get("itemUrl") or f"https://www.tradera.com/item/{it.get('id')}"
        out.append({"id": "t" + str(it.get("id")), "title": htmllib.unescape(it.get("shortDescription") or "?"), "price": price, "plabel": label,
                    "bin": bn if label != "bin" else None, "bids": bids, "end": parse_ts(it.get("endDate")), "loc": it.get("sellerAlias") or "",
                    "ts": 0, "url": url, "image": img or "", "src": "tradera"})
    return out


# -- Blocket (inget officiellt API: läser sökresultatssidan, flera format provas) --
_TITLE_K = ("heading", "title", "subject", "name")
_ID_K = ("ad_id", "adId", "item_id", "itemId", "listing_id", "id")


def _pick(d, *keys):
    for k in keys:
        if d.get(k) not in (None, "", [], {}):
            return d[k]
    return None


def _bl_price(v):
    if isinstance(v, dict):
        w = _pick(v, "value", "amount", "price", "raw")
        if w is None:
            for x in v.values():
                r = _bl_price(x) if isinstance(x, (dict, list, int, float)) and not isinstance(x, bool) else None
                if r is not None:
                    return r
        v = w
    if isinstance(v, list) and v:
        v = _bl_price(v[0])
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        m = re.sub(r"[^\d]", "", v)
        return int(m) if m else None
    return None


def _deep(d, pred, depth=3):
    """Första icke-tomma värdet vars nyckel uppfyller pred, även i nästlade objekt."""
    if depth < 0:
        return None
    if isinstance(d, dict):
        for k, v in d.items():
            if v not in (None, "", [], {}) and pred(str(k).lower()):
                return v
        for v in d.values():
            if isinstance(v, (dict, list)):
                r = _deep(v, pred, depth - 1)
                if r not in (None, "", [], {}):
                    return r
    elif isinstance(d, list):
        for v in d[:6]:
            r = _deep(v, pred, depth - 1)
            if r not in (None, "", [], {}):
                return r
    return None


def _bl_norm(d, base):
    title = _pick(d, *_TITLE_K)
    iid = _pick(d, *_ID_K)
    if not isinstance(title, str) or iid is None or isinstance(iid, (dict, list)):
        return None
    hint = ("price", "pris", "loc", "municip", "image", "img", "thumb", "url", "time", "date", "publish", "area", "media", "city")
    if not any(any(h in str(k).lower() for h in hint) for k in d):
        return None
    price = _bl_price(d.get("price"))
    if price is None:
        price = _bl_price(_deep(d, lambda k: "price" in k or "pris" in k))
    loc = _pick(d, "location", "municipality", "city", "area")
    if loc is None:
        loc = _deep(d, lambda k: any(x in k for x in ("location", "municip", "city", "region", "place", "area", "ort")))
    if isinstance(loc, dict):
        loc = _pick(loc, "name", "municipality", "city", "label", "region") or ""
    elif isinstance(loc, list):
        loc = ", ".join(str(x.get("name") if isinstance(x, dict) else x) for x in loc[:2])
    img = _pick(d, "image", "images", "image_url", "imageUrl", "thumbnail")
    if img is None:
        img = _deep(d, lambda k: any(x in k for x in ("image", "img", "thumb", "photo", "picture")))
    if isinstance(img, list) and img:
        img = img[0]
    if isinstance(img, dict):
        img = _pick(img, "url", "path", "src") or ""
    url = _pick(d, "canonical_url", "share_url", "url", "link", "href") or f"https://www.blocket.se/recommerce/forsale/item/{iid}"
    from urllib.parse import urljoin
    url = urljoin(base, str(url))
    ptxt = ""
    if price is None and isinstance(d.get("price"), str):
        ptxt = d["price"][:30]
    ts = parse_ts(_pick(d, "timestamp", "list_time", "published", "date"))
    if not ts:
        ts = parse_ts(_deep(d, lambda k: any(x in k for x in ("time", "date", "publish", "created", "listed"))))
    desc = _pick(d, "description", "body", "subtitle", "text", "extra_info", "tagline")
    if not isinstance(desc, str):
        desc = ""
    if not ptxt and price is None:
        pv = _deep(d, lambda k: "price" in k)
        if isinstance(pv, dict):
            pv = _pick(pv, "label", "text", "value", "display")
        ptxt = pv[:30] if isinstance(pv, str) else ""
    return {"id": "b" + str(iid), "title": htmllib.unescape(title.strip()), "price": price, "plabel": "ask", "ptext": ptxt, "bin": None, "bids": 0, "end": 0,
            "loc": str(loc or "") if not isinstance(loc, (dict, list)) else "", "ts": ts, "desc": re.sub(r"\s+", " ", desc)[:110], "raw": json.dumps(d, ensure_ascii=False, default=str)[:1800], "url": url,
            "image": urljoin(base, str(img)) if isinstance(img, str) and img else "", "src": "blocket"}


def _walk(o, base, out, depth=0):
    if depth > 14:
        return
    if isinstance(o, dict):
        it = _bl_norm(o, base)
        if it:
            out.append(it)
        for v in o.values():
            if isinstance(v, (dict, list)):
                _walk(v, base, out, depth + 1)
    elif isinstance(o, list):
        for v in o:
            _walk(v, base, out, depth + 1)


BL_LAST = {}


def _unescape_rsc(html):
    """Next.js app router: self.__next_f.push([1,"..."]) – sätt ihop och avkoda strängarna."""
    parts = []
    for m in re.finditer(r'self\.__next_f\.push\(\[\d+,"((?:[^"\\]|\\.)*)"\]\)', html):
        try:
            parts.append(json.loads('"' + m.group(1) + '"'))
        except ValueError:
            continue
    return "".join(parts)


def _obj_around(text, pos, up=0):
    """JSON-objektet som omsluter position pos (up = antal nivåer uppåt)."""
    start, depth, i = None, 0, pos
    lvl = up
    while i >= 0:
        c = text[i]
        if c == "}":
            depth += 1
        elif c == "{":
            if depth == 0:
                if lvl == 0:
                    start = i
                    break
                lvl -= 1
            else:
                depth -= 1
        i -= 1
    if start is None:
        return None
    depth, ins, esc_, j = 0, False, False, start
    while j < len(text) and j - start < 60000:
        c = text[j]
        if ins:
            if esc_:
                esc_ = False
            elif c == "\\":
                esc_ = True
            elif c == '"':
                ins = False
        elif c == '"':
            ins = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:j + 1])
                except ValueError:
                    return None
        j += 1
    return None


def _scan_objects(text, base, out):
    n = 0
    for m in re.finditer(r'"(?:heading|ad_id|adId)"\s*:', text):
        n += 1
        if n > 400:
            break
        for up in range(0, 3):
            o = _obj_around(text, m.start(), up)
            if isinstance(o, dict):
                it = _bl_norm(o, base)
                if it and (it["price"] is not None or it["loc"] or it["ptext"] or it["image"] or it["ts"]):
                    out.append(it)
                    break


def _text_of(h):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _cards_from_html(html, base):
    from urllib.parse import urljoin
    out = []
    blocks = re.findall(r"<article\b.*?</article>", html, re.S)
    if not blocks:   # inga article-taggar: dela upp vid varje annonslänk
        pos = [m.start() for m in re.finditer(r'href="[^"]*?/(?:item|annons)[^"]*?\d{6,}', html)]
        blocks = []
        for i, p0 in enumerate(pos):
            st = (html.find("</a>", pos[i - 1]) + 4) if i and p0 - pos[i - 1] < 4000 else max(0, p0 - 1500)
            blocks.append(html[st:html.find("</a>", p0) + 4])
    for blk in blocks:
        lm = re.search(r'href="([^"]*?/(?:item|annons)[^"]*?(\d{6,})[^"]*)"', blk)
        if not lm:
            continue
        iid = lm.group(2)
        generic = {"gå till annonsen", "go to ad", "annons", "läs mer", "spara annons", "spara"}
        cands = []
        for m in re.finditer(r'(?:aria-label|title|alt)="([^"]{4,160})"', blk):
            cands.append(htmllib.unescape(m.group(1)).strip())
        for m in re.finditer(r"<(?:h[1-6]|p|span|div)[^>]*>([^<]{4,160})</", blk):
            cands.append(htmllib.unescape(m.group(1)).strip())
        texts = [c for c in cands if c.lower() not in generic and not re.fullmatch(r"[\d\s .,]*(kr|:-)?", c)]
        title = texts[0] if texts else ""
        full = _text_of(blk)
        pm = re.search(r"(\d[\d\s .]*)\s*(?:kr|:-)", full)
        pr = _bl_price(pm.group(1)) if pm else None
        im = re.search(r'<img[^>]+(?:src|data-src)="([^"]+)"', blk)
        tm = re.search(r'datetime="([^"]+)"', blk)
        if not title:
            continue
        out.append({"id": "b" + iid, "title": title[:140], "price": pr, "plabel": "ask", "ptext": "", "bin": None, "bids": 0, "end": 0, "loc": "",
                    "ts": parse_ts(tm.group(1)) if tm else 0, "desc": full[:110], "raw": "", "url": urljoin(base, lm.group(1)),
                    "image": urljoin(base, im.group(1)) if im else "", "src": "blocket"})
    return out


def parse_blocket(html, base):
    out = []
    for m in re.finditer(r"<script[^>]*(?:id=\"__NEXT_DATA__\"|type=\"application/(?:ld\+)?json\")[^>]*>(.*?)</script>", html, re.S):
        try:
            _walk(json.loads(m.group(1)), base, out)
        except ValueError:
            continue
    if not out:
        rsc = _unescape_rsc(html)
        if rsc:
            _scan_objects(rsc, base, out)
    if not out:
        _scan_objects(html, base, out)
    if not out:
        out = _cards_from_html(html, base)
    seen, res = set(), []
    for it in out:
        if it["id"] not in seen:
            seen.add(it["id"])
            res.append(it)
    return res


async def fetch_blocket(w):
    from urllib.parse import quote
    url = (w.get("url") or "").strip()
    q = (w.get("query") or "").strip()
    if not url.startswith("http"):
        if not q:
            raise RuntimeError("Ange ett sökord eller klistra in en Blocket-sökadress")
        url = f"https://www.blocket.se/recommerce/forsale/search?q={quote(q)}&sort=PUBLISHED_DESC"
    hdr = {"User-Agent": BROWSER_UA, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "sv-SE,sv;q=0.9,en;q=0.5"}
    async with ClientSession(timeout=ClientTimeout(total=25), headers=hdr) as ses:
        async with ses.get(url) as r:
            html = await r.text()
            if r.status in (403, 429):
                raise RuntimeError(f"Blocket blockerade anropet (HTTP {r.status}) – försök igen senare eller sällan")
            if r.status != 200:
                raise RuntimeError(f"Blocket svarade HTTP {r.status}")
            base = str(r.url)
    items = parse_blocket(html, base)
    scripts = [(re.search(r'id="([^"]+)"', m.group(1)) or re.search(r'type="([^"]+)"', m.group(1)) or [None, "-"])[1] if m.group(1) else "-" for m in re.finditer(r"<script([^>]*)>", html)]
    ix = html.find("/item/")
    BL_LAST.clear()
    BL_LAST.update({"len": len(html), "scripts": scripts[:25], "rsc": len(_unescape_rsc(html)), "snippet": html[max(0, ix - 700):ix + 1300] if ix >= 0 else html[:1500]})
    if not items:
        raise RuntimeError("Hittade inga annonser – sökningen gav inget, eller Blocket har ändrat sidan/blockerat anropet")
    return items


def mkt_filter(w, items):
    mx = _int(w.get("maxprice"))
    if mx:
        items = [i for i in items if i["price"] is None or i["price"] <= mx]
    sort = w.get("sort") or ""
    if sort == "price":
        items = sorted(items, key=lambda i: (i["price"] is None, i["price"] or 0))
    elif sort == "end":
        items = sorted(items, key=lambda i: (not i["end"], i["end"]))
    elif w.get("type") == "blocket" and any(i["ts"] for i in items):
        items = sorted(items, key=lambda i: -i["ts"])
    return items


async def mkt_notify(w, new_items):
    nm = w.get("title") or ("Tradera" if w["type"] == "tradera" else "Blocket")
    title = f"🛍 {nm}: {T('mkt_new')} ({len(new_items)})"
    lines = []
    for i in new_items[:3]:
        pr = f" – {i['price']} kr" if i.get("price") is not None else ""
        lines.append(i["title"][:60] + pr)
    msg = "\n".join(lines) + (f"\n+{len(new_items) - 3}" if len(new_items) > 3 else "")
    url = new_items[0]["url"]
    for p in S["people"]:
        if push_app(p):
            app_push(p["id"], title, msg, "ftmkt_" + w["id"])
    if not SUP_TOKEN:
        return
    svcs = list(NOTIFY)
    for p in S["people"]:
        if push_ha(p) and p.get("notify"):
            svcs += [v.strip() for v in p["notify"].split(",") if v.strip()]
    for svc in dict.fromkeys(svcs):
        if "." not in svc:
            svc = "notify." + svc
        dom, name = svc.split(".", 1)
        try:
            await ha_call("POST", f"/services/{dom}/{name}", {"message": msg, "title": title, "data": {"tag": "ftmkt_" + w["id"], "url": url, "clickAction": url}})
        except Exception as e:
            log.warning("market notify %s failed: %s", svc, e)


async def market_refresh(w, force=False):
    wid = w["id"]
    ivl = max(10, _int(w.get("mins")) or 20) * 60
    e = MKT.get(wid)
    sig = json.dumps([w.get("type"), w.get("query"), w.get("url"), w.get("category")])
    if e and e.get("sig") != sig:
        e = None
        S.get("mkt", {}).pop(wid, None)
    if e and not force and time.time() - e["ts"] < ivl:
        return e
    lock = MKT_LOCK.setdefault(wid, asyncio.Lock())
    async with lock:
        e = MKT.get(wid)
        if e and e.get("sig") == sig and not force and time.time() - e["ts"] < ivl:
            return e
        try:
            items = await (fetch_tradera(w) if w["type"] == "tradera" else fetch_blocket(w))
            err = ""
        except Exception as ex:
            items, err = None, str(ex)[:200]
        if items is None:
            old = (e or {}).get("items", [])
            MKT[wid] = {"ts": time.time() - ivl + 120, "items": old, "error": err, "sig": sig}   # försök igen om ~2 min
            return MKT[wid]
        st = S.setdefault("mkt", {}).setdefault(wid, {"init": False, "seen": {}})
        now_t = int(time.time())
        fresh = []
        for it in items:
            if it["id"] not in st["seen"]:
                st["seen"][it["id"]] = now_t if st["init"] else 0
                if st["init"]:
                    fresh.append(it)
        st["init"] = True
        if len(st["seen"]) > 400:
            keep = sorted(st["seen"].items(), key=lambda kv: kv[1], reverse=True)[:300]
            st["seen"] = dict(keep)
        MKT[wid] = {"ts": time.time(), "items": items, "error": "", "sig": sig}
        bump()
        fresh = mkt_filter(w, fresh)
        if fresh and w.get("notify"):
            asyncio.create_task(mkt_notify(w, fresh))
        return MKT[wid]


def mkt_view(w, e):
    st = S.get("mkt", {}).get(w["id"], {"seen": {}})
    cut = time.time() - 24 * 3600
    items = []
    for it in mkt_filter(w, e["items"])[:40]:
        x = {k: v for k, v in it.items() if k != "raw"}
        x["new"] = (st["seen"].get(it["id"]) or 0) > cut
        items.append(x)
    return {"items": items, "error": e.get("error", ""), "ts": int(e["ts"])}


async def market_widget(req):
    w = widget(req.match_info["wid"])
    if not w or w.get("type") not in MKT_TYPES:
        raise web.HTTPNotFound()
    e = await market_refresh(w, force=req.query.get("force") == "1")
    return web.json_response(mkt_view(w, e))


async def market_debug(req):
    w = widget(req.match_info["wid"])
    if not w or w.get("type") not in MKT_TYPES:
        raise web.HTTPNotFound()
    e = await market_refresh(w, force=True)
    return web.json_response({"error": e.get("error", ""), "count": len(e["items"]), "first": [{k: v for k, v in i.items() if k != "raw"} | {"raw": i.get("raw", "")} for i in e["items"][:2]], "html": dict(BL_LAST)})


async def market_test(req):
    b = await req.json()
    w = {"id": "_test", "type": b.get("type") if b.get("type") in MKT_TYPES else "tradera", **{k: b.get(k) for k in ("query", "url", "category", "maxprice", "sort")}}
    try:
        items = await (fetch_tradera(w) if w["type"] == "tradera" else fetch_blocket(w))
        items = mkt_filter(w, items)
        return web.json_response({"count": len(items), "sample": [i["title"] for i in items[:3]], "error": ""})
    except Exception as ex:
        return web.json_response({"count": 0, "sample": [], "error": str(ex)[:200]})


async def market_loop():
    while True:
        await asyncio.sleep(60)
        try:
            for w in list(S["settings"].get("widgets", []) or []):
                if w.get("type") in MKT_TYPES and w.get("notify"):
                    await market_refresh(w)
        except Exception:
            log.exception("market loop")


async def tradera_set(req):
    b = await req.json()
    if b.get("clear"):
        try:
            os.remove(TRADERA_FILE)
        except OSError:
            pass
    elif b.get("id") and b.get("key"):
        with open(TRADERA_FILE, "w") as f:
            json.dump({"id": str(b["id"]).strip(), "key": str(b["key"]).strip()}, f)
        try:
            os.chmod(TRADERA_FILE, 0o600)
        except OSError:
            pass
    MKT.clear()
    bump()
    return web.json_response({"on": bool(all(tradera_creds()))})


# ---------- Kamerakort (Home Assistant-kamera, MJPEG, stillbild, RTSP via ffmpeg) ----------
CAM_ACTIVE = {"n": 0}
CAM_MAX = 6


def cam_widget(wid):
    for w in S["settings"].get("widgets", []) or []:
        if w.get("id") == wid and w.get("type") == "camera":
            return w
    return None


def cam_upstream(w):
    """(url, headers) för MJPEG/stillbild; kameraadressen läses alltid från sparad konfiguration."""
    k = w.get("kind", "ha")
    if k == "ha":
        ent = str(w.get("entity", ""))
        if not re.match(r"^camera\.[A-Za-z0-9_]+$", ent):
            raise ValueError("Välj en kamera")
        return HA_API + "/camera_proxy_stream/" + ent, {"Authorization": f"Bearer {SUP_TOKEN}"}
    url = str(w.get("url", "")).strip()
    if not re.match(r"^https?://", url):
        raise ValueError("Ange en adress som börjar med http:// eller https://")
    return url, {}


async def camera_entities(req):
    st = await ha_call("GET", "/states") or []
    return web.json_response({"cameras": [{"entity": e["entity_id"], "name": (e.get("attributes") or {}).get("friendly_name") or e["entity_id"]}
                                          for e in st if e.get("entity_id", "").startswith("camera.")]})


async def camera_stream(req):
    w = cam_widget(req.match_info["wid"])
    if not w:
        return web.Response(status=404, text="okänt kamerakort")
    if CAM_ACTIVE["n"] >= CAM_MAX:
        return web.Response(status=429, text="För många öppna kamerabilder")
    CAM_ACTIVE["n"] += 1
    try:
        if w.get("kind") == "rtsp":
            return await camera_rtsp(req, w)
        try:
            url, hd = cam_upstream(w)
        except ValueError as ex:
            return web.Response(status=400, text=str(ex))
        async with ClientSession(timeout=ClientTimeout(total=None, sock_connect=10, sock_read=30), headers=hd) as ses:
            async with ses.get(url) as r:
                if r.status != 200:
                    return web.Response(status=502, text=f"Kameran svarade {r.status}")
                resp = web.StreamResponse(headers={"Content-Type": r.headers.get("Content-Type", "image/jpeg"), "Cache-Control": "no-store"})
                await resp.prepare(req)
                async for chunk in r.content.iter_chunked(16384):
                    await resp.write(chunk)
                return resp
    except (ConnectionResetError, asyncio.CancelledError):
        raise
    except Exception as ex:
        log.warning("camera %s: %s", req.match_info["wid"], ex)
        return web.Response(status=502, text=str(ex)[:120])
    finally:
        CAM_ACTIVE["n"] -= 1


async def camera_snap(req):
    """En enda bild (för kameror som bara ger stillbilder)."""
    w = cam_widget(req.match_info["wid"])
    if not w:
        return web.Response(status=404)
    try:
        if w.get("kind") == "ha":
            url = HA_API + "/camera_proxy/" + str(w.get("entity", ""))
            hd = {"Authorization": f"Bearer {SUP_TOKEN}"}
            if not re.match(r"^camera\.[A-Za-z0-9_]+$", str(w.get("entity", ""))):
                return web.Response(status=400, text="Välj en kamera")
        else:
            url, hd = cam_upstream(w)
        async with ClientSession(timeout=ClientTimeout(total=15), headers=hd) as ses:
            async with ses.get(url) as r:
                body = await r.read()
                if r.status != 200:
                    return web.Response(status=502, text=f"Kameran svarade {r.status}")
                return web.Response(body=body, content_type=r.headers.get("Content-Type", "image/jpeg").split(";")[0],
                                    headers={"Cache-Control": "no-store"})
    except Exception as ex:
        return web.Response(status=502, text=str(ex)[:120])


async def camera_rtsp(req, w):
    url = str(w.get("url", "")).strip()
    if not re.match(r"^rtsps?://", url):
        return web.Response(status=400, text="Adressen ska börja med rtsp://")
    fps = max(1, min(15, int(w.get("fps") or 5)))
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-rtsp_transport", "tcp", "-i", url, "-an",
           "-vf", f"fps={fps},scale=800:-2", "-q:v", "6", "-f", "mpjpeg", "pipe:1"]
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    except FileNotFoundError:
        return web.Response(status=501, text="ffmpeg saknas i tillägget")
    try:
        first = await asyncio.wait_for(proc.stdout.read(16384), timeout=20)
        if not first:
            return web.Response(status=502, text="Fick ingen bild från RTSP-adressen")
        resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace;boundary=ffmpeg", "Cache-Control": "no-store"})
        await resp.prepare(req)
        await resp.write(first)
        while True:
            chunk = await proc.stdout.read(16384)
            if not chunk:
                break
            await resp.write(chunk)
        return resp
    except asyncio.TimeoutError:
        return web.Response(status=504, text="RTSP-kameran svarade inte")
    finally:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        await proc.wait()


# ---------- Diagramkort: historik för en Home Assistant-entitet ----------
async def ha_history(req):
    ent = req.query.get("entity", "")
    if not re.match(r"^[a-z_]+\.[A-Za-z0-9_]+$", ent):
        return web.json_response({"error": "Välj en entitet"})
    try:
        hours = max(1, min(720, int(float(req.query.get("hours", "24")))))
    except ValueError:
        hours = 24
    try:
        t0 = datetime.now(timezone.utc) - timedelta(hours=hours)
        res = await ha_call("GET", "/history/period/" + t0.strftime("%Y-%m-%dT%H:%M:%S+00:00") + "?filter_entity_id=" + ent + "&minimal_response&no_attributes", timeout=30)
        st = await ha_call("GET", "/states/" + ent)
    except Exception as ex:
        return web.json_response({"error": str(ex)[:160]})
    rows = (res or [[]])[0] if isinstance(res, list) and res else []
    pts = []
    for r in rows:
        try:
            v = float(r.get("state"))
        except (TypeError, ValueError):
            continue
        ts = r.get("last_changed") or r.get("last_updated")
        if not ts:
            continue
        try:
            pts.append([int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000), v])
        except ValueError:
            continue
    if len(pts) > 400:   # glesa ut jämnt
        step = len(pts) / 400.0
        pts = [pts[int(i * step)] for i in range(400)] + [pts[-1]]
    a = (st or {}).get("attributes", {}) if isinstance(st, dict) else {}
    return web.json_response({"points": pts, "unit": a.get("unit_of_measurement", ""), "name": a.get("friendly_name", ent),
                              "now": (st or {}).get("state") if isinstance(st, dict) else None, "from": int(t0.timestamp() * 1000)})


# ---------- HTML-flikar: data som sidan sparar (localStorage) delas mellan alla enheter ----------
HSTORE_FILE = os.path.join(DATA, "htmlstore.json")
HSTORE = {}
try:
    with open(HSTORE_FILE, encoding="utf-8") as _f:
        HSTORE = json.load(_f)
except Exception:
    HSTORE = {}


def hstore_save():
    tmp = HSTORE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(HSTORE, f, ensure_ascii=False)
    os.replace(tmp, HSTORE_FILE)


def hstore_id(req):
    tid = req.match_info["tid"]
    if not re.match(r"^[\w-]{1,40}$", tid):
        raise web.HTTPBadRequest(text="felaktigt flik-id")
    return tid


async def hstore_get(req):
    return web.json_response(HSTORE.get(hstore_id(req), {}))


async def hstore_put(req):
    tid = hstore_id(req)
    b = await req.json()
    d = HSTORE.setdefault(tid, {})
    if b.get("clear"):
        d.clear()
    for k, v in (b.get("set") or {}).items():
        d[str(k)[:200]] = str(v)
    for k in b.get("del") or []:
        d.pop(str(k), None)
    hstore_save()
    return web.json_response({"ok": True, "keys": len(d)})


# ---------- Musikkort: styr media_player-entiteter i Home Assistant (Spotify, Sonos m.fl.) ----------
MP_RE = re.compile(r"^media_player\.[A-Za-z0-9_]+$")


def mp_brief(st):
    a = st.get("attributes") or {}
    pic = a.get("entity_picture") or ""
    return {"id": st.get("entity_id"), "name": a.get("friendly_name") or st.get("entity_id"), "state": st.get("state"),
            "title": a.get("media_title") or "", "artist": a.get("media_artist") or a.get("media_album_artist") or "",
            "album": a.get("media_album_name") or "", "channel": a.get("media_channel") or "",
            "art": hashlib.md5(pic.encode()).hexdigest()[:10] if pic else "",
            "vol": a.get("volume_level"), "muted": a.get("is_volume_muted"), "source": a.get("source") or "",
            "sources": (a.get("source_list") or [])[:200], "shuffle": a.get("shuffle"), "repeat": a.get("repeat"),
            "group": a.get("group_members") or [], "feat": a.get("supported_features") or 0,
            "pos": a.get("media_position"), "dur": a.get("media_duration")}


MP_KIND = {"t": 0, "m": None}


async def mp_kinds():
    """entity -> 'Sonos' / 'Spotify' / 'Cast'. None om HA:s mall-API inte svarar. Cachas 5 min."""
    if time.time() - MP_KIND["t"] < 300 and MP_KIND["m"] is not None:
        return MP_KIND["m"]
    m = {}
    try:
        for integ, label in (("sonos", "Sonos"), ("spotify", "Spotify"), ("cast", "Cast"), ("music_assistant", "MA")):
            t = await ha_call("POST", "/template", {"template": "{{ integration_entities('%s') | tojson }}" % integ})
            for e in (json.loads(t) if isinstance(t, str) else (t or [])):
                m.setdefault(e, label)
    except Exception:
        return None
    MP_KIND.update(t=time.time(), m=m)
    return m


async def music_players(req):
    st = await ha_call("GET", "/states") or []
    kinds = await mp_kinds()
    show_all = bool(req.query.get("all"))
    out = []
    for e in st:
        eid = e.get("entity_id", "")
        if not eid.startswith("media_player."):
            continue
        a = e.get("attributes") or {}
        k = (kinds or {}).get(eid, "")
        feat = a.get("supported_features")
        if not show_all:
            # bara riktiga mediaspelare: känd integration (eller okänd) som kan spela media (PLAY_MEDIA=512), ej TV/set-top
            if kinds and not k:
                continue
            if k != "Spotify" and isinstance(feat, int) and not (feat & 512):
                continue
            if a.get("device_class") == "tv" and k != "Cast":
                continue
            if not kinds and not (isinstance(feat, int) and feat & 512):
                continue
        out.append({"id": eid, "name": a.get("friendly_name") or eid, "state": e.get("state"), "kind": k,
                    "sonos": bool(a.get("group_members") is not None), "sources": (a.get("source_list") or []) if k == "Spotify" else []})
    out.sort(key=lambda x: (x["kind"] == "", x["kind"], x["name"].lower()))
    return web.json_response({"players": out, "filtered": not show_all})


async def music_state(req):
    ids = [i for i in req.query.get("ids", "").split(",") if MP_RE.match(i)][:12]
    st = await ha_call("GET", "/states") or []
    by = {e.get("entity_id"): e for e in st}
    kinds = await mp_kinds() or {}
    out, seen = [], set()
    for i in ids:
        if i in by and i not in seen:
            seen.add(i)
            b = mp_brief(by[i])
            b["kind"] = kinds.get(i, "")
            out.append(b)
    for b in list(out):   # grupper: ta med medlemmar som inte valts i kortet (extra=true)
        for m in b["group"]:
            if m not in seen and m in by and MP_RE.match(m):
                seen.add(m)
                x = mp_brief(by[m])
                x["kind"] = kinds.get(m, "")
                x["extra"] = True
                out.append(x)
    return web.json_response({"players": out})


async def music_art(req):
    path = req.query.get("u", "")
    ent = req.query.get("entity", "")
    try:
        if ent:
            if not MP_RE.match(ent):
                return web.Response(status=400)
            st = await ha_call("GET", "/states/" + ent)
            path = ((st or {}).get("attributes") or {}).get("entity_picture") or ""
        if not path:
            return web.Response(status=404)
        hd = {}
        if path.startswith("/"):
            if not path.startswith("/api/"):
                return web.Response(status=400)
            url = HA_API[:-4] + path if HA_API.endswith("/api") else HA_API + path
            hd = {"Authorization": f"Bearer {SUP_TOKEN}"}
        elif re.match(r"^https://", path):
            url = path
        else:
            return web.Response(status=400)
        async with ClientSession(timeout=ClientTimeout(total=15), headers=hd) as ses:
            async with ses.get(url) as r:
                body = await r.read()
                ct = r.headers.get("Content-Type", "image/jpeg")
                if r.status != 200 or not ct.startswith("image/") or len(body) > 6 * 1024 * 1024:
                    return web.Response(status=404)
                return web.Response(body=body, content_type=ct.split(";")[0], headers={"Cache-Control": "max-age=300"})
    except Exception:
        return web.Response(status=404)


MP_CMDS = {
    "on": ("turn_on", lambda b: {}), "off": ("turn_off", lambda b: {}),
    "playpause": ("media_play_pause", lambda b: {}), "play": ("media_play", lambda b: {}), "pause": ("media_pause", lambda b: {}),
    "next": ("media_next_track", lambda b: {}), "prev": ("media_previous_track", lambda b: {}),
    "vol": ("volume_set", lambda b: {"volume_level": max(0.0, min(1.0, float(b.get("v", 0)) / 100.0))}),
    "volup": ("volume_up", lambda b: {}), "voldown": ("volume_down", lambda b: {}),
    "mute": ("volume_mute", lambda b: {"is_volume_muted": bool(b.get("v"))}),
    "source": ("select_source", lambda b: {"source": str(b.get("v", ""))}),
    "shuffle": ("shuffle_set", lambda b: {"shuffle": bool(b.get("v"))}),
    "repeat": ("repeat_set", lambda b: {"repeat": b.get("v") if b.get("v") in ("off", "all", "one") else "off"}),
    "unjoin": ("unjoin", lambda b: {}),
    "play_media": ("play_media", lambda b: {"media_content_id": str(b.get("id", "")), "media_content_type": str(b.get("type", "music"))}),
}


async def music_cmd(req):
    b = await req.json()
    ent, cmd = str(b.get("entity", "")), str(b.get("cmd", ""))
    if not MP_RE.match(ent):
        return web.json_response({"error": "felaktig spelare"}, status=400)
    try:
        if cmd == "join":
            members = [m for m in (b.get("members") or []) if MP_RE.match(str(m)) and m != ent]
            await ha_call("POST", "/services/media_player/join", {"entity_id": ent, "group_members": members}, timeout=20)
        elif cmd in MP_CMDS:
            svc, mk = MP_CMDS[cmd]
            data = {"entity_id": ent}
            data.update(mk(b))
            await ha_call("POST", "/services/media_player/" + svc, data, timeout=20)
        else:
            return web.json_response({"error": "okänt kommando"}, status=400)
    except Exception as ex:
        return web.json_response({"error": str(ex)[:160]}, status=502)
    return web.json_response({"ok": True})


async def ha_ws_call(msg, timeout=20):
    url = HA_API.rsplit("/api", 1)[0].replace("http", "ws", 1) + "/websocket"
    async with ClientSession(timeout=ClientTimeout(total=timeout)) as ses:
        async with ses.ws_connect(url) as ws:
            await ws.receive_json()
            await ws.send_json({"type": "auth", "access_token": SUP_TOKEN})
            if (await ws.receive_json()).get("type") != "auth_ok":
                raise RuntimeError("HA nekade inloggning")
            msg = dict(msg)
            msg["id"] = 1
            await ws.send_json(msg)
            while True:
                r = await ws.receive_json()
                if r.get("id") == 1:
                    if not r.get("success"):
                        raise RuntimeError((r.get("error") or {}).get("message", "misslyckades"))
                    return r.get("result")


def mp_item(c):
    return {"title": c.get("title", ""), "id": c.get("media_content_id", ""), "type": c.get("media_content_type", ""),
            "play": bool(c.get("can_play")), "open": bool(c.get("can_expand")), "thumb": c.get("thumbnail") or ""}


async def music_browse(req):
    ent = req.query.get("entity", "")
    if not MP_RE.match(ent):
        return web.json_response({"error": "felaktig spelare"}, status=400)
    msg = {"type": "media_player/browse_media", "entity_id": ent}
    if req.query.get("id"):
        msg["media_content_id"] = req.query["id"]
        msg["media_content_type"] = req.query.get("type", "")
    try:
        r = await ha_ws_call(msg)
    except Exception as ex:
        return web.json_response({"error": str(ex)[:160]})
    return web.json_response({"title": r.get("title", ""), "self": mp_item(r), "items": [mp_item(c) for c in (r.get("children") or [])][:300]})


# ---------- Navet Player: radio-proxy och säkra HA-anrop ----------
NP_UA = "Familjetavlan/1.25"
NP_SVC = {"turn_on", "turn_off", "media_play", "media_pause", "media_play_pause", "media_stop", "media_next_track",
          "media_previous_track", "volume_set", "volume_up", "volume_down", "volume_mute", "select_source",
          "shuffle_set", "repeat_set", "play_media", "media_seek", "join", "unjoin"}
NP_WS = {"browse_media", "search_media"}
NP_ATTRS = ("friendly_name", "media_title", "media_artist", "media_album_name", "media_duration", "media_position",
            "media_position_updated_at", "volume_level", "is_volume_muted", "source", "source_list", "shuffle",
            "supported_features", "group_members", "media_content_id", "media_channel", "app_name")
NP_CACHE = {}


def np_host_ok(u):
    from urllib.parse import urlsplit
    try:
        p = urlsplit(u)
    except Exception:
        return None
    h = (p.hostname or "").lower()
    if p.scheme in ("http", "https") and (h == "api.sr.se" or h == "api.radio-browser.info" or h.endswith(".api.radio-browser.info")):
        return p
    return None


async def np_json(req):
    u = req.query.get("u", "")
    p = np_host_ok(u)
    if not p:
        return web.json_response({"error": "värden är inte tillåten"}, status=400)
    hit = NP_CACHE.get(u)
    if hit and time.time() - hit[0] < 90:
        return web.Response(body=hit[1], content_type="application/json")
    real = u
    base = os.environ.get("SR_BASE" if p.hostname == "api.sr.se" else "RB_BASE", "")
    if base:
        real = base.rstrip("/") + p.path + ("?" + p.query if p.query else "")
    try:
        async with ClientSession(timeout=ClientTimeout(total=20), headers={"User-Agent": NP_UA}) as ses:
            async with ses.get(real) as r:
                body = await r.read()
                if r.status != 200:
                    return web.json_response({"error": f"{p.hostname} svarade {r.status}"}, status=502)
    except Exception as ex:
        return web.json_response({"error": "kunde inte nå " + str(p.hostname) + ": " + str(ex)[:80]}, status=502)
    if len(NP_CACHE) > 200:
        NP_CACHE.clear()
    NP_CACHE[u] = (time.time(), body)
    return web.Response(body=body, content_type="application/json")


async def np_pipe(req):
    """Strömmar ljud/bilder via tavlan (http-strömmar blockeras annars på https-sidor)."""
    from urllib.parse import urlsplit
    u = req.query.get("u", "")
    try:
        p = urlsplit(u)
    except Exception:
        return web.Response(status=400)
    if p.scheme not in ("http", "https") or not p.hostname:
        return web.Response(status=400)
    hd = {"User-Agent": NP_UA}
    if req.headers.get("Range"):
        hd["Range"] = req.headers["Range"]
    ses = ClientSession(timeout=ClientTimeout(total=None, sock_connect=10, sock_read=40))
    try:
        r = await ses.get(u, headers=hd, allow_redirects=True)
        out = {"Content-Type": r.headers.get("Content-Type", "audio/mpeg"), "Cache-Control": "no-store"}
        for k in ("Content-Length", "Content-Range", "Accept-Ranges"):
            if r.headers.get(k):
                out[k] = r.headers[k]
        resp = web.StreamResponse(status=r.status if r.status in (200, 206) else 502, headers=out)
        await resp.prepare(req)
        async for chunk in r.content.iter_chunked(8192):
            await resp.write(chunk)
        return resp
    except (ConnectionResetError, asyncio.CancelledError):
        raise
    except Exception:
        return web.Response(status=502)
    finally:
        await ses.close()


async def np_mp(req):
    try:
        sts = await ha_call("GET", "/states")
    except Exception as ex:
        return web.json_response({"error": str(ex)[:140]}, status=502)
    out = []
    for s in sts or []:
        eid = s.get("entity_id", "")
        if not eid.startswith("media_player."):
            continue
        a = s.get("attributes") or {}
        keep = {k: a[k] for k in NP_ATTRS if k in a}
        if a.get("entity_picture"):
            keep["entity_picture"] = f"api/music/art?entity={eid}&k=" + hashlib.md5(str(a["entity_picture"]).encode()).hexdigest()[:8]
        out.append({"entity_id": eid, "state": s.get("state"), "attributes": keep})
    return web.json_response(out)


async def np_service(req):
    b = await req.json()
    svc, data = str(b.get("service", "")), dict(b.get("data") or {})
    ents = data.get("entity_id")
    ents = [ents] if isinstance(ents, str) else (ents or [])
    if svc not in NP_SVC or not ents or not all(MP_RE.match(str(e)) for e in ents):
        return web.json_response({"error": "otillåtet anrop"}, status=400)
    if svc in ("join", "unjoin") and not all(MP_RE.match(str(m)) for m in data.get("group_members", [])):
        return web.json_response({"error": "felaktig grupp"}, status=400)
    try:
        await ha_call("POST", "/services/media_player/" + svc, data, timeout=25)
    except Exception as ex:
        return web.json_response({"error": str(ex)[:160]}, status=502)
    return web.json_response({"ok": True})


def np_fix_thumbs(x):
    from urllib.parse import quote
    if isinstance(x, dict):
        t = x.get("thumbnail")
        if isinstance(t, str) and t.startswith("/api/"):
            x["thumbnail"] = "api/music/art?u=" + quote(t, safe="")
        for v in x.values():
            np_fix_thumbs(v)
    elif isinstance(x, list):
        for v in x:
            np_fix_thumbs(v)
    return x


async def np_ws(req):
    b = await req.json()
    t = str(b.get("type", ""))
    ent = str(b.get("entity_id", ""))
    if t not in NP_WS or not MP_RE.match(ent):
        return web.json_response({"error": "otillåtet anrop"}, status=400)
    msg = {"type": "media_player/" + t, "entity_id": ent}
    for k in ("media_content_id", "media_content_type", "search_query", "media_filter_classes"):
        if b.get(k) not in (None, ""):
            msg[k] = b[k]
    try:
        res = await ha_ws_call(msg, timeout=25)
    except Exception as ex:
        return web.json_response({"error": str(ex)[:160]}, status=502)
    return web.json_response({"result": np_fix_thumbs(res)})


async def np_js(req):
    with open(os.path.join(STATIC, "navet-player-card.js"), "rb") as f:
        body = f.read()
    return web.Response(body=body, content_type="application/javascript", charset="utf-8",
                        headers={"Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*"})


# ---------- Spotify Connect (Spotify Web API, PKCE – bara Client ID behövs) ----------
SPOT_FILE = os.path.join(DATA, "spotify.json")
SPOT_API = os.environ.get("SPOTIFY_API", "https://api.spotify.com/v1")
SPOT_ACC = os.environ.get("SPOTIFY_ACC", "https://accounts.spotify.com")
SPOT_REDIR = "http://127.0.0.1:8888/callback"
SPOT_SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing user-read-recently-played "
               "playlist-read-private playlist-read-collaborative user-library-read")


def spot_load():
    try:
        with open(SPOT_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def spot_save(d):
    tmp = SPOT_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, SPOT_FILE)
    try:
        os.chmod(SPOT_FILE, 0o600)
    except Exception:
        pass


async def spot_token_call(form):
    async with ClientSession(timeout=ClientTimeout(total=20)) as ses:
        async with ses.post(SPOT_ACC + "/api/token", data=form) as r:
            try:
                j = await r.json(content_type=None)
            except Exception:
                j = {}
            if r.status != 200:
                raise RuntimeError(str(j.get("error_description") or j.get("error") or r.status))
            return j


async def spot_token():
    d = spot_load()
    if not d.get("refresh_token"):
        raise RuntimeError("Spotify är inte kopplat")
    if d.get("access_token") and d.get("expires_at", 0) > time.time() + 60:
        return d["access_token"]
    j = await spot_token_call({"grant_type": "refresh_token", "refresh_token": d["refresh_token"], "client_id": d["client_id"]})
    d["access_token"] = j["access_token"]
    d["expires_at"] = time.time() + int(j.get("expires_in", 3600))
    if j.get("refresh_token"):
        d["refresh_token"] = j["refresh_token"]
    spot_save(d)
    return d["access_token"]


async def spot_req(method, path, params=None, body=None):
    """Returnerar (status, json|None)."""
    tok = await spot_token()
    async with ClientSession(timeout=ClientTimeout(total=20)) as ses:
        async with ses.request(method, SPOT_API + path, params=params, json=body, headers={"Authorization": "Bearer " + tok}) as r:
            if r.status == 204:
                return 204, None
            try:
                j = await r.json(content_type=None)
            except Exception:
                j = None
            return r.status, j


def spot_err(st, j):
    m = ((j or {}).get("error") or {}) if isinstance(j, dict) else {}
    txt = m.get("message") if isinstance(m, dict) else str(m)
    reason = m.get("reason") if isinstance(m, dict) else ""
    return {"error": txt or f"Spotify svarade {st}", "reason": reason, "status": st}


async def spot_status(req):
    d = spot_load()
    return web.json_response({"client_id": d.get("client_id", ""), "connected": bool(d.get("refresh_token")), "user": d.get("user", ""), "redirect": SPOT_REDIR})


async def spot_setup(req):
    b = await req.json()
    cid = str(b.get("client_id", "")).strip()
    if not re.fullmatch(r"[0-9a-fA-F]{20,64}", cid):
        return web.json_response({"error": "Client ID ser fel ut (ska vara 32 tecken, siffror och bokstäver)"}, status=400)
    import base64
    ver = secrets.token_urlsafe(64)[:96]
    chal = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(12)
    d = spot_load()
    d.update({"client_id": cid, "verifier": ver, "state": state})
    spot_save(d)
    from urllib.parse import urlencode
    url = SPOT_ACC + "/authorize?" + urlencode({"client_id": cid, "response_type": "code", "redirect_uri": SPOT_REDIR, "scope": SPOT_SCOPES,
                                                 "code_challenge_method": "S256", "code_challenge": chal, "state": state})
    return web.json_response({"url": url, "redirect": SPOT_REDIR})


async def spot_finish(req):
    from urllib.parse import urlsplit, parse_qs
    b = await req.json()
    raw = str(b.get("url", "")).strip()
    d = spot_load()
    if not d.get("verifier"):
        return web.json_response({"error": "Börja med att trycka Logga in"}, status=400)
    q = parse_qs(urlsplit(raw).query) if "?" in raw else {}
    code = (q.get("code") or [""])[0] or (raw if re.fullmatch(r"[A-Za-z0-9_\-]{20,}", raw) else "")
    if q.get("error"):
        return web.json_response({"error": "Spotify nekade: " + q["error"][0]}, status=400)
    if not code:
        return web.json_response({"error": "Hittade ingen kod i adressen. Kopiera hela adressen du hamnade på."}, status=400)
    if q.get("state") and q["state"][0] != d.get("state"):
        return web.json_response({"error": "Fel state – börja om med Logga in"}, status=400)
    try:
        j = await spot_token_call({"grant_type": "authorization_code", "code": code, "redirect_uri": SPOT_REDIR, "client_id": d["client_id"], "code_verifier": d["verifier"]})
    except Exception as ex:
        return web.json_response({"error": "Spotify: " + str(ex)}, status=400)
    d.update({"access_token": j["access_token"], "refresh_token": j.get("refresh_token", ""), "expires_at": time.time() + int(j.get("expires_in", 3600))})
    d.pop("verifier", None)
    d.pop("state", None)
    spot_save(d)
    try:
        st, me = await spot_req("GET", "/me")
        if st == 200 and me:
            d["user"] = me.get("display_name") or me.get("id") or ""
            spot_save(d)
    except Exception:
        pass
    return web.json_response({"ok": True, "user": d.get("user", "")})


async def spot_logout(req):
    d = spot_load()
    spot_save({"client_id": d.get("client_id", "")})
    return web.json_response({"ok": True})


def sp_http(st):
    return 409 if st == 401 else (st if 400 <= st < 600 else 502)


def sp_img(imgs):
    imgs = imgs or []
    return (imgs[-2] if len(imgs) > 2 else imgs[-1])["url"] if imgs else ""


def sp_track(t, ctx=""):
    t = t or {}
    return {"name": t.get("name", ""), "sub": ", ".join(a.get("name", "") for a in t.get("artists", [])), "img": sp_img((t.get("album") or {}).get("images")),
            "uri": t.get("uri", ""), "type": "track", "play": True, "expand": False, "ctx": ctx}


async def spot_guard(fn):
    try:
        return await fn()
    except RuntimeError as ex:
        return web.json_response({"error": str(ex), "status": 409, "reason": "NOT_CONNECTED"}, status=409)
    except Exception as ex:
        return web.json_response({"error": "Kunde inte nå Spotify: " + str(ex)[:100], "status": 502}, status=502)


async def spot_devices(req):
    async def go():
        st, j = await spot_req("GET", "/me/player/devices")
        if st != 200:
            return web.json_response(spot_err(st, j), status=sp_http(st))
        return web.json_response({"devices": [{"id": x.get("id"), "name": x.get("name"), "type": x.get("type"), "active": bool(x.get("is_active")),
                                               "volume": x.get("volume_percent"), "restricted": bool(x.get("is_restricted"))} for x in j.get("devices", [])]})
    return await spot_guard(go)


async def spot_state(req):
    async def go():
        st, j = await spot_req("GET", "/me/player")
        if st == 204 or not j:
            return web.json_response({"active": False})
        if st != 200:
            return web.json_response(spot_err(st, j), status=sp_http(st))
        it = j.get("item") or {}
        dv = j.get("device") or {}
        al = it.get("album") or (it.get("show") or {})
        return web.json_response({"active": True, "playing": bool(j.get("is_playing")), "shuffle": bool(j.get("shuffle_state")), "repeat": j.get("repeat_state"),
                                  "progress": (j.get("progress_ms") or 0) / 1000, "duration": (it.get("duration_ms") or 0) / 1000,
                                  "title": it.get("name", ""), "artist": ", ".join(a.get("name", "") for a in it.get("artists", [])) or (it.get("show") or {}).get("name", ""),
                                  "album": al.get("name", ""), "img": sp_img(al.get("images")), "uri": it.get("uri", ""),
                                  "device": {"id": dv.get("id"), "name": dv.get("name"), "volume": dv.get("volume_percent")}})
    return await spot_guard(go)


async def spot_cmd(req):
    b = await req.json()
    c = str(b.get("cmd", ""))
    dev = str(b.get("device_id", "") or "")
    q = {"device_id": dev} if dev else {}
    async def go():
        if c == "play":
            body = {}
            if b.get("context"):
                body["context_uri"] = b["context"]
                if b.get("uri") and str(b["uri"]).startswith("spotify:track:"):
                    body["offset"] = {"uri": b["uri"]}
            elif b.get("uri"):
                if str(b["uri"]).startswith("spotify:track:") or str(b["uri"]).startswith("spotify:episode:"):
                    body["uris"] = [b["uri"]]
                else:
                    body["context_uri"] = b["uri"]
            st, j = await spot_req("PUT", "/me/player/play", q, body or None)
        elif c == "pause":
            st, j = await spot_req("PUT", "/me/player/pause", q)
        elif c == "next":
            st, j = await spot_req("POST", "/me/player/next", q)
        elif c == "prev":
            st, j = await spot_req("POST", "/me/player/previous", q)
        elif c == "volume":
            st, j = await spot_req("PUT", "/me/player/volume", dict(q, volume_percent=max(0, min(100, int(b.get("v", 0))))))
        elif c == "shuffle":
            st, j = await spot_req("PUT", "/me/player/shuffle", dict(q, state="true" if b.get("on") else "false"))
        elif c == "repeat":
            st, j = await spot_req("PUT", "/me/player/repeat", dict(q, state=b.get("mode") if b.get("mode") in ("off", "track", "context") else "off"))
        elif c == "seek":
            st, j = await spot_req("PUT", "/me/player/seek", dict(q, position_ms=int(float(b.get("pos", 0)) * 1000)))
        elif c == "transfer":
            if not dev:
                return web.json_response({"error": "Ingen enhet vald"}, status=400)
            st, j = await spot_req("PUT", "/me/player", None, {"device_ids": [dev], "play": bool(b.get("play", True))})
        else:
            return web.json_response({"error": "okänt kommando"}, status=400)
        if st in (200, 202, 204):
            return web.json_response({"ok": True})
        return web.json_response(spot_err(st, j), status=sp_http(st))
    return await spot_guard(go)


async def spot_browse(req):
    kind = req.query.get("kind", "")
    ident = re.sub(r"[^A-Za-z0-9]", "", req.query.get("id", ""))
    qtext = req.query.get("q", "").strip()
    async def go():
        if not kind:
            return web.json_response({"title": "Spotify", "items": [
                {"name": "Dina spellistor", "sub": "", "kind": "playlists", "expand": True, "play": False},
                {"name": "Sparade låtar", "sub": "", "kind": "saved", "expand": True, "play": False},
                {"name": "Sparade album", "sub": "", "kind": "albums", "expand": True, "play": False},
                {"name": "Senast spelat", "sub": "", "kind": "recent", "expand": True, "play": False}]})
        items, title = [], ""
        if kind == "playlists":
            st, j = await spot_req("GET", "/me/playlists", {"limit": 50}); title = "Spellistor"
            if st == 200:
                items = [{"name": p.get("name", ""), "sub": (p.get("owner") or {}).get("display_name", ""), "img": sp_img(p.get("images")), "uri": p.get("uri", ""), "kind": "playlist", "id": p.get("id"), "play": True, "expand": True} for p in j.get("items", []) if p]
        elif kind == "playlist":
            st, j = await spot_req("GET", f"/playlists/{ident}/items", {"limit": 100})
            if st == 404 or st == 403:
                st, j = await spot_req("GET", f"/playlists/{ident}/tracks", {"limit": 100})
            title = "Spellista"
            if st == 200:
                ctx = "spotify:playlist:" + ident
                items = [sp_track(x.get("item") or x.get("track"), ctx) for x in j.get("items", []) if (x.get("item") or x.get("track"))]
        elif kind == "saved":
            st, j = await spot_req("GET", "/me/tracks", {"limit": 50}); title = "Sparade låtar"
            if st == 200:
                items = [sp_track(x.get("track")) for x in j.get("items", []) if x.get("track")]
        elif kind == "albums":
            st, j = await spot_req("GET", "/me/albums", {"limit": 50}); title = "Sparade album"
            if st == 200:
                items = [{"name": a.get("name", ""), "sub": ", ".join(x.get("name", "") for x in a.get("artists", [])), "img": sp_img(a.get("images")), "uri": a.get("uri", ""), "kind": "album", "id": a.get("id"), "play": True, "expand": True} for a in (x.get("album") for x in j.get("items", [])) if a]
        elif kind == "album":
            st, j = await spot_req("GET", f"/albums/{ident}/tracks", {"limit": 50}); title = "Album"
            if st == 200:
                ctx = "spotify:album:" + ident
                items = [dict(sp_track(t, ctx)) for t in j.get("items", [])]
        elif kind == "recent":
            st, j = await spot_req("GET", "/me/player/recently-played", {"limit": 30}); title = "Senast spelat"
            if st == 200:
                items = [sp_track(x.get("track")) for x in j.get("items", []) if x.get("track")]
        elif kind == "search":
            if not qtext:
                return web.json_response({"title": "Sök", "items": []})
            st, j = await spot_req("GET", "/search", {"q": qtext, "type": "track,album,playlist,artist", "limit": 10}); title = "Sök"
            if st == 200:
                for t in (j.get("tracks") or {}).get("items", []) or []:
                    if t:
                        items.append(sp_track(t))
                for a in (j.get("albums") or {}).get("items", []) or []:
                    if a:
                        items.append({"name": a.get("name", ""), "sub": "Album · " + ", ".join(x.get("name", "") for x in a.get("artists", [])), "img": sp_img(a.get("images")), "uri": a.get("uri", ""), "kind": "album", "id": a.get("id"), "play": True, "expand": True})
                for p in (j.get("playlists") or {}).get("items", []) or []:
                    if p:
                        items.append({"name": p.get("name", ""), "sub": "Spellista", "img": sp_img(p.get("images")), "uri": p.get("uri", ""), "kind": "playlist", "id": p.get("id"), "play": True, "expand": True})
                for a in (j.get("artists") or {}).get("items", []) or []:
                    if a:
                        items.append({"name": a.get("name", ""), "sub": "Artist", "img": sp_img(a.get("images")), "uri": a.get("uri", ""), "kind": "artist", "play": True, "expand": False})
        else:
            return web.json_response({"error": "okänd lista"}, status=400)
        if st != 200:
            return web.json_response(spot_err(st, j), status=sp_http(st))
        return web.json_response({"title": title, "items": items})
    return await spot_guard(go)


# ---------- Android-widgets: en kompakt översikt ----------
async def widget_data(req):
    t0 = today()
    d = t0
    try:
        if req.query.get("date"):
            d = date.fromisoformat(req.query["date"])
            if abs((d - t0).days) > 60:
                d = t0
    except Exception:
        d = t0
    cm = {c["id"]: c for c in S["chores"]}
    ch = []
    for e in chores_for_day(d):
        c = cm.get(e["chore"]) or {}
        by = e.get("by")
        ch.append({"id": e["chore"], "title": c.get("title", ""), "icon": c.get("icon", ""), "time": e.get("time") or "",
                   "slot": e.get("slot", ""), "done": bool(e.get("done")), "by": by if isinstance(by, str) else None,
                   "person": e.get("person"), "late": bool(e.get("late")), "anytime": bool(e.get("anytime")),
                   "count": e.get("count", 0), "coins": int(c.get("coins", 0))})
    msgs = []
    for m in sorted(S["messages"], key=lambda x: -x.get("ts", 0))[:15]:
        msgs.append({"id": m["id"], "text": m.get("text", ""), "kind": m.get("kind", "note"), "from": m.get("from", ""),
                     "to": m.get("to") or [], "ts": m.get("ts", 0), "ack": [a.get("by") for a in m.get("ack", [])],
                     "acked": msg_acked(m)})
    shop = [i.get("text") or i.get("name") or "" for i in S["shopping"] if not i.get("done")][:30]
    meals = []
    for k in range(4):
        ds = (d + timedelta(days=k)).isoformat()
        dn = (S["meals"].get(ds) or {}).get("dinner", "")
        if dn:
            meals.append({"date": ds, "dinner": dn})
    evs = []
    try:
        for e in sorted(all_events(t0, t0 + timedelta(days=7)), key=lambda x: x.get("start", ""))[:12]:
            evs.append({"title": e.get("title", ""), "start": e.get("start", ""), "allDay": bool(e.get("allDay"))})
    except Exception:
        log.exception("widget events")
    lists = [{"title": l.get("title", ""), "items": [i.get("text", "") for i in (l.get("items") or []) if not i.get("done")][:8]} for l in S["lists"][:4]]
    nums = [{"title": n.get("title", ""), "phone": n.get("phone", "")} for n in S["numbers"][:10]]
    return web.json_response({
        "date": d.isoformat(), "today": t0.isoformat(), "ver": VER,
        "people": [{"id": p["id"], "name": p.get("name", ""), "emoji": p.get("emoji", ""), "color": p.get("color", ""), "coins": int(p.get("coins", 0))} for p in S["people"]],
        "chores": ch, "messages": msgs, "shopping": shop, "meals": meals, "events": evs, "lists": lists, "numbers": nums})


# ---------- Cast till Google Nest-skärm (DashCast via Home Assistant) ----------
CAST_ST = {}


def cast_cfg():
    c = S["settings"].get("cast") or {}
    try:
        ev = max(2, min(240, int(c.get("every") or 5)))
    except Exception:
        ev = 5
    return {"on": bool(c.get("on")), "targets": [str(x) for x in (c.get("targets") or [])][:8],
            "base": str(c.get("base") or "").strip().rstrip("/"), "every": ev,
            "from": str(c.get("from") or "06:00"), "to": str(c.get("to") or "23:00"),
            "tab": str(c.get("tab") or "")}


def cast_url(c):
    u = c["base"] + "/cast"
    q = []
    if re.match(r"^[\w-]{1,40}$", str(c.get("tab") or "")):
        q.append("tab=" + c["tab"])
    if PIN:
        q.append("pin=" + PIN)
    return u + ("?" + "&".join(q) if q else "")


async def cast_start_one(eid, url):
    # Rätt väg: DashCast-integrationen (HACS, AlexxIT/DashCast) med tjänsten dash_cast.load_url
    try:
        await ha_call("POST", "/services/dash_cast/load_url", {"entity_id": eid, "url": url, "force": True}, timeout=40)
        CAST_ST[eid] = {"t": time.time(), "ok": True, "err": ""}
        return ""
    except Exception as ex:
        msg = str(ex)[:200]
        if "404" in msg:
            msg = "Integrationen DashCast saknas i Home Assistant (installera via HACS: AlexxIT/DashCast och starta om HA)."
    CAST_ST[eid] = {"t": time.time(), "ok": False, "err": msg}
    return msg


async def cast_players(req):
    st = await ha_call("GET", "/states") or []
    casts = None
    try:   # bara spelare som tillhör Google Cast-integrationen (inte t.ex. Music Assistant-kopior)
        t = await ha_call("POST", "/template", {"template": "{{ integration_entities('cast') | tojson }}"})
        casts = set(json.loads(t) if isinstance(t, str) else (t or []))
    except Exception:
        casts = None
    out = []
    for e in st:
        eid = e.get("entity_id", "")
        if not eid.startswith("media_player."):
            continue
        if casts is not None and eid not in casts:
            continue
        if casts is None and (e.get("attributes") or {}).get("mass_player_type"):
            continue
        a = e.get("attributes") or {}
        nm = a.get("friendly_name") or eid
        likely = bool(re.search(r"nest|hub|chromecast|google|cast|display|skärm", nm + " " + eid, re.I))
        out.append({"entity": eid, "name": nm, "state": e.get("state"), "app": a.get("app_name") or "", "likely": likely})
    out.sort(key=lambda x: (not x["likely"], x["name"].lower()))
    return web.json_response({"players": out})


async def cast_set(req):
    b = await req.json()
    c = dict(S["settings"].get("cast") or {})
    if "base" in b:
        base = str(b["base"] or "").strip().rstrip("/")
        if base:
            if not re.match(r"^https?://", base):
                base = "http://" + base
            host = re.sub(r"^https?://", "", base).split("/")[0].split(":")[0]
            if host.endswith(".local") or host in ("localhost", "homeassistant"):
                return web.json_response({"error": "Använd IP-adress (t.ex. http://192.168.1.20:8765). Nest-skärmar kan inte slå upp .local-namn."}, status=400)
        c["base"] = base
    for k in ("on", "every", "from", "to"):
        if k in b:
            c[k] = b[k]
    if b.get("theme") in ("auto", "light", "dark"):
        c["theme"] = b["theme"]
    if "tab" in b:
        c["tab"] = b["tab"] if re.match(r"^[\w-]{1,40}$", str(b["tab"] or "")) else ""
    if "targets" in b:
        c["targets"] = [str(x) for x in (b["targets"] or []) if str(x).startswith("media_player.")][:8]
    S["settings"]["cast"] = c
    bump()
    return web.json_response({"cast": cast_cfg()})


async def cast_start_core(b):
    """Gemensam kärna för API-anrop och HA-händelser. Returnerar (svar, status)."""
    c = cast_cfg()
    if not c["base"]:
        return {"error": "Fyll i tavlans adress (IP-adress) först"}, 400
    tg = [b["entity"]] if b.get("entity") else c["targets"]
    if not tg:
        return {"error": "Välj minst en skärm"}, 400
    if "tab" in b:   # id eller namn på fliken; tomt = hela tavlan
        want = str(b.get("tab") or "").strip()
        tid = ""
        if want:
            for t in S["settings"].get("tabs") or []:
                if want in (t.get("id"), t.get("name")) or want.lower() == str(t.get("name", "")).lower():
                    tid = t["id"]
                    break
            else:
                return {"error": f"Hittar ingen flik som heter {want}"}, 404
        c["tab"] = tid
    res = {}
    for eid in tg:
        res[eid] = await cast_start_one(eid, cast_url(c))
    if not b.get("entity"):
        cc = S["settings"].setdefault("cast", {})
        cc["on"] = True
        if "tab" in b:
            cc["tab"] = c["tab"]
        bump()
    else:
        mark_sensors()
    return {"results": res}, 200


async def cast_start(req):
    try:
        b = await req.json()
    except Exception:
        b = {}
    r, st = await cast_start_core(b)
    return web.json_response(r, status=st)


async def cast_stop_core(b):
    c = cast_cfg()
    one = bool(b.get("entity"))
    for eid in ([b["entity"]] if one else c["targets"]):
        try:
            await ha_call("POST", "/services/media_player/turn_off", {"entity_id": eid})
        except Exception:
            pass
    if not one:
        S["settings"].setdefault("cast", {})["on"] = False
        bump()
    else:
        mark_sensors()


async def cast_stop(req):
    try:
        b = await req.json()
    except Exception:
        b = {}
    await cast_stop_core(b)
    return web.json_response({"ok": True})


def mark_sensors():
    global DIRTY_SENSORS
    DIRTY_SENSORS = True


async def cast_status(req):
    c = cast_cfg()
    out = {}
    for eid in c["targets"]:
        o = dict(CAST_ST.get(eid) or {})
        try:
            st = await ha_call("GET", f"/states/{eid}")
            o["state"] = st.get("state")
            o["app"] = (st.get("attributes") or {}).get("app_name") or ""
        except Exception as ex:
            o["state"] = "?"
            o["err"] = o.get("err") or str(ex)[:120]
        out[eid] = o
    return web.json_response({"cfg": c, "status": out})


async def cast_loop():
    await asyncio.sleep(45)
    while True:
        await asyncio.sleep(60)
        try:
            c = cast_cfg()
            if not (c["on"] and c["base"] and c["targets"] and SUP_TOKEN):
                continue
            hm = now().strftime("%H:%M")
            a, z = c["from"], c["to"]
            inside = (a <= hm < z) if a <= z else (hm >= a or hm < z)
            if not inside:
                continue
            for eid in c["targets"]:
                last = (CAST_ST.get(eid) or {}).get("t", 0)
                if time.time() - last < c["every"] * 60:
                    continue
                try:
                    st = await ha_call("GET", f"/states/{eid}")
                except Exception:
                    continue
                state = st.get("state")
                app = (st.get("attributes") or {}).get("app_name") or ""
                if state in ("unavailable", "unknown"):
                    continue
                if app.lower() == "dashcast":
                    continue
                if state in ("playing", "paused", "buffering") and app.lower() not in ("", "backdrop"):
                    continue
                await cast_start_one(eid, cast_url(c))
        except Exception:
            log.exception("cast loop")


# ---------- Fondkort (Home Assistant-integrationen "Avanza Fonder") ----------
FUND_PERIODS = (("d", "idag"), ("w", "vecka"), ("m", "manad"), ("m3", "tre_manader"), ("y", "ar"))


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def funds_summary(states):
    """Bygger fondlista + totalsiffror av sensorer som har attributet fond_id (Kurs-sensorn i integrationen)."""
    funds = []
    for st in states:
        a = st.get("attributes") or {}
        if not st.get("entity_id", "").startswith("sensor.") or a.get("fond_id") in (None, ""):
            continue
        name = str(a.get("friendly_name") or st["entity_id"])
        name = re.sub(r"\s+Kurs$", "", name)
        funds.append({"id": str(a.get("fond_id")), "name": name, "nav": _num(st.get("state")), "cur": a.get("unit_of_measurement") or "",
                      "units": _num(a.get("andelar")), "value": _num(a.get("värde")), "date": a.get("kursdatum") or "",
                      "pct": {k: _num(a.get(attr + "_%")) for k, attr in FUND_PERIODS}})
    funds.sort(key=lambda f: -(f["value"] or 0))
    held = [f for f in funds if f["value"] is not None]
    tot = {"value": sum(f["value"] for f in held) if held else None, "pct": {}, "chg": {}}
    for k, _ in FUND_PERIODS:
        # värdeviktad förändring: nuvarande värde jämfört med värdet vid periodens start
        now_v = start_v = 0.0
        for f in held:
            p = f["pct"].get(k)
            if p is None or p <= -100:
                continue
            now_v += f["value"]
            start_v += f["value"] / (1 + p / 100)
        tot["pct"][k] = round((now_v - start_v) / start_v * 100, 2) if start_v else None
        tot["chg"][k] = round(now_v - start_v, 0) if start_v else None
    return {"funds": funds, "total": tot}


async def funds_widget(req):
    w = widget(req.match_info["wid"], "funds")
    if not w:
        raise web.HTTPNotFound()
    if not SUP_TOKEN:
        return web.json_response({"funds": [], "total": None, "error": "Home Assistant är inte tillgängligt"})
    try:
        sts = await ha_call("GET", "/states")
    except Exception as e:
        return web.json_response({"funds": [], "total": None, "error": str(e)[:120]})
    d = funds_summary(sts)
    if not d["funds"]:
        d["error"] = "Hittade inga fondsensorer (integrationen Avanza Fonder)"
    return web.json_response(d)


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


def apply_restore(b):
    global S
    base = default_state()
    for k, v in b.items():
        if k == "settings" and isinstance(v, dict):
            base["settings"].update(v)
        elif k in base:
            base[k] = v
    S = base
    bump()


async def restore(req):
    apply_restore(await req.json())
    return web.json_response({"ok": True})


async def restore_url(req):
    """Hämta en säkerhetskopia (.json) från en adress, t.ex. HA:s /local/-mapp, och återställ den."""
    b = await req.json()
    url = str(b.get("url", "")).strip()
    if not re.match(r"^https?://", url):
        return web.json_response({"error": "Adressen ska börja med http:// eller https://"}, status=400)
    try:
        async with ClientSession(timeout=ClientTimeout(total=25)) as ses:
            async with ses.get(url) as r:
                if r.status != 200:
                    return web.json_response({"error": f"Adressen svarade {r.status}"}, status=400)
                raw = await r.content.read(30 * 1024 * 1024 + 1)
        if len(raw) > 30 * 1024 * 1024:
            return web.json_response({"error": "Filen är för stor"}, status=400)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not ("settings" in data or "people" in data):
            return web.json_response({"error": "Det ser inte ut som en säkerhetskopia från Familjetavlan"}, status=400)
    except Exception as ex:
        return web.json_response({"error": "Kunde inte läsa filen: " + str(ex)[:120]}, status=400)
    apply_restore(data)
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
    app["tasks"] = [asyncio.create_task(f()) for f in (ics_loop, notify_loop, reminder_loop, sensors_loop, ha_init, ha_ws_loop, market_loop, cast_loop)]


async def on_stop(app):
    for t in app.get("tasks", []):
        t.cancel()


def make_app():
    app = web.Application(middlewares=[error_mw, auth_mw], client_max_size=8 * 1024 * 1024)
    r = app.router
    r.add_get("/", index)
    r.add_get("/index.html", index)
    r.add_get("/cast", index)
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
    r.add_get("/api/market/{wid}", market_widget)
    r.add_get("/api/funds/{wid}", funds_widget)
    r.add_get("/api/widget", widget_data)
    r.add_get("/api/camera_entities", camera_entities)
    r.add_get("/api/music/players", music_players)
    r.add_get("/api/music/state", music_state)
    r.add_get("/api/music/art", music_art)
    r.add_post("/api/music/cmd", music_cmd)
    r.add_get("/api/np/json", np_json)
    r.add_get("/api/spotify/status", spot_status)
    r.add_post("/api/spotify/setup", spot_setup)
    r.add_post("/api/spotify/finish", spot_finish)
    r.add_post("/api/spotify/logout", spot_logout)
    r.add_get("/api/spotify/devices", spot_devices)
    r.add_get("/api/spotify/state", spot_state)
    r.add_post("/api/spotify/cmd", spot_cmd)
    r.add_get("/api/spotify/browse", spot_browse)
    r.add_get("/api/np/pipe", np_pipe)
    r.add_get("/api/np/mp", np_mp)
    r.add_post("/api/np/service", np_service)
    r.add_post("/api/np/ws", np_ws)
    r.add_get("/navet-player-card.js", np_js)
    r.add_get("/api/music/browse", music_browse)
    r.add_get("/api/ha/history", ha_history)
    r.add_get("/api/camera/{wid}/stream", camera_stream)
    r.add_get("/api/camera/{wid}/snap", camera_snap)
    r.add_get("/api/cast/players", cast_players)
    r.add_put("/api/cast", cast_set)
    r.add_post("/api/cast/start", cast_start)
    r.add_post("/api/cast/stop", cast_stop)
    r.add_get("/api/cast/status", cast_status)
    r.add_post("/api/market_test", market_test)
    r.add_get("/api/market_debug/{wid}", market_debug)
    r.add_put("/api/tradera", tradera_set)
    r.add_post("/api/recipes/delete", recipes_delete)
    r.add_post("/api/meals/clear", meals_clear)
    r.add_post("/api/shopping/clear_all", shopping_clear_all)
    r.add_post("/api/gemini/plan", gemini_plan)
    r.add_post("/api/gemini/recipe", gemini_one)
    r.add_put("/api/gemini", gemini_set)
    r.add_post("/api/gemini/test", gemini_test)
    r.add_get("/api/gemini/status", gemini_status)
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
    r.add_post("/api/restore_url", restore_url)
    r.add_get("/api/htmlstore/{tid}", hstore_get)
    r.add_put("/api/htmlstore/{tid}", hstore_put)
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
