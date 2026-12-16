#!/usr/bin/env bash
# Installs JetBot web control as a systemd service. See docs/instalace.md.
set -euo pipefail

SOURCE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
SERVICE="jetbot-web"
UNIT="/etc/systemd/system/$SERVICE.service"
CONFIG="/etc/default/$SERVICE"
PYTHON="/usr/bin/python3"
PORT=8080

usage() {
	cat <<EOF
Instalace JetBot web ovládání.

  sudo bash ${JETBOT_INSTALLER:-install.sh} [volby]

  --check               jen zkontroluje hardware a software, nic nemění
  --no-start            nainstaluje, ale službu nezapne (chybějící hardware nevadí)
  --uninstall           vypne a odstraní službu (kód a snímky zůstanou)
  --user JMÉNO          účet, pod kterým služba poběží (výchozí: kdo volá sudo)
  --i2c-bus ČÍSLO       I2C sběrnice s řadičem motorů (výchozí 1)
  --i2c-address ADRESA  adresa řadiče motorů (výchozí 0x60)
  --camera PIPELINE     GStreamer pipeline jiné kamery (musí končit appsink)
EOF
}

die() {
	echo "CHYBA: $1" >&2
	exit 1
}

check_only=0
no_start=0
uninstall=0
run_user=""
bus_option=""
address_option=""
camera_option=""

while [ $# -gt 0 ]; do
	case "$1" in
		--check) check_only=1 ;;
		--no-start) no_start=1 ;;
		--uninstall) uninstall=1 ;;
		--user | --i2c-bus | --i2c-address | --camera)
			[ $# -ge 2 ] || die "volbě $1 chybí hodnota"
			case "$1" in
				--user) run_user=$2 ;;
				--i2c-bus) bus_option=$2 ;;
				--i2c-address) address_option=$2 ;;
				--camera) camera_option=$2 ;;
			esac
			shift
			;;
		-h | --help)
			usage
			exit 0
			;;
		*) die "neznámá volba $1 (viz --help)" ;;
	esac
	shift
done

if [ "$check_only" = 0 ] && [ "$(id -u)" != 0 ]; then
	die "spusť přes sudo"
fi

if [ "$uninstall" = 1 ]; then
	[ "$check_only" = 0 ] || die "--check a --uninstall nejdou dohromady"
	if [ -f "$UNIT" ]; then
		systemctl disable --now "$SERVICE" || true
		rm -f "$UNIT"
		systemctl daemon-reload
		echo "Služba odstraněna. Kód, $CONFIG a ~/jetbot-data zůstaly."
	else
		echo "Služba není nainstalovaná."
	fi
	exit 0
fi

run_user=${run_user:-${SUDO_USER:-$(id -un)}}
[ "$run_user" != "root" ] || die "zadej běžný účet: --user JMÉNO"
home=$(getent passwd "$run_user" | cut -d: -f6) || die "účet $run_user neexistuje"
destination="$home/$SERVICE"

# Values from an earlier installation stay unless an option replaces them.
saved() {
	[ -f "$CONFIG" ] || return 0
	sed -n "s/^$1=//p" "$CONFIG" | tail -n 1 | sed 's/^"\(.*\)"$/\1/'
}

bus=${bus_option:-$(saved JETBOT_I2C_BUS)}
bus=${bus:-1}
address=${address_option:-$(saved JETBOT_I2C_ADDRESS)}
address=${address:-0x60}
camera=${camera_option:-$(saved JETBOT_CAMERA)}

[[ "$bus" =~ ^[0-9]+$ ]] || die "I2C sběrnice musí být číslo, ne '$bus'"
[[ "$address" =~ ^(0x[0-9a-fA-F]+|[0-9]+)$ ]] || die "špatná I2C adresa '$address'"
[[ "$camera" != *'"'* ]] || die "pipeline kamery nesmí obsahovat uvozovky"

failures=0
ok() { echo "  OK     $1"; }
warn() { echo "  POZOR  $1"; }
fail() {
	echo "  CHYBÍ  $1"
	failures=$((failures + 1))
}
# Without a start, missing hardware is not a reason to refuse the installation.
missing_hardware() {
	if [ "$no_start" = 1 ]; then warn "$1"; else fail "$1"; fi
}

# The service runs as the user, so the libraries must be visible to that account.
as_user() {
	if [ "$(id -u)" = 0 ]; then
		runuser -u "$run_user" -- "$@"
	else
		"$@"
	fi
}

