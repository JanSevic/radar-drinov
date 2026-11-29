"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const PAGE = 150;
  const MONTHS = ["Leden", "Únor", "Březen", "Duben", "Květen", "Červen", "Červenec", "Srpen", "Září", "Říjen", "Listopad", "Prosinec"];
  const SHORT = {
    desu: "DESÚ", cenia_eia: "CENIA – EIA", cenia_sea: "CENIA – SEA", kraj_stc: "Středočeský kraj", kraj_ust: "Ústecký kraj",
    sz_zakazky: "Správa železnic", kralupy: "MěÚ Kralupy", uzsvm: "ÚZSVM", dotace_sfzp: "SFŽP", dotace_opzp: "OPŽP",
    dotace_npzp: "NPŽP", dotace_irop: "IROP", dotace_mmr: "MMR", dotace_nsa: "Sportovní agentura", dotace_hzs: "MV – hasiči",
    dotace_mas: "MAS Kralupsko",
  };
  const ICON = {
    sure: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linejoin="miter" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>',
    warn: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="miter" aria-hidden="true"><path d="M12 3l10 18H2z"/><path d="M12 10v5"/><path d="M12 18v.5"/></svg>',
    off: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><path d="M6 12h12"/></svg>',
    no: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  };
  const STATUS = {
    souvisi: ["b-sure", ICON.sure, "Souvisí"],
    nejiste: ["b-warn", ICON.warn, "Ověřit"],
    "": ["b-off", ICON.off, "Neověřeno"],
    nesouvisi: ["b-off", ICON.no, "Zamítnuto"],
  };
  const STAV_OPTIONS = {
    drinov: [["", "Všechny stavy"], ["souvisi", "Souvisí"], ["nejiste", "Ověřit"], ["", "Neověřeno", "none"]],
    zamitnute: [["", "Zamítnuté"]],
  };

  const state = { tab: "drinov", q: "", obec: "", src: "", stav: "", period: 0, desc: true, shown: PAGE };
  let items = [], sources = {};

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  const cz = (iso) => (iso ? `${+iso.slice(8, 10)}. ${+iso.slice(5, 7)}. ${iso.slice(0, 4)}` : "");
  const verdict = (it) => (it.verdict && it.verdict.v) || "";
  const rejected = (it) => verdict(it) === "nesouvisi";
  const plural = (n, a, b, c) => `${n} ${n === 1 ? a : n >= 2 && n <= 4 ? b : c}`;
  const srcName = (id) => {
    if (SHORT[id]) return SHORT[id];
    const name = (sources[id] || {}).name || id;
    return id.startsWith("deska_") ? "Obec " + name.split(" – ")[0] : name;
  };

  function passes(it) {
    if (state.tab === "zamitnute" ? !rejected(it) : rejected(it)) return false;
    if (state.src && it.source !== state.src) return false;
    if (state.stav === "none" ? verdict(it) !== "" : state.stav && verdict(it) !== state.stav) return false;
    if (state.period) {
      const from = new Date(Date.now() - state.period * 864e5).toISOString().slice(0, 10);
      if (!it.published || it.published < from) return false;
    }
    if (state.q && !norm(state.q).split(/\s+/).filter(Boolean).every((w) => norm(it.title).includes(w))) return false;
    if (state.obec && !norm((it.obce || []).join(" ") + " " + (it.uzemi || "")).includes(norm(state.obec))) return false;
    return true;
  }

  function deadline(it) {
    const d = it.verdict && it.verdict.uzaverka;
    if (!d) return "";
    const today = new Date().toISOString().slice(0, 10);
    return d < today
      ? `<span class="badge b-closed" title="Příjem žádostí skončil ${esc(cz(d))}">Uzavřeno</span>`
      : `<div class="deadline">uzávěrka ${esc(cz(d))}</div>`;
  }

  function row(it) {
    const [cls, icon, label] = STATUS[verdict(it)] || STATUS[""];
    const why = it.verdict && it.verdict.duvod ? `<div class="why">${esc(it.verdict.duvod)}</div>` : "";
    const where = it.uzemi ? `<span class="uzemi">${esc(it.uzemi)}</span>` : esc((it.obce || []).join(", "));
    return `<tr class="row">
      <td class="c-date">${esc(cz(it.published))}</td>
      <td class="c-src">${esc(srcName(it.source))}</td>
      <td class="c-title"><a class="title" href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>${why}</td>
      <td class="c-obce">${where}</td>
      <td class="c-stav"><span class="badge ${cls}">${icon}${label}</span>${deadline(it)}</td>
    </tr>`;
  }

  function render() {
    const list = items.filter(passes).sort((a, b) => {
      const x = (a.published || ""), y = (b.published || "");
      return state.desc ? y.localeCompare(x) : x.localeCompare(y);
    });
    const shown = list.slice(0, state.shown);
    let html = "", month = null;
    for (const it of shown) {
      const m = (it.published || "").slice(0, 7);
      if (m !== month) {
        month = m;
        const n = list.filter((x) => (x.published || "").slice(0, 7) === m).length;
        const label = m ? `${MONTHS[+m.slice(5) - 1]} ${m.slice(0, 4)}` : "Bez data";
        html += `<tr class="month"><th colspan="5">${label} <span>· ${plural(n, "záznam", "záznamy", "záznamů")}</span></th></tr>`;
      }
      html += row(it);
    }
    $("rows").innerHTML = html;
    $("empty").hidden = list.length > 0;
    $("more").hidden = list.length <= state.shown;
    $("arrow").textContent = state.desc ? "↓" : "↑";
    $("sort").setAttribute("aria-label", state.desc ? "Řazeno od nejnovějších, přepnout" : "Řazeno od nejstarších, přepnout");

    $("n-drinov").textContent = items.filter((i) => !rejected(i)).length;
    $("n-zamitnute").textContent = items.filter(rejected).length;
    document.querySelectorAll(".tabs [role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === state.tab)));
    $("results").setAttribute("aria-labelledby", "tab-" + state.tab);
    $("intro").textContent = state.tab === "zamitnute"
      ? "Záznamy, které prošly hrubým sítem, ale jazykový model je vyhodnotil jako nesouvisející – u každého je důvod."
      : "";
  }

  function fillSelects() {
    const inTab = items.filter((it) => (state.tab === "zamitnute" ? rejected(it) : !rejected(it)));
    const ids = [...new Set(inTab.map((i) => i.source))].sort((a, b) => srcName(a).localeCompare(srcName(b), "cs"));
    if (!ids.includes(state.src)) state.src = "";
    $("f-src").innerHTML = `<option value="">Všechny zdroje</option>` +
      ids.map((id) => `<option value="${esc(id)}"${id === state.src ? " selected" : ""}>${esc(srcName(id))}</option>`).join("");
    const opts = STAV_OPTIONS[state.tab];
    if (!opts.some((o) => (o[2] || o[0]) === state.stav)) state.stav = "";
    $("f-stav").innerHTML = opts.map((o) => `<option value="${o[2] || o[0]}"${(o[2] || o[0]) === state.stav ? " selected" : ""}>${o[1]}</option>`).join("");
    $("f-stav").disabled = opts.length < 2;
  }

  function renderStatus(meta) {
    $("lastrun").textContent = meta.last_run
      ? "Poslední sběr " + new Date(meta.last_run).toLocaleString("cs-CZ", { day: "numeric", month: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" })
      : "";
    const label = { ok: "v provozu", blokovano: "blokuje automatický přístup", pripravuje: "připravuje se" };
    $("status").innerHTML = "<tr><th>Zdroj</th><th>Stav</th></tr>" + (meta.sources || []).map((s) => {
      const bad = s.status !== "ok" || s.last_error;
      const txt = s.last_error ? "chyba při posledním sběru" : label[s.status] || s.status;
      return `<tr><td><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a></td><td class="${bad ? "bad" : "ok"}">${esc(txt)}</td></tr>`;
    }).join("");
  }

  function setTab(tab) {
    state.tab = tab; state.shown = PAGE;
    if (location.hash !== "#" + tab) history.replaceState(null, "", tab === "drinov" ? location.pathname : "#" + tab);
    fillSelects(); render();
  }

  const bind = (id, ev, key, fn = (v) => v) => $(id).addEventListener(ev, (e) => { state[key] = fn(e.target.value); state.shown = PAGE; render(); });
  bind("f-q", "input", "q");
  bind("f-obec", "input", "obec");
  bind("f-src", "change", "src");
  bind("f-stav", "change", "stav");
  bind("f-period", "change", "period", Number);
  $("sort").addEventListener("click", () => { state.desc = !state.desc; render(); });
  $("more").addEventListener("click", () => { state.shown += PAGE; render(); });
  document.querySelectorAll(".tabs [role=tab]").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
  window.addEventListener("hashchange", () => setTab(location.hash === "#zamitnute" ? "zamitnute" : "drinov"));

  Promise.all([
    fetch("data/drinov.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : [])),
    fetch("data/meta.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : {})),
  ]).then(([data, meta]) => {
    items = data;
    (meta.sources || []).forEach((s) => { sources[s.id] = s; });
    renderStatus(meta);
    setTab(location.hash === "#zamitnute" ? "zamitnute" : "drinov");
  }).catch((e) => { $("lastrun").textContent = "Data se nepodařilo načíst."; console.error(e); });
})();
