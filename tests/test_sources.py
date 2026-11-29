"""Zpracování zdrojů bez sítě: názvy z desek přes edesky.cz, data vyhlášení výzev, úložiště."""
import json

from collector import llm
from collector.sources import edesky, watch
from collector.store import Store


def test_nazev_souboru_se_ocisti():
    assert edesky._clean("Babčák,RD 437-10 Úžice (732 kB)") == "Babčák,RD 437-10 Úžice"
    assert edesky._clean("VKM-vyhled-2027-2029-navrh.pdf") == "VKM vyhled 2027 2029 navrh"
    assert edesky._readable("Přístupová komunikace k pískovně Dušníky-Vojkovice", "", "") == \
        "Přístupová komunikace k pískovně Dušníky-Vojkovice"


def test_useknuty_nazev_z_textu():
    text = "Obec Dřínov, 277 45 Dřínov\nZÁPIS\nze zasedání zastupitelstva obce Dřínov ze dne 3.11.2026"
    assert edesky._readable("zápis č. 2.pdf", "", text) == "Zápis ze zasedání zastupitelstva obce Dřínov ze dne 3.11.2026"
    assert edesky._readable("VKM_výhled ...řejnění.pdf", "",
                            "Návrh střednědobého výhledu rozpočtu Svazku VKM na roky 2027 - 2029") \
        == "Návrh střednědobého výhledu rozpočtu Svazku VKM na roky 2027 - 2029"


def test_z_textu_se_nebere_jmeno_ani_adresa():
    assert edesky._first_line("Ing. Jan Šefl / l. 859\nPalackého nám. 1\nM ě s t s k ý ú ř a d") == ""


def test_datum_vyhlaseni_vyzvy():
    assert watch.announced("… vyhlášení výzvy 16.12.2024 …") == "2024-12-16"
    assert watch.announced("Datum vyhlášení: 1. 2. 2026") == "2026-02-01"
    assert watch.announced("bez data") == ""


def test_datum_od_claude_jen_iso():
    assert llm._iso("2026-03-31") == "2026-03-31"
    assert llm._iso("31. 3. 2026") == "" and llm._iso("") == ""


def test_texty_se_neukladaji_do_dat(tmp_path):
    data = tmp_path / "data"
    store = Store(data)
    store.add("2026-11", {"id": "a:1", "source": "desu", "title": "T", "published": "2026-11-01"}, "tajný text")
    store.flush()
    stored = "".join(p.read_text("utf-8") for p in data.rglob("*.json"))
    assert "tajný text" not in stored and not (data / "fulltext").exists()
    assert json.loads((tmp_path / "data.texty.json").read_text("utf-8")) == {"a:1": "tajný text"}
    assert Store(data).text_of("a:1") == "tajný text"      # další krok téhož běhu text najde
