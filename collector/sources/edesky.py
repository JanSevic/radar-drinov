"""Úřední desky přes agregátor edesky.cz.

Seznam dokumentů z RSS desky (posledních 100: název, datum, odkaz). Text
dokumentu je veřejně ve tvaru https://edesky.cz/dokument/<id>.txt (robots.txt
zakazuje robotům jen /attachments/, a ty nestahujeme). Soubor .txt obsahuje
u každé přílohy hlavičku „<id přílohy> <id dokumentu> <název> <původní URL>“
a za ní rozpoznaný text; původní URL vede na web úřadu.

Použito pro Středočeský kraj (jeho web blokuje servery mimo ČR a desku
nepublikuje jako otevřená data) a pro desky obcí v okolí Dřínova.
"""
import html
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .. import net
from ..model import Doc, Record

BOT_UA = "RadarDrinov/1.0 (sledovani uredni desky pro obec Drinov; +https://www.jansevic.cz/radar-drinov/)"
HEADERS = {"User-Agent": BOT_UA}
MAX_TEXT = 30_000
_lock = threading.Lock()
_last = [0.0]


def _polite_get(url, **kw):
    """Na edesky.cz nejvýš jeden požadavek za sekundu (i při paralelním zpracování)."""
    with _lock:
        wait = 1.0 - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            return net.get(url, timeout=60, headers=HEADERS, **kw)
        finally:
            _last[0] = time.monotonic()


FILE_EXT = re.compile(r"\.(pdf|docx?|odt|xlsx?|rtf|zip|jpe?g|png)$", re.I)
SIZE = re.compile(r"\s*\(\d+(?:[.,]\d+)?\s*[kKMG]i?B\)\s*$")
DIACRITICS = re.compile(r"[áčďéěíňóřšťúůýž]", re.I)
# řádky, které nejsou názvem: hlavička úřadu, adresy, kontakty, jména úředníků, preambule
SKIP = re.compile(r"\b\d{3}\s?\d{2}\b|\bIČO?\b|\btel\b|\blinka\b|e-mail|www\.|@|\bč\.\s?j\.|\bsp\.\s?zn|"
                  r"\b(Ing|Mgr|Bc|JUDr|MUDr|RNDr|PhDr|Dr)\.|\d+\s*/\s*\d+\s*$|/\s*\d{3}|\bnám\.|\bul\.|\bnáměstí\b|\bč\.\s?p\.|"
                  r"^(obec|obecní úřad|městský úřad|městys|krajský úřad|svazek|spisová značka|vyřizuje|datum|"
                  r"v .+ dne|v souladu|na základě|podle ustanovení)\b", re.I)


def _despace(line):
    """„I n f o r m a c e“ -> „Informace“ (proložené písmo v PDF)."""
    return re.sub(r"(?<!\S)(?:\w ){3,}\w(?!\S)", lambda m: m.group(0).replace(" ", ""), line)


def _clean(title):
    t = SIZE.sub("", title)
    t = FILE_EXT.sub("", t.strip())
    t = t.replace("...", " ").replace("…", " ").replace("_", " ")
    if " " not in t.strip():
        t = t.replace("-", " ")          # „VKM-vyhled-2027-navrh“ – pomlčky jen u názvů souborů
    return re.sub(r"\s+", " ", t).strip()


def _uninformative(title):
    """Useknutý nebo nic neříkající název souboru („zápis č. 2.pdf“, „DIO 1“, „2024-162589 1“)."""
    if "..." in title or "…" in title:
        return True
    words = [w for w in _clean(title).split() if re.search(r"[^\W\d_]{2,}", w)]
    return len(words) < 2


def _first_line(text):
    """První smysluplný řádek textu, případně spojený s nadpisem verzálkami („ZÁPIS“ + „ze zasedání…“)."""
    heading = ""
    for line in (text or "").splitlines()[:40]:
        line = re.sub(r"\s+", " ", _despace(html.unescape(line))).strip(" -–:;,.")
        line = re.sub(r"^(?:\S\s+)+(?=\S{2})", "", line)      # osamělé znaky na začátku (šum z OCR)
        if not line or SKIP.search(line) or line.startswith(("Sb.", "Sb,")):
            continue
        tokens = line.split()
        if sum(bool(re.fullmatch(r"[^\W\d_]+[.,]?", t)) for t in tokens) < 0.5 * len(tokens):
            continue                     # technické kódy, čísla, tabulky
        if line.isupper() and len(line) >= 40:
            continue                     # hlavička úřadu verzálkami
        letters = [c for c in line if c.isalpha()]
        upper = letters and sum(c.isupper() for c in letters) / len(letters) > 0.7
        if len(line) < 40 and (upper or (line[0].isupper() and len(line.split()) <= 4)):
            heading = line if "OBEC" not in line.upper() else ""   # „ZÁPIS“, „Zápis č. 1/2026“
            continue
        real_words = [w for w in line.split() if len(re.sub(r"\W", "", w)) >= 4]
        if not (12 <= len(line) <= 200) or len(real_words) < 3:
            heading = ""
            continue
        if line[0].islower() and heading:
            head = heading.capitalize() if heading.isupper() else heading
            if len(line) > 90 or "§" in line or "(" in line:
                return head              # za nadpisem pokračuje dlouhé souvětí – stačí nadpis
            line = f"{head} {line}"
        return line if len(line) <= 140 else line[:139].rsplit(" ", 1)[0] + "…"
    return ""


