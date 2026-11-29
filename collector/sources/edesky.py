"""Úřední desky přes agregátor edesky.cz.

Seznam dokumentů z RSS desky (posledních 100: název, datum, odkaz). Text
dokumentu je veřejně ve tvaru https://edesky.cz/dokument/<id>.txt (robots.txt
zakazuje robotům jen /attachments/, a ty nestahujeme). Soubor .txt obsahuje
u každé přílohy hlavičku „<id přílohy> <id dokumentu> <název> <původní URL>“
a za ní rozpoznaný text; původní URL vede na web úřadu.

Použito pro Středočeský kraj (jeho web blokuje servery mimo ČR a desku
nepublikuje jako otevřená data) a pro desky obcí v okolí Dřínova.
"""
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .. import net
from ..model import Doc, Record

BOT_UA = "ObecniRadar/1.0 (sledovani uredni desky pro obec Drinov; +https://www.jansevic.cz/municipal-info-tracking/)"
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


def _readable(title, orig_url):
    """Název v RSS bývá zkrácený název souboru („VKM_výhled ...řejnění.pdf“);
    pak je čitelnější název souboru z původní adresy."""
    if "..." not in title and "…" not in title:
        return title
    name = urllib.parse.unquote(orig_url.rsplit("/", 1)[-1].split("?", 1)[0])
    name = re.sub(r"\.(pdf|docx?|odt|xlsx?|rtf|zip)$", "", name, flags=re.I)
    name = re.sub(r"[-_]+", " ", name).strip()
    return name if len(name) > 8 and not name.isdigit() else title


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
    if docs:
        rec.title = _readable(rec.title, docs[0].url)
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
    "refetch": 1,      # jednorázově znovu načíst uložené dokumenty, tentokrát s textem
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
} for sid, nazev, okres, deska in OBCE]
IDS = {"kraj_stc"} | {s["id"] for s in OBEC_SOURCES}
