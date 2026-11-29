"""Rozpoznávání obcí v textu – případy, na kterých se dřív chybovalo."""
from collector import matching

DRINOV, UZICE, UZICE_KH = 534773, 535257, 534510
VOJKOVICE, HOSTIN = 535290, 531928
LITVINOV = 567256
CISTA = {577944, 535630, 541699}
ORP_KRALUPY = matching.territory({"orp": ["Kralupy nad Vltavou"]})


def find(text, prefer=("Mělník",), allowed=None):
    return set(matching.find_obce(text, list(prefer), allowed))


def test_sklonovani():
    assert DRINOV in find("Stavba se nachází v Dřínově u Kralup.")
    assert DRINOV in find("Obec Dřínovem prochází silnice.")


def test_obec_stejneho_jmena_podle_okresu():
    found = find("Rozhodnutí o umístění stavby v obci Úžice, okres Mělník.")
    assert UZICE in found and UZICE_KH not in found


def test_obec_stejneho_jmena_podle_uzemi_zdroje():
    found = find("Novostavba rodinného domu, Úžice", prefer=("Mělník",), allowed=ORP_KRALUPY)
    assert found == {UZICE}


def test_postovni_adresa_se_nepocita():
    assert UZICE not in find("Žadatel: ABC s.r.o., Hlavní 12, 277 45 Úžice. Stavba v obci Brno.")


def test_zacatek_vety_neni_obec():
    assert not (find("Čistá dešťová kanalizace bude napojena na stoku.") & CISTA)


def test_katastr_patri_obci():
    assert LITVINOV in find("Pozemky v k. ú. Záluží u Litvínova", prefer=("Most",))


def test_obec_uvnitr_delsiho_nazvu():
    found = find("Veřejná vyhláška obce Hostín u Vojkovic")
    assert HOSTIN in found and VOJKOVICE not in found


def test_vzdalenost_bez_prahy():
    assert matching.near([UZICE], DRINOV, 15)
    assert not matching.near([LITVINOV], DRINOV, 40)


def test_klicova_slova():
    assert matching.find_keywords("Stavba RS 4 VRT", ["RS 4", "VRT"]) == ["RS 4", "VRT"]
    assert matching.find_keywords("prodej vrtaček", ["VRT"]) == []          # zkratka jen jako celé slovo
    assert matching.find_keywords("transevropské sítě", ["transevropsk"]) == ["transevropsk"]