def _readable(title, orig_url, text=""):
    """Čitelný název. RSS často nese jen název souboru: ten se očistí (přípona, podtržítka,
    velikost), a když je useknutý nebo nic neříká, použije se první řádek textu dokumentu."""
    cleaned = _clean(title)
    if not _uninformative(title):
        return cleaned or title
    line = _first_line(text)
    if line:
        return line
    if orig_url:
        name = _clean(urllib.parse.unquote(orig_url.rsplit("/", 1)[-1].split("?", 1)[0]))
        if not _uninformative(name):
            return name
    return cleaned or title


def fill(rec):
    """Doplní text, přílohy (odkazy na web úřadu) a čitelný název z edesky.cz/dokument/<id>.txt."""
    doc_id = rec.id.rsplit(":", 1)[-1]
    try:
        r = _polite_get(f"https://edesky.cz/dokument/{doc_id}.txt")
        r.raise_for_status()
        raw = r.content.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 – chybějící text nesmí shodit běh
        rec.text_status = "chyba"
        return rec
    parts = re.split(rf"(?m)^\d+ {re.escape(doc_id)} (.*?) (https?://\S+) ?", raw)
    docs, texts = [], []
    for i in range(1, len(parts) - 2, 3):
        name, url, body = parts[i], parts[i + 1], parts[i + 2]
        docs.append(Doc(name=name.strip(), url=url))
        texts.append(body)
    if not docs and raw.strip():
        texts = [raw]
    text = re.sub(r"[ \t\r\f\v]+", " ", "\n".join(texts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    rec.docs = docs[:4]
    rec.title = _readable(rec.title, docs[0].url if docs else "", texts[0] if texts else "")
    if docs:
        rec.url = docs[0].url          # odkaz na originál na webu úřadu
    if len(text) >= 20:
        rec.text, rec.text_status = text[:MAX_TEXT], ""
    else:
        rec.text_status = "bez_textu"
    return rec


def make_fetch(src_id, deska_id):
    def fetch(state):
        # edesky.cz (ochrana Anubis) prověřuje klienty, kteří se vydávají za prohlížeč;
        # otevřeně označený automatický klient čte RSS bez prověřování
        xml = _polite_get(f"https://edesky.cz/desky/{deska_id}.rss").content
        out = []
        for it in ET.fromstring(xml).iter("item"):
            link = (it.findtext("link") or "").strip()
            if not link:
                continue
            try:
                published = parsedate_to_datetime(it.findtext("pubDate")).date().isoformat()
            except (TypeError, ValueError):
                published = ""
            out.append(Record(
                id=f"{src_id}:{link.rsplit('/', 1)[-1]}", source=src_id,
                title=(it.findtext("title") or "").strip(), url=link,
                published=published, category="",
            ))
        return out
    return fetch


STC = {
    "id": "kraj_stc", "name": "Středočeský kraj – úřední deska (přes edesky.cz)", "group": "Kraje",
    "url": "https://edesky.cz/desky/50", "govradar": True, "uzemi": {"kraj": "Středočeský"},
    "refetch": 2,      # jednorázově znovu načíst uložené dokumenty (2: čitelné názvy)
}
fetch_stc = make_fetch("kraj_stc", 50)

# desky obcí v okolí Dřínova: (id zdroje, název obce, okres, id desky na edesky.cz)
OBCE = [
    ("deska_drinov", "Dřínov", "Mělník", 3348),
    ("deska_uzice", "Úžice", "Mělník", 1937),
    ("deska_vojkovice", "Vojkovice", "Mělník", 2220),
    ("deska_zlosyn", "Zlosyň", "Mělník", 3244),
    ("deska_kozomin", "Kozomín", "Mělník", 3549),
    ("deska_hostin", "Hostín u Vojkovic", "Mělník", 4197),
    ("deska_ujezdec", "Újezdec", "Mělník", 5809),
    ("deska_odolena_voda", "Odolena Voda", "Praha-východ", 327),
    ("deska_nelahozeves", "Nelahozeves", "Mělník", 1319),
    ("deska_veltrusy", "Veltrusy", "Mělník", 565),
]
OBEC_SOURCES = [{
    "id": sid, "name": f"{nazev} – úřední deska (přes edesky.cz)", "group": "Obce v okolí",
    "url": f"https://edesky.cz/desky/{deska}", "govradar": False, "okresy": [okres],
    "uzemi": {"okresy": sorted({"Mělník", "Praha-východ"})},
    "fetch": make_fetch(sid, deska), "status": "ok",
    "refetch": 1,      # jednorázově znovu načíst (čitelné názvy místo názvů souborů)
} for sid, nazev, okres, deska in OBCE]
IDS = {"kraj_stc"} | {s["id"] for s in OBEC_SOURCES}
