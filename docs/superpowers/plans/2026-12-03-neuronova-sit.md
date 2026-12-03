# Neuronová síť pro blokování směrů (etapa 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to
> implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Provádí se v téže konverzaci, každý dokončený krok se hned odškrtne, na konci jedna
> nezávislá kontrola celého kódu.

**Goal:** O blokování vpřed, doleva a doprava rozhoduje na robotu neuronová síť.

**Architecture:** Předtrénovaná SqueezeNet 1.1 se třemi výstupy se doučí v počítači,
uloží jako ONNX a na Jetsonu ji spustí `cv2.dnn` z už nainstalovaného OpenCV. Na robotu
se nic neinstaluje. Rozhraní detektoru zůstává `detect(frame_bgr) -> Detection`.

**Tech Stack:** PC: Python 3.10 přes `uv`, PyTorch a torchvision (jen CPU). Jetson:
Python 3.6, OpenCV 4.1.1, NumPy 1.13.3.

**Spec:** `docs/2026-12-02-manualni-ovladani-design.md`

## Global Constraints

- Kód v `jetbot_web/` běží na Pythonu 3.6 a nepřidává žádnou knihovnu.
- Pravidlo popisků: potvrzené (vpřed, vlevo, vpravo) = (1, 1, 1) se učí jako (1, 0, 0);
  ostatní kombinace beze změny. Soubory `checked.csv` se nepřepisují.
- Síť vidí jen hlídanou oblast: řádky od 0,55 výšky snímku dolů.
- Příprava obrazu je jedna funkce, společná pro učení i robota.
- Couvání je vždy volné. Rozhoduje se jen na robotu.
- Data (`data/`) se do gitu neukládají. Styl podle `STYLE.md`.

## Co znamená "dost dobré" (návrh)

Na testovacích snímcích, které se síť neučila, pro každý ze tří směrů:

- přehlédnuto nejvýš 5 % případů, kdy se blokovat mělo,
- falešně zablokováno nejvýš 10 % případů, kdy se blokovat nemělo,
- celkem méně přehlédnutí než současná detekce OpenCV,
- na Jetsonu příprava obrazu a síť do 150 ms na snímek (medián) při běžící kameře.

Když to nevyjde, práce se zastaví a rozhodne uživatel nad čísly a chybnými snímky.

## Zvažované způsoby

| Způsob | Výhody | Nevýhody |
|---|---|---|
| **ONNX + `cv2.dnn`** (vybráno) | na robotu nic neinstalovat | běží na procesoru, starší OpenCV neumí vše |
| PyTorch na Jetsonu | grafický čip, rychlejší | velká instalace, jen staré verze |
| TensorRT | nejrychlejší | nejpracnější, citlivé na verze |

## Review Focus

1. Horší nebo jiné světlo než při nahrávání: raději blokovat, tmu (průměrný jas pod 40)
   blokovat vždy.
2. Chybějící nebo poškozený soubor sítě: server se nespustí a řekne proč. Žádné tiché
   přepnutí na OpenCV.
3. Pomalá síť (přes 0,5 s): hlídač blokuje, robot nejede naslepo.
4. Jiná příprava obrazu v počítači a na robotu (barvy BGR/RGB, ořez, měřítko).
5. Tmavé věci, které nejsou páska (kabely, nábytek, stíny): síť je v datech skoro
   neviděla; chování ověřit zkouškou a nahlásit.

---

### Task 1: Ověření, že robot síť spustí

Největší riziko, proto první. Potřebuje zapnutého robota na síti. Motory se nepoužívají.

**Files:** Create `jetbot_web/netdetector.py`, `tests/test_netdetector.py`,
`tools/model.py`, `tools/bench.py`

**Interfaces:**
- Produces: `netdetector.preprocess(frame_bgr) -> float32 (1, 3, 96, 224)`;
  `model.build(pretrained=True)` vrací síť se vstupem (N, 3, 96, 224) a výstupem (N, 3)
  v pořadí `Detection` (logity); `model.export(net, path)` (opset 9, starší exportér).
- Hlava sítě zachovává polohu: `Conv2d(512, 32, 1)`, ReLU, Flatten, Dropout(0.5),
  `Linear(2080, 3)`. Globální průměrování by smazalo rozdíl vlevo a vpravo.

- [x] **Step 1:** Test `preprocess`: tvar (1, 3, 96, 224), typ float32; snímek, kde je
  červený jen spodek, dá nejvyšší hodnoty v kanálu 0 (RGB); změna horních 55 % snímku
  výsledek nezmění. Normalizace ImageNet (průměr 0.485, 0.456, 0.406; odchylka 0.229,
  0.224, 0.225).
- [x] **Step 2:** `preprocess` a `model.py`; stáhnout PyTorch (asi 200 MB) a předtrénované
  váhy SqueezeNet (asi 5 MB).
- [x] **Step 3:** Vyexportuj nenaučenou síť. V počítači porovnej `cv2.dnn` a PyTorch:
  rozdíl pod 0.001.
