# JetBot ruční ovládání, etapa 1: plán prací

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruční ovládání JetBota z webu s blokováním směrů podle černé čáry (detekce kontrastu a hran).

**Architecture:** Jeden proces v Pythonu na Jetsonu: kamera dodává snímky detektoru, hlídač (`Guard`) jako jediný ovládá motory a web mu jen posílá povely. Detektor je vyměnitelný, v etapě 2 ho nahradí neuronová síť.

**Tech Stack:** Python 3.6, jen standardní knihovna, OpenCV 4.1.1 a NumPy 1.13.3 (už na Jetsonu jsou), HTML a JavaScript bez frameworku. **Na Jetson se nic neinstaluje, internet není potřeba.**

**Spec:** `docs/2026-12-02-manualni-ovladani-design.md`

**Etapa 2 (neuronová síť, ukládání a popisování snímků)** dostane vlastní plán, až bude etapa 1 jezdit.

## Global Constraints

- Python 3.6.9: žádné `dataclasses`, `asyncio.run` ani `ThreadingHTTPServer`.
- Tabulátory, dvojité uvozovky, řádek Pythonu 88 znaků, JS a HTML 100, LF.
- Povel i snímek starší než 0,5 s se považuje za chybějící.
- Couvání se nikdy neblokuje.
- Motory: PCA9685 na `0x60`, sběrnice 1, prescale 3, MODE1 `0xA1`, MODE2 `0x04`.
  Levé kolo: PWM 8, vpřed 9 a 0, vzad 10 a 1.
  Pravé kolo: PWM 13, vpřed 12 a 3, vzad 11 a 2. (Obráceno po zkoušce s webem.)
- Testy v počítači:
  `uv run --system-certs --with numpy --with opencv-python-headless python -m unittest discover -s tests -v`
- Testy na Jetsonu (v `~/jetbot-web`): `python3 -m unittest discover -s tests -v`
- Při každé zkoušce s motory jsou kola ve vzduchu, dokud úloha 7 neřekne jinak.

## Rozhodnutí doplněná oproti návrhu

- **Čára napříč před robotem blokuje jen vpřed.** Souvislá tmavá oblast, která zasahuje
  do středu, blokuje pouze `forward`. Zatáčení blokuje jen oblast mimo střed.
- Zablokování platí hned, odblokování až po 3 čistých snímcích po sobě.
- Tmavý obraz (průměrný jas sledované oblasti pod 40) blokuje vše kromě couvání.
- Rychlost je omezená na 50 % výkonu.
- Zastavit smí kterýkoli klient. Řízení se uvolní po 2 s bez povelu.
- Web běží na portu 8080.

## Review Focus

1. Proces spadne nebo je ukončen za jízdy: motory se musí vypnout (úlohy 1 a 6).
2. Kamera zamrzne nebo detektor vyhodí výjimku: vpřed a zatáčení se zablokují (úlohy 3 a 4).
3. Tma nebo zakrytá kamera: nesmí to vypadat jako volná cesta (úloha 2).
4. Prst sjede z tlačítka, zhasne telefon, přepne se karta: robot zastaví (úloha 5).
5. Neplatný povel (neznámý směr, rychlost `NaN`, vadný JSON): chyba 400, žádný pohyb (úlohy 3 a 5).

---

### Task 1: Základ projektu, SSH klíč a motory

**Files:**
- Create: `.gitignore`, `jetbot_web/__init__.py`, `jetbot_web/motors.py`, `tests/test_motors.py`

**Interfaces:**
- Produces: `I2CBus(bus=1, address=0x60).write(register: int, value: int)`;
  `Motors(bus)` s `set(left: float, right: float)` (rozsah -1 až 1) a `stop()`;
  `python3 -m jetbot_web.motors --off`

- [x] **Step 1:** `git init` v `C:\Users\petra\jetbot-web`.
- [x] **Step 2:** Vytvoř klíč `~/.ssh/jetbot_ed25519` bez hesla a veřejnou část přidej na
  Jetsonu do `~/.ssh/authorized_keys` (přes COM3).
  Ověř: `ssh -i ~/.ssh/jetbot_ed25519 robot2@192.168.55.1 hostname` vypíše `robot2`.
