# Radar obce Dřínov

Vlastní náhrada služby GovRadar pro obec Dřínov (okres Mělník, ORP Kralupy n. Vlt.).
Sleduje úřední desky a portály, vybere záznamy, které se Dřínova týkají, a posílá
je e-mailem. Běží zdarma na GitHubu: sběr obstarává GitHub Actions, web GitHub Pages.
Ke kontrole souvislosti se používá Claude přes předplatné.

**Web:** https://www.jansevic.cz/radar-drinov/
(adresa `jansevic.github.io/radar-drinov/` na něj přesměrovává).

## Jak to funguje

1. **Sběr.** Každý den ve 3:00 stáhne GitHub Action (`.github/workflows/radar.yml`) nové
   záznamy ze všech zdrojů. U každého přečte i text příloh (PDF, DOCX, ODT) a rozpozná
   zmíněné obce. Rozpoznává všech ~6 250 obcí ČR a zohledňuje skloňování, katastry
   a obce stejného jména.
2. **Hrubé síto** (`collector/sieve.py`). Propustí vše, co by mohlo s Dřínovem souviset,
   i za cenu nesouvisejících záznamů. Zbytek zahodí.
3. **Kontrola přes Claude** (`collector/llm.py`). Jazykový model posoudí každý záznam,
   který prošel sítem, a vrátí jeden z verdiktů:
   **souvisí**, **nejisté** (ověřit ručně), nebo **nesouvisí** s krátkým důvodem.
   Zadání pro model je v `config/llm_prompt.md`, upravit ho můžete přímo tam.
   Verdikty se ukládají do `verdicts.json` ve větvi `data`.
4. **Web** má dvě záložky:
   - **Dřínov**: související záznamy, nejisté s příznakem a dosud neověřené;
   - **Zamítnuté**: záznamy, které model vyhodnotil jako nesouvisející, i s důvodem.

   Filtrovat lze hledáním v názvu, obdobím a zdroji.
5. **E-mail.** Chodí do něj nové související a nejisté záznamy. Bez kontroly
   (chybí token) chodí všechno ze síta s označením „neověřeno“.

### Hrubé síto – kdy záznam projde

V tomto pořadí; první pravidlo, které platí, se uvede u záznamu na webu:

- rozpoznaná obec předvolby Dřínov. To je Dřínov, sousedé katastrem (Hostín u Vojkovic,
  Vojkovice, Zlosyň, Újezdec, Úžice), Kralupy nad Vltavou, Kozomín a Odolena Voda
  (seznam je v `config/drinov.json`);
- jakýkoli záznam z úřední desky MěÚ Kralupy (ORP) a z desek obcí v okolí, každá dotační
  výzva a každá koncepce SEA;
- volná zmínka těchto 9 obcí v textu v jakémkoli tvaru, včetně přídavných jmen
  (kralupský, odolenovodský) a zkratek (Kralupy n. Vlt.);
- obec do 15 km od Dřínova, rozpoznaná nebo jako volná zmínka jednoznačného
  názvu či přídavného jména (nelahozeveský, mělnický);
- DESÚ, CENIA EIA, ŘSD a deska SŽ: záměr s obcí do 40 km;
- zakázky Správy železnic s obcí do 25 km; VRT RS 4 nebo tratě 072, 090, 092, 095, 096;
- desky krajů a zakázky SŽ: obec do 40 km a téma velké stavby (D8, D0, VRT, ZÚR,
  přeložka, vedení VVN/ZVN, těžba, skládky, spalovny, FVE, větrníky, logistika…);
- ZÚR Středočeského kraje v názvu dokumentu;
- nabídka ÚZSVM s obcí do 15 km.

Praha se do vzdáleností nepočítá, protože se objevuje skoro v každé adrese.

### Co model považuje za související

Podrobně to popisuje `config/llm_prompt.md`, ve zkratce:

1. území Dřínova a bezprostředních sousedů;
2. větší záměry v Kralupech, Odoleně Vodě a nejbližším okolí s dopadem za hranice obce;
3. velké dopravní a liniové stavby přímo u Dřínova (D8 Zdiby – Úžice, D0, nová vedení);
4. obec Dřínov je účastníkem řízení;
5. dotace, o kterou může malá obec reálně žádat;
6. nabídka státního majetku (ÚZSVM) v Dřínově a u bezprostředních sousedů.