- [x] **Step 4:** Zkopíruj na Jetson, `tools/bench.py` změří medián z 50 snímků při
  běžícím serveru a vypíše výstupy. Očekávání: načte se, rozdíl proti počítači pod 0.01,
  do 150 ms. Když ne, zapiš rozhodnutí (menší vstup nebo ResNet18) a zkus znovu.
- [ ] **Step 5:** Commit `feat: network input and export`.

### Task 2: Data pro učení

**Files:** Create `tools/dataset.py`, `tools/test_dataset.py`, `labels/`; modify
`tools/label.html`

**Interfaces:**
- Produces: `training_flags(flags) -> (forward, left, right)`;
  `split(names, block=50, gap=5) -> {name: "train" | "val" | "test" | None}` pro jednu
  složku; `mirror(image, flags) -> (image, flags)` (prohodí vlevo a vpravo).

- [x] **Step 1:** Zkopíruj oba `checked.csv` do `labels/<složka>.csv` a ulož do gitu,
  ať ruční práce není jen na jednom místě.
- [x] **Step 2:** Testy a kód. `training_flags((True, True, True)) == (True, False,
  False)`, ostatních 7 kombinací beze změny. `split`: bloky po 50 po sobě jdoucích
  snímcích, v každé pětici bloků je 4. na ladění (`val`) a 5. na test; trénovací snímky
  do 5 snímků od nich se vynechají (`None`). Sousední snímky jsou skoro stejné, náhodné
  dělení by výsledek přikrášlilo.
- [x] **Step 3:** Uprav text na stránce kontroly na nové pravidlo.
- [x] **Step 4:** Commit `feat: training data`.

### Task 3: Učení a vyhodnocení

**Files:** Create `tools/train.py`, `tools/evaluate.py`, `tools/test_evaluate.py`,
`models/blocker.onnx`, `models/blocker.json`

**Interfaces:**
- Consumes: Task 1 `preprocess`, `build`, `export`; Task 2 všechny tři funkce.
- Produces: `models/blocker.onnx`; `models/blocker.json` s prahy
  `{"forward": p, "left": p, "right": p}`;
  `evaluate.count(truth, predicted) -> {směr: (přehlédnuto, mělo, falešně, nemělo)}`.

- [x] **Step 1:** Test a kód `count`.
- [x] **Step 2:** `train.py`: nejdřív jen hlava, potom jemně celá síť; zrcadlení, změny
  jasu a barev, rozmazání. Bez posunů do stran, ty by měnily popisky. Pevné náhodné
  semínko.
- [x] **Step 3:** Nauč síť. Prahy vyber jen na `val`: nejmenší 3 × přehlédnuto + falešně.
- [x] **Step 4:** `evaluate.py` na `test`: tabulka síť proti OpenCV a koláž chybných
  snímků. Porovnej s částí "dost dobré". Čísla ukaž uživateli.
- [x] **Step 5:** Commit `feat: trained network`.

### Task 4: Síť na robotu

**Files:** Modify `jetbot_web/netdetector.py`, `tests/test_netdetector.py`,
`jetbot_web/__main__.py`

**Interfaces:**
- Produces: `NetDetector(model_path, thresholds_path, min_brightness=40)` s
  `detect(frame_bgr) -> Detection`; `python3 -m jetbot_web` používá síť,
  `python3 -m jetbot_web --opencv` starou detekci.

- [x] **Step 1:** Testy: práh platí pro každý směr zvlášť; tma blokuje všechny tři směry;
  chybějící nebo poškozený soubor vyvolá chybu při startu.
- [x] **Step 2:** Kód; robotí i nástrojové testy prochází.
- [x] **Step 3:** Nasaď včetně `models/`, spusť testy na Jetsonu, ověř shodu výstupů
  s počítačem na 20 snímcích a čas na snímek.
- [x] **Step 4:** Commit `feat: network decides blocking`.

### Task 5: Zkouška v provozu

Potřebuje uživatele u robota. Nahrazuje kroky 3 a 4 Tasku 7 z prvního plánu.

- [x] **Step 1:** Uživatel nahraje asi 150 nových snímků s jinak položenou páskou, část
  na prázdné podlaze. Zkontroluje je na stránce.
- [x] **Step 2:** `evaluate.py` na nové sadě. To je nejpoctivější číslo: z této sady se
  nic neučilo ani neladilo.
  Výsledek (190 snímků, `data/field`): přehlédnuto vpřed 1/34, vlevo 5/48,
  vpravo 1/37; falešně 0/156, 3/142, 2/153. **Vlevo nesplňuje hranici 5 %**,
  o dalším postupu rozhodne uživatel.
- [ ] **Step 3:** Na zemi: 10 nájezdů na čáru vpřed (10 z 10 zastaví), čára vlevo a
  vpravo, couvání, tmavé předměty místo pásky.
  Zatím (hlášeno uživatelem): vpřed zastavil pokaždé, blokování stran fungovalo,
  couvání v pořádku. **Tmavé předměty nezkoušeny**, robot přestal odpovídat v síti.
- [ ] **Step 4:** Do `README.md` zapiš spuštění, učení, výsledky a známé slabiny.
  Commit `docs: network results`.
