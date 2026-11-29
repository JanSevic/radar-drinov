"""Jeden běh sběru: stáhne zdroje, uloží nové záznamy, zařadí je do odběrů
a rozešle splatné e-maily.

  python -m collector.main --data ./data [--only desu,cenia_eia] [--no-email]
"""
import argparse
import re
import json
import logging
import pathlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import feed, matching, notify, sieve, textextract
from .sources import BY_ID, SOURCES, edesky
from .store import Store

log = logging.getLogger("collector")
ROOT = pathlib.Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Prague")
KNOWN_KEEP_DAYS = 400


def vocabulary(subs):
    """Klíčová slova, jejichž výskyt v textu předpočítáme pro web."""
    gr = json.loads((ROOT / "config" / "govradar_kd8.json").read_text("utf-8"))
    presets = json.loads((ROOT / "config" / "presets.json").read_text("utf-8"))
    words = set(gr["desu_klicova_slova"] + gr["cenia_klicova_slova"] + gr["sz_zakazky_klicova_slova"]
                + gr["stredocesky_kraj"]["klicova_slova"] + gr["ustecky_kraj"]["klicova_slova"])
    for p in presets:
        words.update(p["filter"].get("keywords") or [])
        for t in p["filter"].get("topics") or []:
            words.update(t["keywords"])
    for s in subs:
        words.update(s.get("filter", {}).get("keywords") or [])
        for t in s.get("filter", {}).get("topics") or []:
            words.update(t.get("keywords") or [])
    return sorted(w for w in words if w.strip())


MATCHING_VERSION = 8   # zvýšit při změně rozpoznávání obcí / klíčových slov -> přeznačí uložená data


def tag_obce(source_id, title, category, text, obce_struct=()):
    """Obce záznamu s ohledem na kontext zdroje (území působnosti)."""
    src = BY_ID.get(source_id, {})
    prefer = list(src.get("okresy", ()))
    spec = src.get("uzemi")
    if source_id.startswith("cenia"):
        # CENIA: jen strukturovaný údaj „Umístění“ (kraj, okres, obec, katastr), ne zbytek textu
        if obce_struct:
            return sorted(obce_struct)
        m = re.search(r"Umístění:([^\n]*)", text or "")
        if not m:
            return []
        place = re.sub(r"\s+", " ", m.group(1))   # „… Středočeský kraj Mělník Dřínov Dřínov u Nelahozevsi …“
        return sorted(o["kod"] for o in matching.obce() if f"{o['okres']} {o['nazev']} " in place + " ")
    if source_id == "uzsvm":
        # ÚZSVM: nabídka má uvedený okres
        m = re.search(r"Okres: ([^\n]+)", text or "")
        if m:
            spec = {"okresy": [m.group(1).strip()]}
            prefer.append(m.group(1).strip())
            text = text.replace(m.group(0), "")   # údaj o okrese není zmínka obce (okresní město)
    hay = f"{title}\n{category}\n{text}"
    return sorted(set(obce_struct) | set(matching.find_obce(hay, prefer, matching.territory(spec))))


def process(rec):
    if rec.source in edesky.IDS:
        edesky.fill(rec)
    elif rec.docs:
        textextract.fill_text(rec)
    return rec, tag_obce(rec.source, rec.title, rec.category, rec.text, rec.obce_struct)


def retag(store, vocab):
    """Přeznačí všechny uložené záznamy podle aktuálních pravidel (obce, klíčová slova)."""
    n = 0
    for r in store.all_records():
        text = store.text_of(r["id"])
        if not text:
            # texty se neukládají: bez textu zůstanou obce i síto z doby sběru (síto jen rozšířit podle názvu)
            r["sieve"] = sieve.sieve(r, "") or r.get("sieve")
            continue
        # u CENIA je strukturované „Umístění“ součástí textu, takže stačí text
        r["obce"] = tag_obce(r["source"], r["title"], r.get("category", ""), text)
        r["kw"] = matching.find_keywords(f"{r['title']}\n{r.get('category', '')}\n{text}", vocab)
        r["sieve"] = sieve.sieve(r, text)
        n += 1
    log.info("Přeznačeno %d uložených záznamů s textem (verze pravidel %d)", n, MATCHING_VERSION)