Zmínka jen v adrese, obec stejného jména jinde v ČR, záměry v jiných obcích, opravy
stávajících tratí, koncepce bez konkrétního opatření a vnitřní agenda obcí se zamítnou.

Zadání se ladí na testovací sadě `tools/eval/testset.json` (záznamy ručně označené
A/N/?). Srovnání modelů: `LLM_LOCAL=1 python tools/eval/compare.py --data data sonnet:high opus:medium`.

## Osobní údaje a mazání

Dokumenty z úředních desek obsahují jména a adresy. Obec je smí zveřejnit jen na dobu
vyvěšení, proto:

- **Texty dokumentů se neukládají.** Existují jen během nočního běhu v dočasném souboru
  `data.texty.json` mimo repozitář. Když je text později potřeba (třeba po změně zadání),
  stáhne se znovu z originálu, pokud ještě visí.
- **Web ukazuje jen název, důvod a odkaz na originál** na webu úřadu.
- **Záznamy se mažou po skončení lhůty** (`collector/retention.py`):
  - po konci vyvěšení nebo platnosti, pokud ho zdroj uvádí (DESÚ, Ústecký kraj, MěÚ Kralupy, ÚZSVM);
  - u desek přes edesky.cz 30 dní od vyvěšení;
  - kde konec neznáme (CENIA, zakázky SŽ, dotace), záznam zůstává.
- **Anonymizovaný log za rok** (`log.json`): datum, zdroj, obce, verdikt a název bez
  osobních údajů. Anonymizovaný název vytvoří Claude při kontrole, bez kontroly se název
  neuvádí. Položky starší než rok se mažou.
- **Větev `data` drží jen poslední stav** (jeden commit, přepisuje se), takže smazané
  záznamy nezůstávají v historii gitu.
- Důvody zamítnutí neobsahují jména fyzických osob (pokyn v zadání pro Claude).

Přehled je **neoficiální**. Připravil ho zastupitel obce a nejde o stránky obce, což web
uvádí v patičce.

## Sledované zdroje

| Zdroj | Stav | Poznámka |
|---|---|---|
| DESÚ – úřední deska | ✅ | v GovRadaru |
| CENIA – EIA záměry | ✅ | v GovRadaru; obce z údaje „Umístění“ záměru |
| Středočeský kraj – úřední deska | ✅ | v GovRadaru; přes agregátor **edesky.cz** (web kraje blokuje servery mimo ČR) |
| Ústecký kraj – úřední deska | ✅ | v GovRadaru; otevřená data (OFN) |
| Správa železnic – veřejné zakázky | ✅ | v GovRadaru; XML export profilu zadavatele |
| ŘSD – úřední deska | ⛔ | **web blokuje servery mimo ČR** |
| Správa železnic – úřední deska | 🔧 | chybějící certifikát jsme doplnili (`config/geotrust_ev_rsa_ca_g2.pem`); firewall webu ale odmítá automatický přístup |
| Ministerstvo dopravy – úřední deska | 🔧 | web je chráněný proti robotům |
| CENIA – SEA koncepce | ✅ | |
| MěÚ Kralupy n. Vlt. (ORP, stavební úřad) | ✅ | ORP pro Dřínov |
| Státní pozemkový úřad – úřední deska | 🔧 | web SPÚ momentálně nefunguje (chyba 504) |
| SFŽP – dotační výzvy | ✅ | finanční nástroje, půjčky, Modernizační fond, EUA |
| OPŽP – výzvy | ✅ | odpady, voda, kanalizace, protipovodňová opatření, energie |
| Národní program Životní prostředí | ✅ | |
| IROP – výzvy | ✅ | školy, cyklostezky, hasiči, památky, eGovernment |
| MMR – národní dotace | ✅ | nové programy a výzvy |
| Národní sportovní agentura | ✅ | investiční i neinvestiční výzvy |
| MV/HZS – dotace pro jednotky hasičů obcí | ✅ | |
| MAS Kralupsko – výzvy | ✅ | IROP, OP TAK a SZP pro území MAS |
| SZIF (zemědělství, venkov) | 🔧 | web blokuje automatický přístup (ochrana F5); výzvy SZP pro Dřínov pokrývá MAS Kralupsko |
| SFDI (chodníky, cyklostezky) | 🔧 | server odmítá automatický přístup (403) |
| ÚZSVM – nabídka majetku pro obce | ✅ | |
| Úřední desky obcí v okolí | ✅ | přes **edesky.cz**: Dřínov, Úžice, Vojkovice, Zlosyň, Kozomín, Hostín u Vojkovic, Újezdec, Odolena Voda, Nelahozeves, Veltrusy |

