#!/usr/bin/env bash
# Builds one file that carries the committed code and installs it.
set -euo pipefail

cd "$(dirname "$0")/.."
output=${1:-dist/jetbot-install.run}
mkdir -p "$(dirname "$output")"

{
	cat <<'HEADER'
#!/usr/bin/env bash
# JetBot web control installer. Usage: sudo bash jetbot-install.run [--help]
set -euo pipefail
unpacked=$(mktemp -d)
trap 'rm -rf "$unpacked"' EXIT
# The service account must be able to read the files for the checks.
chmod 755 "$unpacked"
start=$(awk '/^__PAYLOAD__$/ { print NR + 1; exit }' "$0")
tail -n +"$start" "$0" | tar -xz -C "$unpacked"
JETBOT_INSTALLER=$(basename "$0") bash "$unpacked/install.sh" "$@"
exit
__PAYLOAD__
HEADER
	git archive --format=tar.gz HEAD install.sh jetbot_web models deploy tests
} >"$output"

echo "$output ($(wc -c <"$output") B)"
