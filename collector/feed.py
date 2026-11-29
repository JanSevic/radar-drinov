"""Data pro web Dřínova: data/drinov.json = záznamy, které prošly hrubým sítem,
s verdiktem kontroly přes LLM (data/verdicts.json).

Web z nich skládá záložky: Dřínov (souvisí + nejisté + zatím neověřené)
a Zamítnuté (nesouvisí, s důvodem).
"""
import json
import pathlib

from .matching import _km, _pos_of, obce

FIELDS = ("id", "source", "title", "url", "published", "valid_to", "category", "ref", "sieve", "text_status")
DRINOV = 534773


def _obce_names(kody):
    """Názvy rozpoznaných obcí, nejbližší k Dřínovu první (max. 8)."""
    by = {o["kod"]: o for o in obce()}
    pos = _pos_of()
    c = pos[DRINOV]
    ks = sorted((k for k in kody if k in by), key=lambda k: _km(pos[k], c) if k in pos else 9999)
    return [by[k]["nazev"] for k in ks[:8]]


def load_verdicts(data_dir):
    p = pathlib.Path(data_dir) / "verdicts.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def save_verdicts(data_dir, verdicts):
    p = pathlib.Path(data_dir) / "verdicts.json"
    p.write_text(json.dumps(verdicts, ensure_ascii=False, indent=0, sort_keys=True), "utf-8")


def sieved(store):
    """Všechny záznamy, které prošly sítem: [(index, text)]."""
    out = []
    for m in store.months():
        recs, ft = store._month(m)
        out += [(r, ft.get(r["id"], "") or r.get("snippet", "")) for r in recs if r.get("sieve")]
    return out


def write(store, data_dir):
    verdicts = load_verdicts(data_dir)
    items = []
    for r, _ in sieved(store):
        it = {k: r.get(k) for k in FIELDS if r.get(k) not in (None, "", [])}
        if r.get("obce"):
            it["obce"] = _obce_names(r["obce"])
        it["docs"] = [d for d in (r.get("docs") or [])[:4] if d.get("url")]
        v = verdicts.get(r["id"])
        if v:
            it["verdict"] = {k: v[k] for k in ("v", "duvod", "model", "date") if v.get(k)}
        items.append(it)
    items.sort(key=lambda x: (x.get("published") or "", x["id"]), reverse=True)
    (pathlib.Path(data_dir) / "drinov.json").write_text(
        json.dumps(items, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return items
