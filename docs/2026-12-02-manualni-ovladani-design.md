# JetBot: ruční ovládání z webu s blokováním směrů podle čáry

Datum: 2026-12-02. Stav: schváleno.

Položky označené **(návrh)** jsem doplnil sám a lze je změnit.

## Záměr
Robot se řídí ručně z webové stránky. Podle obrazu z kamery se blokují směry, ve
kterých je před robotem černá čára. Součástí zadání je neuronová síť.

## Cíle
- Ovládání vpřed, vzad, doleva, doprava a zastavení z webového prohlížeče.
- Čára jen vlevo blokuje zatáčení doleva, jen vpravo doprava, ve středu jízdu vpřed.
  Zasahuje-li ze strany do středu, blokuje vpřed i tu stranu. Jde-li přes celou šířku
  (obě strany i střed), blokuje jen vpřed, aby šlo zatočit. (Změněno 2026-12-03; platí
  pro síť, detekce z etapy 1 do středu zasahující čáru blokuje jen vpřed.)
- Couvání je vždy volné.
- Ve finální verzi o blokování rozhoduje neuronová síť.

## Mimo rozsah
- Autonomní jízda.
- Hlídání prostoru vzadu a po stranách mimo záběr kamery.
- Rozpoznávání překážek jiných než černá čára.
- Ovládání přes internet. **(návrh)**
- Zobrazení stavu baterie a využití displeje. **(návrh)**

## Čemu se musíme vyhnout
- Robot jede vpřed přes čáru, kterou kamera vidí.
- Robot jede dál po ztrátě spojení nebo po zamrznutí obrazu.
- Blokování se dá obejít z prohlížeče. Rozhoduje se jen na robotu.

## Zjištěný stav
- JetBot, Jetson Nano 4 GB, L4T R32.7.1, Ubuntu 18.04, Python 3.6.9.
- Kamera IMX219 (CSI).
- I2C sběrnice 1: `0x60` a `0x70` (motory), `0x3c` (displej), `0x41` (baterie).
  Typy čipů jsou odhad podle adres. Motory se při zkoušce 2026-12-02 roztočily
  (řízení přes `0x60`), potvrdil to uživatel. Směry sedí: motor 1 je levé kolo
  (PWM kanály 8, 9, 10 a 0, 1), motor 2 pravé (kanály 11, 12, 13 a 2, 3). Zkouška
  s webem ukázala, že směr otáčení obou motorů je vůči kameře obrácený. Opraveno
  v `jetbot_web/motors.py`.
- Nainstalováno: OpenCV 4.1.1, NumPy 1.13.3. Chybí: smbus, webový framework,
  knihovna pro neuronové sítě.
- Wi-Fi je odpojená. Přístup přes USB: 192.168.55.1 (SSH a sériová linka COM3).
- Počítač má jen grafiku Intel Iris Xe, tedy bez CUDA.

## Omezení
- Robot musí být na Wi-Fi: pro jízdu bez kabelu i pro instalaci balíčků.
  Název sítě a heslo dodá uživatel při nastavení.
- Kamera nevidí dozadu, do boků ani těsně před robota. Když je robot postavený
  tak, že čára leží v tomto slepém místě, směr se **nezablokuje**.

## Zvažované způsoby
| Způsob | Výhody | Nevýhody |
|---|---|---|
| A. Klasifikace tří zón sítí | rychlé popisování dat, lehká síť | nezná přesnou polohu čáry |
| B. Segmentace sítí | přesná, laditelná vzdálenost | pracné popisování, pomalejší |
| C. Jen zpracování obrazu | bez dat a učení | nesplňuje zadání se sítí |

**Vybráno:** postup po etapách. Nejdřív detekce kontrastu a hran (C), potom síť.
Důvod: ovládání a blokování budou fungovat brzy a síť je zadáním. Pro druhou etapu
volím síť typu A **(návrh)**.

## Řešení

### Části
- **Motory:** řízení dvou kol, rychlost, okamžité zastavení.
- **Kamera:** průběžné snímky.
- **Detektor:** ze snímku vrátí tři hodnoty ano/ne (vlevo, uprostřed, vpravo).
  Obě etapy mají stejné rozhraní, takže se detektor jen vymění.
- **Hlídač:** spojí povel z webu s výstupem detektoru a rozhodne, zda se smí jet.
- **Web:** server v Pythonu na Jetsonu a stránka pro PC i telefon.

### Chování **(návrh)**
- Robot jede, jen dokud je tlačítko (nebo klávesa) stisknuté.
- Doleva a doprava znamená otáčení na místě. Šikmá jízda není.
- Když se právě používaný směr zablokuje, robot hned zastaví.
- Když povely nepřicházejí déle než 0,5 s, robot zastaví.
- Když není čerstvý snímek déle než 0,5 s, blokuje se vpřed, doleva i doprava.
- Řídit může v jednu chvíli jen jeden klient.
- Web nemá přihlášení. Kdo je na stejné Wi-Fi, může robota ovládat.

### Vzhled stránky **(návrh)**
```
+-------------------------------+
|  [ obraz z kamery se zónami ] |
|  vlevo  |  STŘED  |  vpravo   |
+-------------------------------+
           [ VPŘED  X ]
   [ VLEVO ] [ STOP ] [ VPRAVO ]
             [ VZAD ]
   rychlost: ----o------
```
Zablokovaný směr je červený a nejde použít.

### Etapa 1: detekce kontrastu a hran
V dolní části obrazu se v každé zóně hledá tmavá oblast s ostrým přechodem do
světlého okolí. Prahy a výška sledované oblasti se dají nastavit.
Tmavost se posuzuje vůči jasu podlahy ve snímku, ne pevnou hodnotou. (Upřesněno
2026-12-03.)

### Etapa 2: neuronová síť
- Web umí ukládat snímky při jízdě. Výsledek z etapy 1 slouží jako předběžný popis,
  který uživatel zkontroluje a opraví.
- Návrh popisků se v počítači spočítá znovu aktuální detekcí. Kontrola probíhá na
  místní stránce; počítá se jen páska v hlídané oblasti, pravidlo zón je stejné jako
  u blokování. (Schváleno 2026-12-03.)
- Malá předtrénovaná síť se třemi výstupy se doučí na počítači **(návrh)**.
- Na Jetsonu pak nahradí detektor z etapy 1.

## Jak poznáme, že to funguje
- Najíždění na čáru vpřed: robot zastaví před čarou, v 10 pokusech z 10.
- Čára v levé nebo pravé zóně: příslušné zatáčení nejde použít.
- Couvání funguje i při zablokování všech ostatních směrů.
- Po vypnutí Wi-Fi nebo zavření stránky robot do 1 s stojí.
- Etapa 2: stejné zkoušky projdou se sítí na snímcích, které se neučila.

## Zbývá na řešiteli
Volba knihoven, architektura sítě, formát přenosu obrazu, spouštění po startu a
hodnoty prahů.