def run(data_dir, only=None, send_email=True, backfill=None):
    store = Store(data_dir)
    state = store.load_state()
    subs = notify.load_subscriptions()
    vocab = vocabulary(subs)
    now = datetime.now(TZ)
    new_total = []
    if state.get("matching_version") != MATCHING_VERSION and not only:
        retag(store, vocab)
        state["matching_version"] = MATCHING_VERSION

    for src in SOURCES:
        sid = src["id"]
        sst = state["sources"].setdefault(sid, {"known": set()})
        if only and sid not in only:
            continue
        if not src.get("fetch") or src.get("status") != "ok":
            continue
        # první běh zdroje nebo doplnění historie: uložit, ale neposílat e-mailem
        baseline = not sst["known"] or bool(backfill)
        refetch = src.get("refetch") and sst.get("refetch") != src["refetch"]   # jednorázově znovu načíst vše
        fetch_state = {**sst, "since": backfill, "backfill": True} if backfill else sst
        try:
            fetched = src["fetch"](fetch_state)
        except Exception as e:  # noqa: BLE001 – výpadek jednoho zdroje nesmí zastavit ostatní
            log.exception("Zdroj %s selhal", sid)
            sst["last_error"] = f"{now.isoformat(timespec='minutes')}: {type(e).__name__}: {e}"[:400]
            continue
        fresh = [r for r in fetched if r.id not in sst["known"] or refetch]
        if refetch:
            baseline = True
            sst["refetch"] = src["refetch"]
        log.info("%s: staženo %d, nových %d", sid, len(fetched), len(fresh))
        with ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(process, fresh))
        for rec, obce in results:
            sst["known"].add(rec.id)
            if not rec.published:          # výchozí stav (např. MMR) – jen zapamatovat
                continue
            idx = rec.to_index()
            idx["obce"] = obce
            idx["kw"] = matching.find_keywords(f"{rec.title}\n{rec.category}\n{rec.text}", vocab)
            idx["fetched"] = now.isoformat(timespec="minutes")
            idx["sieve"] = sieve.sieve(idx, rec.text)
            store.add(rec.published[:7], idx, rec.text)
            if not baseline and idx["sieve"]:
                new_total.append(idx)
        sst["last_ok"] = now.isoformat(timespec="minutes")
        sst["last_error"] = None
        sst["since"] = (date.today() - timedelta(days=3)).isoformat()
        sst["last_new"] = len(fresh)

    # nové záznamy ze síta čekají na kontrolu přes LLM; do e-mailů je zařadí až collector.llm
    cand = state.setdefault("notify_candidates", [])
    have = {c["id"] for c in cand}
    cand += [{k: idx.get(k) for k in ("id", "source", "title", "url", "published", "category", "ref")}
             for idx in new_total if idx["id"] not in have]

    state["last_run"] = now.isoformat(timespec="minutes")
    store.flush()
    store.save_state(state)
    store.write_meta({
        "last_run": state["last_run"],
        "months": store.months(),
        "vocabulary": vocab,   # klíčová slova předpočítaná v záznamech (pole kw)
        "sources": [{
            "id": s["id"], "name": s["name"], "group": s["group"], "url": s["url"],
            "govradar": s.get("govradar", False), "status": s["status"],
            "last_ok": state["sources"].get(s["id"], {}).get("last_ok"),
            "last_error": state["sources"].get(s["id"], {}).get("last_error"),
        } for s in SOURCES],
    })
    feed.write(store, data_dir)
    log.info("Hotovo: %d nových záznamů prošlo sítem", len(new_total))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--only", default="")
    ap.add_argument("--no-email", action="store_true")
    ap.add_argument("--backfill-since", default="", help="jednorázově doplnit historii od data YYYY-MM-DD")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    run(a.data, only=set(filter(None, a.only.split(","))), send_email=not a.no_email,
        backfill=a.backfill_since or None)


if __name__ == "__main__":
    main()