Desky přes edesky.cz: seznam dokumentů z RSS desky (posledních 100), text dokumentu
z veřejného `edesky.cz/dokument/<id>.txt` (nejvýš 1 požadavek za sekundu; přílohy
z `/attachments/`, které robots.txt zakazuje, nestahujeme). Odkazy na přílohy vedou na
web úřadu. Desku další obce přidáte řádkem v `OBCE` v `collector/sources/edesky.py`
(id desky je v adrese `edesky.cz/desky/<id>`).

## Nastavení (jednorázově)

1. **GitHub Pages:** Settings → Pages → Source: *GitHub Actions*.
2. **Token pro Claude:** na svém počítači spusťte `claude setup-token`. Vznikne
   dlouhodobý token pro vaše předplatné Claude. Uložte ho do Settings → Secrets and
   variables → Actions → *New repository secret* jako `CLAUDE_CODE_OAUTH_TOKEN`.
   Bez tokenu web i e-maily fungují dál, jen bez kontroly (záznamy jsou „neověřeno“).
   Model a úsilí se dají změnit proměnnými repozitáře (záložka *Variables*):
   `LLM_MODEL` (výchozí `sonnet`) a `LLM_EFFORT` (výchozí `high`).
3. **Klíč pro šifrování e-mailů:** secret `SUBSCRIPTIONS_PRIVATE_KEY` s celým obsahem
   soukromého klíče, včetně řádků `-----BEGIN/END PRIVATE KEY-----`. Veřejný klíč je
   v `config/public_key.pem`. Nový pár vytvoří `python tools/generate_keys.py klic.pem`;
   dosavadní odběry pak ale přestanou jít dešifrovat.
4. **SMTP**, tedy odkud se e-maily posílají: secrets `SMTP_HOST`, `SMTP_PORT`
   (výchozí 587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` a volitelně
   `SMTP_SECURITY` (`starttls` jako výchozí, `ssl` nebo `none`).

## Přidání e-mailového odběru

1. Zašifrujte adresu: `python tools/encrypt_email.py starosta@example.cz`.
   Ve veřejném repozitáři pak zůstane nečitelná.
2. Do pole `subscriptions` v `config/subscriptions.json` přidejte položku:
   `{"id": "starosta", "name": "Obec Dřínov", "frequency": "denne", "email": "enc:…"}`.
   Pole `frequency` může být `ihned`, `denne`, nebo `tydne` (v pondělí).

Sběr běží jednou denně kolem 3:07, takže „ihned“ i „denně“ chodí hned po něm.
GitHub plánované běhy při vytížení odkládá, takže běh může proběhnout i o několik
hodin později. Když nic nového není, e-mail se nepošle.

## Ruční spuštění a historie

Actions → *Radar Dřínov – sběr a web* → *Run workflow*:

- **Zkušební běh:** nic se neuloží, neodešle ani nenasadí.
- **Doplnit historii od data** (např. `2025-11-29`): DESÚ z archivu, CENIA,
  Ústecký kraj a zakázky SŽ za zadané období, ÚZSVM všechny aktuální nabídky.
  Doplněné záznamy se e-mailem neposílají.
- **Kontrola přes Claude – kolik starších záznamů:** běžně se kontrolují jen nové
  záznamy. Starší, dosud nezkontrolované záznamy projdou kontrolou až tady, a to po
  zadaném počtu (od nejnovějších). Při změně `config/llm_prompt.md` se dají starší
  záznamy stejně tak zkontrolovat znovu.

## Lokální spuštění

```bash
pip install -r requirements.txt
python -m collector.main --data data
LLM_LOCAL=1 python -m collector.llm --data data --no-email   # s přihlášeným `claude`
tools/build_site.sh data _site && python -m http.server -d _site 8000
python -m pytest -q                               # testy (běží i na GitHubu při každém pushi)
```

Číselník obcí a sousedů Dřínova z RÚIAN se obnoví příkazem
`python tools/build_municipalities.py`.