- [x] **Step 3:** Napiš testy. `FakeBus` ukládá zápisy do slovníku registrů.

```python
def test_init_leaves_motors_off(self):
	# po Motors(bus): registr 0xFD má hodnotu 0x10 a 0xFE hodnotu 3
def test_forward_left_wheel(self):
	# set(0.5, 0): kanál 10 plně zapnutý, 9 vypnutý, 8 a 1 mají střídu 2047, 0 vypnutý
def test_backward_right_wheel(self):
	# set(0, -0.5): kanál 12 zapnutý, 11 vypnutý, 13 a 3 mají střídu 2047, 2 vypnutý
def test_values_are_clamped(self):
	# set(5, 5) dá střídu 4095
def test_stop(self):
	# po set(1, 1) a stop() je 0xFD == 0x10
```

- [x] **Step 4:** Spusť testy, očekává se selhání (modul neexistuje).
- [x] **Step 5:** Implementuj `motors.py`. `I2CBus` používá `/dev/i2c-1` a `ioctl` 0x0703;
  `fcntl` importuj až uvnitř třídy, aby testy běžely i na Windows.
- [x] **Step 6:** Spusť testy, všechny projdou. Commit `feat: motor control`.

### Task 2: Detektor čáry

**Files:**
- Create: `jetbot_web/detector.py`, `tests/test_detector.py`

**Interfaces:**
- Produces: `Detection = namedtuple("Detection", "forward left right")` (`True` = blokovat);
  `LineDetector(dark_threshold=70, roi_top=0.55, min_area=0.01, min_zone=0.03,
  min_edge=0.5, min_brightness=40).detect(frame_bgr) -> Detection`

- [x] **Step 1:** Napiš testy na umělých snímcích 640x360 (podklad 220, čára 20).

```python
def test_clear_floor(self):          # == Detection(False, False, False)
def test_line_in_center(self):       # == Detection(True, False, False)
def test_line_across_whole_view(self):  # == Detection(True, False, False)
def test_line_only_left(self):       # == Detection(False, True, False)
def test_line_only_right(self):      # == Detection(False, False, True)
def test_separate_lines(self):       # střed a vlevo odděleně: (True, True, False)
def test_line_above_roi_ignored(self):  # == Detection(False, False, False)
def test_soft_shadow_ignored(self):  # plynulý přechod 220 -> 50: vše False
def test_dark_frame_blocks(self):    # celý snímek 10: == Detection(True, True, True)
```

- [x] **Step 2:** Spusť testy, očekává se selhání.
- [x] **Step 3:** Implementuj. Postup: v dolní části obrazu maska `šedá < dark_threshold`;
  souvislé oblasti o ploše aspoň `min_area`; ponech jen ty, u nichž aspoň `min_edge`
  obrysu leží na rozšířených hranách z `cv2.Canny(50, 150)`. Zóny jsou třetiny šířky.
  Oblast pokrývající aspoň `min_zone` střední zóny dá `forward`, jinak `left`/`right`.
- [x] **Step 4:** Spusť testy, všechny projdou. Commit `feat: line detector`.

### Task 3: Hlídač

**Files:**
- Create: `jetbot_web/guard.py`, `tests/test_guard.py`

**Interfaces:**
- Consumes: `Motors`, `Detection`
- Produces: `Guard(motors, command_timeout=0.5, frame_timeout=0.5, lease=2.0,
  clear_frames=3, max_speed=0.5, clock=time.monotonic)` s metodami
  `update(detection, captured_at)`, `drive(client, direction, speed) -> "ok"|"blocked"|"busy"`,
  `stop()`, `tick()`, `status(client) -> dict` s klíči `blocked` (slovník `forward`,
  `left`, `right`), `moving`, `camera_ok`, `busy`. Směry: `forward (1, 1)`,
  `backward (-1, -1)`, `left (-1, 1)`, `right (1, -1)`.

- [x] **Step 1:** Napiš testy s falešnými motory a hodinami.

