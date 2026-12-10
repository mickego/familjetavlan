/* Navet Player – mediaspelarkort för Home Assistant (Lovelace) och Familjetavlan.
   Webradio, Sveriges Radio och Spotify (via HA:s media_player). MIT-licens. */
(() => {
  if (customElements.get('navet-player-card')) return;
  const VERSION = '1.0.0';

  /* ---------- Skins ---------- */
  const SKINS = {
    denon: { n: 'Borstat stål', sw: ['#3a3d42', '#22d3ee', '#d62839'] },
    glass: { n: 'Svart glas', sw: ['#0b0b0d', '#ff7a18', '#ffb703'] },
    wood: { n: 'Retro trä', sw: ['#6b4423', '#ffb000', '#d9c8a0'] },
    neon: { n: 'Neon', sw: ['#0d0622', '#ff2bd6', '#2be8ff'] },
    light: { n: 'Ljus aluminium', sw: ['#e7e9ec', '#2f7de1', '#7a8b78'] },
    mono: { n: 'Enkel (följer HA-tema)', sw: ['#444', '#03a9f4', '#888'] },
  };
  const CSS = `
:host{display:block;container-type:inline-size;-webkit-tap-highlight-color:transparent}
*{box-sizing:border-box}
.rack{--font:"Segoe UI",Roboto,Helvetica,Arial,sans-serif;position:relative;border-radius:16px;padding:12px;color:var(--fg);font-family:var(--font);background:var(--case);box-shadow:var(--shadow);overflow:hidden;user-select:none;-webkit-user-select:none;min-height:300px}
.s-denon{--case:repeating-linear-gradient(90deg,rgba(255,255,255,.03) 0 1px,rgba(0,0,0,.05) 1px 3px),linear-gradient(180deg,#3d4045,#1b1c1f 55%,#2a2c30);--fg:#e8e8e8;--dim:#9aa0a8;--dbg:#000;--dfg:#22d3ee;--dd:#5fb7c6;--acc:#d62839;--btn:radial-gradient(circle at 35% 30%,#5a5e64,#1d1e21);--btnfg:#e8e8e8;--pane:#15171a;--line:rgba(255,255,255,.1);--shadow:inset 0 0 0 1px rgba(255,255,255,.08),0 6px 18px rgba(0,0,0,.5);--glow:0 0 10px rgba(34,211,238,.45)}
.s-glass{--case:linear-gradient(160deg,#1b1d22,#050506 60%);--fg:#f1f1f1;--dim:#8c8f96;--dbg:#07080a;--dfg:#ff9a3c;--dd:#c27a35;--acc:#ff7a18;--btn:linear-gradient(180deg,#2c2f35,#121316);--btnfg:#f1f1f1;--pane:#0c0d10;--line:rgba(255,255,255,.09);--shadow:inset 0 0 0 1px rgba(255,255,255,.1),inset 0 1px 0 rgba(255,255,255,.18),0 6px 18px rgba(0,0,0,.5);--glow:0 0 10px rgba(255,122,24,.4)}
.s-wood{--case:repeating-linear-gradient(92deg,rgba(0,0,0,.08) 0 2px,rgba(255,255,255,.03) 2px 5px),linear-gradient(180deg,#7a4e2a,#4a2d16 60%,#6b4423);--fg:#f3e6cf;--dim:#cdb48e;--dbg:#150d06;--dfg:#ffb000;--dd:#b9822a;--acc:#ffb000;--btn:radial-gradient(circle at 35% 30%,#e3d4ad,#a89466);--btnfg:#2b1d0d;--pane:#2a1a0c;--line:rgba(255,230,180,.18);--shadow:inset 0 0 0 2px #2a170a,0 6px 18px rgba(0,0,0,.5);--glow:0 0 8px rgba(255,176,0,.5)}
.s-neon{--case:linear-gradient(160deg,#150a33,#07030f 70%);--fg:#f3eaff;--dim:#9a86c9;--dbg:#05020c;--dfg:#2be8ff;--dd:#ff2bd6;--acc:#ff2bd6;--btn:linear-gradient(180deg,#2a1560,#12082e);--btnfg:#f3eaff;--pane:#0b0520;--line:rgba(190,120,255,.3);--shadow:inset 0 0 0 1px rgba(255,43,214,.5),0 0 22px rgba(255,43,214,.25);--glow:0 0 12px rgba(43,232,255,.7)}
.s-light{--case:linear-gradient(180deg,#f4f5f7,#cfd3d8 60%,#e3e6ea);--fg:#1c1f23;--dim:#59606a;--dbg:#c9d6c0;--dfg:#16301a;--dd:#3f5a40;--acc:#2f7de1;--btn:radial-gradient(circle at 35% 30%,#ffffff,#c4c9d0);--btnfg:#1c1f23;--pane:#eceef1;--line:rgba(0,0,0,.12);--shadow:inset 0 0 0 1px rgba(0,0,0,.1),0 4px 14px rgba(0,0,0,.2);--glow:none}
.s-mono{--case:var(--ha-card-background,var(--card-background-color,#1c1c1c));--fg:var(--primary-text-color,#e8e8e8);--dim:var(--secondary-text-color,#999);--dbg:rgba(127,127,127,.15);--dfg:var(--primary-text-color,#e8e8e8);--dd:var(--secondary-text-color,#999);--acc:var(--primary-color,#03a9f4);--btn:rgba(127,127,127,.22);--btnfg:var(--primary-text-color,#e8e8e8);--pane:var(--ha-card-background,var(--card-background-color,#1c1c1c));--line:rgba(127,127,127,.3);--shadow:var(--ha-card-box-shadow,none);--glow:none}
.top{display:flex;gap:10px;align-items:stretch}
.lcol,.vcol{display:flex;flex-direction:column;align-items:center;justify-content:space-between;gap:8px;flex:none}
.rb{border:0;cursor:pointer;color:var(--btnfg);background:var(--btn);width:44px;height:44px;border-radius:50%;font:600 .62rem var(--font);box-shadow:0 2px 5px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.18);display:flex;align-items:center;justify-content:center;flex:none;padding:0;line-height:1.1;text-align:center}
.rb:active{transform:translateY(1px);filter:brightness(1.15)}
.rb.on{outline:2px solid var(--acc);box-shadow:var(--glow)}
.rb.pw{font-size:1.2rem;color:var(--acc)}.rb.pw.on{outline:2px solid var(--acc)}
.rb.sq{border-radius:10px}.rb.big{width:56px;height:56px;font-size:1.4rem}
.rb[disabled]{opacity:.35;cursor:default}
.disp{flex:1;min-width:0;border-radius:10px;background:var(--dbg);color:var(--dfg);padding:8px 12px;display:flex;flex-direction:column;gap:4px;box-shadow:inset 0 2px 10px rgba(0,0,0,.6),0 0 0 1px var(--line);min-height:150px;position:relative}
.dtop,.dbot{display:flex;justify-content:space-between;gap:8px;font-size:.66rem;letter-spacing:.06em;color:var(--dd);text-transform:uppercase;white-space:nowrap}
.dtop b{color:var(--dfg);font-weight:600}.dtop span{overflow:hidden;text-overflow:ellipsis}
.dvol{font-size:1.5rem;font-weight:300;color:var(--dfg);text-shadow:var(--glow);text-align:right;letter-spacing:.02em}
.dmid{flex:1;display:flex;gap:10px;align-items:center;min-height:0}
.art{width:64px;height:64px;border-radius:6px;object-fit:cover;flex:none;background:rgba(127,127,127,.2)}
.dtx{min-width:0;flex:1;text-align:center}
.dt{font-size:1.45rem;font-weight:300;color:var(--dfg);text-shadow:var(--glow);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;line-height:1.2}
.ds{font-size:.95rem;color:var(--dd);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:2px}
.plate{color:var(--dim);letter-spacing:.12em;font-size:.62rem}.plate b{color:var(--dfg);font-weight:600}
.dbar{height:3px;background:rgba(127,127,127,.3);border-radius:2px;overflow:hidden}.dbar i{display:block;height:100%;background:var(--dfg);width:0}
.vcol{width:52px}.vbar{flex:1;width:26px;min-height:70px;border-radius:8px;background:var(--dbg);box-shadow:inset 0 2px 6px rgba(0,0,0,.6),0 0 0 1px var(--line);position:relative;cursor:pointer;touch-action:none;overflow:hidden}
.vbar i{position:absolute;left:3px;right:3px;bottom:3px;border-radius:5px;background:linear-gradient(180deg,color-mix(in srgb,var(--acc) 70%,#fff),var(--acc));height:0;box-shadow:var(--glow)}
.vl{font-size:.55rem;letter-spacing:.1em;color:var(--dim)}
.tr{display:flex;justify-content:center;align-items:center;gap:10px;margin:12px 0 8px;flex-wrap:wrap}
.src{display:flex;gap:8px;flex-wrap:wrap;justify-content:center}
.sb{cursor:pointer;border:0;color:var(--btnfg);background:var(--btn);border-radius:10px;padding:9px 12px;font:600 .8rem var(--font);box-shadow:0 2px 5px rgba(0,0,0,.4),inset 0 1px 0 rgba(255,255,255,.15);min-width:84px;display:flex;align-items:center;justify-content:center;gap:6px}
.sb.on{outline:2px solid var(--acc);box-shadow:var(--glow)}
.sb .ic{font-size:1.1rem}.sp{color:#1db954}
.toast{position:absolute;left:50%;bottom:10px;transform:translateX(-50%);background:rgba(0,0,0,.85);color:#fff;border-radius:10px;padding:8px 14px;font-size:.82rem;z-index:30;max-width:90%;text-align:center;pointer-events:none}
.pane{position:absolute;inset:0;background:var(--pane);z-index:20;display:flex;flex-direction:column;border-radius:16px}
.ph{display:flex;gap:8px;align-items:center;padding:10px 12px;border-bottom:1px solid var(--line)}
.ph h3{margin:0;font-size:1rem;flex:1;font-weight:600}
.pb{flex:1;overflow:auto;padding:6px 10px 12px}
.pt{display:flex;gap:6px;padding:8px 12px 0;flex-wrap:wrap}
.chip{cursor:pointer;border:1px solid var(--line);background:transparent;color:var(--fg);border-radius:999px;padding:5px 11px;font:.78rem var(--font)}
.chip.on{background:var(--acc);color:#fff;border-color:transparent}
.in{flex:1 1 140px;min-width:110px;border-radius:10px;border:1px solid var(--line);background:rgba(127,127,127,.15);color:var(--fg);padding:9px 12px;font:.9rem var(--font);user-select:text;-webkit-user-select:text}
select.in{flex:none;max-width:60%}
.it{display:flex;gap:10px;align-items:center;padding:7px 4px;border-bottom:1px solid var(--line);cursor:pointer}
.it:active{background:rgba(127,127,127,.15)}
.th{width:44px;height:44px;border-radius:7px;object-fit:cover;flex:none;background:rgba(127,127,127,.2);display:flex;align-items:center;justify-content:center;font-size:1.2rem;overflow:hidden}
.th img{width:100%;height:100%;object-fit:cover}
.ix{flex:1;min-width:0}.ix b{display:block;font-weight:600;font-size:.92rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ix small{display:block;color:var(--dim);font-size:.74rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ib{border:0;background:transparent;color:var(--fg);font-size:1.15rem;cursor:pointer;padding:6px 8px;flex:none}
.ib.on{color:var(--acc)}
.sec{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin:12px 4px 2px}
.msg{color:var(--dim);text-align:center;padding:24px 10px;font-size:.88rem}
.sk{display:flex;gap:6px;margin-left:auto}.sk i{width:16px;height:16px;border-radius:50%;display:block;border:1px solid var(--line)}
@container (max-width:470px){
 .top{flex-wrap:wrap}.lcol{flex-direction:row;width:100%;justify-content:center;order:0}.disp{order:1;flex-basis:100%}.vcol{order:2;flex-direction:row;width:100%;gap:10px}
 .vbar{height:26px;min-height:26px;width:auto;flex:1}.vbar i{top:3px;bottom:3px;left:3px;right:auto;height:auto!important}.vl{display:none}
 .plate{display:none}.dt{font-size:1.15rem}.rb{width:40px;height:40px}.rb.big{width:52px;height:52px}.src{display:grid;grid-template-columns:repeat(auto-fit,minmax(50px,1fr));gap:6px}.sb{min-width:0;flex-direction:column;gap:1px;padding:6px 2px;font-size:.64rem;line-height:1.15;text-align:center}.sb .ic{font-size:1rem}
}`;

  /* ---------- Texter ---------- */
  const TX = {
    sv: { radio: 'Webradio', sr: 'Sveriges Radio', spotify: 'Spotify', fav: 'Favoriter', search: 'Sök', out: 'Utgång', skin: 'Skin', here: 'Den här enheten', close: 'Stäng', back: 'Tillbaka',
      srch: 'Sök…', chan: 'Kanaler', prog: 'Program', none: 'Inget hittades', load: 'Hämtar…', fail: 'Kunde inte hämta', nofav: 'Inga favoriter än. Tryck på ☆ vid en station eller låt för att spara den här.',
      nospot: 'Hittar ingen Spotify-spelare i Home Assistant. Ange spotify: media_player.xxx i kortets inställningar.', dev: 'Spela på…', ready: 'Redo', off: 'Av', play: 'SPELAR', pause: 'PAUS', stop: 'STOPP', buf: 'LADDAR',
      pickout: 'Välj var musiken ska spelas', nosearch: 'Sökning stöds inte av den här spelaren. Bläddra i listorna i stället.', spotchoose: 'Välj enhet under "Spela på…" först', errs: 'Strömmen kunde inte spelas (kanske blockerad http-ström på https-sida)',
      nostream: 'Ingen spelare vald', spdev: 'Spotify Connect-enhet…', spnodev: 'Ingen aktiv Spotify-enhet. Välj en under Spotify Connect-enhet (öppna Spotify-appen på enheten om den saknas).', sprestr: 'Spotify kan inte styra den enheten (t.ex. Sonos). Välj en HA-högtalare under UTGÅNG så skickas låten direkt dit.', spoff: 'Spotify är inte kopplat. Koppla under Inställningar → Spotify Connect, eller ange en HA-spelare.', restricted: 'begränsad', direct: 'Spelar direkt på', nospotplay: 'Spotify-spelaren i HA kan inte starta uppspelning. Välj en HA-högtalare under UTGÅNG, så skickas låten direkt dit.', genres: 'Genrer', country: 'Land', all: 'Alla', epi: 'Avsnitt', mixed: 'Strömmen är http och sidan https. Välj en HA-högtalare som utgång.' },
    en: { radio: 'Web radio', sr: 'Swedish Radio', spotify: 'Spotify', fav: 'Favourites', search: 'Search', out: 'Output', skin: 'Skin', here: 'This device', close: 'Close', back: 'Back',
      srch: 'Search…', chan: 'Channels', prog: 'Programmes', none: 'Nothing found', load: 'Loading…', fail: 'Could not load', nofav: 'No favourites yet. Tap ☆ on a station or track to save it.',
      nospot: 'No Spotify player found in Home Assistant. Set spotify: media_player.xxx in the card config.', dev: 'Play on…', ready: 'Ready', off: 'Off', play: 'PLAYING', pause: 'PAUSED', stop: 'STOPPED', buf: 'LOADING',
      pickout: 'Choose where to play', nosearch: 'This player does not support search. Browse the lists instead.', spotchoose: 'Pick a device under "Play on…" first', errs: 'Stream could not be played (http stream blocked on https page?)',
      nostream: 'No player selected', spdev: 'Spotify Connect device…', spnodev: 'No active Spotify device. Pick one under Spotify Connect device (open the Spotify app on it if missing).', sprestr: 'Spotify cannot control that device (e.g. Sonos). Pick an HA speaker under UTGÅNG to send the track directly.', spoff: 'Spotify is not connected. Connect it under Settings → Spotify Connect, or set an HA player.', restricted: 'restricted', direct: 'Playing directly on', nospotplay: 'The HA Spotify player cannot start playback. Pick an HA speaker under UTGÅNG and the track is sent straight to it.', genres: 'Genres', country: 'Country', all: 'All', epi: 'Episodes', mixed: 'The stream is http but the page is https. Choose an HA speaker as output.' },
  };
  const GENRES = [['Pop', 'pop'], ['Rock', 'rock'], ['Jazz', 'jazz'], ['Klassiskt', 'classical'], ['Nyheter', 'news'], ['Dans', 'dance'], ['Country', 'country'], ['Oldies', 'oldies'], ['Chill', 'chillout']];
  const SR = 'https://api.sr.se/api/v2';
  const RBH = ['de1', 'de2', 'nl1', 'at1'];
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = t => { t = Math.max(0, Math.round(+t || 0)); const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = t % 60; return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0'); };
  const LS = { get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { v == null || v === '' ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) {} } };

  /* ---------- Delad ljudspelare (överlever omritning) ---------- */
  const NPA = window.__navetAudio || (window.__navetAudio = (() => {
    const a = new Audio(); a.preload = 'none';
    const o = { a, item: null, queue: [], idx: -1, subs: new Set(), err: '', busy: false };
    const fire = () => o.subs.forEach(f => { try { f(); } catch (e) {} });
    ['play', 'pause', 'ended', 'volumechange', 'timeupdate', 'durationchange'].forEach(ev => a.addEventListener(ev, fire));
    a.addEventListener('waiting', () => { o.busy = true; fire(); });
    a.addEventListener('playing', () => { o.busy = false; o.err = ''; fire(); });
    a.addEventListener('error', () => { o.busy = false; o.err = 'err'; fire(); });
    o.play = (item, src, queue) => {
      o.item = item; o.queue = queue || [item]; o.idx = Math.max(0, o.queue.indexOf(item)); o.err = ''; o.busy = true;
      a.src = src; const p = a.play(); if (p && p.catch) p.catch(() => { o.busy = false; o.err = 'err'; fire(); }); fire();
    };
    o.stop = () => { a.pause(); a.removeAttribute('src'); a.load(); o.item = null; o.busy = false; o.err = ''; fire(); };
    return o;
  })());

  class NavetPlayerCard extends HTMLElement {
    constructor() { super(); this._sr = this.attachShadow({ mode: 'open' }); this._items = []; this._pane = null; this._toastT = null; this._cache = {}; this._sub = () => this._upd(); }
    static getStubConfig() { return { skin: 'denon', brand: 'NAVET', model: 'PLAYER' }; }
    getCardSize() { return 6; }
    setConfig(c) {
      this._cfg = Object.assign({ skin: 'denon', brand: 'NAVET', model: 'PLAYER', country: 'SE', sources: ['radio', 'sr', 'spotify', 'fav', 'search'], players: [], presets: [], volume_step: 5, art: true }, c || {});
      this._key = String(this._cfg.id || this._cfg.title || 'std');
      this._skin = LS.get('np_skin_' + this._key) || this._cfg.skin;
      if (!SKINS[this._skin]) this._skin = 'denon';
      this._out = LS.get('np_out_' + this._key) || this._cfg.default_out || 'browser';
      this._favs = Array.isArray(this._cfg.favs) ? this._cfg.favs.slice() : JSON.parse(LS.get('np_favs_' + this._key) || '[]');
      this._spDev = LS.get('np_spdev_' + this._key) || '';
      this._lang = (this._cfg.lang || ((this._hass && this._hass.language) || 'sv')).slice(0, 2) === 'en' ? 'en' : 'sv';
      this._build();
    }
    set hass(h) { this._hass = h; if (!this._cfg) return; this._upd(); }
    get hass() { return this._hass; }
    connectedCallback() {
      NPA.subs.add(this._sub);
      if (!this._cfg && this.dataset.cfg) { try { this.setConfig(JSON.parse(this.dataset.cfg)); } catch (e) {} if (window.NP_HASS) this._hass = window.NP_HASS; }
      this._tick = setInterval(() => this._upd(true), 1000); this._upd();
      const live = window.__npLive = window.__npLive || {}, prev = live[this._key]; live[this._key] = this;
      let u = (window.__npUI || {})[this._key]; if (!u && prev && prev !== this && prev._pane) u = { id: prev._pane.id, t: Date.now(), rq: prev._rq, srTab: prev._srTab };
      if (u && !this._pane && Date.now() - u.t < 3000) { if (window.__npUI) delete window.__npUI[this._key]; this._rq = u.rq; this._srTab = u.srTab; this._open(u.id); }
    }
    disconnectedCallback() { NPA.subs.delete(this._sub); clearInterval(this._tick); clearInterval(this._srT); if (this._pane && this._key) (window.__npUI = window.__npUI || {})[this._key] = { id: this._pane.id, t: Date.now(), rq: this._rq, srTab: this._srTab }; }
    t(k) { return (TX[this._lang] || TX.sv)[k] || TX.sv[k] || k; }

    /* ----- HA-hjälp ----- */
    get _sp() { const h = this._hass; return h && h.sp && h.sp.connected ? h.sp : null; }
    get _np() { return !!(this._hass && this._hass.np); }
    _st(id) { return this._hass && this._hass.states ? this._hass.states[id] : null; }
    _players() {
      const st = (this._hass && this._hass.states) || {}, sp = this._spotify(), want = this._cfg.players || [];
      return Object.keys(st).filter(k => k.startsWith('media_player.') && k !== sp && (want.length ? want.includes(k) : true) && st[k].state !== 'unavailable');
    }
    _spotify() {
      if (this._cfg.spotify) return this._cfg.spotify;
      const st = (this._hass && this._hass.states) || {}; return Object.keys(st).find(k => k.startsWith('media_player.') && /spotify/i.test(k)) || '';
    }
    _name(id) { const s = this._st(id); return (s && s.attributes.friendly_name) || id; }
    _call(svc, data) { return this._hass.callService('media_player', svc, data); }
    async _J(url) {
      const u = this._np ? 'api/np/json?u=' + encodeURIComponent(url) : url;
      const r = await fetch(u); if (!r.ok) throw new Error(r.status); return r.json();
    }
    async _RB(path) {
      let err; for (const h of RBH) { try { return await this._J(`https://${h}.api.radio-browser.info/json/${path}`); } catch (e) { err = e; } }
      throw err || new Error('radio');
    }
    _pipe(url) { return url && url.startsWith('http:') && this._np ? 'api/np/pipe?u=' + encodeURIComponent(url) : url; }
    _img(url) { if (!url) return ''; return this._np && url.startsWith('http:') ? 'api/np/pipe?u=' + encodeURIComponent(url) : url; }
    _artUrl(u) { if (this._np) return u.startsWith('api/') ? u : this._img(u); return this._hass && this._hass.hassUrl && u.startsWith('/') ? this._hass.hassUrl(u) : u; }
    _toast(m) { const e = this._sr.querySelector('.toast'); if (!e) return; e.textContent = m; e.style.display = ''; clearTimeout(this._toastT); this._toastT = setTimeout(() => e.style.display = 'none', 3200); }

    /* ----- Nu spelas ----- */
    _now() {
      const c = this._cur, A = NPA, sp = this._spotify(), spa = this._sp;
      if (spa) {
        const s = spa.state, auto = !c && s && s.active && s.playing && !(A.item && !A.a.paused);
        if (this._src === 'spotify' || (c && c.kind === 'sp') || auto) {
          if (s && s.active) { let pos = s.progress; if (s.playing) pos += (Date.now() - (s.t || Date.now())) / 1000; const dv = s.device || {};
            return { target: 'spa', state: s.playing ? 'playing' : 'paused', title: s.title, sub: [s.artist, s.album].filter(Boolean).join(' · '), art: s.img, vol: dv.volume == null ? null : dv.volume / 100, muted: this._spPrev != null, pos, dur: s.duration, shuffle: s.shuffle, outName: dv.name, mode: 'SPOTIFY CONNECT' }; }
          if (this._src === 'spotify' || (c && c.kind === 'sp')) return { target: 'spa', state: 'idle', title: '', sub: '', outName: this._spDevName || '–', mode: 'SPOTIFY CONNECT', vol: null };
        }
      }
      const via = c && c.kind === 'ha' && c.via && this._st(c.via) ? c.via : '', useSp = !via && (this._src === 'spotify' && sp || (c && c.kind === 'ha' && sp));
      let id = via || (useSp ? sp : (this._out !== 'browser' ? this._out : ''));
      if (id) {
        const s = this._st(id), a = (s && s.attributes) || {}; if (!s) return { target: 'ent', id, state: 'off', title: '', sub: '' };
        const mine = c && c.kind === 'stream' && a.media_content_id === c.url;
        let pos = a.media_position; if (s.state === 'playing' && pos != null && a.media_position_updated_at) pos += (Date.now() - Date.parse(a.media_position_updated_at)) / 1000;
        const title = a.media_title || (mine || (!a.media_title && c && c.kind === 'stream') ? c.name : '');
        return { target: 'ent', id, state: s.state, title, sub: a.media_artist || (mine ? c.sub : '') || a.media_channel || '', art: a.entity_picture || (mine && c.img) || '', vol: a.volume_level, muted: a.is_volume_muted, pos, dur: a.media_duration, shuffle: a.shuffle, source: a.source, mode: via ? 'SPOTIFY' : useSp ? 'SPOTIFY CONNECT' : (c && c.bitrate ? (c.codec || 'STREAM') + ' ' + c.bitrate + 'k' : 'STREAM') };
      }
      const it = A.item, a = A.a; let state = !it ? 'idle' : A.err ? 'error' : a.paused ? 'paused' : A.busy ? 'buffering' : 'playing';
      return { target: 'audio', state, title: it ? it.name : '', sub: it ? (this._live && this._live.id === it.srId && this._live.text) || it.sub || '' : '', art: it && it.img, vol: a.volume, muted: a.muted, pos: it && it.ep ? a.currentTime : null, dur: it && it.ep && isFinite(a.duration) ? a.duration : null,
        mode: it ? (it.bitrate ? (it.codec || 'STREAM') + ' ' + it.bitrate + 'k' : 'STREAM') : '' };
    }

    /* ----- Skelett ----- */
    _build() {
      const c = this._cfg, srcs = c.sources;
      const meta = { radio: ['📻', 'radio'], sr: ['<b style="font-size:.8rem">SR</b>', 'sr'], spotify: ['<span class="sp">●</span>', 'spotify'], fav: ['★', 'fav'], search: ['🔍', 'search'] };
      this._sr.innerHTML = `<style>${CSS}</style><div class="rack s-${this._skin}">
       <div class="top"><div class="lcol"><button class="rb pw" data-a="power" title="Power">⏻</button><button class="rb" data-a="pane" data-p="out">${this.t('out').toUpperCase()}</button><button class="rb" data-a="pane" data-p="skin">${this.t('skin').toUpperCase()}</button></div>
        <div class="disp"><div class="dtop"><span><i>SOURCE:</i> <b class="d-src">–</b></span><span><i>OUT:</i> <b class="d-out"></b></span></div><div class="dvol">–</div>
         <div class="dmid"><img class="art" alt="" style="display:none"><div class="dtx"><div class="dt">–</div><div class="ds"></div></div></div>
         <div class="dbar"><i></i></div><div class="dbot"><span class="d-mode"></span><span class="plate"><b>${esc(c.brand)}</b>${c.model ? " | " + esc(c.model) : ""}</span><span class="d-time"></span></div></div>
        <div class="vcol"><button class="rb sq" data-a="vup">▲</button><button class="rb sq" data-a="mute">🔇</button><div class="vbar"><i></i></div><button class="rb sq" data-a="vdn">▼</button><span class="vl">VOLUME</span></div></div>
       <div class="tr"><button class="rb" data-a="prev">⏮</button><button class="rb big" data-a="pp">▶</button><button class="rb" data-a="next">⏭</button><button class="rb" data-a="shuf" style="display:none">🔀</button></div>
       <div class="src">${srcs.filter(s => meta[s]).map(s => `<button class="sb" data-a="pane" data-p="${s}"><span class="ic">${meta[s][0]}</span>${this.t(s)}</button>`).join('')}</div>
       <div class="toast" style="display:none"></div><div class="pane" style="display:none"></div></div>`;
      this._sr.addEventListener('click', e => { const b = e.target.closest('[data-a]'); if (b) { e.stopPropagation(); this._act(b.dataset.a, b); } });
      this._sr.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.classList.contains('in') && e.target.dataset.q) this._act(e.target.dataset.q, e.target); });
      this._sr.addEventListener('change', e => { const t = e.target; if (t.dataset.c) this._act(t.dataset.c, t); });
      const vb = this._sr.querySelector('.vbar'), vol = e => { const r = vb.getBoundingClientRect(), horiz = r.width > r.height; const v = horiz ? (e.clientX - r.left) / r.width : 1 - (e.clientY - r.top) / r.height; this._setVol(Math.min(1, Math.max(0, v)), e.type === 'pointerup'); };
      vb.onpointerdown = e => { vb.setPointerCapture(e.pointerId); this._vd = true; vol(e); };
      vb.onpointermove = e => { if (this._vd) vol(e); };
      vb.onpointerup = e => { if (this._vd) { this._vd = false; vol(e); } };
      this._upd();
    }

    /* ----- Uppdatera display ----- */
    _upd(tick) {
      if (!this._cfg || !this._sr.querySelector('.rack')) return;
      const q = s => this._sr.querySelector(s), n = this._now(), c = this._cur;
      const stTxt = { playing: this.t('play'), paused: this.t('pause'), idle: this.t('ready'), off: this.t('off'), standby: this.t('off'), buffering: this.t('buf'), error: 'ERR', unavailable: 'N/A' }[n.state] || String(n.state || '').toUpperCase();
      const srcLbl = n.target === 'spa' ? 'SPOTIFY' : { radio: 'RADIO', sr: 'SR', spotify: 'SPOTIFY', fav: 'FAV', search: 'SÖK' }[this._src] || (c && (c.kind === 'ha' || c.kind === 'sp') ? 'SPOTIFY' : c && c.sr ? 'SR' : 'NET');
      q('.d-src').textContent = srcLbl;
      q('.d-out').textContent = n.target === 'audio' ? this.t('here') : n.target === 'spa' ? (n.outName || '–') : this._name(n.id);
      q('.dvol').textContent = n.vol == null ? '–' : Math.round(n.vol * 100);
      q('.dt').textContent = n.title || (n.state === 'playing' ? '…' : srcLbl);
      q('.ds').textContent = n.state === 'error' ? this.t('errs') : (n.sub || stTxt);
      q('.d-mode').textContent = (n.mode ? n.mode + ' · ' : '') + stTxt;
      const art = q('.art'), au = this._cfg.art !== false && n.art ? this._artUrl(n.art) : '';
      if (art.dataset.u !== au) { art.dataset.u = au; if (au) { art.src = au; art.style.display = ''; art.onerror = () => art.style.display = 'none'; } else art.style.display = 'none'; }
      q('.d-time').textContent = n.pos != null && n.dur ? fmt(n.pos) + ' / ' + fmt(n.dur) : '';
      q('.dbar i').style.width = n.pos != null && n.dur ? Math.min(100, n.pos / n.dur * 100) + '%' : '0';
      const on = n.state === 'playing' || n.state === 'buffering', vi = q('.vbar i'), v = n.vol == null ? 0 : n.vol, horiz = this._sr.querySelector('.vbar').clientWidth > this._sr.querySelector('.vbar').clientHeight;
      if (!this._vd) { if (horiz) { vi.style.width = (v * 100) + '%'; vi.style.height = 'auto'; } else { vi.style.height = 'calc(' + (v * 100) + '% - ' + (v * 6) + 'px)'; vi.style.width = ''; } }
      q('[data-a=pp]').textContent = on ? '⏸' : '▶';
      q('[data-a=power]').classList.toggle('on', n.state !== 'off' && n.state !== 'idle' && n.state !== 'standby' && n.state !== 'unavailable');
      q('[data-a=mute]').textContent = n.muted ? '🔇' : '🔊'; q('[data-a=mute]').classList.toggle('on', !!n.muted);
      const sh = q('[data-a=shuf]'); sh.style.display = n.shuffle == null ? 'none' : ''; sh.classList.toggle('on', !!n.shuffle);
      this._sr.querySelectorAll('.sb').forEach(b => b.classList.toggle('on', !!this._pane && this._pane.id === b.dataset.p));
      if (!tick) this._pollSR();
    }
    _pollSR() {
      const it = NPA.item, c = this._cur;
      const sid = (this._now().target === 'audio' ? it : c) && (this._now().target === 'audio' ? it : c).srId;
      if (!sid) { this._live = null; return; }
      if (this._live && this._live.id === sid && Date.now() - this._live.t < 20000) return;
      this._live = { id: sid, t: Date.now(), text: this._live && this._live.id === sid ? this._live.text : '' };
      this._J(`${SR}/playlists/rightnow?channelid=${sid}&format=json`).then(d => { const p = d.playlist || {}, s = p.song || p.previoussong; this._live = { id: sid, t: Date.now(), text: s ? [s.artist, s.title].filter(Boolean).join(' – ') : '' }; this._upd(true); }).catch(() => {});
    }

    /* ----- Åtgärder ----- */
    _setVol(v, send) {
      const n = this._now(); if (n.target === 'audio') { NPA.a.volume = v; return; }
      if (n.target === 'spa') { const now = Date.now(); this._sr.querySelector('.vbar i').style[this._sr.querySelector('.vbar').clientWidth > this._sr.querySelector('.vbar').clientHeight ? 'width' : 'height'] = v * 100 + '%'; if (send || now - (this._vt || 0) > 400) { this._vt = now; this._spc({ cmd: 'volume', v: Math.round(v * 100) }); } return; }
      if (!n.id) return; const vi = this._sr.querySelector('.vbar i'), horiz = this._sr.querySelector('.vbar').clientWidth > this._sr.querySelector('.vbar').clientHeight;
      if (horiz) vi.style.width = v * 100 + '%'; else vi.style.height = 'calc(' + v * 100 + '% - ' + v * 6 + 'px)';
      const now = Date.now(); if (send || now - (this._vt || 0) > 250) { this._vt = now; this._call('volume_set', { entity_id: n.id, volume_level: Math.round(v * 100) / 100 }); }
    }
    _act(a, el) {
      const A = this['a_' + a]; if (A) A.call(this, el);
    }
    a_power() { const n = this._now(); if (n.target === 'spa') return n.state === 'playing' ? this._spc({ cmd: 'pause' }) : this._open('spotify'); if (n.target === 'audio') return NPA.stop(); if (!n.id) return; this._call(n.state === 'off' || n.state === 'standby' ? 'turn_on' : 'turn_off', { entity_id: n.id }); }
    a_pp() { const n = this._now(); if (n.target === 'spa') return n.state === 'idle' ? this._open('spotify') : this._spc({ cmd: n.state === 'playing' ? 'pause' : 'play' }); if (n.target === 'audio') { if (!NPA.item) return this._open('radio'); const a = NPA.a; if (a.paused) { if (!a.src) NPA.play(NPA.item, this._pipe(NPA.item.url)); else a.play(); } else a.pause(); return; } if (n.id) this._call('media_play_pause', { entity_id: n.id }); }
    a_next() { this._step(1); } a_prev() { this._step(-1); }
    _step(d) { const n = this._now(); if (n.target === 'spa') return this._spc({ cmd: d > 0 ? 'next' : 'prev' }); if (n.target === 'ent') return this._call(d > 0 ? 'media_next_track' : 'media_previous_track', { entity_id: n.id }); const q = NPA.queue; if (q.length > 1) { const i = (NPA.idx + d + q.length) % q.length; this._playStream(q[i], q); } }
    a_vup() { this._bump(1); } a_vdn() { this._bump(-1); }
    _bump(d) { const n = this._now(), st = (this._cfg.volume_step || 5) / 100; this._setVol(Math.min(1, Math.max(0, (n.vol || 0) + d * st)), true); }
    a_mute() { const n = this._now(); if (n.target === 'spa') { if (this._spPrev != null) { const p = this._spPrev; this._spPrev = null; this._setVol(p, true); } else { this._spPrev = n.vol || .3; this._setVol(0, true); } return; } if (n.target === 'audio') NPA.a.muted = !NPA.a.muted; else if (n.id) this._call('volume_mute', { entity_id: n.id, is_volume_muted: !n.muted }); }
    a_shuf() { const n = this._now(); if (n.target === 'spa') return this._spc({ cmd: 'shuffle', on: !n.shuffle }); if (n.id) this._call('shuffle_set', { entity_id: n.id, shuffle: !n.shuffle }); }
    a_pane(el) { this._open(el.dataset.p); }
    a_close() { this._pane = null; this._sr.querySelector('.pane').style.display = 'none'; this._upd(true); }

    _playStream(it, list) {
      this._cur = it; this._src = it.sr || it.ep ? 'sr' : 'radio'; const out = this._out;
      if (out === 'browser' || !this._st(out)) {
        if (it.url.startsWith('http:') && location.protocol === 'https:' && !this._np) this._toast(this.t('mixed'));
        NPA.play(it, this._pipe(it.url), (list || []).filter(x => x.kind === 'stream' && x.url));
      } else { NPA.a.pause(); this._call('play_media', { entity_id: out, media_content_id: it.url, media_content_type: 'music', extra: { title: it.name, thumb: it.img || undefined } }); }
      if (it.uuid) this._RB('url/' + it.uuid).catch(() => {});
      this._upd(); this._poll();
    }
    _poll() { if (this._hass && this._hass.refresh) setTimeout(() => this._hass.refresh(), 700); }
    async _playHa(it) {
      const sp = this._spotify(); if (!sp) return this._toast(this.t('nospot'));
      const s = this._st(sp), a = (s && s.attributes) || {}, feat = a.supported_features, canSp = !!s && (feat == null || (feat & 512) !== 0);
      const out = this._out !== 'browser' && this._st(this._out) ? this._out : '', msg = e => String((e && (e.message || e.body && e.body.message)) || e);
      const idle = s && ['off', 'idle', 'standby'].includes(s.state) && !a.source && (a.source_list || []).length;
      let ok = false, err = '';
      if (canSp && idle && !out) return this._toast(this.t('spotchoose'));
      if (canSp && !(idle && out)) {
        try { it.via = ''; this._cur = it; await this._call('play_media', { entity_id: sp, media_content_id: it.id, media_content_type: it.type }); ok = true; } catch (e) { err = msg(e); }
      }
      if (!ok && out) {
        try { await this._call('play_media', { entity_id: out, media_content_id: it.id, media_content_type: String(it.type || '').replace(/^spotify:\/\//, '') || 'music' }); it.via = out; this._cur = it; ok = true; this._toast(this.t('direct') + ' ' + this._name(out)); } catch (e) { err = (err ? err + ' / ' : '') + msg(e); }
      }
      if (!ok) this._toast(err ? err.slice(0, 150) + (out ? '' : ' – ' + this.t('nospotplay')) : this.t('nospotplay'));
      this._upd(); this._poll();
    }
    a_playi(el) { const it = this._items[+el.dataset.i]; if (!it) return; if (it.kind === 'stream') this._playStream(it, this._items); else if (it.kind === 'ha') { if (it.expand && !it.play) return this._spOpen(it); this._playHa(it); } else if (it.kind === 'sp') { if (it.expand && !it.play) return this._spaOpen(it); this._playSpa(it); } }
    a_openi(el) { const it = this._items[+el.dataset.i]; if (!it) return; if (it.kind === 'ha') this._spOpen(it); else if (it.kind === 'sp') this._spaOpen(it); else if (it.kind === 'prog') this._srEpisodes(it); }
    a_fav(el) { const it = this._items[+el.dataset.i]; if (!it) return; const k = x => x.kind + '|' + (x.url || x.uri || x.id), i = this._favs.findIndex(f => k(f) === k(it));
      if (i >= 0) this._favs.splice(i, 1); else this._favs.push(this._slim(it)); this._saveFavs(); el.textContent = i >= 0 ? '☆' : '★'; el.classList.toggle('on', i < 0); if (this._pane && this._pane.id === 'fav') this._open('fav'); }
    _slim(it) { const { kind, name, sub, img, url, id, type, bitrate, codec, srId, ep, play, expand, uri, ctx, skind, sid, sr } = it; return { kind, name, sub, img, url, id, type, bitrate, codec, srId, ep, play, expand, uri, ctx, skind, sid, sr }; }
    _isFav(it) { return this._favs.some(f => f.kind === it.kind && (f.url || f.uri || f.id) === (it.url || it.uri || it.id)); }
    _saveFavs() { LS.set('np_favs_' + this._key, JSON.stringify(this._favs)); this.dispatchEvent(new CustomEvent('np-favs', { detail: this._favs, bubbles: true, composed: true })); }

    /* ----- Paneler ----- */
    _open(id) {
      this._pane = { id, stack: [] }; const p = this._sr.querySelector('.pane'); p.style.display = ''; this._upd(true);
      const head = (title, extra) => `<div class="ph"><h3>${title}</h3>${extra || ''}<button class="ib" data-a="close" title="${this.t('close')}">✕</button></div>`;
      const set = (h, b, tabs) => { p.innerHTML = head(h, '') + (tabs ? `<div class="pt">${tabs}</div>` : '') + `<div class="pb">${b}</div>`; };
      this._items = [];
      if (id === 'skin') return set('🎨 ' + this.t('skin'), Object.keys(SKINS).map(k => `<div class="it" data-a="skinset" data-k="${k}"><div class="ix"><b>${SKINS[k].n}${k === this._skin ? ' ✓' : ''}</b></div><span class="sk">${SKINS[k].sw.map(c => `<i style="background:${c}"></i>`).join('')}</span></div>`).join(''));
      if (id === 'out') {
        const pl = this._players();
        return set(this.t('pickout'), `<div class="it" data-a="outset" data-o="browser"><div class="th">📱</div><div class="ix"><b>${this.t('here')}${this._out === 'browser' ? ' ✓' : ''}</b></div></div>` + pl.map(e => `<div class="it" data-a="outset" data-o="${esc(e)}"><div class="th">🔊</div><div class="ix"><b>${esc(this._name(e))}${this._out === e ? ' ✓' : ''}</b><small>${esc(e)} · ${esc(this._st(e).state)}</small></div></div>`).join(''));
      }
      if (id === 'fav') {
        const all = [...this._cfg.presets.map(x => Object.assign({ kind: 'stream', preset: 1 }, x)), ...this._favs];
        this._items = all; return set('★ ' + this.t('fav'), all.length ? this._list(all) : `<div class="msg">${this.t('nofav')}</div>`);
      }
      if (id === 'radio') {
        this._rq = this._rq || { q: '', tag: '' };
        set('📻 ' + this.t('radio'), '', `<input class="in" data-q="rsearch" placeholder="${this.t('srch')}" value="${esc(this._rq.q)}"><button class="chip" data-a="rsearch">🔍</button>` + GENRES.map(g => `<button class="chip ${this._rq.tag === g[1] ? 'on' : ''}" data-a="rtag" data-t="${g[1]}">${g[0]}</button>`).join(''));
        return this._radioLoad();
      }
      if (id === 'sr') { this._srTab = this._srTab || 'chan'; return this._srRender(); }
      if (id === 'spotify') return this._sp ? this._spaRoot() : this._spRoot();
      if (id === 'search') {
        set('🔍 ' + this.t('search'), `<div class="msg">${this.t('srch')}</div>`, `<input class="in" data-q="gsearch" placeholder="${this.t('srch')}"><button class="chip" data-a="gsearch">🔍</button>`);
        const i = p.querySelector('.in'); if (i) setTimeout(() => i.focus(), 50); return;
      }
    }
    _body(h) { const b = this._sr.querySelector('.pane .pb'); if (b) b.innerHTML = h; this._thumbs(); }
    _list(items, from) {
      from = from || 0;
      return items.map((it, k) => { const i = k + from, fav = this._isFav(it), hx = it.kind === 'ha' || it.kind === 'sp', open = it.kind === 'prog' || (hx && it.expand && !it.play);
        return `<div class="it" data-a="${open || (hx && it.expand) ? 'openi' : 'playi'}" data-i="${i}"><div class="th">${it.img ? `<img data-s="${esc(it.img)}" alt="">` : (hx ? '🎵' : '📻')}</div><div class="ix"><b>${esc(it.name)}</b><small>${esc(it.sub || '')}</small></div>${hx && it.expand && it.play ? `<button class="ib" data-a="playi" data-i="${i}" title="Spela">▶</button>` : ''}${it.kind === 'prog' ? '' : `<button class="ib ${fav ? 'on' : ''}" data-a="fav" data-i="${i}">${fav ? '★' : '☆'}</button>`}</div>`; }).join('');
    }
    async _thumbs() {
      for (const im of this._sr.querySelectorAll('.pb img[data-s]')) {
        let u = im.dataset.s; delete im.dataset.s;
        try { if (u.startsWith('/') && this._hass && this._hass.callWS && !this._np) { const r = await this._hass.callWS({ type: 'auth/sign_path', path: u }); u = this._hass.hassUrl ? this._hass.hassUrl(r.path) : r.path; } else u = this._img(u); } catch (e) { continue; }
        im.src = u; im.onerror = () => im.remove();
      }
    }
    a_skinset(el) { this._skin = el.dataset.k; LS.set('np_skin_' + this._key, this._skin); this._sr.querySelector('.rack').className = 'rack s-' + this._skin; this._open('skin'); }
    a_outset(el) { this._out = el.dataset.o; LS.set('np_out_' + this._key, this._out); this.a_close(); }

    /* Webradio */
    a_rtag(el) { this._rq.tag = this._rq.tag === el.dataset.t ? '' : el.dataset.t; this._rq.q = (this._sr.querySelector('.pane .in') || {}).value || ''; this._open('radio'); }
    a_rsearch() { this._rq.q = (this._sr.querySelector('.pane .in') || {}).value || ''; this._radioLoad(); }
    async _radioLoad() {
      this._body(`<div class="msg">${this.t('load')}</div>`);
      const r = this._rq, qs = new URLSearchParams({ limit: 60, hidebroken: 'true', order: 'clickcount', reverse: 'true' });
      if (r.q) qs.set('name', r.q); if (r.tag) qs.set('tag', r.tag); if (this._cfg.country && this._cfg.country !== 'ALL') qs.set('countrycode', this._cfg.country);
      try { const d = await this._RB('stations/search?' + qs); this._items = this._radioItems(d); this._body(this._items.length ? this._list(this._items) : `<div class="msg">${this.t('none')}</div>`); } catch (e) { this._body(`<div class="msg">${this.t('fail')}</div>`); }
    }
    _radioItems(d) { return (d || []).filter(s => s.url_resolved || s.url).map(s => ({ kind: 'stream', uuid: s.stationuuid, name: (s.name || '').trim(), sub: [s.tags && s.tags.split(',').slice(0, 3).join(', '), s.bitrate ? s.bitrate + ' kbps' : '', s.codec].filter(Boolean).join(' · '), img: s.favicon, url: s.url_resolved || s.url, bitrate: s.bitrate, codec: s.codec })); }

    /* Sveriges Radio */
    async _srChannels() {
      if (window.__npSrCh && Date.now() - window.__npSrCh.t < 600000) return window.__npSrCh.v;
      const d = await this._J(`${SR}/channels?format=json&pagination=false`);
      const v = (d.channels || []).filter(c => c.liveaudio && c.liveaudio.url).map(c => ({ kind: 'stream', sr: 1, srId: c.id, name: c.name, sub: c.tagline || c.channeltype || '', img: c.image || c.imagetemplate, url: c.liveaudio.url }));
      window.__npSrCh = { t: Date.now(), v }; return v;
    }
    _srRender() {
      const p = this._sr.querySelector('.pane'), tab = this._srTab;
      p.innerHTML = `<div class="ph"><h3>SR ${this.t('sr')}</h3><button class="ib" data-a="close">✕</button></div><div class="pt"><button class="chip ${tab === 'chan' ? 'on' : ''}" data-a="srtab" data-t="chan">${this.t('chan')}</button><button class="chip ${tab === 'prog' ? 'on' : ''}" data-a="srtab" data-t="prog">${this.t('prog')}</button>${tab === 'prog' ? `<input class="in" data-q="srprog" placeholder="${this.t('srch')}" value="${esc(this._srQ || '')}"><button class="chip" data-a="srprog">🔍</button>` : ''}</div><div class="pb"><div class="msg">${this.t('load')}</div></div>`;
      if (tab === 'chan') this._srChan(); else this._srProg();
    }
    a_srtab(el) { this._srTab = el.dataset.t; this._srRender(); }
    async _srChan() { try { this._items = await this._srChannels(); this._body(this._list(this._items)); } catch (e) { this._body(`<div class="msg">${this.t('fail')}</div>`); } }
    a_srprog() { this._srQ = (this._sr.querySelector('.pane .in') || {}).value || ''; this._srProg(); }
    async _srProg() {
      try {
        if (!window.__npSrPr || Date.now() - window.__npSrPr.t > 1800000) { const d = await this._J(`${SR}/programs/index?format=json&pagination=false&isarchived=false`); window.__npSrPr = { t: Date.now(), v: (d.programs || []).map(x => ({ kind: 'prog', pid: x.id, name: x.name, sub: x.description || '', img: x.programimage || x.socialimage })) }; }
        const q = (this._srQ || '').toLowerCase(), all = window.__npSrPr.v.filter(x => !q || (x.name + ' ' + x.sub).toLowerCase().includes(q)).slice(0, 80);
        this._items = all; this._body(all.length ? this._list(all) : `<div class="msg">${this.t('none')}</div>`);
      } catch (e) { this._body(`<div class="msg">${this.t('fail')}</div>`); }
    }
    async _srEpisodes(prog) {
      this._body(`<div class="msg">${this.t('load')}</div>`);
      try {
        const d = await this._J(`${SR}/episodes/index?programid=${prog.pid}&format=json&pagination=false&size=40`);
        const eps = (d.episodes || []).map(e => { const f = (e.listenpodfile || e.downloadpodfile || (e.broadcast && e.broadcast.broadcastfiles && e.broadcast.broadcastfiles[0]) || {}); return { kind: 'stream', ep: 1, name: e.title, sub: (e.publishdateutc || '').toString().replace(/\/Date\((\d+)\)\//, (m, t) => new Date(+t).toLocaleDateString()) + (e.description ? ' · ' + e.description : ''), img: e.imageurl || prog.img, url: f.url }; }).filter(e => e.url);
        this._items = eps; this._body(`<div class="sec">${esc(prog.name)}</div>` + (eps.length ? this._list(eps) : `<div class="msg">${this.t('none')}</div>`));
      } catch (e) { this._body(`<div class="msg">${this.t('fail')}</div>`); }
    }

    /* Spotify (via HA) */
    _spHead(title) {
      const sp = this._spotify(), s = this._st(sp), a = (s && s.attributes) || {}, dev = a.source_list || [];
      const p = this._sr.querySelector('.pane');
      p.innerHTML = `<div class="ph"><h3><span class="sp">●</span> ${esc(title || 'Spotify')}</h3><button class="ib" data-a="close">✕</button></div>
       <div class="pt"><input class="in" data-q="spsearch" placeholder="${this.t('srch')}"><button class="chip" data-a="spsearch">🔍</button>${dev.length ? `<select class="in" data-c="spdev"><option value="">${this.t('dev')}</option>${dev.map(d => `<option ${d === a.source ? 'selected' : ''}>${esc(d)}</option>`).join('')}</select>` : ''}</div>
       <div class="pb"><div class="msg">${this.t('load')}</div></div>`;
    }
    async _spRoot() { const sp = this._spotify(); if (!sp) { this._spHead(); return this._body(`<div class="msg">${this.t('spoff')}</div>`); } this._pane.stack = []; this._spHead(); await this._spLoad(null); }
    a_spdev(el) { const v = el.value; if (v) this._call('select_source', { entity_id: this._spotify(), source: v }); }
    async _spLoad(it) {
      const sp = this._spotify();
      try {
        const r = await this._hass.callWS(Object.assign({ type: 'media_player/browse_media', entity_id: sp }, it ? { media_content_id: it.id, media_content_type: it.type } : {}));
        this._items = this._haItems(r.children || []);
        const back = this._pane.stack.length ? `<div class="it" data-a="spback"><div class="th">←</div><div class="ix"><b>${this.t('back')}</b><small>${esc(r.title || '')}</small></div></div>` : '';
        this._body(back + (this._items.length ? this._list(this._items) : `<div class="msg">${this.t('none')}</div>`));
      } catch (e) { this._body(`<div class="msg">${this.t('fail')}: ${esc(String(e.message || e).slice(0, 120))}</div>`); }
    }
    _haItems(ch) { return ch.map(c => ({ kind: 'ha', name: c.title, sub: (c.media_class || '').replace('_', ' '), img: c.thumbnail, id: c.media_content_id, type: c.media_content_type, play: !!c.can_play, expand: !!c.can_expand })); }
    _spOpen(it) { this._pane.stack.push(it); this._spLoad(it); }
    a_spback() { this._pane.stack.pop(); const it = this._pane.stack[this._pane.stack.length - 1]; this._spLoad(it || null); }
    async a_spsearch() {
      const q = (this._sr.querySelector('.pane .in') || {}).value || ''; if (!q) return;
      this._body(`<div class="msg">${this.t('load')}</div>`);
      try {
        const r = await this._hass.callWS({ type: 'media_player/search_media', entity_id: this._spotify(), search_query: q });
        const list = Array.isArray(r) ? r : (r && (r.result || r.children)) || [];
        this._items = this._haItems(list); this._body(this._items.length ? this._list(this._items) : `<div class="msg">${this.t('none')}</div>`);
      } catch (e) { this._body(`<div class="msg">${this.t('nosearch')}<br><small>${esc(String(e.message || e).slice(0, 100))}</small></div>`); }
    }

    /* Spotify Connect (Web API via tillägget) */
    _spErr(e) {
      const m = String((e && e.message) || e || ''), r = e && e.reason;
      if (r === 'NO_ACTIVE_DEVICE' || (e && e.status === 404)) { this._toast(this.t('spnodev')); if (this._pane && this._pane.id !== 'spotify') this._open('spotify'); return; }
      if (e && (e.status === 403 || r === 'PREMIUM_REQUIRED')) { this._toast(r === 'PREMIUM_REQUIRED' ? m : this.t('sprestr')); return; }
      this._toast(m.slice(0, 150));
    }
    async _spc(o) {
      const sp = this._sp; if (!sp) return;
      const s = sp.state || {}, dev = (s.device && s.device.id) || this._spDev || '';
      try { await sp.cmd(Object.assign(dev ? { device_id: dev } : {}, o)); } catch (e) { this._spErr(e); }
      if (sp.refresh) sp.refresh(); this._upd(true);
    }
    async _playSpa(it) {
      const sp = this._sp; if (!sp) return;
      const out = this._out !== 'browser' && this._st(this._out) ? this._out : '';
      if (out) { // vald HA-spelare: aldrig Connect-lista här; prova flera vägar och visa verkligt fel
        const msg = e => String((e && (e.message || (e.body && e.body.message))) || e), errs = [], uri = it.uri || '';
        const done = () => { NPA.a.pause(); it.kind = 'ha'; it.id = uri; it.via = out; this._cur = it; this._src = 'spotify'; this._upd(true); this._poll && this._poll(); };
        try { await this._call('play_media', { entity_id: out, media_content_id: uri, media_content_type: 'music' }); return done(); } catch (e) { errs.push(msg(e)); }
        const t2 = uri.split(':')[1];
        if (t2) try { await this._call('play_media', { entity_id: out, media_content_id: uri, media_content_type: t2 }); return done(); } catch (e) { errs.push(msg(e)); }
        const hs = this._spotify();
        if (hs) try { // via HA:s Spotify-spelare: välj enheten som källa och spela
          await this._call('select_source', { entity_id: hs, source: this._name(out) });
          await new Promise(r => setTimeout(r, 800));
          await this._call('play_media', { entity_id: hs, media_content_id: uri, media_content_type: t2 || 'music' }); return done(); } catch (e) { errs.push(msg(e)); }
        this._toast((this._name(out) + ': ' + (errs[0] || '')).slice(0, 160)); return;
      }
      const s = sp.state || {}; let dev = (s.active && s.device && s.device.id) || this._spDev || '';
      if (!dev) { try { const l = await sp.devices(), ok = l.filter(d => !d.restricted), pick = ok.find(d => d.id === this._spDev) || ok.find(d => d.active) || ok[0];
        if (!pick) { this._toast(this.t('spnodev')); this._spaDevPick(); return; }
        dev = pick.id; this._spDev = dev; this._spDevName = pick.name; LS.set('np_spdev_' + this._key, dev); } catch (e) { return this._spErr(e); } }
      try {
        await sp.cmd({ cmd: 'play', uri: it.uri, context: it.ctx || '', device_id: dev });
        NPA.a.pause(); this._cur = it; this._src = 'spotify'; if (sp.refresh) sp.refresh(); this._upd(true);
      } catch (e) {
        const out = this._out !== 'browser' && this._st(this._out) ? this._out : '';
        if (out && (e.status === 403 || e.status === 404)) {
          try { await this._call('play_media', { entity_id: out, media_content_id: it.uri, media_content_type: String(it.uri || '').split(':')[1] || 'music' }); it.kind = 'ha'; it.id = it.uri; it.via = out; this._cur = it; this._toast(this.t('direct') + ' ' + this._name(out)); this._upd(true); return; } catch (e2) {}
        }
        this._spErr(e);
      }
    }
    async _spaDevPick() { const sel = this._sr.querySelector('select[data-c=spadev]'); if (sel) sel.focus(); }
    _spaHead(title) {
      const p = this._sr.querySelector('.pane');
      p.innerHTML = `<div class="ph"><h3><span class="sp">●</span> ${esc(title || 'Spotify')}</h3><button class="ib" data-a="close">✕</button></div>
       <div class="pt"><input class="in" data-q="spasearch" placeholder="${this.t('srch')}"><button class="chip" data-a="spasearch">🔍</button><select class="in" data-c="spadev"><option value="">${this.t('dev')}</option></select></div>
       <div class="pb"><div class="msg">${this.t('load')}</div></div>`;
      this._sp.devices().then(l => { const sel = this._sr.querySelector('select[data-c=spadev]'); if (!sel) return; const cur = this._spDev || (l.find(d => d.active) || {}).id;
        sel.innerHTML = `<option value="">${this.t('spdev')}</option>` + l.map(d => `<option value="${esc(d.id)}" ${d.id === cur ? 'selected' : ''}>${esc(d.name)}${d.restricted ? ' (' + this.t('restricted') + ')' : ''}${d.active ? ' ●' : ''}</option>`).join(''); }).catch(e => this._spErr(e));
    }
    a_spadev(el) { const id = el.value; this._spDev = id || ''; this._spDevName = el.selectedOptions[0] ? el.selectedOptions[0].textContent.replace(/ ●$/, '') : ''; LS.set('np_spdev_' + this._key, this._spDev);
      if (id) { const s = this._sp.state || {}; this._sp.cmd({ cmd: 'transfer', device_id: id, play: !!(s.active && s.playing) }).then(() => this._sp.refresh && this._sp.refresh()).catch(e => this._spErr(e)); } }
    async _spaRoot() { this._pane.stack = []; this._spaHead(); await this._spaLoad(null); }
    async _spaLoad(it) {
      try {
        const r = await this._sp.browse(it ? it.skind : '', it ? it.sid : '', '');
        this._items = r.items.map(x => this._spaItem(x));
        const back = this._pane.stack.length ? `<div class="it" data-a="spaback"><div class="th">←</div><div class="ix"><b>${this.t('back')}</b><small>${esc(r.title || '')}</small></div></div>` : '';
        this._body(back + (this._items.length ? this._list(this._items) : `<div class="msg">${this.t('none')}</div>`));
      } catch (e) { this._body(`<div class="msg">${this.t('fail')}: ${esc(String(e.message || e).slice(0, 120))}</div>`); }
    }
    _spaItem(x) { return { kind: 'sp', name: x.name, sub: x.sub, img: x.img, uri: x.uri, ctx: x.ctx, skind: x.kind || x.type, sid: x.id, play: !!x.play, expand: !!x.expand }; }
    _spaOpen(it) { this._pane.stack.push(it); this._spaLoad(it); }
    a_spaback() { this._pane.stack.pop(); const it = this._pane.stack[this._pane.stack.length - 1]; this._spaLoad(it || null); }
    async a_spasearch() {
      const q = (this._sr.querySelector('.pane .in') || {}).value || ''; if (!q.trim()) return; this._body(`<div class="msg">${this.t('load')}</div>`);
      try { const r = await this._sp.browse('search', '', q); this._items = r.items.map(x => this._spaItem(x)); this._body(this._items.length ? this._list(this._items) : `<div class="msg">${this.t('none')}</div>`); } catch (e) { this._body(`<div class="msg">${this.t('fail')}: ${esc(String(e.message || e).slice(0, 120))}</div>`); }
    }

    /* Global sök */
    async a_gsearch() {
      const q = (this._sr.querySelector('.pane .in') || {}).value || ''; if (!q.trim()) return;
      this._body(`<div class="msg">${this.t('load')}</div>`); const ql = q.toLowerCase(), parts = [];
      const sp = this._spotify(), jobs = [
        this._RB('stations/search?' + new URLSearchParams({ name: q, limit: 20, hidebroken: 'true', order: 'clickcount', reverse: 'true', ...(this._cfg.country && this._cfg.country !== 'ALL' ? { countrycode: this._cfg.country } : {}) })).then(d => parts.push([this.t('radio'), this._radioItems(d)])).catch(() => {}),
        this._srChannels().then(v => parts.push([this.t('sr'), v.filter(x => (x.name + ' ' + x.sub).toLowerCase().includes(ql))])).catch(() => {}),
        this._sp ? this._sp.browse('search', '', q).then(r => parts.push(['Spotify', r.items.map(x => this._spaItem(x))])).catch(() => {}) : sp ? this._hass.callWS({ type: 'media_player/search_media', entity_id: sp, search_query: q }).then(r => parts.push(['Spotify', this._haItems(Array.isArray(r) ? r : (r && (r.result || r.children)) || [])])).catch(() => {}) : null,
      ].filter(Boolean);
      await Promise.all(jobs);
      const order = [this.t('radio'), this.t('sr'), 'Spotify']; parts.sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0]));
      this._items = []; let h = '';
      for (const [t, l] of parts) { if (!l.length) continue; h += `<div class="sec">${t}</div>` + this._list(l, this._items.length); this._items = this._items.concat(l); }
      this._body(h || `<div class="msg">${this.t('none')}</div>`);
    }
  }
  customElements.define('navet-player-card', NavetPlayerCard);
  window.NavetPlayer = { version: VERSION, skins: Object.fromEntries(Object.entries(SKINS).map(([k, v]) => [k, v.n])) };
  window.customCards = window.customCards || [];
  window.customCards.push({ type: 'navet-player-card', name: 'Navet Player', description: 'Webradio, Sveriges Radio och Spotify (via HA) i en hi-fi-mottagare med skins', preview: false });
})();
