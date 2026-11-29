"""Hrubé síto pro Dřínov.

Má zachytit VŠE, co by mohlo s Dřínovem souviset (i za cenu nesouvisejících
záznamů) – přesné posouzení dělá až kontrola přes LLM (collector/llm.py).
Proto se neopírá jen o přesné rozpoznávání obcí (matching.find_obce, které je
záměrně přísné), ale hledá i volně v textu (přídavná jména, zkratky).

sieve(rec_index, text) -> název pravidla, které záznam pustilo, nebo None.
"""
import collections
import json
import pathlib
import re
from functools import lru_cache

from .matching import _km, _pos_of, _stem, find_keywords, near, obce

ROOT = pathlib.Path(__file__).resolve().parent.parent
DRINOV = 534773

# témata velkých staveb (desky krajů, zakázky SŽ) – hledá se s obcí do 40 km
TOPICS = ["D8", "D0", "VRT", "RS 4", "ZÚR", "přeložka", "vedení", "VVN", "ZVN", "pískovn", "těžb", "ložisk",
          "skládk", "spalovn", "bioplyn", "fotovolta", "větrn", "logistick", "průmyslov", "dálnic", "železnic"]
# čísla tratí v okolí (sledoval je i GovRadar)
TRACKS = re.compile(r"(?<!\d)(072|090|092|095|096)(?!\d)")

# 9 obcí Dřínova v libovolném tvaru – bez ohledu na jednoznačnost názvu; jiné katastry stejného jména vyloučeny
CORE_RX = re.compile(
    r"(?<!\w)(?:"
    r"Dřínov(?!sk)\w*(?!\w)(?!\s+u\s+(?:Krom|Zlon|Komo))"
    r"|Úžic\w*(?!\w)(?!\s+u\s+Kutn)"
    r"|Vojkovic\w*|Zlosy\w+|Újezdc\w*|Újezdec"
    r"|Hostín\w*\s+u\s+Vojkovic"
    r"|Kralup\w*(?!\w)(?!\s+u\s+Chomutova)|kralupsk\w*"
    r"|Kozomín\w*|kozomínsk\w*|Odolen\w*\s+Vod\w*|odolenovodsk\w*)")

SHORTEN = str.maketrans("áéíóúůý", "aeiouoy")
ADJ_FIRST = re.compile(r"(ské|ská|ský|cké|cká|cký|ní|ná|ný|ová|ové|ý|á|é)$")


@lru_cache(maxsize=1)
def _preset():
    return json.loads((ROOT / "config" / "presets.json").read_text("utf-8"))[0]["filter"]


@lru_cache(maxsize=1)
def _local():
    """Obce do 15 km od Dřínova a volné vzory pro jejich jednoznačné názvy."""
    pos = _pos_of()
    c = pos[DRINOV]
    local = [o for o in obce() if pos.get(o["kod"]) and _km(pos[o["kod"]], c) <= 15]
    first_count = collections.Counter(o["nazev"].split(" ")[0].split("-")[0] for o in obce())
    pats = set()
    for o in local:
        first = o["nazev"].split(" ")[0].split("-")[0]
        if first_count[first] != 1 or ADJ_FIRST.search(first):
            continue                       # víc obcí stejného jména / obecné slovo -> řeší rozpoznávání obcí
        st = _stem(first)
        if first.endswith("ves"):
            st = first[:-3] + "ve"         # Nelahozeves -> nelahozeveský
        if len(st) < 5:
            continue
        if st[-1] in "kh" and len(st) >= 6:
            st = st[:-1]                   # Mělník -> Mělní(ku), mělni(cký)
        loose = "".join("[" + ch + ch.translate(SHORTEN) + "]" if ch in "áéíóúůý" else re.escape(ch) for ch in st[1:])
        pats.add(re.escape(st) + r"(?!(?:s?k|ck)[áéíýě])(?!\w*[sc]k[áéíýěo])\w*(?!\w)")   # Kralupy, Kralupech; ne ulice
        pats.add(st[0].lower() + loose + r"\w{0,3}(?:sk|ck)\w*(?!\w)")                    # kralupský, mělnický
    rx = re.compile(r"(?<!\w)(?:" + "|".join(sorted(pats, key=len, reverse=True)) + r")(?!\w)(?!\s+u\s+Chomutova)")
    return {o["kod"] for o in local}, rx


def sieve(r, text):
    obce_rec = set(r.get("obce") or [])
    src = r["source"]
    hay = r["title"] + "\n" + (text or "")
    local_kody, local_rx = _local()
    if obce_rec & set(_preset()["obce"]):
        return "obce_drinova"
    if src == "kralupy":
        return "orp_kralupy"
    if src.startswith("deska_"):
        return "deska_okolni_obce"
    if src.startswith("dotace"):
        return "dotace"
    if src == "cenia_sea":
        return "koncepce_sea"
    if CORE_RX.search(hay):
        return "text_obce_drinova"
    if obce_rec & local_kody:
        return "obec_do_15km"
    if local_rx.search(hay):
        return "text_okoli_15km"
    if src in ("desu", "cenia_eia", "rsd", "sz_deska") and near(r.get("obce") or [], DRINOV, 40):
        return "zamer_do_40km"
    if src == "sz_zakazky" and near(r.get("obce") or [], DRINOV, 25):
        return "zeleznice_do_25km"
    if src in ("sz_zakazky", "sz_deska", "cenia_eia", "desu") and (
            find_keywords(hay, ["RS 4"]) or (src.startswith("sz") and TRACKS.search(hay))):
        return "zeleznice_rs4_trate"
    if src in ("kraj_ust", "kraj_stc", "sz_zakazky") and near(r.get("obce") or [], DRINOV, 40) \
            and find_keywords(hay, TOPICS):
        return "tema_do_40km"
    if src == "kraj_stc" and find_keywords(r["title"], ["ZÚR", "zásad územního rozvoje", "Zásady územního rozvoje"]):
        return "zur_stredocesky"            # ZÚR kraje bez konkrétní obce v názvu
    if src == "uzsvm" and near(r.get("obce") or [], DRINOV, 15):
        return "uzsvm_do_15km"
    return None