```python
def test_blocked_without_frame(self):      # forward "blocked", backward "ok"
def test_drive_when_clear(self):           # "ok", motory (0.5, 0.5) při speed 1.0
def test_block_while_moving_stops(self):   # update s forward=True zastaví ihned
def test_command_timeout_stops(self):      # po 0.51 s a tick() motory stojí
def test_stale_frame_stops_and_blocks(self):  # po 0.51 s bez update
def test_backward_survives_stale_frame(self):
def test_unblock_needs_three_clear_frames(self):  # po 2 stále "blocked", po 3 "ok"
def test_second_client_busy(self):         # "busy"; po 2.01 s "ok"
def test_invalid_input_raises(self):       # "up", NaN, -1, "fast": ValueError, bez pohybu
```

- [x] **Step 2:** Spusť testy, očekává se selhání.
- [x] **Step 3:** Implementuj, všechny veřejné metody pod jedním zámkem.
- [x] **Step 4:** Spusť testy, všechny projdou. Commit `feat: drive guard`.

### Task 4: Kamera

**Files:**
- Create: `jetbot_web/camera.py`, `tests/test_camera.py`

**Interfaces:**
- Produces: `Camera(on_frame, source=None, clock=time.monotonic)` s `start()`, `stop()`,
  `latest_jpeg() -> (bytes, int) nebo None`; `on_frame(frame_bgr, captured_at)`.
  Bez `source` otevře CSI kameru přes `nvarguscamerasrc`, 640x360, 30 fps,
  `appsink drop=1 max-buffers=1`.

- [x] **Step 1:** Napiš testy s falešným zdrojem (`read() -> (ok, frame)`).

```python
def test_frames_reach_callback(self):
def test_failed_read_calls_nothing(self):      # ok == False: žádné volání
def test_callback_error_keeps_thread(self):    # výjimka v on_frame, další snímek dorazí
```

- [x] **Step 2:** Spusť testy, očekává se selhání.
- [x] **Step 3:** Implementuj se čtením ve vlastním vlákně.
- [x] **Step 4:** Testy projdou. Na Jetsonu ověř, že skutečná kamera dá snímek 640x360,
  a zkontroluj, že obraz není vzhůru nohama. Commit `feat: camera`.

### Task 5: Web

**Files:**
- Create: `jetbot_web/server.py`, `jetbot_web/__main__.py`, `jetbot_web/static/index.html`,
  `jetbot_web/static/app.js`, `tests/test_server.py`

**Interfaces:**
- Consumes: `Guard`, `Camera`, `LineDetector`, `Motors`
- Produces: `make_server(guard, camera, host="0.0.0.0", port=8080)`; `GET /`, `/app.js`,
  `/stream.mjpg`, `/api/status?client=ID`; `POST /api/drive`
  `{"client", "direction", "speed"}` (200 `ok`, 409 `blocked`/`busy`, 400), `POST /api/stop`

- [x] **Step 1:** Napiš testy proti serveru na portu 0.

```python
def test_drive_ok(self):          # 200, {"result": "ok"}
def test_drive_blocked(self):     # 409, {"result": "blocked"}
def test_bad_json(self):          # 400, guard.drive se nezavolal
def test_unknown_direction(self): # 400
def test_stop(self):              # 200, guard.stop se zavolal
def test_unknown_path(self):      # 404, i pro "/../guard.py"
```

- [x] **Step 2:** Spusť testy, očekává se selhání.
- [x] **Step 3:** Implementuj server a `__main__`: propojení částí, vlákno volající
  `guard.tick()` po 50 ms, na `SIGTERM`, `SIGINT` i při výjimce `motors.stop()`.
- [x] **Step 4:** Stránka podle náčrtu v návrhu. Povel se opakuje po 150 ms, dokud je
  stisk. `stop` při `pointerup`, `pointercancel`, `pointerleave`, `blur` a
  `visibilitychange`. Šipky a WASD řídí, mezerník zastaví. Zablokované tlačítko je červené.
- [x] **Step 5:** Testy, `biome check` a `html-validate` projdou. Commit `feat: web control`.

### Task 6: Nasazení na robota

**Files:**
- Create: `deploy/jetbot-web.service`, `README.md`

- [x] **Step 1:** Zkopíruj `jetbot_web`, `tests` a `deploy` do `~/jetbot-web` přes `scp`
  a spusť testy na Jetsonu. Všechny projdou.
- [ ] **Step 2:** Kola ve vzduchu. Spusť `python3 -m jetbot_web`, otevři
  `http://192.168.55.1:8080` a s uživatelem ověř čtyři směry a blokování černou páskou.
