"""Kontrola záznamů ze síta přes Claude (Claude Code CLI s tokenem předplatného)
a rozeslání e-mailů se schválenými záznamy.

  python -m collector.llm --data data [--history 0] [--model sonnet] [--effort high] [--no-email]

Běžně se kontrolují jen nové záznamy z posledního sběru; --history N navíc zkontroluje
(volitelně jen zdroje začínající --history-prefix, např. „dotace“)
N starších dosud nezkontrolovaných záznamů (od nejnovějších) – historii pouštíme ručně.

Autorizace: proměnná CLAUDE_CODE_OAUTH_TOKEN (vznikne příkazem `claude setup-token`).
Bez tokenu se kontrola přeskočí a nové záznamy ze síta jdou do e-mailu jako „neověřeno“.

Verdikty: data/verdicts.json  {id: {v: souvisi|nesouvisi|nejiste, duvod, model, prompt, date}}
Zadání pro model: config/llm_prompt.md (změna zadání => PROMPT_VERSION se změní a záznamy
se při dalších bězích zkontrolují znovu).
"""
import argparse
import hashlib
import json
import logging
import os
import pathlib
import re
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

from . import feed, notify, retention, sieve, textextract
from .matching import obce
from .model import Record
from .sources import SOURCES, edesky
from .store import Store

log = logging.getLogger("collector.llm")
ROOT = pathlib.Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Prague")
PROMPT = (ROOT / "config" / "llm_prompt.md").read_text("utf-8")
PROMPT_VERSION = hashlib.sha256(PROMPT.encode()).hexdigest()[:10]
BATCH = 8
EXCERPT = 6000            # znaků textu na záznam
SCHEMA = {
    "type": "object",
    "properties": {"verdikty": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "verdikt": {"type": "string", "enum": ["souvisi", "nesouvisi", "nejiste"]},
            "duvod": {"type": "string"},
            "nazev_anon": {"type": "string"},
            "uzaverka": {"type": "string"},
            "vyhlaseno": {"type": "string"},
        },
        "required": ["id", "verdikt", "duvod", "nazev_anon", "uzaverka", "vyhlaseno"],
        "additionalProperties": False,
    }}},
    "required": ["verdikty"],
    "additionalProperties": False,
}


def excerpt(r, text):
    """Začátek dokumentu + okolí zmínek obcí z okolí Dřínova (to rozhoduje o souvislosti)."""
    text = text or ""
    if len(text) <= EXCERPT:
        return text
    names = {o["kod"]: o["nazev"] for o in obce()}
    pats = [sieve.CORE_RX, sieve._local()[1]] + [
        re.compile(re.escape(names[k].split(" ")[0][:-1] if len(names[k]) > 5 else names[k]))
        for k in (r.get("obce") or [])[:10] if k in names]
    spans = []
    for rx in pats:
        for m in list(rx.finditer(text))[:3]:
            spans.append((max(0, m.start() - 350), min(len(text), m.end() + 350)))
    spans.sort()
    parts, used = [text[:1500]], 1500
    last_end = 1500
    for a, b in spans:
        if used > EXCERPT:
            break
        a = max(a, last_end)
        if b <= a:
            continue
        parts.append("…" + text[a:b] + "…")
        used += b - a
        last_end = b
    return "\n".join(parts)[:EXCERPT + 500]


def describe(r, text):
    names = {o["kod"]: f'{o["nazev"]} (okres {o["okres"]})' for o in obce()}
    src = {s["id"]: s["name"] for s in SOURCES}
    lines = [
        f'id: {r["id"]}',
        f'zdroj: {src.get(r["source"], r["source"])}',
        f'název: {r["title"]}',
    ]
    for k, label in (("published", "zveřejněno"), ("category", "kategorie"), ("ref", "značka")):
        if r.get(k):
            lines.append(f"{label}: {r[k]}")
    if r.get("obce"):
        lines.append("rozpoznané obce: " + ", ".join(names.get(k, str(k)) for k in r["obce"][:15]))
    if r.get("text_status") == "bez_textu":
        lines.append("text: (příloha je sken nebo zdroj poskytuje jen název)")
    lines.append("text:\n" + (excerpt(r, text) or "(bez textu)"))
    return "\n".join(lines)


def classify(batch, model, effort):
    """batch: [(index, text)] -> {id: {v, duvod}}"""
    body = "Posuď tyto záznamy:\n\n" + "\n\n=====\n\n".join(describe(r, t) for r, t in batch)
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--output-format", "json",
           "--json-schema", json.dumps(SCHEMA), "--system-prompt", PROMPT,
           "--tools", "", "--no-session-persistence"]
    res = subprocess.run(cmd, input=body, capture_output=True, text=True, timeout=900)
    if res.returncode != 0:
        raise RuntimeError(f"claude skončil s kódem {res.returncode}: {res.stderr[-500:]}")
    out = json.loads(res.stdout)
    if out.get("is_error"):
        raise RuntimeError(f"claude vrátil chybu: {str(out.get('result'))[:500]}")
    data = out.get("structured_output")
    if data is None:
        txt = out.get("result") or ""
        m = re.search(r"\{.*\}", txt, re.S)
        data = json.loads(m.group(0)) if m else {"verdikty": []}
    ids = {r["id"] for r, _ in batch}
    return {v["id"]: {"v": v["verdikt"], "duvod": v.get("duvod", ""), "anon": v.get("nazev_anon", ""),
                       "uzaverka": _iso(v.get("uzaverka", "")), "vyhlaseno": _iso(v.get("vyhlaseno", ""))}
            for v in data.get("verdikty", []) if v.get("id") in ids}


