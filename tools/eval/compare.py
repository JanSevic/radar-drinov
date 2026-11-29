"""Porovná modely na testovací sadě (tools/eval/testset.json s vyplněným "label": A/N/?).

  LLM_LOCAL=1 python tools/eval/compare.py --data data sonnet:high opus:medium

Vypíše pro každý model shodu s ručním označením a seznam rozdílů. Nejdůležitější
chyba je „zamítnuto, ale souvisí“ (A -> nesouvisi): takový záznam by obec neviděla.
"""
import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from collector import feed, llm  # noqa: E402
from collector.store import Store  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("models", nargs="+", help="model:effort, např. sonnet:high opus:medium")
    a = ap.parse_args()
    tests = json.loads((HERE / "testset.json").read_text("utf-8"))
    labels = {t["id"]: t["label"] for t in tests if t.get("label")}
    recs = {r["id"]: (r, t) for r, t in feed.sieved(Store(a.data)) if r["id"] in labels}
    missing = set(labels) - set(recs)
    if missing:
        print("V datech chybí:", ", ".join(sorted(missing)))
    num = {t["id"]: t["n"] for t in tests}
    results = {}
    for spec in a.models:
        model, _, effort = spec.partition(":")
        effort = effort or "high"
        got, t0 = {}, time.time()
        items = list(recs.values())
        for i in range(0, len(items), llm.BATCH):
            got.update(llm.classify(items[i:i + llm.BATCH], model, effort))
        results[spec] = got
        miss_a = [k for k, l in labels.items() if l == "A" and got.get(k, {}).get("v") == "nesouvisi"]
        extra = [k for k, l in labels.items() if l == "N" and got.get(k, {}).get("v") == "souvisi"]
        unsure = [k for k, l in labels.items() if l in "AN" and got.get(k, {}).get("v") == "nejiste"]
        ok = sum(1 for k, l in labels.items() if l in "AN" and got.get(k, {}).get("v") == {"A": "souvisi", "N": "nesouvisi"}[l])
        n = sum(1 for l in labels.values() if l in "AN")
        print(f"\n=== {spec}  ({time.time() - t0:.0f} s) ===")
        print(f"přesně správně {ok}/{n} · CHYBNĚ ZAMÍTNUTO {len(miss_a)} · navíc propuštěno {len(extra)} · nejisté {len(unsure)}")
        for title, ks in (("Chybně zamítnuto (souvisí)", miss_a), ("Propuštěno, ale nesouvisí", extra), ("Nejisté", unsure)):
            for k in sorted(ks, key=num.get):
                print(f"  {title}: #{num[k]} {recs[k][0]['title'][:80]} – {got[k].get('duvod', '')[:140]}")
    (HERE / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
