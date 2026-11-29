"""Úřední desky přes agregátor edesky.cz (RSS).

Použito pro Středočeský kraj, jehož web blokuje servery mimo ČR a desku
nepublikuje jako otevřená data. RSS obsahuje posledních 100 dokumentů
(název, datum, odkaz). Přílohy z edesky.cz nestahujeme (robots.txt je pro
roboty zakazuje), text dokumentů je dostupný jen přes API edesky.cz s klíčem.
"""
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .. import net
from ..model import Record

BOT_UA = "ObecniRadar/1.0 (sledovani uredni desky pro obec Drinov; +https://www.jansevic.cz/municipal-info-tracking/)"


def make_fetch(src_id, deska_id):
    def fetch(state):
        # edesky.cz (ochrana Anubis) prověřuje klienty, kteří se vydávají za prohlížeč;
        # otevřeně označený automatický klient čte RSS bez prověřování
        xml = net.get(f"https://edesky.cz/desky/{deska_id}.rss", timeout=60,
                      headers={"User-Agent": BOT_UA}).content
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
                published=published, category="", text_status="bez_textu",
            ))
        return out
    return fetch


STC = {
    "id": "kraj_stc", "name": "Středočeský kraj – úřední deska (přes edesky.cz)", "group": "Kraje",
    "url": "https://edesky.cz/desky/50", "govradar": True, "uzemi": {"kraj": "Středočeský"},
}
fetch_stc = make_fetch("kraj_stc", 50)
