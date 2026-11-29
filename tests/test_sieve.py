"""Hrubé síto: má propustit vše, co může s Dřínovem souviset."""
from collector import sieve

DRINOV, LITVINOV = 534773, 567256


def rec(source="desu", title="Oznámení", obce=()):
    return {"id": "x:1", "source": source, "title": title, "obce": list(obce)}


def test_obec_drinova():
    assert sieve.sieve(rec(obce=[DRINOV]), "") == "obce_drinova"


def test_cele_zdroje():
    assert sieve.sieve(rec(source="kralupy"), "") == "orp_kralupy"
    assert sieve.sieve(rec(source="deska_uzice"), "") == "deska_okolni_obce"
    assert sieve.sieve(rec(source="dotace_irop"), "") == "dotace"


def test_volna_zminka_v_textu():
    assert sieve.sieve(rec(), "stavba v k. ú. Úžice u Kralup") == "text_obce_drinova"
    assert sieve.sieve(rec(), "areál u Kralup n. Vlt.") == "text_obce_drinova"


def test_jine_misto_stejneho_jmena():
    assert sieve.sieve(rec(), "Kralupy u Chomutova, Úžice u Kutné Hory") is None


def test_okoli_15_km_pridavnym_jmenem():
    assert sieve.sieve(rec(source="sz_zakazky", title="Rekonstrukce nelahozeveských tunelů"), "") == "text_okoli_15km"


def test_vzdaleny_zamer_neprojde():
    assert sieve.sieve(rec(obce=[LITVINOV], title="Přeložka vedení"), "Litvínov") is None