check_software() {
	if ! command -v systemctl >/dev/null; then
		fail "systemd (systemctl)"
	fi
	if ! "$PYTHON" -c "import sys; sys.exit(sys.version_info < (3, 6))" 2>/dev/null; then
		fail "Python 3.6 nebo novější jako $PYTHON"
		return
	fi
	ok "$("$PYTHON" --version 2>&1)"
	if ! as_user "$PYTHON" -c "import cv2, numpy" 2>/dev/null; then
		fail "OpenCV a NumPy pro Python (na JetPacku jsou předinstalované)"
		return
	fi
	ok "OpenCV a NumPy"
	if as_user "$PYTHON" -c "import cv2, re, sys
sys.exit(not re.search(r'GStreamer:\s+YES', cv2.getBuildInformation()))"; then
		ok "OpenCV umí GStreamer"
	else
		fail "OpenCV bez GStreameru, kamera by nefungovala"
	fi
	if (cd "$SOURCE" && as_user "$PYTHON" -B -c "from jetbot_web.netdetector import NetDetector
NetDetector('models/blocker.onnx', 'models/blocker.json')"); then
		ok "neuronová síť se načte a spočítá"
	else
		fail "tahle verze OpenCV nespustí models/blocker.onnx"
	fi
}

check_hardware() {
	if [ -f /etc/nv_tegra_release ]; then
		ok "Jetson: $(head -n 1 /etc/nv_tegra_release | cut -d, -f1-2)"
	else
		warn "tohle není NVIDIA Jetson"
	fi
	if [ -n "$camera" ]; then
		warn "vlastní pipeline kamery, ověř ji po spuštění v prohlížeči"
	elif command -v gst-inspect-1.0 >/dev/null &&
		gst-inspect-1.0 nvarguscamerasrc >/dev/null 2>&1; then
		ok "ovladač CSI kamery (nvarguscamerasrc)"
	else
		missing_hardware "ovladač CSI kamery (nvarguscamerasrc), případně --camera"
	fi
	if [ ! -e "/dev/i2c-$bus" ]; then
		missing_hardware "I2C sběrnice /dev/i2c-$bus (viz --i2c-bus)"
	elif [ ! -r "/dev/i2c-$bus" ] || [ ! -w "/dev/i2c-$bus" ]; then
		warn "k /dev/i2c-$bus nemáš přístup, řadič motorů ověř přes sudo"
	# Reading one byte does not move anything.
	elif "$PYTHON" -c "import fcntl, os, sys
fd = os.open('/dev/i2c-' + sys.argv[1], os.O_RDWR)
fcntl.ioctl(fd, 0x0703, int(sys.argv[2], 0))
os.read(fd, 1)" "$bus" "$address" 2>/dev/null; then
		ok "řadič motorů na sběrnici $bus, adrese $address"
	else
		missing_hardware "řadič motorů: na sběrnici $bus, adrese $address nic neodpovídá"
	fi
}

echo "Kontrola (účet $run_user):"
check_software
check_hardware
if [ "$failures" -gt 0 ]; then
	die "kontrola našla chyb: $failures. Nic se nezměnilo."
fi
if [ "$check_only" = 1 ]; then
	echo "Vše potřebné je k dispozici."
	exit 0
fi

# Stopping runs ExecStopPost, which switches the motors off.
if [ -f "$UNIT" ]; then
	systemctl stop "$SERVICE" || true
fi

if [ "$SOURCE" != "$(cd "$destination" 2>/dev/null && pwd -P)" ]; then
	if [ -e "$destination" ]; then
		backup="$destination.bak-$(date +%Y%m%d-%H%M%S)"
		mv "$destination" "$backup"
		echo "Původní verze přesunuta do $backup"
	fi
	mkdir -p "$destination"
	for item in install.sh jetbot_web models deploy tests; do
		cp -r "$SOURCE/$item" "$destination/"
	done
	find "$destination" -name __pycache__ -type d -prune -exec rm -rf {} +
	chown -R "$run_user:" "$destination"
fi

for group in i2c video; do
	getent group "$group" >/dev/null || groupadd --system "$group"
done
usermod -aG i2c,video "$run_user"

{
	echo "# Nastavení jetbot-web. Po změně: sudo systemctl restart $SERVICE"
	echo "JETBOT_I2C_BUS=$bus"
	echo "JETBOT_I2C_ADDRESS=$address"
	echo "JETBOT_CAMERA=\"$camera\""
} >"$CONFIG"

sed -e "s|^User=.*|User=$run_user|" -e "s|/home/robot2/jetbot-web|$destination|" \
	"$SOURCE/deploy/$SERVICE.service" >"$UNIT"
systemctl daemon-reload

if [ "$no_start" = 1 ]; then
	echo "Nainstalováno do $destination. Zapneš: sudo systemctl enable --now $SERVICE"
	exit 0
fi

systemctl enable "$SERVICE"
since=$(date "+%Y-%m-%d %H:%M:%S")
systemctl restart "$SERVICE"

echo "Čekám, až se web rozběhne..."
running=0
for _ in $(seq 1 30); do
	sleep 1
	if systemctl is-active --quiet "$SERVICE" &&
		"$PYTHON" -c "import urllib.request
urllib.request.urlopen('http://127.0.0.1:$PORT/', timeout=2)" 2>/dev/null; then
		running=1
		break
	fi
done
if [ "$running" = 0 ]; then
	journalctl -u "$SERVICE" --since "$since" --no-pager | tail -n 30 >&2
	die "služba se nerozběhla (výpis výše). Vypneš: sudo systemctl disable --now $SERVICE"
fi
if journalctl -u "$SERVICE" --since "$since" --no-pager | grep -q "camera did not open"; then
	warn "kamera se neotevřela, robot smí jen couvat"
fi

echo "Hotovo. Ovládání: http://$(hostname -I | awk '{ print $1 }'):$PORT"
echo "První zkoušku udělej s koly ve vzduchu a ověř směry i blokování čárou."