def _iso(s):
    """Datum uzávěrky jen ve tvaru RRRR-MM-DD, jinak prázdné."""
    m = re.fullmatch(r"\s*(\d{4})-(\d{2})-(\d{2})\s*", s or "")
    return "-".join(m.groups()) if m else ""


def fetch_text(r):
    """Text se neukládá; když chybí (starší záznam), zkusí se stáhnout znovu z originálu."""
    try:
        if r["source"].startswith(retention.EDESKY_PREFIXES):
            rec = Record(id=r["id"], source=r["source"], title=r["title"], url=r["url"], published=r.get("published", ""))
            return edesky.fill(rec).text
        texts = []
        for d in (r.get("docs") or [])[:2]:
            t, _ = textextract.fetch_text(d["url"], d.get("name", ""))
            texts.append(t)
        return "\n\n".join(t for t in texts if t)
    except Exception as e:  # noqa: BLE001
        log.warning("Text pro %s se nepodařilo stáhnout: %s", r["id"], e)
        return ""


MAX_NEW = 200          # pojistka: víc nových záznamů za běh se nekontroluje (zbytek příště)


def run(data_dir, history=0, model="sonnet", effort="high", send_email=True, prefix=""):
    store = Store(data_dir)
    state = store.load_state()
    verdicts = feed.load_verdicts(data_dir)
    enabled = bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")
                   or os.environ.get("LLM_LOCAL"))   # LLM_LOCAL=1: lokálně přihlášený `claude`
    today = datetime.now(TZ).date().isoformat()

    new_ids = {c["id"] for c in state.get("notify_candidates", [])}
    all_sieved = feed.sieved(store)
    sieved_ids = {r["id"] for r, _ in all_sieved}
    unchecked = [(r, t) for r, t in all_sieved
                 if verdicts.get(r["id"], {}).get("prompt") != PROMPT_VERSION
                 and not ((retention.expires(r) or "9999") < today)]   # prošlé se stejně smažou
    unchecked.sort(key=lambda x: (x[0].get("published") or ""), reverse=True)   # nejdřív nové
    new = [x for x in unchecked if x[0]["id"] in new_ids][:MAX_NEW]
    old = [x for x in unchecked if x[0]["id"] not in new_ids and x[0]["source"].startswith(prefix)][:history]
    todo = new + old
    log.info("Ke kontrole: %d nových + %d z historie (nezkontrolováno celkem %d, zadání %s)",
             len(new), len(old), len(unchecked), PROMPT_VERSION)
    if enabled:
        todo = [(r, t or fetch_text(r)) for r, t in todo]
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            try:
                got = classify(batch, model, effort)
            except Exception as e:  # noqa: BLE001 – při chybě (limit předplatného…) pokračujeme příště
                log.error("Kontrola dávky selhala: %s", e)
                break
            for rid, v in got.items():
                verdicts[rid] = {**v, "model": model, "effort": effort, "prompt": PROMPT_VERSION, "date": today}
            log.info("Dávka %d: %d verdiktů (%s)", i // BATCH + 1, len(got),
                     ", ".join(f'{v["v"]}' for v in got.values()))
            feed.save_verdicts(data_dir, verdicts)
    else:
        log.warning("Chybí CLAUDE_CODE_OAUTH_TOKEN – kontrola přes LLM se přeskakuje")

    # nové záznamy ze síta -> e-maily (schválené a nejisté; bez LLM jako „neověřeno“)
    subs = notify.load_subscriptions()
    keep = []
    for c in state.get("notify_candidates", []):
        if c["id"] not in sieved_ids:
            continue             # po přeznačení už sítem neprošel
        v = verdicts.get(c["id"])
        if v and v.get("prompt") == PROMPT_VERSION:
            flag = {"souvisi": "", "nejiste": "nejisté – ověřit ručně"}.get(v["v"])
        elif not enabled:
            flag = "neověřeno"
        else:
            keep.append(c)       # počká na kontrolu v dalším běhu
            continue
        if flag is None:
            continue             # nesouvisí
        for sub in subs:
            st = state["subs"].setdefault(sub["id"], {"pending": [], "last_sent": None})
            if c["id"] not in {p["id"] for p in st["pending"]}:
                st["pending"].append({**c, "flag": flag})
    state["notify_candidates"] = keep
    if send_email:
        notify.deliver(state, {s["id"]: s["name"] for s in SOURCES}, datetime.now(TZ))
    store.save_state(state)
    feed.write(store, data_dir)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--history", type=int, default=int(os.environ.get("LLM_HISTORY") or 0))
    ap.add_argument("--history-prefix", default=os.environ.get("LLM_HISTORY_PREFIX") or "",
                    help="z historie jen zdroje s tímto začátkem id, např. dotace")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL") or "sonnet")
    ap.add_argument("--effort", default=os.environ.get("LLM_EFFORT") or "high")
    ap.add_argument("--no-email", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run(a.data, a.history, a.model, a.effort, not a.no_email, a.history_prefix)


if __name__ == "__main__":
    main()
