"""Úložiště dat (adresář DATA_DIR, v GitHubu větev `data`).

  records/YYYY-MM.json   – index záznamů (název, odkazy, data, obce, síto) – BEZ textu
  state.json             – stav sběru a fronty e-mailů
  meta.json              – přehled pro web (zdroje, poslední běh)
  verdicts.json          – verdikty kontroly přes Claude
  log.json               – anonymizovaný log za poslední rok (collector.retention)

Texty dokumentů se veřejně neukládají (mohou obsahovat osobní údaje). Existují
jen během běhu: sběr je zapíše do dočasného souboru <data>.texty.json vedle
adresáře s daty (mimo repozitář dat), odkud je čte kontrola přes Claude.
"""
import json
import pathlib
import shutil


class Store:
    def __init__(self, root):
        self.root = pathlib.Path(root)
        (self.root / "records").mkdir(parents=True, exist_ok=True)
        self.texts_path = pathlib.Path(str(self.root).rstrip("/") + ".texty.json")
        self._records = {}
        self._texts = self._read_abs(self.texts_path, {})
        self._migrate_fulltext()

    # --- obecné ---
    @staticmethod
    def _read_abs(p, default):
        return json.loads(p.read_text("utf-8")) if p.exists() else default

    def _read(self, rel, default):
        return self._read_abs(self.root / rel, default)

    def _write(self, rel, data, compact=False):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        txt = json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact \
            else json.dumps(data, ensure_ascii=False, indent=1)
        p.write_text(txt, "utf-8")

    def _migrate_fulltext(self):
        """Dřívější verze ukládala texty do fulltext/. Načíst je pro tento běh, adresář smazat při flush()."""
        ft = self.root / "fulltext"
        if ft.is_dir():
            for p in ft.glob("*.json"):
                for k, v in json.loads(p.read_text("utf-8")).items():
                    self._texts.setdefault(k, v)

    # --- stav ---
    def load_state(self):
        st = self._read("state.json", {"sources": {}, "subs": {}})
        for s in st["sources"].values():
            s["known"] = set(s.get("known", []))
        return st

    def save_state(self, st):
        out = {"sources": {}, "subs": st["subs"], "last_run": st.get("last_run"),
               "matching_version": st.get("matching_version"),
               "notify_candidates": st.get("notify_candidates", [])}
        for k, s in st["sources"].items():
            out["sources"][k] = {**s, "known": sorted(s.get("known", []))}
        self._write("state.json", out)

    # --- záznamy ---
    def _month(self, m):
        if m not in self._records:
            recs = self._read(f"records/{m}.json", [])
            for r in recs:
                r.pop("snippet", None)      # dřívější verze ukládala začátek textu
            self._records[m] = recs
        return self._records[m]

    def add(self, month, index_rec, text):
        recs = self._month(month)
        recs[:] = [r for r in recs if r["id"] != index_rec["id"]]   # znovu načtený záznam nahradí starý
        recs.append(index_rec)
        if text:
            self._texts[index_rec["id"]] = text

    def text_of(self, rid):
        return self._texts.get(rid, "")

    def set_text(self, rid, text):
        if text:
            self._texts[rid] = text

    def months(self):
        """Měsíce na disku i ty, které v tomto běhu teprve přibyly (ještě nezapsané)."""
        return sorted({p.stem for p in (self.root / "records").glob("*.json")} | set(self._records))

    def all_records(self):
        for m in self.months():
            yield from self._month(m)

    def remove(self, ids):
        ids = set(ids)
        for m in self.months():
            recs = self._month(m)
            recs[:] = [r for r in recs if r["id"] not in ids]
        for i in ids:
            self._texts.pop(i, None)

    def flush(self):
        for m, recs in self._records.items():
            p = self.root / "records" / f"{m}.json"
            if not recs:
                p.unlink(missing_ok=True)
                continue
            recs.sort(key=lambda r: (r.get("published") or "", r["id"]), reverse=True)
            self._write(f"records/{m}.json", recs, compact=True)
        shutil.rmtree(self.root / "fulltext", ignore_errors=True)
        # texty jen do dočasného souboru mimo repozitář dat
        self.texts_path.write_text(json.dumps(self._texts, ensure_ascii=False), "utf-8")

    def write_meta(self, meta):
        self._write("meta.json", meta)
