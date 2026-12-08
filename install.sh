#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run as root"; exit 1; }
case "$#" in
    0) ;;
    1) [ "$1" = "--force" ] || [ "$1" = "--check" ] || { echo "Usage: sh install.sh [--force] [--check]"; exit 2; } ;;
    2) { [ "$1" = "--force" ] && [ "$2" = "--check" ]; } || { [ "$1" = "--check" ] && [ "$2" = "--force" ]; } || { echo "Usage: sh install.sh [--force] [--check]"; exit 2; } ;;
    *) echo "Usage: sh install.sh [--force] [--check]"; exit 2 ;;
esac
check_only=no
force=no
for arg in "$@"; do
    case "$arg" in
        --check) check_only=yes ;;
        --force) force=yes ;;
    esac
done
if [ "$check_only" = yes ]; then
    if [ "$force" = yes ]; then
        exec python3 patcher.py check --force
    fi
    exec python3 patcher.py check
fi
command -v snmpget >/dev/null || { echo "Install snmp first"; exit 1; }
command -v snmpwalk >/dev/null
install -d /opt/pve-snmp-memory
install -m 0644 collector.py patcher.py /opt/pve-snmp-memory/
if [ ! -e /etc/pve-snmp-memory.json ]; then
    install -m 0600 config.example.json /etc/pve-snmp-memory.json
    echo "Edit /etc/pve-snmp-memory.json and rerun installer."
    exit 0
fi
if [ "$force" = yes ]; then
    python3 /opt/pve-snmp-memory/patcher.py apply --force
else
    python3 /opt/pve-snmp-memory/patcher.py apply
fi
install -m 0644 pve-snmp-memory.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable pve-snmp-memory.service
systemctl restart pve-snmp-memory.service
systemctl restart pvestatd pvedaemon pveproxy
