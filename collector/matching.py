"""Rozpoznávání obcí v textu a vyhodnocení filtrů.

Stejná pravidla implementuje web (web/app.js), aby filtr na webu a v e-mailu
vracel totéž:
  * klíčové slovo musí začínat na začátku slova (stejně jako GovRadar:
    "transevropsk" najde "transevropské"). Slovo psané malými písmeny se
    hledá bez ohledu na velikost písmen; obsahuje-li velké písmeno (zkratky
    VRT, ZÚR, D8), rozlišuje se velikost. Krátké zkratky (do 4 znaků) se
    hledají jen jako celé slovo – "VRT" nenajde "vrtaček", "D8" nenajde "D80".
  * obec: název s velkým počátečním písmenem; u jednoslovných názvů s
    kmenem >= 4 znaky se toleruje skloňování (Dřínov, Dřínově, Dřínovem).
"""
import json
import pathlib
import re
from functools import lru_cache

ROOT = pathlib.Path(__file__).resolve().parent.parent
VOWELS = "aeiouyáéíóúůýě"
WORD = re.compile(r"\w+", re.UNICODE)
# koncovky pro krátké kmeny: běžné pády, ale ne libovolné dokončení slova (Ostr-ava)
SHORT_SUFFIX = r"(?:\w{0,2}|ích|ách|ech|ími|ami|ově|ovi|ové)"


@lru_cache(maxsize=1)
def obce():
    return json.loads((ROOT / "config" / "obce.json").read_text("utf-8"))


def _stem(word: str) -> str:
    w = word
    if w[-1].lower() in VOWELS:
        w = w[:-1]
    if w.endswith("ec") and len(w) > 4:   # Kostelec -> Kostelc(e), Sedlec -> Sedlc(i)
        w = w[:-2] + "c"
    return w


@lru_cache(maxsize=1)
def _index():
    """stem prvního slova -> [(regex, [kódy])]"""
    by_name = {}
    for o in obce():
        by_name.setdefault(o["nazev"], []).append(o["kod"])
    idx = {}
    for name, kody in by_name.items():
        words = name.split(" ")
        first = words[0]
        if "-" in first or len(_stem(first)) < 4:
            pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
            stems = {first.split("-")[0]}
        else:
            stems = set()
            st = _stem(first)
            # koncovka: u krátkého kmene max. 2 znaky (Ostrá ≠ Ostrava)
            alt = {re.escape(first), re.escape(st) + (r"\w{0,3}" if len(st) >= 5 else SHORT_SUFFIX)}
            if first.endswith("ves"):           # Nelahozeves -> Nelahozevsi
                alt.add(re.escape(first[:-3]) + r"vs\w{0,2}")
                stems.add(first[:-3] + "vs")
            if first.endswith("ec") and len(first) > 5:
                alt.add(re.escape(first[:-2]) + r"c\w{0,3}")
            rest = "".join(r"\s+" + re.escape(w) for w in words[1:])
            pattern = r"(?<!\w)(?:" + "|".join(sorted(alt)) + r")" + rest + r"(?!\w)"
            stems |= {st, first}
        rx = re.compile(pattern)
        for s in stems:
            idx.setdefault(s, []).append((rx, kody, name))
    # katastrální území („Záluží u Litvínova“ -> obec Litvínov); delší název vyhraje nad „Záluží“
    for kat, kod in katastry():
        rx = re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in kat.split(" ")) + r"(?!\w)")
        idx.setdefault(kat.split(" ")[0], []).append((rx, [kod], kat))
    return idx


@lru_cache(maxsize=1)
def katastry():
    p = ROOT / "config" / "katastry.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else []


def territory(spec) -> set | None:
    """Kódy obcí v území působnosti zdroje. spec: {"orp": [..]} | {"kraj": ".."} | {"okresy": [..]}"""
    if not spec:
        return None
    return _territory(json.dumps(spec, sort_keys=True, ensure_ascii=False))


@lru_cache(maxsize=256)
def _territory(spec_json):
    spec = json.loads(spec_json)
    out = set()
    for o in obce():
        if (o["orp"] in spec.get("orp", ()) or o["kraj"] == spec.get("kraj")
                or o["okres"] in spec.get("okresy", ())):
            out.add(o["kod"])
    return out


# výslovné určení místa před názvem obce: „k. ú. Úžice“, „obec Dřínov“, „v obci …“
PLACE_CUE = re.compile(r"(k\.\s?ú\.|kat\.\s?ú\.|katastráln\w*\s+územ\w*|obec|obci|obce|městys\w*)\s*$",
                       re.IGNORECASE)


