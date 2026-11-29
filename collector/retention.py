"""Mazání záznamů po skončení lhůty a anonymizovaný log za poslední rok.

  python -m collector.retention --data data

Záznam se smaže:
  - po konci vyvěšení / platnosti, pokud ho zdroj uvádí (valid_to: DESÚ, Ústecký
    kraj, MěÚ Kralupy, ÚZSVM …),
  - u desek přes edesky.cz (konec vyvěšení neuvádějí) EDESKY_DAYS dní od vyvěšení,
  - dotační výzvy rok po uzávěrce (bez známé uzávěrky rok od zveřejnění),
  - kde konec neznáme (CENIA, zakázky SŽ), záznam zůstává.

Záznamy, které prošly sítem (byly na webu), se před smazáním zapíšou do
anonymizovaného logu data/log.json: datum, zdroj, obce, verdikt a název bez
osobních údajů (anonymizuje ho Claude při kontrole; bez kontroly se název
neuvádí). Položky logu starší než LOG_DAYS dní se mažou.
"""
import argparse
import json
import logging
import pathlib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

log = logging.getLogger("collector.retention")
TZ = ZoneInfo("Europe/Prague")
EDESKY_DAYS = 30
LOG_DAYS = 365
EDESKY_PREFIXES = ("kraj_stc", "deska_")


DOTACE_DAYS = 365


def expires(r, verdict=None):
    """Datum (ISO), od kterého se záznam maže; None = neznámé, záznam zůstává.

    Dotační výzvy zůstávají rok po uzávěrce (zjistí ji Claude při kontrole),
    a když ji neznáme, rok od zveřejnění."""
    if r["source"].startswith("dotace"):
        base = ((verdict or {}).get("uzaverka") or (verdict or {}).get("vyhlaseno")
                or (r.get("published") or "")[:10])
        if not base:
            return None
        return (date.fromisoformat(base) + timedelta(days=DOTACE_DAYS)).isoformat()
    if r.get("valid_to"):
        return r["valid_to"][:10]
    if r["source"].startswith(EDESKY_PREFIXES) and r.get("published"):
        return (date.fromisoformat(r["published"][:10]) + timedelta(days=EDESKY_DAYS)).isoformat()
    return None


def _log_entry(r, v):
    return {
        "id": r["id"],                     # technický identifikátor zdroje (číslo), bez osobních údajů
        "datum": r.get("published"),
        "zdroj": r["source"],
        "obce": r.get("obce_n") or [],
        "sito": r.get("sieve"),
        "verdikt": (v or {}).get("v", "neověřeno"),
        "nazev": (v or {}).get("anon"),    # jen anonymizovaný název od Claude
    }


def apply(store, verdicts, today=None, data_dir=None):
    """Smaže prošlé záznamy (vrací jejich počet), doplní a pročistí log."""
    from .feed import _obce_names
    today = (today or datetime.now(TZ).date()).isoformat()
    data_dir = pathlib.Path(data_dir or store.root)
    log_path = data_dir / "log.json"
    entries = json.loads(log_path.read_text("utf-8")) if log_path.exists() else []
    have = {e["id"] for e in entries}
    gone = []
    for r in store.all_records():
        exp = expires(r, verdicts.get(r["id"]))
        if exp and exp < today:
            gone.append(r["id"])
            if r.get("sieve") and r["id"] not in have:
                entries.append(_log_entry({**r, "obce_n": _obce_names(r.get("obce") or [])}, verdicts.get(r["id"])))
    store.remove(gone)
    for rid in gone:
        verdicts.pop(rid, None)
    limit = (date.fromisoformat(today) - timedelta(days=LOG_DAYS)).isoformat()
    entries = sorted((e for e in entries if (e.get("datum") or today) >= limit),
                     key=lambda e: (e.get("datum") or "", e["id"]), reverse=True)
    log_path.write_text(json.dumps(entries, ensure_ascii=False, indent=0), "utf-8")
    log.info("Smazáno %d záznamů po skončení lhůty; v logu %d položek", len(gone), len(entries))
    return len(gone)


def main():
    from . import feed
    from .store import Store
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    store = Store(a.data)
    verdicts = feed.load_verdicts(a.data)
    apply(store, verdicts, data_dir=a.data)
    feed.save_verdicts(a.data, verdicts)
    store.flush()
    state = store.load_state()
    # fronta e-mailů nesmí odkazovat na smazané záznamy déle, než je nutné
    alive = {r["id"] for r in store.all_records()}
    state["notify_candidates"] = [c for c in state.get("notify_candidates", []) if c["id"] in alive]
    store.save_state(state)
    feed.write(store, a.data)


if __name__ == "__main__":
    main()
