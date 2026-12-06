#!/bin/sh
set -eu
[ "$(id -u)" = 0 ] || exit 1
python3 /opt/pve-snmp-memory/patcher.py remove
systemctl disable --now pve-snmp-memory.service
rm -f /etc/systemd/system/pve-snmp-memory.service
rm -f /opt/pve-snmp-memory/collector.py /opt/pve-snmp-memory/patcher.py
systemctl daemon-reload
systemctl restart pvestatd pvedaemon pveproxy
echo "Config and backup retained."