- [ ] **Step 3:** Za jízdy proces ukonči (`kill`, potom `kill -9`). Po `kill` se motory
  zastaví samy; po `kill -9` je musí vypnout služba z kroku 4.
- [ ] **Step 4:** Nainstaluj službu (vyžaduje `sudo`): `User=robot2`,
  `ExecStart=/usr/bin/python3 -m jetbot_web`, `Restart=on-failure`,
  `ExecStopPost=/usr/bin/python3 -m jetbot_web.motors --off`.
  Zopakuj `kill -9`: motory se do 1 s zastaví. Ověř spuštění po restartu.
- [ ] **Step 5:** Do `README.md` napiš spuštění, zastavení a ladění prahů.
  Commit `feat: deploy as service`.

### Task 7: Wi-Fi a zkouška v provozu

- [x] **Step 1:** Připoj Jetson na Wi-Fi (`nmcli`), název a heslo dodá uživatel.
  Heslo nikam do projektu neukládej.
- [ ] **Step 2:** Otevři web z telefonu přes adresu na Wi-Fi.
- [ ] **Step 3:** Na zemi, s uživatelem: 10 nájezdů na čáru vpřed, 10 z 10 zastaví před
  ní. Když ne, uprav `roi_top` nebo `max_speed` a zkoušky opakuj od začátku.
- [ ] **Step 4:** Čára jen vlevo a jen vpravo blokuje příslušné zatáčení; couvání funguje.
- [ ] **Step 5:** Za jízdy vypni Wi-Fi a potom zavři stránku: robot do 1 s stojí.
- [ ] **Step 6:** Zapiš výsledné prahy do `README.md`. Commit `docs: tuned thresholds`.

### Task 8: Nahrávání snímků (začátek etapy 2)

**Files:** Create `jetbot_web/recorder.py`, `tests/test_recorder.py`; modify `server.py`,
`__main__.py`, `static/index.html`, `static/app.js`, `tests/test_server.py`

Snímky se ukládají na robotu do `~/jetbot-data/session-<čas>/`, popisky z OpenCV
(`forward,left,right`) do `labels.csv`. Interval 0,5 s. Při volném místě pod 1 GB nebo
chybě zápisu se nahrávání vypne; blokování tím nesmí být dotčeno.

- [x] **Step 1:** Testy a `Recorder`.
- [x] **Step 2:** `POST /api/record {"on": bool}`, stav ve `/api/status`, tlačítko NAHRÁVAT.
- [x] **Step 3:** Nasazení na robota a ověření, že snímky a popisky vznikají.

### Task 9: Detekce na světlejší a rozmazanou pásku

**Files:** Modify `jetbot_web/detector.py`, `tests/test_detector.py`

Práh se odvozuje od jasu podlahy (0,72 × 75. percentil), hrany Canny 30/90, podíl hrany 0,3.
Na 57 ručně popsaných snímcích: přehlédnuto 9 → 3, falešné blokování 1 → 0.
Parametry byly vybrány na témže vzorku. Zbývá známá slabina: odlesk pásku rozdělí.

- [x] **Step 1:** Testy (nejdřív selhaly na staré detekci) a úprava; 50 testů prochází
- [x] **Step 2:** Nasazení na robota, testy tam, restart serveru

### Task 10: Automatická anotace v počítači

**Files:** Create `tools/labels.py`, `tools/test_labels.py`

Pro každou složku `data/session-*` zapíše `auto.csv` (návrh z detekce). `labels.csv`
z robota se nemění.

- [x] **Step 1:** Testy a kód
- [x] **Step 2:** Spuštění na všech nasbíraných snímcích

### Task 11: Stránka na kontrolu popisků

**Files:** Create `tools/label.py`, `tools/label.html`, `tools/label.js`, `tools/test_label.py`

Běží jen na tomto počítači (127.0.0.1). Ukáže snímek s hranicí hlídané oblasti a zónami,
klávesami se přepíná vpřed/vlevo/vpravo, Enter potvrdí. Ukládá do `checked.csv`.

- [x] **Step 1:** Testy a server
- [x] **Step 2:** Stránka, kontrola v prohlížeči
- [x] **Step 3:** Uživatel projde snímky