def find_obce(text: str, prefer_okresy=(), allowed=None) -> list[int]:
    """Kódy obcí zmíněných v textu.

    prefer_okresy: okresy, kde zdroj působí (rozlišení obcí stejného jména).
    allowed: kódy obcí v území působnosti zdroje; obec mimo něj se započítá jen
             s výslovným určením místa („k. ú. …“, „obec …“).
    """
    if not text:
        return []
    idx = _index()
    candidates = []
    seen_tokens = set()
    for m in WORD.finditer(text):
        tok = m.group(0)
        if not tok[:1].isupper() or tok in seen_tokens:
            continue
        seen_tokens.add(tok)
        for cut in range(0, 4):
            if cut and len(tok) - cut < 4:
                break
            key = tok[:len(tok) - cut] if cut else tok
            if key in idx:
                candidates.extend(idx[key])
    # 1) všechny výskyty kandidátů i s pozicí
    hits = []   # (start, end, kódy, název)
    checked = set()
    for rx, kody, name in candidates:
        if rx.pattern in checked:
            continue
        checked.add(rx.pattern)
        multi = " " in name
        for m in rx.finditer(text):
            if not multi and (_common_word_use(text, m.start(), m.end()) or _adjective(m.group(0), name)):
                continue
            if multi and PSC_BEFORE.search(text[max(0, m.start() - 9):m.start()]):
                continue             # „278 01 Kralupy nad Vltavou“ – adresa
            hits.append((m.start(), m.end(), kody, name))
    # 2) při překryvu vyhrává delší název obce („Hostín u Vojkovic“ > „Vojkovice“,
    #    „Vojkovice“ > „Vojkov“, „Újezdec“ > „Újezd“)
    hits = [h for h in hits if not any(g is not h and g[0] <= h[0] and h[1] <= g[1] and len(g[3]) > len(h[3])
                                       for g in hits)]
    groups = [kody for _, _, kody, _ in hits]
    cued = {k for s, _, kody, _ in hits if PLACE_CUE.search(text[max(0, s - 30):s]) for k in kody}
    # 3) obce stejného jména: vybrat podle okresu
    found = _disambiguate(groups, text, set(prefer_okresy))
    # 4) území působnosti zdroje
    if allowed is not None:
        names = {o["kod"]: o["nazev"] for o in obce()}
        inside = {names[k] for k in found if k in allowed}
        # mimo území jen s výslovným určením místa – a ne, pokud stejnojmenná obec je uvnitř území
        found = {k for k in found if k in allowed
                 or (k in cued and names[k] not in inside and _close_to(k, allowed, 20))}
    return sorted(found)


ADJ_END = re.compile(r"(sk|ck|k|n|ov)[áéýíéhm]\w*$")


def _adjective(word, name):
    """Přídavné jméno odvozené od názvu („Lidická ulice“, „kralupská“) není obec."""
    return len(word) > len(name) and ADJ_END.search(word[len(_stem(name.split(" ")[0])):]) is not None


SENTENCE_END = re.compile(r"[.!?:;•\n\r]\s*$")
ABBREV_BEFORE = re.compile(r"(?<!\w)\w{1,3}\.\s*$")   # „k. ú.“, „č.“, „ul.“, „kat.“ – zkratka, ne konec věty
PSC_BEFORE = re.compile(r"\d{3}\s?\d{2}\s+$")
PAGE_NO = re.compile(r"\s*\d+\s*(/|z|ze)\s*\d+")


def _common_word_use(text, start, end):
    """Jednoslovný název obce použitý jako běžné slovo: na začátku věty
    („Čistá dešťová kanalizace…“) nebo jako zápatí („Stránka 1/5“)."""
    if PAGE_NO.match(text, end):
        return True
    if PSC_BEFORE.search(text[max(0, start - 9):start]):
        return True                  # poštovní adresa („411 08 Štětí“) – sídlo účastníka, ne místo záměru
    if start and text[start - 1] == "-" and start > 1 and text[start - 2].isalnum():
        return True                  # část složeného názvu („Přerov VI-Újezdec“)
    if start == 0:
        return False                 # začátek názvu záznamu („Úžice – …“)
    before = text[max(0, start - 3):start]
    if not SENTENCE_END.search(before):
        return False
    return not ABBREV_BEFORE.search(text[max(0, start - 12):start])


@lru_cache(maxsize=1)
def _okres_of():
    return {o["kod"]: o["okres"] for o in obce()}


@lru_cache(maxsize=1)
def _pos_of():
    return {o["kod"]: (o["lat"], o["lon"]) for o in obce() if o.get("lat")}


def _km(a, b):
    import math
    dy = (a[0] - b[0]) * 111.2
    dx = (a[1] - b[1]) * 111.2 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(dx, dy)


@lru_cache(maxsize=1)
def _big_cities():
    return {o["kod"] for o in obce() if o["nazev"] == "Praha"}


def _close_to(kod, area, km):
    """Leží obec do `km` od některé obce z `area`? (obec mimo území zdroje jen těsně za hranicí)"""
    pos = _pos_of()
    p = pos.get(kod)
    return bool(p) and any(pos.get(a) and _km(p, pos[a]) <= km for a in area)


def near(kody, center_kod, km):
    """Je některá z obcí (kromě Prahy) do `km` od obce `center_kod`?"""
    pos = _pos_of()
    c = pos.get(center_kod)
    big = _big_cities()
    return bool(c) and any(k not in big and pos.get(k) and _km(pos[k], c) <= km for k in kody)


