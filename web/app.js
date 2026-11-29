"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const PAGE = 50;
  const SIEVE = {
    obce_drinova: "zmínka Dřínova nebo sousední obce",
    text_obce_drinova: "zmínka Dřínova nebo sousední obce v textu",
    orp_kralupy: "úřední deska ORP Kralupy",
    deska_okolni_obce: "úřední deska obce v okolí",
    dotace: "dotační výzva",
    koncepce_sea: "koncepce (SEA)",
    obec_do_15km: "obec do 15 km",
    text_okoli_15km: "obec do 15 km v textu",
    zamer_do_40km: "záměr do 40 km",
    zeleznice_do_25km: "železnice do 25 km",
    zeleznice_rs4_trate: "VRT RS 4 / tratě v okolí",
    tema_do_40km: "velká stavba do 40 km",
    zur_stredocesky: "ZÚR Středočeského kraje",
    uzsvm_do_15km: "majetek státu do 15 km",
  };
  const state = { tab: "drinov", q: "", from: "", to: "", off: new Set(), shown: PAGE };
  let items = [], sources = [];

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const cz = (iso) => { if (!iso) return ""; const [y, m, d] = iso.slice(0, 10).split("-"); return `${+d}. ${+m}. ${y}`; };
  const norm = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  const srcName = (id) => (sources.find((s) => s.id === id) || {}).name || id;
  const plural = (n, one, few, many) => `${n} ${n === 1 ? one : n >= 2 && n <= 4 ? few : many}`;
  const rejected = (it) => it.verdict && it.verdict.v === "nesouvisi";

  function inTab(it) { return state.tab === "zamitnute" ? rejected(it) : !rejected(it); }
  function passes(it) {
    if (state.off.has(it.source)) return false;
    const d = it.published || "";
    if (state.from && d && d < state.from) return false;
    if (state.to && d && d > state.to) return false;
    if (state.q) {
      const words = norm(state.q).split(/\s+/).filter(Boolean);
      const t = norm(it.title);
      if (!words.every((w) => t.includes(w))) return false;
    }
    return true;
  }

  function badge(it) {
    const v = it.verdict && it.verdict.v;
    if (v === "nejiste") return `<span class="tag warn" title="${esc(it.verdict.duvod)}">nejisté – ověřit ručně</span>`;
    if (!v) return `<span class="tag muted" title="Jazykový model záznam zatím neposoudil">neověřeno</span>`;
    return "";
  }

  function card(it) {
    const meta = [cz(it.published), it.category, it.ref].filter(Boolean).map((x) => `<span>${esc(x)}</span>`).join("");
    const docs = (it.docs || []).map((d) => `<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.name || "příloha")}</a>`).join("");
    const reason = it.verdict && it.verdict.duvod && (state.tab === "zamitnute" || it.verdict.v === "nejiste")
      ? `<p class="reason"><b>${state.tab === "zamitnute" ? "Proč zamítnuto" : "Proč nejisté"}:</b> ${esc(it.verdict.duvod)}</p>` : "";
    const tags = [badge(it)]
      .concat((it.obce || []).map((o) => `<span class="tag">${esc(o)}</span>`))
      .concat(it.sieve ? [`<span class="tag sieve" title="Pravidlo hrubého síta, které záznam propustilo">${esc(SIEVE[it.sieve] || it.sieve)}</span>`] : [])
      .filter(Boolean).join("");
    return `<li class="item${it.verdict && it.verdict.v === "nejiste" ? " unsure" : ""}">
      <div class="meta"><span class="src-name">${esc(srcName(it.source))}</span>${meta}</div>
      <h3><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></h3>
      ${reason}
      ${docs ? `<div class="docs">${docs}</div>` : ""}
      <div class="tags">${tags}</div>
    </li>`;
  }

  function render() {
    const tabItems = items.filter(inTab);
    const list = tabItems.filter(passes);
    $("n-drinov").textContent = items.filter((i) => !rejected(i)).length;
    $("n-zamitnute").textContent = items.filter(rejected).length;
    document.querySelectorAll(".tabs [role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === state.tab)));
    $("results").setAttribute("aria-labelledby", "tab-" + state.tab);
    const unsure = list.filter((i) => i.verdict && i.verdict.v === "nejiste").length;
    const unchecked = list.filter((i) => !i.verdict).length;
    $("intro").innerHTML = state.tab === "zamitnute"
      ? `<strong>${plural(list.length, "záznam", "záznamy", "záznamů")}</strong>: hrubé síto je propustilo, ale jazykový model je vyhodnotil jako nesouvisející. U každého je uveden důvod.`
      : `<strong>${plural(list.length, "záznam", "záznamy", "záznamů")}</strong>`
        + (unsure ? ` · <span class="tag warn">${plural(unsure, "nejistý", "nejisté", "nejistých")}</span>` : "")
        + (unchecked ? ` · <span class="tag muted">${plural(unchecked, "neověřený", "neověřené", "neověřených")}</span>` : "");
    $("list").innerHTML = list.slice(0, state.shown).map(card).join("");
    $("more").hidden = list.length <= state.shown;
    $("empty").hidden = list.length > 0;
    renderSources(tabItems);
  }

  function renderSources(tabItems) {
    const counts = {};
    tabItems.forEach((i) => { counts[i.source] = (counts[i.source] || 0) + 1; });
    const ids = sources.map((s) => s.id).filter((id) => counts[id]);
    Object.keys(counts).forEach((id) => { if (!ids.includes(id)) ids.push(id); });
    $("sources").innerHTML = ids.map((id) => `<label class="src"><input type="checkbox" data-src="${esc(id)}" ${state.off.has(id) ? "" : "checked"}>
      <span>${esc(srcName(id))} <small>${counts[id]}</small></span></label>`).join("") || `<p class="hint">Zatím žádné záznamy.</p>`;
  }

  function renderStatus(meta) {
    $("lastrun").textContent = meta.last_run ? "Poslední sběr: " + new Date(meta.last_run).toLocaleString("cs-CZ", { dateStyle: "medium", timeStyle: "short" }) : "";
    const label = { ok: "v provozu", blokovano: "blokuje automatický přístup", pripravuje: "připravuje se" };
    $("status").innerHTML = "<tr><th>Zdroj</th><th>Stav</th></tr>" + sources.map((s) => {
      const bad = s.status !== "ok" || s.last_error;
      const txt = s.last_error ? "chyba: " + s.last_error : label[s.status] || s.status;
      return `<tr><td><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a></td><td class="${bad ? "bad" : "ok"}">${esc(txt)}</td></tr>`;
    }).join("");
  }

  function setTab(tab) {
    state.tab = tab; state.shown = PAGE;
    if (location.hash !== "#" + tab) history.replaceState(null, "", tab === "drinov" ? location.pathname : "#" + tab);
    render();
  }

  // ovládání
  document.querySelectorAll(".tabs [role=tab]").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
  $("q").addEventListener("input", (e) => { state.q = e.target.value.trim(); state.shown = PAGE; render(); });
  $("from").addEventListener("change", (e) => { state.from = e.target.value; state.shown = PAGE; render(); });
  $("to").addEventListener("change", (e) => { state.to = e.target.value; state.shown = PAGE; render(); });
  $("quick-range").addEventListener("click", (e) => {
    const days = e.target.dataset && e.target.dataset.days;
    if (days === undefined) return;
    if (+days) { const d = new Date(Date.now() - days * 864e5); state.from = d.toISOString().slice(0, 10); } else state.from = "";
    state.to = ""; $("from").value = state.from; $("to").value = ""; state.shown = PAGE; render();
  });
  $("sources").addEventListener("change", (e) => {
    const id = e.target.dataset.src; if (!id) return;
    e.target.checked ? state.off.delete(id) : state.off.add(id); state.shown = PAGE; render();
  });
  $("src-all").addEventListener("click", () => { state.off.clear(); render(); });
  $("src-none").addEventListener("click", () => { items.forEach((i) => state.off.add(i.source)); render(); });
  $("more").addEventListener("click", () => { state.shown += PAGE; render(); });
  $("filters-toggle").addEventListener("click", () => {
    const on = document.body.classList.toggle("show-filters");
    $("filters-toggle").setAttribute("aria-expanded", String(on));
  });
  window.addEventListener("hashchange", () => setTab(location.hash === "#zamitnute" ? "zamitnute" : "drinov"));

  Promise.all([
    fetch("data/drinov.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : [])),
    fetch("data/meta.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : {})),
  ]).then(([data, meta]) => {
    items = data; sources = meta.sources || [];
    renderStatus(meta);
    state.tab = location.hash === "#zamitnute" ? "zamitnute" : "drinov";
    render();
  }).catch((e) => { $("lastrun").textContent = "Data se nepodařilo načíst."; console.error(e); });
})();
