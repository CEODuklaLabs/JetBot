# Instalace na jiného robota

## Co musí robot mít

- NVIDIA Jetson s obrazem JetPack (vyzkoušený robot: Jetson Nano 4 GB, L4T R32.7.1).
  Python, OpenCV i NumPy v obrazu už jsou, internet není potřeba.
- Kameru CSI (IMX219).
- Řadič motorů PCA9685 na I2C se stejným zapojením kanálů jako JetBot
  (viz `jetbot_web/motors.py`).

## Instalace

Zkopíruj `jetbot-install.run` na robota a spusť ho:

```
scp jetbot-install.run uzivatel@adresa-robota:
ssh uzivatel@adresa-robota
bash jetbot-install.run --check   # jen kontrola, nic nemění
sudo bash jetbot-install.run      # instalace a spuštění
```

Skript nainstaluje kód do `~/jetbot-web`, přidá účet do skupin `i2c` a `video`, založí
službu `jetbot-web`, která startuje po zapnutí, a vypíše adresu webu. Starší
`~/jetbot-web` nesmaže, jen přejmenuje na `~/jetbot-web.bak-<čas>`.

Bez souboru `.run` jde totéž z naklonovaného repozitáře: `sudo bash install.sh`.

## Jiný hardware

| Co se liší | Volba |
|---|---|
| I2C sběrnice (třeba novější desky Jetson) | `--i2c-bus 7` |
| Adresa řadiče motorů | `--i2c-address 0x40` |
| Jiná kamera | `--camera "v4l2src ! videoconvert ! video/x-raw, width=640, height=360, format=BGR ! appsink drop=1 max-buffers=1"` |

Nastavení se uloží do `/etc/default/jetbot-web`. Na jiné desce ani s jinou kamerou
zatím nic vyzkoušené není.

## Před první jízdou

- Zkoušej s koly ve vzduchu: vpřed, vzad, doleva, doprava.
- Síť se učila na obraze z jedné kamery a na jedné podlaze. Na jiném robotu nebo
  podlaze může čáru přehlédnout, proto blokování znovu ověř. Když selhává, je potřeba
  nasbírat nové snímky a síť doučit, nebo přidat do `ExecStart` volbu `--opencv`.
- Web nemá přihlášení. Kdo je na stejné síti, může robota řídit.

## Odinstalace

```
sudo bash jetbot-install.run --uninstall
```

Kód a snímky v `~/jetbot-data` zůstanou.

## Jak vytvořit nový instalační soubor

Po změně kódu a commitu spusť `bash deploy/make_installer.sh`. Vznikne
`dist/jetbot-install.run`.
