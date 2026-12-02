# Ruční obchodování opcí přes TWS

Webová aplikace pro **ruční** nákup a prodej amerických akciových opcí přes
Interactive Brokers TWS API. Obchodník zadá ticker, množství a směr; program
sám vybere expiraci i strike podle aktuální ceny podkladu a nabídne tlačítka
pro nákup a prodej za konkrétní cenu z kotace.

Aplikace **nezadává žádné automatické cíle ani stop-lossy**. Každý příkaz
vzniká výhradně stiskem tlačítka.

---

## Obsah

- [Co aplikace dělá](#co-aplikace-dělá)
- [Instalace a spuštění](#instalace-a-spuštění)
- [Nastavení TWS](#nastavení-tws)
- [Ovládání](#ovládání)
  - [Hlavička](#hlavička)
  - [Zadání a náhled kontraktu](#zadání-a-náhled-kontraktu)
  - [Nákup](#nákup)
  - [Prodej a runner](#prodej-a-runner)
  - [Rozpor prémie s podkladem](#rozpor-prémie-s-podkladem)
  - [Úklid přehledu](#úklid-přehledu)
  - [Přecenění příkazu, kterému utekl trh](#přecenění-příkazu-kterému-utekl-trh)
  - [Ochrana proti druhému příkazu](#ochrana-proti-druhému-příkazu)
- [Přehled výsledků](#přehled-výsledků)
  - [Dlaždice Z účtu](#dlaždice-z-účtu)
- [Výběr expirace a strike](#výběr-expirace-a-strike)
  - [Limit ceny opce a minimální delta](#limit-ceny-opce-a-minimální-delta)
  - [Vyhnutí se obsazenému kontraktu](#vyhnutí-se-obsazenému-kontraktu)
- [Výsledek pozice](#výsledek-pozice)
- [Konfigurace](#konfigurace)
- [Obnova po restartu](#obnova-po-restartu)
- [Struktura projektu](#struktura-projektu)
- [Testy](#testy)
- [Omezení](#omezení)

---

## Co aplikace dělá

1. Zadáte **ticker**, **množství** kontraktů a zvolíte **CALL / PUT**.
2. Program načte z TWS cenu podkladu, vybere expiraci a strike a ověří,
   že takový opční kontrakt v TWS existuje. Zobrazí jeho kotaci BID/ASK,
   střed trhu, spread, deltu a odhad nákladů.
3. Tlačítky **Koupit za ASK** nebo **Koupit za MID** zadáte limitní nákupní
   příkaz.
4. Po nakoupení nabídne pozice tlačítka pro prodej: celé pozice, její
   základní části (v trhu zůstane **runner**), nebo pevného počtu 1, 2 či 3
   kontraktů.

Všechny příkazy jsou limitní. Cena se bere z aktuální kotace v okamžiku
stisku tlačítka a zaokrouhluje se na minimální tik kontraktu.

---

## Instalace a spuštění

Vyžaduje **Python 3.11 nebo novější** a běžící **TWS** (nebo IB Gateway)
**ve verzi 10.51 nebo novější** s povoleným API. Aplikace používá knihovnu
`ib_async` 3, která mluví s TWS už jen protokolem protobuf - ke starší TWS
se nepřipojí (IBKR od prosince 2026 starší verze pro API stejně nepovoluje).

Kdo má virtuální prostředí `.venv` ze starší verze aplikace (s `ib_async` 2),
musí závislosti jednou ručně aktualizovat - spouštěcí skript je instaluje jen
při zakládání prostředí:

```bash
.venv/bin/pip install --upgrade -r requirements.txt          # macOS / Linux
.venv\Scripts\pip.exe install --upgrade -r requirements.txt  # Windows
```

**macOS / Linux**

```bash
./run.sh
```

**Windows**

```bat
run.bat
```

Skript při prvním spuštění založí virtuální prostředí `.venv`, doinstaluje
závislosti z `requirements.txt` a aplikaci spustí. Rozhraní pak běží na
<http://127.0.0.1:8081>.

Případné přepínače se předávají aplikaci:

| Přepínač | Význam |
| --- | --- |
| `--no-connect` | nepřipojovat se k TWS při startu (spojení lze navázat tlačítkem v hlavičce) |
| `--verbose` | podrobné logování včetně komunikace knihovny `ib_async` |
| `-c CESTA`, `--config CESTA` | jiný konfigurační soubor než `config.yaml` |

Při prvním spuštění se z `config.example.yaml` vytvoří `config.yaml`.
Upravujte `config.yaml`; šablona slouží jen jako komentovaný vzor.

---

## Nastavení TWS

V TWS: **File → Global Configuration → API → Settings**

- zaškrtnout *Enable ActiveX and Socket Clients*,
- ověřit **Socket port** (7497 papírový účet, 7496 ostrý; IB Gateway 4002 / 4001)
  a zapsat jej do `connection.port` - šablona `config.example.yaml` má
  předvyplněno 7496,
- `connection.client_id` musí být jiné než u ostatních aplikací připojených
  ke stejné TWS,
- `connection.readonly: true` aplikaci zakáže zadávat příkazy (jen sledování).

Bez odběru tržních dat pro opce zůstane kotace prázdná a nákup skončí
chybovou hláškou - limitní cenu totiž není z čeho spočítat. Tlačítka ve
formuláři přitom zůstávají aktivní (nákup si kontrakt připraví sám), na
kartě pozice se bez kotace nepovolí.

---

## Ovládání

### Hlavička

Vlevo stojí název aplikace, vpravo odpočet do otevření burzy (jen mimo
seanci), přepínač vzhledu, stav spojení s TWS včetně účtu, ukazatel
kvality spojení a tlačítko připojení. Přepínač střídá světlý, tmavý a
automatický vzhled podle systému (ikona „A"), který se sám přepne, když
systém přejde mezi denním a nočním režimem. Volba vzhledu se pamatuje mezi
spuštěními a má přednost před `ui.dark` z konfigurace.

Ukazatel `TWS 2,1 ms · data 0,1 s` říká, že spojení nejen stojí, ale i žije:

- **odezva TWS** je doba, za kterou TWS odpoví na dotaz na aktuální čas.
  Neměří síť k IB - běží-li TWS na tomtéž stroji, je to odezva samotné
  aplikace, tedy známka, že není zatuhlá. Měří se ve vlastním, řidším tempu
  (`ui.latency_interval_sec`, výchozí 5 s), protože jde o skutečný dotaz do
  TWS; nulou se měření vypne.
- **stáří dat** je doba od nejčerstvější kotace ze všech odebíraných
  kontraktů. Bere se nejnovější čas, ne nejstarší - nelikvidní opce se
  aktualizuje zřídka i při zdravém spojení, kdežto stojící maximum znamená,
  že nepřichází nic.

Při odezvě nad 500 ms se ukazatel zvýrazní žlutě; stojící kotace (nad 15 s)
se hlásí jen během seance - mimo obchodní hodiny trh nic neposílá a varování
by svítilo pořád. Bez spojení se ukazatel skrývá.

Za ukazatelem stojí **Order Efficiency Ratio** dne s počtem odeslaných zpráv
(`OER 3,4 · zprávy 57`). Interactive
Brokers za každý obchodní den porovnává, kolik zpráv účet do systému pošle,
s tím, kolik z nich vede k obchodu:

```text
OER = (odeslané příkazy + úpravy + zrušení) / (vyplněné příkazy + 1)
```

IBKR očekává hodnotu nejvýš kolem 20; při vyšší posílá varování a při
opakování omezuje obchodování. IBKR sleduje dvě věci najednou: objem
zpráv a poměr. Při malém objemu se OER prakticky neposuzuje; uvádí se
hranice kolem 500 zpráv denně a zkušenosti obchodníků (200 denně bez
problémů, 2000 už s varováním) tomu odpovídají. Nad touto hranicí je
bezpečné držet OER do 20 - například 2000 zpráv denně vyžaduje zhruba
100 a více vyplněných příkazů. Údaj se proto zvýrazní žlutě, až když
zpráv je víc než 500 a zároveň OER přesáhne 20. Je jen informativní -
aplikace podle něj nic neomezuje.

- **Zprávy** jsou nové příkazy, jejich přecenění (úprava téhož příkazu)
  i zrušení, které tato aplikace do TWS odeslala.
- **Vyplněné příkazy** jsou příkazy aplikace s aspoň jednou exekucí dne;
  částečně vyplněný příkaz se počítá jednou. Seznam exekucí dne pošle TWS
  po připojení, takže se neukládají.
- Den se určuje v časové zóně burzy (`trading.exchange_timezone`); s novým
  dnem se počítadlo zpráv nuluje. Ukládá se do `state.json` spolu s pozicemi,
  takže ho restart během seance nevynuluje.

IBKR počítá poměr za celý účet. Zprávy druhé aplikace nebo příkazy zadané
ručně v TWS aplikace nevidí, proto je vynechává i mezi vyplněnými. Tooltip
nad údajem ukazuje počty, ze kterých poměr vyšel. Bez spojení se skrývá.

Mimo obchodní hodiny se v hlavičce ukazuje odpočet do nejbližšího otevření
burzy (`Otevření trhu za ...`). Časuje se v časové zóně burzy podle voleb
`trading.exchange_timezone`, `exchange_open_time` a `exchange_close_time`,
takže posun letního a zimního času vůči času počítače nehraje roli. Po
zavření a o víkendu míří odpočet na otevření následujícího obchodního dne -
u delších pauz proto vypisuje i počet dní. Svátky ani zkrácené obchodní dny
aplikace nezná. Během seance je odpočet skrytý a obchodování neovlivňuje.
Všechny tři volby se ověřují při načtení konfigurace, takže překlep v názvu
zóny nebo v zápisu času aplikace ohlásí hned při startu.

### Zadání a náhled kontraktu

Kontrakt se hledá po opuštění pole s tickerem, po stisku Enter a po
přepnutí CALL / PUT, aby se do TWS neposílal dotaz po každém napsaném
znaku; změna množství jen přepočítá odhad nákladů a popisky tlačítek.
**Stisk už vybraného směru** (CALL na CALL, PUT na PUT) zadání připraví
znovu - hodí se, když kontrakt mezitím obsadil někdo jiný a strike se má
vybrat podle aktuálního stavu.
Během dotazu do TWS svítí hláška `Načítám data z TWS…`. Náhled ukazuje:

- vybraný kontrakt a počet dní do expirace,
- cenu podkladu a deltu opce (dopočítanou deltu označí `(odhad)`),
- BID / ASK / MID a spread,
- odhad nákladů na zadané množství (počítáno ze středu trhu).

Upozornění se vypisují pod náhledem - například když je spread nad limitem
z konfigurace, když vybraný strike není pro danou expiraci obchodovatelný
a použil se nejbližší dostupný, nebo když se strike posunul kvůli limitu ceny
opce a nesplnil minimální deltu.

Pod formulářem stojí karta **Nastavení** s podstatnými hodnotami
z konfigurace (expirace, strike, runner, limit spreadu, tolerance, přirážky,
prahy rozporu prémie s podkladem a platnost příkazů), aby bylo na první pohled vidět, podle čeho se
kontrakt vybírá a co nabízejí prodejní tlačítka.

### Nákup

| Tlačítko | Limitní cena | Kdy se hodí |
| --- | --- | --- |
| **N ks za ASK** | poptávaná cena (+ volitelná tolerance) | příkaz má projít hned |
| **N ks za MID** | střed trhu | levnější vstup, nemusí se vyplnit |

Na tlačítku je vždy vidět cena, se kterou příkaz do trhu půjde - například
`3 ks za ASK · 3.50`.

### Prodej a runner

Po vyplnění nákupu nabídne karta pozice až pět řádků tlačítek, které se liší
jen množstvím: celá pozice, základní pozice a pevně 3, 2 a 1 ks. U pozice
se třemi kontrakty nakoupenými za 3.20, runnerem 1 ks a kotací BID 3.10 /
ASK 3.20 vypadají takto:

```
BID (3 ks) · 3.10 · -30 USD   MID (3 ks) · 3.15 · -15 USD   ASK (3 ks) · 3.20 · 0 USD   +1 % · 3.23 · +9 USD   +2 % · 3.26 · +18 USD   …
BID (2 ks) · 3.10 · -20 USD   MID (2 ks) · 3.15 · -10 USD   ASK (2 ks) · 3.20 · 0 USD   +1 % · 3.23 · +6 USD   +2 % · 3.26 · +12 USD   …
BID (1 ks) · 3.10 · -10 USD   MID (1 ks) · 3.15 · -5 USD    ASK (1 ks) · 3.20 · 0 USD   +1 % · 3.23 · +3 USD   +2 % · 3.26 · +6 USD    …
```

Na každém tlačítku stojí **limitní cena** a za ní **zisk nebo ztráta**, kterou
prodej za tuto cenu přinese - tedy rozdíl proti nákupní ceně krát sto krát
počet prodávaných kusů, zaokrouhlený na celé dolary. Provize se do něj
nepočítají: prodejní se dopředu nezná, takže číslo vychází čistě z cen,
stejně jako limit vedle něj. Výsledek celé pozice včetně provizí zůstává
v řádku údajů nad tlačítky (`P/L`).

Totéž číslo se zapisuje i do **panelu průběhu**, aby bylo u každého příkazu
vidět, s čím do trhu šel:

```
Prodejní příkaz v trhu: 2 ks za LMT 3.23 (přirážka +1 %), zisk 6 USD, v pozici zbývá runner (1 ks).
Prodejní příkaz přeceněn: 3 ks za LMT 3.00 (BID), ztráta 60 USD.
```

Ve větě nese znaménko slovo (`zisk` / `ztráta`), prodej za nákupní cenu se
hlásí jako `bez zisku i ztráty`. Přirážka se v zápisu píše se slovem
(`přirážka +1 %`), aby bylo zpětně poznat, které tlačítko příkaz zadalo.

Nabídka jde zleva doprava od nejjistějšího vyplnění k nejvyšší ceně: na BID
se prodá hned a zaplatí se celý spread, na MID se čeká na střed trhu, na ASK
se spread naopak inkasuje a přirážky míří ještě výš.

| Řádek | Barva | Co prodá |
| --- | --- | --- |
| první | červená | celou drženou pozici |
| druhý | oranžová | základní pozici, v trhu zůstane runner |
| třetí | světle modrá | tři kontrakty |
| čtvrtý | azurová | dva kontrakty |
| pátý | tyrkysová | jediný kontrakt - pro odprodávání po kusech |

Všechny řádky mají stejně široké sloupce, takže tlačítka téhož druhu leží
přesně nad sebou; co které udělá, říká barva a pořadí řádku. Plnou barvou
svítí jen tlačítko, jehož příkaz leží v trhu (viz přecenění níže). Popisek
začíná druhem ceny (u přirážky procenty, bez počtu kusů - ten je zřejmý
z tlačítek vedle) a pokračuje částkou, se kterou příkaz skutečně půjde do trhu.

Řádek se nezobrazí, pokud by dělal totéž co jiný: u pozice o jednom kontraktu
zbude jen ten první. Řádek s pevným počtem kusů se ukáže, jen když pozice drží
víc kusů, než kolik prodává, a základní pozice nevychází na stejný počet.
U deseti kontraktů s runnerem 1 jsou tak vidět řádky 10, 9, 3, 2 a 1 ks,
u tří kontraktů jen 3, 2 a 1 ks.

**Přirážky** se počítají z vyšší z cen vstup / ASK, zisk na tlačítku je
vždy proti nákupní ceně:

- **Pozice ve ztrátě** (ASK pod nákupní cenou) míří na zisk daný procenty
  z nákupu. Nákup za 2.01 dá při ASK 1.96 s přirážkou +1 % limit 2.03
  a zisk 2 USD za kontrakt.
- **Pozice v zisku** (ASK nad nákupní cenou) staví přirážky nad ASK. Při ASK
  2.16 dá +1 % limit 2.18 a zisk 17 USD. Přirážka nad nákupem by tu ležela
  pod trhem - příkaz by se vyplnil hned za tržní cenu a řada tlačítek by
  po ASK s +15 USD spadla zpět na +2 USD.

Bez kotace zbývá jako základ nákupní cena. Pozor u kontraktů s hrubým
rastrem - je-li tik 0,05 a základ 3,20, vyjde +1 % i +2 % na stejnou cenu
3,25. Skutečná cena i zisk jsou proto vždy napsané na tlačítku.

Nabídku přirážek určuje `trading.sell_markups_pct` v konfiguraci - seznam
procent, ve kterém jsou povolena i desetinná místa:

```yaml
trading:
  # Výchozí nabídka: sedm tlačítek s přirážkou
  sell_markups_pct: [1.0, 2.0, 3.0, 4.0, 5.0, 7.0, 9.0]
  # Jemnější rozestup po půl procentu
  # sell_markups_pct: [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
```

Každá hodnota přidá do řádku jedno tlačítko a pořadí v seznamu je pořadím
tlačítek zleva doprava; prázdný seznam přirážky vypne. Řádek se sloupci
přizpůsobí sám, žádné další místo se kvůli tomu nepřepisuje.

Základní pozice je držené množství snížené o runner (`trading.runner_quantity`,
ve výchozím nastavení 1 kontrakt). Po jejím prodeji zbývá v pozici jen runner
a zůstane jediný řádek, kterým se doprodá - přesně tak, jak má scale-out
fungovat.

### Rozpor prémie s podkladem

Jde-li podklad od vstupu ve prospěch opce - u **CALL nahoru, u PUT dolů** -
a prémie opce přesto **klesá**, opce podklad nesleduje. Typicky ji rozpouští
časový rozpad nebo pokles implikované volatility a další pohyb podkladu ji
nemusí zachránit; nejspíš je čas vystoupit. Karta pozice to ohlásí žlutým
pruhem pod řádkem údajů:

```
Rozpor s podkladem: podklad od vstupu +0.35 % (330.20 → 331.36), prémie -3.1 % (2.42 → 2.34) - opce nesleduje podklad, zvažte výstup.
```

- Výchozím bodem je **stav trhu v okamžiku vyplnění nákupu** - cena podkladu
  a střed trhu opce (MID). Prémie se neporovnává s nákupní cenou: nákup
  za ASK leží nad středem o půl spreadu a ten by se jinak tvářil jako pokles.
- Aktuální prémie je také střed trhu, stejně jako u P/L.
- Aby upozornění neblikalo kvůli šumu kotace, musí se podklad pohnout aspoň
  o `trading.divergence_underlying_pct` (výchozí 0,1 %) a prémie klesnout
  aspoň o `trading.divergence_premium_pct` (výchozí 2 %).
- Hlídá se jen u držených kontraktů (otevřená pozice, i s prodejním příkazem
  v trhu). Výchozí bod se ukládá do `state.json`, takže platí i po restartu;
  pozice nakoupené dřív, než aplikace rozpor hlídala, nebo dohledané po
  restartu bez záznamu o vyplnění výchozí bod nemají a upozornění neukážou.
- Je to jen upozornění - aplikace sama nic neprodává.

### Úklid přehledu

Ukončené pozice - uzavřené, zrušené i chybové - zůstávají v přehledu, dokud
je obchodník neodstraní. Slouží k tomu buď tlačítko **Odstranit z přehledu**
u jednotlivé pozice, nebo **Odstranit ukončené** v hlavičce přehledu, které
vyklidí všechny naráz (ukazuje se, jen když je co uklidit). Otevřených pozic
se úklid nedotkne a do TWS neposílá nic; jde čistě o obrazovku.

### Přecenění příkazu, kterému utekl trh

Limitní příkaz se nemusí vyplnit - trh se mezitím pohne jinam. **Opakovaný
stisk téhož tlačítka proto nezakládá druhý příkaz, ale přecení ten stávající**
na aktuální cenu (v TWS jde o modifikaci příkazu se stejným `orderId`).

- U pozice s nevyplněným **nákupem** k tomu slouží nákupní tlačítka na její
  kartě. Totéž udělá i tlačítko ve formuláři, pokud na daném tickeru a směru
  nevyplněný nákup čeká.
- U pozice s nevyplněným **prodejem** přecení příkaz kterékoliv prodejní
  tlačítko. Přejít lze i mezi řádky - z prodeje základní pozice na prodej
  všeho a zpět; příkaz se jen upraví, druhý nevzniká.
- Tlačítko, kterým vznikl příkaz v trhu, má plnou barvu; ostatní zůstávají
  obtažená. Platí to na kartě pozice i ve formuláři, čeká-li na tickeru
  nevyplněný nákup. Po přecenění jiným tlačítkem se zvýraznění přesune na něj
  a po vyplnění nebo zrušení příkazu zmizí. Co přesně v trhu leží, vypisuje
  hláška pozice.
- Přecenění mění i **množství**: přepsáním pole ve formuláři a novým stiskem
  se upraví počet kontraktů nákupního příkazu.
- **Částečně vyplněný příkaz se přecenit dá** - upraví se limit zbývajícího
  množství, už nakoupené (resp. prodané) kusy zůstávají za svou cenou.
  Celkový objem příkazu nesmí klesnout pod to, co je vyplněné; aplikace
  na to upozorní místo toho, aby poslala do TWS nesmyslnou úpravu.
- Nezměnila-li se cena ani počet kusů, do TWS se nic neposílá - zbytečná
  modifikace by příkaz jen vrátila na konec fronty.
- Přecenit lze jen příkaz, který v TWS čeká (stav `PreSubmitted` nebo
  `Submitted`). Příkaz, který se právě vyplňuje nebo ruší, aplikace
  odmítne upravit a nic do trhu neposílá.

#### Kontrola nabídky při stisku nákupu

Stisk nákupního tlačítka zadání nejdřív **připraví znovu** - mezi vykreslením
tlačítka a stiskem se strike mohl obsadit i uvolnit. Nabídne-li příprava jiný
kontrakt, než jaký byl na obrazovce, **do trhu nejde nic**: v náhledu zůstane
ten nový a rozhoduje až druhý stisk.

- Je-li důvodem kolize, hláška ji pojmenuje - *„Kontrakt AAPL 20260916 CALL
  332.50 mezitím obsadil cizí příkaz …"*.
- Jinak se jen ohlásí posun nabídky - *„Nabídka se změnila: místo … je
  připravený …"*.
- Platí to pro **nový nákup**. Čeká-li na tickeru nevyplněný příkaz, stisk
  se nezdržuje a příkaz se rovnou **přepíše** na nově vybraný strike (viz
  níže) - v trhu by jinak zůstal viset příkaz na kontraktu, který už neplatí.
- Kontrakt, u kterého náhled kolizi ohlásil a obchodník jej přesto ponechal,
  se takto nezdržuje - příprava vrátí tentýž kontrakt a nákup projde.

#### Přepis pozice na jiný strike

Přecenění mění cenu, ne kontrakt - strike zadaného příkazu v TWS upravit nelze.
Nabízí-li náhled **jiný kontrakt**, než na kterém nevyplněný příkaz visí
(typicky když se uvolní strike, kterému se při zadání ustoupilo kvůli
obsazení), stisk tlačítka ve formuláři pozici **přepíše**: v TWS se příkaz
zruší a zadá znovu na novém striku, ale **v přehledu zůstává táž pozice** -
jen změní kontrakt. Druhá karta ani zrušený záznam nevznikají.

- Na tlačítku svítí cena **nového** kontraktu; ze kterého striku na který se
  pozice přepsala, vypíše hláška pozice i panel průběhu.
- Nový příkaz odchází teprve **po potvrzení zrušení z TWS**. Nepřijde-li
  do tří sekund, pozice zůstane na původním striku a aplikace vyzve
  k opakování - v trhu nesmí viset oba příkazy naráz.
- Vyplní-li se původní příkaz dřív, než zrušení dojde, pozice zůstane na svém
  kontraktu a nepřepisuje se; aplikace to ohlásí.
- Chybí-li kotace nového kontraktu, nezruší se ani ten původní příkaz -
  pozice by jinak zůstala bez příkazu v trhu.
- Každý přepis dává novému příkazu vlastní značku (`buy`, `buy2`, ...), takže
  obnova po restartu pozici spáruje s tím živým, ne se zrušeným.

Tlačítkem **Zrušit příkaz v trhu** lze příkaz kdykoliv stáhnout; skutečné
zrušení potvrdí až TWS a teprve pak se změní stav pozice.

### Ochrana proti druhému příkazu

Vyplnění příkazu a stisk tlačítka se mohou potkat - TWS příkaz vyplní
o zlomek sekundy dřív, než se rozhraní překreslí. Aby z toho nevznikl
nechtěný druhý nákup nebo prodej:

- před každým zadáním se stav nevyřízených příkazů srovná s TWS,
- tlačítko nese stav, ve kterém bylo vykresleno; pokud se stav pozice
  mezitím změnil (příkaz se **celý** vyplnil, nebo naopak nový vznikl), akce
  se **odmítne s vysvětlením** a do trhu nic nejde (částečné vyplnění
  přecenění nebrání - viz výše),
- dokud se příkaz odesílá, další stisk se zahodí, takže z dvojkliku
  nevzniknou dva příkazy.

---

## Přehled výsledků

Tlačítko **Výsledky** v hlavičce přehledu pozic otevře souhrn obchodního dne
přes celou obrazovku. Ukazuje na jednom místě, co se dnes obchodovalo, co se
ještě drží a s jakým výsledkem:

- **sedm dlaždic** nahoře - výsledek dne, tentýž výsledek v procentech účtu,
  realizovaná část, otevřené pozice, úspěšnost, profit factor a počty pozic,
- **seznam držených pozic** s živým P/L, který tiká spolu se zbytkem aplikace,
- **seznam ukončených pozic** s nákupní a průměrnou prodejní cenou, dobou
  držení a pruhem, který obchody porovnává mezi sebou,
- **křivku průběhu dne** - kumulovaný realizovaný výsledek po provizích;
  osa x čísluje obchody v pořadí ukončení (0 je výchozí bod, pak 1, 2, 3, …),
- **sloupcový graf podle tickeru**.

Přepínač **Dnes / Vše** rozhoduje o rozsahu: *Dnes* bere pozice založené
nebo ukončené dnešního dne a všechny dosud běžící - aplikace může běžet přes
noc a pozice otevřená před půlnocí a prodaná ráno patří do dnešního výsledku.
*Vše* ukazuje celý obsah přehledu bez ohledu na datum.

Přehled zabírá celou obrazovku a hlavičku aplikace tím zakryje, proto má
vedle přepínače rozsahu **vlastní tlačítko světlého a tmavého vzhledu** -
přepíná tentýž režim jako tlačítko v hlavičce, včetně barev obou grafů.

Hlavní hodnota je vždy ta **po provizích** - v závorce vedle ní stojí drobněji
tatáž částka bez nich. Provize se přitom dělí mezi prodanou a drženou část
pozice: držené kusy nesou jen poměrnou část nákupní provize, protože prodejní
u nich ještě nevznikla. O tom, jestli obchod skončil v zisku, proto rozhoduje
výsledek po provizích - těsný zisk umí provize otočit ve ztrátu a statistika
by jinak lhala.

### Dlaždice Z účtu

Dlaždice **Z účtu** ukazuje tentýž výsledek dne jako podíl z účtu v procentech
(`+0.62 %`), v popisku pak velikost účtu a rozpad na realizovanou a drženou
část. Znaménko se uvádí vždy a barva se řídí výsledkem stejně jako u částek.

Velikost účtu se **přebírá z TWS** - je to skutečná likvidační hodnota účtu
(`NetLiquidation`) včetně otevřených pozic, žádná hodnota z konfigurace do
toho nevstupuje. Načítá se po připojení a dál se obnovuje v intervalu
`engine.account_refresh_sec` (výchozí 60 s, `0` přebírání vypne); převzetí
se poprvé ohlásí v panelu průběhu. U živého účtu je v hodnotě dnešní výsledek
už obsažen - rozdíl proti počítání ze stavu na začátku dne je v řádu desetin
procenta a jeden základ pro všechna čísla je čitelnější.

Dokud velikost účtu není známa (z TWS zatím nic nedorazilo, nebo je přebírání
vypnuté), ukazuje dlaždice pomlčku - dělit nulou nelze a odhad by lhal.

---

## Výběr expirace a strike

**Expirace** (`expiration.mode`):

- `nearest` - nejbližší expirace s alespoň `min_dte` dny do splatnosti
  (0 = i dnešní expirace). Není-li žádná vhodná, použije se nejvzdálenější
  dostupná.
- `fixed` - konkrétní datum z `expiration.fixed_date` ve tvaru `YYYYMMDD`.

**Strike** (`strike.mode`) se určuje z aktuální ceny podkladu:

- `otm_offset` - strike odsazený mimo peníze: u CALL nad cenou, u PUT pod ní.
  `strike.otm_steps` udává, kolikátý takový strike se vezme, a počítá se
  v **krocích rastru řetězce**, ne v bodech. Jedno nastavení tak platí pro
  všechny tickery: u SPY (rastr 1) je krok dolar, u AAPL (rastr 2,5) dva a půl.
- `atm` - nejbližší strike aktuální ceně podkladu.

### Limit ceny opce a minimální delta

Je-li nastaveno `strike.max_option_cost` (cena **jednoho kontraktu** v USD,
tedy MID × 100), příprava zadání nejdřív vybere strike podle `strike.mode`
jako obvykle. **Vejde-li se opce do limitu, výběr se nemění.** Je-li dražší,
posuzují se strike dál mimo peníze (u CALL výš, u PUT níž, nejvýš 12 striků),
dokud se nenajde první opce v limitu. Strike, které pro expiraci neexistují,
a obsazené kontrakty se přeskočí.

`strike.min_delta` hlídá, aby posun neskončil u opce, která z pohybu podkladu
skoro nic nevytěží. Nesplní-li žádný strike cenu i deltu zároveň (v limitu
ceny je až opce s nízkou deltou), vybere se **nejbližší kompromis**: strike,
který limity poruší relativně nejméně. Překročení ceny i nedostatek delty se
měří v procentech limitu - například opce za 520 USD (o 4 % nad limitem 500)
vyhraje nad sousední opcí s deltou 0,15 (o 25 % pod minimem 0,20). Náhled
v takovém případě i u levné opce s deltou pod minimem **varuje**, nákup ale
nezakazuje.

Deltu bere aplikace z TWS (model greeks). Když ji TWS nepošle, dopočítá ji
z ceny opce modelem Black-Scholes a v náhledu ji označí `(odhad)`.

Výběr probíhá znovu i při stisku nákupního tlačítka. Pohne-li se mezitím cena
opce přes limit, může příprava vybrat sousední strike - nákup se pak odmítne
stejně jako při jiné změně nabídky a o zadání rozhodne druhý stisk.

```yaml
strike:
  max_option_cost: 500   # 0 = vypnuto
  min_delta: 0.20        # 0 = vypnuto
```

Opční řetězec vrací strike ceny pro všechny expirace dohromady, takže vybraný
strike nemusí být pro zvolenou expiraci obchodovatelný. Aplikace proto zkouší
kandidáty podle vzdálenosti od cíle (nejvýš osm), dokud se některý v TWS
neověří, a náhradu ohlásí v náhledu.

### Vyhnutí se obsazenému kontraktu

TWS vede pozice **po kontraktech, ne po aplikacích**. Nakoupí-li tato aplikace
kontrakt, který zrovna obchoduje jiná (například automat u téže TWS), sečtou
se obě pozice v jedinou a prodejní příkaz jedné aplikace odprodá kusy té
druhé. Je-li `strike.avoid_occupied: true` (výchozí), příprava zadání se
takovému kontraktu vyhne a vybere strike o krok dál mimo peníze.

Za obsazený se kontrakt považuje, když:

- v TWS na něj visí **živý příkaz bez značky této aplikace** - příkaz jiné
  aplikace připojené ke stejné TWS, nebo příkaz zadaný ručně v okně TWS.
  Zjišťuje se dotazem `reqAllOpenOrders`, který vrací i příkazy ostatních
  klientů TWS; zachytí tedy i příkaz, který teprve čeká na cenovou podmínku
  a pozice z něj ještě není,
- nebo na něm účet drží **pozici, kterou aplikace neřídí** - tutéž, na jakou
  upozorňuje pruh neřízených pozic,
- nebo si jej drží **čekající obchod jiné aplikace**, přečtený z jejího
  stavového souboru (viz níže).

Vlastní příkazy ani vlastní pozice obsazení nezakládají, takže do svého
kontraktu jde dokupovat dál. Ustoupí se nejvýš o čtyři kroky rastru - dál od
peněz už delta klesá natolik, že kontrakt z pohybu podkladu vytěží málo.
Nenajde-li se volno ani tam, nabídne se původní výběr a náhled na kolizi
**upozorní**; nákup zůstává na obchodníkovi, stejně jako u širokého spreadu.

Kontrola se opakuje ještě těsně před odesláním nákupu - kontrakt mohl někdo
obsadit mezi přípravou náhledu a stiskem tlačítka. V takovém případě stisk do
trhu nic nepošle, připraví se nový náhled s volným strikem a nákup se odmítne
s vysvětlením.

#### Čekající obchody druhé aplikace

Do TWS se dívá jen ta část ochrany, která hledá živé příkazy a pozice.
Obchod, který v sousední aplikaci TWS-opce teprve čeká - typicky **blokovaný
spreadem**, než se kotace zúží - v TWS zadaný není, takže o něm dotaz do TWS
nic neřekne. Přitom právě on míří na stejný strike a zadá se, jakmile spread
povolí.

Jediné, co o něm vypovídá, je uložený stav druhé aplikace. Cesty k němu se
nastavují v `strike.reserved_state_files`:

```yaml
strike:
  avoid_occupied: true
  reserved_state_files:
    - ../TWS-opce/state.json
```

Soubor se čte pouze pro čtení a nezávisle na tom, jestli druhá aplikace běží;
znovu se parsuje teprve po změně na disku. Za zamluvený se bere kontrakt
každého obchodu, který **neskončil** - tedy vše kromě stavů `CLOSED`,
`CANCELLED`, `MISSED` a `ERROR`. Neznámý stav se počítá za zamluvený, aby nově
přidaný stav v druhé aplikaci ochranu tiše nevypnul. Chybějící soubor nevadí,
po poškozeném se použije naposledy přečtený obsah - výpadek čtení ochranu
nevypne. Vlastní stavový soubor se ze seznamu vynechává.

Rezervace drží tak dlouho, dokud obchod v druhé aplikaci existuje: zrušený
nebo uklizený obchod strike hned uvolní, zapomenutý čekající obchod jej drží
dál. Blokovat to ale nic nemůže - nenajde-li se volný strike, nákup se jen
ohlásí a rozhodne obchodník.

**Opačným směrem ochrana nefunguje.** Aplikace TWS-opce vyhýbání se obsazeným
kontraktům nemá a o ručních pozicích neví, takže kolize může vzniknout z její
strany. Pořadí zadávání proto má být: **nejdřív obchod v TWS-opce, potom
ruční nákup**, který se už jejímu striku vyhne.

---

## Výsledek pozice

Karta pozice ukazuje **P/L po provizích**. Zbývá-li v pozici zbytek po
částečném prodeji (typicky runner), jsou vidět dvě čísla - **výsledek
drženého zbytku a v závorce celek za celou pozici**:

```
P/L: 53.35 (153.66) USD     runner vydělal 53,35; celá pozice 153,66
P/L: 41.01 USD              nic prodáno není, jde o celý výsledek
```

Barvu určuje první číslo, protože podle něj se rozhoduje, zda runner ještě
držet. Obě čísla jsou po provizích: zbytku se připisuje poměrná část nákupní
provize (prodejní u něj ještě nevznikla), celku všechny provize pozice.
Stejné číslo za drženou část ukazuje i přehled výsledků. Do výpočtu vstupují:

- prodané kontrakty se počítají skutečnými prodejními cenami (i z několika
  prodejů za různé ceny),
- držené kontrakty se oceňují **středem trhu** - skutečný prodej ale proběhne
  za cenu, kterou trh v daný okamžik nabídne,
- provize se přebírají z TWS, jakmile dorazí zpráva o vyúčtování (obvykle
  krátce po vyplnění).

---

## Konfigurace

Popis všech voleb je v komentářích souboru `config.example.yaml`. Nejčastěji
se mění:

| Volba | Význam |
| --- | --- |
| `connection.port`, `connection.client_id` | připojení k TWS |
| `connection.readonly` | `true` = aplikace nesmí zadávat příkazy, jen sleduje |
| `trading.runner_quantity` | kolik kontraktů zůstane jako runner |
| `trading.default_quantity`, `trading.default_right` | co je předvyplněné ve formuláři |
| `trading.ask_tolerance_pct`, `trading.bid_tolerance_pct` | o kolik procent smí limit přesáhnout ASK, resp. podlézt BID (0 = přesně na kotaci) |
| `trading.sell_markups_pct` | seznam prodejních přirážek v procentech (i desetinných) nad vyšší z cen vstup / ASK - každá přidá jedno prodejní tlačítko |
| `trading.max_spread_pct` | nad kolik procent spreadu rozhraní upozorní (nákup nezakazuje) |
| `trading.divergence_underlying_pct`, `divergence_premium_pct` | prahy upozornění na rozpor: o kolik procent musí podklad od vstupu jít ve prospěch opce a o kolik zároveň klesnout prémie |
| `trading.tif` | `DAY` = do konce obchodního dne, `GTC` = do zrušení |
| `trading.outside_rth` | `true` = příkazy smí být vyplněny i mimo hlavní obchodní hodiny |
| `trading.exchange_timezone`, `exchange_open_time`, `exchange_close_time` | hodiny burzy pro odpočet v hlavičce (obchodování neovlivňují) |
| `strike.mode`, `strike.otm_steps` | jak se vybírá strike |
| `strike.max_option_cost`, `strike.min_delta` | nejvyšší cena jednoho kontraktu v USD (MID × 100) a nejnižší delta - dražší opce se posune dál mimo peníze (0 = vypnuto) |
| `strike.avoid_occupied` | `true` = vyhnout se kontraktu, který obsadil cizí příkaz, neřízená pozice nebo obchod jiné aplikace |
| `strike.reserved_state_files` | stavové soubory jiných aplikací, ze kterých se čte, které kontrakty drží jejich čekající obchody |
| `expiration.mode`, `expiration.min_dte` | jak se vybírá expirace |
| `engine.market_data_timeout_sec`, `engine.quotes_grace_sec` | jak dlouho se při přípravě zadání čeká na ceny z TWS |
| `engine.account_refresh_sec` | jak často se z TWS přebírá velikost účtu pro procenta v přehledu (0 = vypnuto) |
| `state.enabled`, `state.file` | ukládání stavu pozic (`false` = po restartu aplikace o pozicích neví) |
| `ui.port`, `ui.dark` | webové rozhraní |
| `ui.refresh_interval_sec` | jak často se překresluje stránka (kotace, P/L, odpočet) |
| `ui.latency_interval_sec` | jak často se měří odezva TWS pro ukazatel v hlavičce (0 = vypnuto) |

---

## Obnova po restartu

Stav pozic se ukládá do `state.json` po každé změně. Po startu aplikace
(a po každém obnovení spojení) se uložené pozice **ověří proti TWS**:

- kontrakty se znovu ověří a naváže se odběr tržních dat,
- příkazy se dohledají podle značky `TWSRUCNE:<pozice>:<druh>` v poli `orderRef`
  (`buy`, `sell1`, `sell2`, ...),
- držené množství se přebírá z TWS - je závazné. Rozdíl proti uloženému stavu
  se srovná a **nahlásí** v hlášce pozice i v průběhu; chybějící prodejní cena
  se odhadne z posledního limitu (případně ze středu trhu nebo nákupní ceny),
  což je vždy vidět v logu.

Srovnání běží po kontraktech, protože na jednom opčním kontraktu může běžet
více pozic (třeba po dokoupení) a TWS hlásí jediný součet. Dokud součet sedí,
nemění se nic; rozdíl se připíše, resp. odepíše nejnovější pozici. Pozice
s nevyplněným nákupním příkazem se neupravují - jejich množství řídí příkaz
v TWS - a co se přiřadit nepodaří, se hlásí v průběhu s předponou `POZOR`.
Ukončené pozice se jen vrátí do přehledu, nic se u nich neověřuje.

Opční pozice na účtu, ke kterým aplikace nemá záznam, se vypíšou v červeném
pruhu nahoře. Aplikace k nim sama nic nezadává - patří do TWS.

---

## Struktura projektu

| Soubor | Obsah |
| --- | --- |
| `main.py` | vstupní bod, parametry příkazové řádky, start serveru |
| `run.sh`, `run.bat` | spuštění včetně založení `.venv` a instalace závislostí |
| `config.example.yaml` | komentovaná šablona konfigurace; kopíruje se do `config.yaml` |
| `state.json` | uložený stav pozic (vzniká za běhu, není v gitu) |
| `tws_rucne/config.py` | načtení a validace konfigurace |
| `tws_rucne/calc.py` | výpočty bez závislosti na TWS (strike, expirace, limitní ceny, P/L) |
| `tws_rucne/models.py` | model pozice, stavy a dostupnost tlačítek |
| `tws_rucne/ib_service.py` | obálka nad `ib_async` - spojení, kontrakty, data, příkazy |
| `tws_rucne/engine.py` | obchodní logika a monitorovací smyčka |
| `tws_rucne/store.py` | ukládání a načítání stavu |
| `tws_rucne/oer.py` | denní počítadlo Order Efficiency Ratio (zprávy do TWS / vyplnění) |
| `tws_rucne/report.py` | výpočet souhrnu obchodního dne (bez vykreslování) |
| `tws_rucne/report_dialog.py` | popup s přehledem výsledků - dlaždice, seznamy, grafy |
| `tws_rucne/theme.py` | přepínač vzhledu - světlý, tmavý, podle systému |
| `tws_rucne/ui.py` | webové rozhraní (NiceGUI) |
| `tws_rucne/static/styles.css` | styly |
| `tws_rucne/static/system_theme.js` | hlásí serveru systémový vzhled kvůli barvám grafů |
| `tests/` | testy; `fake_ib.py` je náhrada TWS, `zaklad.py` společná příprava enginu |

---

## Testy

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

Testy běží proti náhradě TWS (`tests/fake_ib.py`), která dědí z ostré služby -
sestavování příkazů knihovnou `ib_async` se tedy testuje doopravdy, jen se
nikam nepřipojuje. **Testy se nikdy nepřipojí k běžící TWS.**

---

## Omezení

- Aplikace hlídá jen příkazy, které sama zadala. Cokoliv zadaného ručně
  v TWS je mimo její dosah - upozorní na to pruhem s neřízenými pozicemi.
- Vyhýbání se obsazenému kontraktu je jednostranné: druhá aplikace u téže TWS
  o pozicích této aplikace neví a může si tentýž kontrakt vybrat sama.
- Prodej je vždy limitní. Nevyplněný příkaz je potřeba přecenit nebo zrušit;
  tržní prodej aplikace nenabízí.
- Souběžně může na jednom tickeru a směru čekat jen jeden nevyplněný nákupní
  příkaz - další stisk jej přecení. Nová pozice na tomtéž kontraktu vznikne
  až po vyplnění té předchozí.
- Zkrácené obchodní dny ani stav burzy aplikace nesleduje - odpočet do
  otevření trhu se řídí jen hodinami z konfigurace a svátky nezná.