def _nearest(group, sure_pts, pos, limit_km=25):
    """Obec stejného jména nejblíž ostatním (jednoznačným) obcím v textu."""
    if not sure_pts:
        return []
    scored = [(min(_km(pos[k], p) for p in sure_pts), k) for k in group if pos.get(k)]
    if not scored:
        return []
    d, k = min(scored)
    return [k] if d <= limit_km else []


def _okres_mentioned(okres, text):
    stem = okres.split("-")[0].split(" ")[0]
    stem = stem[:-1] if len(stem) > 5 and stem[-1] in VOWELS else stem
    return re.search(r"(?<!\w)" + re.escape(stem), text) is not None


def _disambiguate(groups, text, prefer_okresy):
    okres = _okres_of()
    found = set()
    uniq = {tuple(g) for g in groups}
    sure_okresy = {okres[g[0]] for g in uniq if len(g) == 1}   # okresy jednoznačných obcí
    ambiguous = [g for g in uniq if len(g) > 1]
    pos = _pos_of()
    # Praha jako vodítko polohy nepomáhá – objevuje se skoro v každé adrese
    sure_pts = [pos[g[0]] for g in uniq if len(g) == 1 and pos.get(g[0]) and g[0] not in _big_cities()]
    for g in ambiguous:
        others = {okres[k] for h in ambiguous if h != g for k in h}   # okres společný s jinou nejednoznačnou obcí
        pick = ([k for k in g if okres[k] in prefer_okresy]
                or [k for k in g if okres[k] in sure_okresy]
                or _nearest(g, sure_pts, pos)
                or [k for k in g if okres[k] in others]
                or [k for k in g if _okres_mentioned(okres[k], text)])
        if len(pick) > 1:          # stále víc kandidátů -> jen ten nejbližší ostatním obcím, jinak nic
            pick = _nearest(pick, sure_pts, pos, limit_km=10_000)
        # nelze rozhodnout -> nepočítat (v ČR je např. víc obcí Újezdec; přiřazení naslepo by klamalo)
        found.update(pick)
    found.update(g[0] for g in uniq if len(g) == 1)
    return found


@lru_cache(maxsize=4096)
def _kw_rx(kw: str):
    kw = kw.strip()
    case_sensitive = kw != kw.lower()
    whole = case_sensitive and len(kw) <= 4
    pattern = r"(?<!\w)" + re.escape(kw) + (r"(?!\w)" if whole else "")
    return re.compile(pattern, 0 if case_sensitive else re.IGNORECASE)


def find_keywords(text: str, keywords) -> list[str]:
    return [k for k in keywords if k.strip() and _kw_rx(k).search(text or "")]


def matches(filter_: dict, rec_index: dict, text: str) -> bool:
    """Vyhodnotí filtr nad záznamem.

    filter_ = {"sources": [..] | None, "obce": [kód..], "keywords": [..],
               "topics": [{"keywords": [..], "sources": [..],
                           "okresy": [..] | "near": {"kod": .., "km": ..},
                           "title_only": true (volitelné)}],
               "mode": "or" | "and"}

    keywords platí ve všech zdrojích, topics jen ve svých zdrojích
    (např. ZÚR jen na deskách krajů). Obojí se počítá jako „klíčové slovo“.
    """
    srcs = filter_.get("sources")
    if srcs and rec_index["source"] not in srcs:
        return False
    obce_f = set(filter_.get("obce") or [])
    kws = list(filter_.get("keywords") or [])
    topics = filter_.get("topics") or []
    if not obce_f and not kws and not topics:
        return True
    rec_obce = rec_index.get("obce") or []
    title_kws = []
    rec_okresy = {_okres_of().get(k) for k in rec_obce}
    for t in topics:
        if rec_index["source"] not in (t.get("sources") or []):
            continue
        if t.get("okresy") and not rec_okresy & set(t["okresy"]):
            continue          # téma vázané na území: záznam musí zmiňovat obec z těchto okresů
        if t.get("near") and not near(rec_obce, t["near"]["kod"], t["near"]["km"]):
            continue          # téma vázané na okolí: záznam musí zmiňovat obec v daném okruhu
        if t.get("title_only"):   # jen v názvu (v textu bývá jen formální citace, např. ZÚR)
            title_kws += t.get("keywords") or []
        else:
            kws += t.get("keywords") or []
    hit_obec = bool(obce_f & set(rec_index.get("obce") or []))
    hay = rec_index["title"] + "\n" + rec_index.get("category", "") + "\n" + (text or "")
    hit_kw = bool(find_keywords(hay, kws)) if kws else False
    if not hit_kw and title_kws:
        hit_kw = bool(find_keywords(rec_index["title"], title_kws))
    has_kw_side = bool(filter_.get("keywords") or topics)
    if filter_.get("mode") == "and" and obce_f and has_kw_side:
        return hit_obec and hit_kw
    return hit_obec or hit_kw
