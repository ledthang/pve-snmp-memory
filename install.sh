#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run as root"; exit 1; }
command -v snmpget >/dev/null || { echo "Install snmp first"; exit 1; }
command -v snmpwalk >/dev/null
install -d /opt/pve-snmp-memory
install -m 0644 collector.py patcher.py /opt/pve-snmp-memory/
if [ ! -e /etc/pve-snmp-memory.json ]; then
    install -m 0600 config.example.json /etc/pve-snmp-memory.json
    echo "Edit /etc/pve-snmp-memory.json and rerun installer."
    exit 0
fi
python3 /opt/pve-snmp-memory/patcher.py apply
install -m 0644 pve-snmp-memory.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now pve-snmp-memory.service
systemctl restart pve-snmp-memory.service
echo "Restart pvestatd and pvedaemon during a suitable maintenance window."
