# Otevřené body – kde příště navázat

Stav k 29. 11. 2026 večer. Web: https://www.jansevic.cz/radar-drinov/

Na webu je 477 záznamů: 46 souvisí, 16 k ověření, 415 zamítnutých, žádný neověřený.
Sběr běží každou noc ve 3:00, aktivní zdroje fungují bez chyb.

## 1. Co opravit jako první

- **Uzávěrky starších dotačních výzev chybí** (zjištěné jen u 2 z 64). Texty se
  neukládají a výzvy z hlídaných webů (OPŽP, NPŽP, IROP, NSA, MV – hasiči, MAS) nemají
  přílohy, ze kterých by se text dal znovu stáhnout – kontrola starších výzev tak vidí
  jen název. Oprava: v `collector/llm.py` (`fetch_text`) u záznamů bez příloh stáhnout
  znovu stránku výzvy (`url`), pak spustit kontrolu historie jen pro `dotace`.
  U nových výzev se uzávěrka zjišťuje správně (text je k dispozici při sběru).
- **Ověřit výsledek jednorázového znovunačtení** (běh spuštěný 29. 11. ve 22:51):
  desky obcí a kraje mají mít čitelné názvy místo názvů souborů (teď ještě 5 názvů
  končí na .pdf) a výzvy datum vyhlášení. Když něco nesedí, upravit pravidla
  v `collector/sources/edesky.py` (`_readable`, `_first_line`).

## 2. Zdroje, které zatím nefungují

| Zdroj | Problém | Možné řešení |
|---|---|---|
| ŘSD – úřední deska | web blokuje servery mimo ČR (GitHub Actions běží v USA) | ověřit, zda desku nemá edesky.cz (jako Středočeský kraj); jinak self-hosted runner v ČR |
| Správa železnic – úřední deska | firewall odmítá automatický přístup („Request Rejected“), certifikát je vyřešený | edesky.cz; nebo požádat SŽ o přístup či otevřená data |
| Ministerstvo dopravy – úřední deska | ochrana proti robotům | edesky.cz; obcházet ochranu nebudeme |
| Státní pozemkový úřad – úřední deska | web vracel chybu 504 | zkusit znovu; případně edesky.cz |
| SZIF (zemědělské a venkovské dotace) | ochrana F5 blokuje přístup | výzvy SZP pro Dřínov zatím pokrývá MAS Kralupsko |
| SFDI (chodníky, cyklostezky) | server odpovídá 403 | ručně nebo přes jiný zdroj (dotační portály) |

Self-hosted runner = počítač nebo NAS v ČR (např. na obecním úřadě), který by blokované
zdroje sbíral místo GitHubu. Zdarma, ale musí trvale běžet.

## 3. Zdroje, které fungují, ale chtějí doladit

- **Středočeský kraj (edesky.cz):** síto propouští asi třetinu dokumentů kraje – pravidlo
  „velká stavba do 40 km“ chytá i usnesení o nečinnosti stavebních úřadů apod. Stojí to
  limity předplatného; zvážit hledání témat jen v názvu dokumentu.
- **Desky obcí (edesky.cz):** u skenů s chybami rozpoznávání textu zůstávají názvy
  nepřesné („Hill J'r Veřejnoprávní smlouva…“). Dokonale opravit nejde.
- **Dotace z hlídaných webů:** datum zveřejnění se bere z webu výzvy jen tam, kde ho
  uvádí (MAS u SZP ano, u IROP a OP TAK ne); jinak ho zjišťuje Claude z textu.
- **ÚZSVM, CENIA, zakázky SŽ:** záznamy bez známého konce platnosti se nemažou –
  časem porostou. Zvážit pravidlo (např. 2 roky od zveřejnění).

## 4. Kontrola přes Claude (kvalita)

- **Projít záložku Zamítnuté** (415 záznamů) – aspoň vzorek, jestli tam nepropadlo
  něco souvisejícího. Podle chyb doladit `config/llm_prompt.md`.
- **Nezávislá testovací sada.** Zadání je laděné na `tools/eval/testset.json` (34/34)
  a měřené na stejné sadě, takže výsledek je optimistický. Druhá sada 20–30 nových
  záznamů ukáže skutečnou přesnost (`tools/eval/compare.py`).
- **Starší verdikty mají starší verzi zadání.** Denní běh kontroluje jen nové záznamy;
  starší se znovu zkontrolují jen ručně (Actions → Run workflow → „kolik starších“,
  případně jen pro zdroj, např. `dotace`).
- **Anonymizace se nekontroluje.** Anonymizovaný název v logu a důvod zamítnutí
  vytváří Claude podle pokynu; automatická kontrola, že tam nejsou jména, zatím není.
- 236 záznamů, kterým vypršela lhůta dřív, než je Claude zkontroloval, je v logu
  (`log.json`) bez názvu a jako „neověřeno“.

## 5. E-maily

- **Zatím nikomu nic nechodí** – `config/subscriptions.json` je prázdný.
  1. ověřit v GitHub Secrets `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
     `SMTP_FROM` a `SUBSCRIPTIONS_PRIVATE_KEY`,
  2. zašifrovat adresu `python tools/encrypt_email.py adresa@example.cz` a přidat odběr,
  3. **odeslání zatím nebylo vyzkoušené naostro** – po prvním odběru zkontrolovat doručení.
- Vzhled e-mailu neodpovídá webu (P3) – sjednotit barvy, štítky stavu a „Uzavřeno“.

## 6. Web

- Tmavý režim je připravený, ale vypnutý (zakomentovaný blok v `web/style.css`).
- Návrhy vzhledu: plátno „Radar obce Dřínov – návrhy vzhledu“ na claude.ai
  (vybraná varianta P3 · Tlumená zelená).

## 7. Rozhodnutí, která zbývají

- **Nabídnout nástroj obci jako oficiální službu?** Pak by mohl nést obecní vzhled
  a znak (se souhlasem obce podle § 34b zákona o obcích), ideálně pod obecní doménou.
  Návrh ve stylu obce je připravený na plátně (C × Dřínov).
- **Další desky přes edesky.cz** – zvážit Chvatěruby, Postřižín, Všestudy, Kralupy
  (deska města, nejen MěÚ).
- **Zveřejnění webu** – zatím ho zná jen ten, kdo má odkaz; rozhodnout, zda ho šířit
  občanům (zpravodaj, web obce, sociální sítě).

## Jak pokračovat

- Ruční spuštění: GitHub → Actions → *Radar Dřínov – sběr a web* → *Run workflow*.
- Testy: `python -m pytest -q` (běží i na GitHubu při každém pushi).
- Popis fungování, zdrojů a pravidel: `README.md`.
