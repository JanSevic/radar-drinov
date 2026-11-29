# Otevřené body – kde příště navázat

Stav k 29. 11. 2026. Web: https://www.jansevic.cz/radar-drinov/

## 1. Zdroje, které zatím nefungují

| Zdroj | Problém | Možné řešení |
|---|---|---|
| ŘSD – úřední deska | web blokuje servery mimo ČR (GitHub Actions běží v USA) | ověřit, zda desku nemá edesky.cz (jako Středočeský kraj); jinak self-hosted runner v ČR |
| Správa železnic – úřední deska | firewall odmítá automatický přístup („Request Rejected“), certifikát už je vyřešený | edesky.cz; nebo požádat SŽ o přístup či otevřená data |
| Ministerstvo dopravy – úřední deska | ochrana proti robotům | edesky.cz; obcházet ochranu nebudeme |
| Státní pozemkový úřad – úřední deska | web vracel chybu 504 | zkusit znovu; případně edesky.cz |
| SZIF (zemědělské a venkovské dotace) | ochrana F5 blokuje přístup | výzvy SZP pro Dřínov zatím pokrývá MAS Kralupsko |
| SFDI (chodníky, cyklostezky) | server odpovídá 403 | ručně nebo přes jiný zdroj (např. dotační portály) |

Self-hosted runner = počítač nebo NAS v ČR (např. na obecním úřadě), který by tyto zdroje
sbíral místo GitHubu. Zdarma, ale musí běžet.

## 2. Kontrola přes Claude (kvalita)

- **Projít záložku Zamítnuté** (asi 435 záznamů) – aspoň vzorek, jestli tam nepropadlo
  něco souvisejícího. Podle chyb doladit `config/llm_prompt.md`.
- **Nová testovací sada pro ověření.** Zadání je laděné na sadě `tools/eval/testset.json`
  (34/34), ale na stejné sadě, takže výsledek je optimistický. Druhá, nezávislá sada
  (20–30 nových záznamů) by ukázala skutečnou přesnost.
- **Starší verdikty mají starší verzi zadání.** Denní běh kontroluje jen nové záznamy;
  starší se znovu zkontrolují jen ručně (Actions → Run workflow → „kolik starších“,
  případně jen pro zdroj, např. `dotace`).
- **Šum ze Středočeského kraje:** od doby, kdy se čte text dokumentů, propouští síto
  z desky kraje asi třetinu dokumentů (pravidlo „velká stavba do 40 km“ chytá např.
  usnesení o nečinnosti stavebních úřadů). Stojí to limity předplatného – zvážit
  zpřísnění pravidla jen na název dokumentu.
- **Anonymizace se nekontroluje.** Anonymizovaný název v logu a důvod zamítnutí
  vytváří Claude podle pokynu; žádná automatická kontrola, že tam opravdu nejsou jména,
  zatím není.

## 3. E-maily

- **Zatím nikomu nic nechodí** – `config/subscriptions.json` je prázdný.
  1. ověřit, že jsou v GitHub Secrets nastavené `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
     `SMTP_PASSWORD`, `SMTP_FROM` (a `SUBSCRIPTIONS_PRIVATE_KEY`),
  2. zašifrovat adresu `python tools/encrypt_email.py adresa@example.cz` a přidat odběr,
  3. **odeslání zatím nebylo vyzkoušené naostro** – po prvním odběru zkontrolovat doručení.
- Vzhled e-mailu neodpovídá novému webu (P3) – sjednotit barvy a štítky stavu.

## 4. Web

- Řadit lze jen podle data (kvůli seskupení po měsících). Případně přidat řazení podle
  zdroje nebo stavu.
- Filtr stavu nemá volbu „Uzavřeno“ (u dotací).
- Některé dokumenty z desek obcí mají jako název jen useknutý název souboru
  (např. „Upozorneni k odstraneni a okle“) – tak je obec sama zveřejnila; šlo by
  nahradit prvním řádkem textu dokumentu.
- U výzev MAS Kralupsko není známé datum zveřejnění, používá se datum prvního stažení
  (ovlivňuje mazání „rok od zveřejnění“, když chybí uzávěrka).
- Tmavý režim web nemá.

## 5. Úklid kódu

- Pozůstatky obecného nástroje pro všechny obce: předvolba „Všechno“ v
  `config/presets.json`, klíčová slova (`vocabulary`, pole `kw`), `config/govradar_kd8.json`,
  šablony na plátně. Web je už nepoužívá – smazat, ať je kód přehlednější.
- Název workflow „Obecní radar – sběr a web“ přejmenovat na „Radar Dřínov“.
- Chybí automatické testy (rozpoznávání obcí, síto, mazání po lhůtě).
- Cloudové prostředí Claude se pořád jmenuje `municipal-info-tracking` – případně přejmenovat.

## 6. Rozhodnutí, která zbývají

- **Nabídnout nástroj obci jako oficiální službu?** Pak by mohl nést obecní vzhled
  a znak (se souhlasem obce podle § 34b zákona o obcích), ideálně pod obecní doménou.
  Návrh ve stylu obce je připravený na plátně (C × Dřínov).
- **Odolena Voda** byla přidána mezi desky obcí bez výslovného pokynu (je v seznamu obcí
  Dřínova) – potvrdit, nebo odebrat (jeden řádek v `collector/sources/edesky.py`).
- **Další desky přes edesky.cz** – např. Veltrusy a Nelahozeves už jsou; zvážit Chvatěruby,
  Postřižín, Všestudy, Kralupy (deska města, nejen MěÚ).
- **Zveřejnění webu** – zatím ho zná jen ten, kdo má odkaz; rozhodnout, zda ho šířit
  občanům (zpravodaj, web obce, sociální sítě).

## 7. Jak pokračovat

- Návrhy vzhledu: plátno „Radar obce Dřínov – návrhy vzhledu“ na claude.ai
  (vybraná varianta P3 · Tlumená zelená).
- Ruční spuštění: GitHub → Actions → *Obecní radar – sběr a web* → *Run workflow*.
- Popis fungování, zdrojů a pravidel: `README.md`.
