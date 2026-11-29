"""Mazání po lhůtě a anonymizovaný log."""
import json
from datetime import date

from collector import retention
from collector.store import Store


def r(source, published="2026-01-10", valid_to=""):
    return {"id": f"{source}:1", "source": source, "published": published, "valid_to": valid_to}


def test_konec_vyveseni_ze_zdroje():
    assert retention.expires(r("desu", valid_to="2026-02-01")) == "2026-02-01"


def test_edesky_30_dni():
    assert retention.expires(r("deska_drinov")) == "2026-02-09"
    assert retention.expires(r("kraj_stc")) == "2026-02-09"


def test_dotace_rok_po_uzaverce_jinak_od_zverejneni():
    assert retention.expires(r("dotace_irop"), {"uzaverka": "2026-03-31"}) == "2027-03-31"
    assert retention.expires(r("dotace_mas"), {"vyhlaseno": "2024-12-16"}) == "2025-12-16"
    assert retention.expires(r("dotace_nsa")) == "2027-01-10"


def test_bez_konce_zustava():
    assert retention.expires(r("cenia_eia")) is None


def test_apply_maze_a_loguje_bez_osobnich_udaju(tmp_path):
    store = Store(tmp_path / "data")
    old = {"id": "deska_uzice:1", "source": "deska_uzice", "title": "Smlouva – Jan Novák",
           "published": "2026-01-01", "sieve": "deska_okolni_obce", "obce": []}
    new = {**old, "id": "deska_uzice:2", "published": "2026-11-20"}
    store.add("2026-01", old, "text s osobními údaji")
    store.add("2026-11", new, "")
    verdicts = {"deska_uzice:1": {"v": "nesouvisi", "anon": "Smlouva – [osoba]"}}
    n = retention.apply(store, verdicts, today=date(2026, 11, 29), data_dir=tmp_path / "data")
    assert n == 1
    assert [x["id"] for x in store.all_records()] == ["deska_uzice:2"]
    assert store.text_of("deska_uzice:1") == "" and "deska_uzice:1" not in verdicts
    log = json.loads((tmp_path / "data" / "log.json").read_text("utf-8"))
    assert log[0]["nazev"] == "Smlouva – [osoba]" and "Novák" not in json.dumps(log, ensure_ascii=False)
