# pve-snmp-memory

Guest-observed RAM usage for SNMP-enabled QEMU guests on Proxmox VE, including RouterOS. The collector polls HOST-RESOURCES-MIB every 10 seconds and writes atomic byte-count cache files under /run/proxmox-rmem. The intended PVE integration accepts data younger than 30 seconds, preserves memhost, and otherwise falls back to native reporting.

## Collector setup (development preview)

Install python3 and snmp, then as root:

```sh
install -d /opt/pve-snmp-memory
install -m 0644 collector.py /opt/pve-snmp-memory/
install -m 0600 config.example.json /etc/pve-snmp-memory.json
# Edit the config with actual VM IDs, addresses and SNMP credentials.
install -m 0644 pve-snmp-memory.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now pve-snmp-memory
journalctl -u pve-snmp-memory -f
```

Each VM accepts Net-SNMP command options in snmp_args, including SNMPv2c or SNMPv3. Prefer SNMPv3 authPriv; restrict configuration permissions. Credentials passed as command arguments may be visible locally. Omit index to discover a unique hrStorageRam row; RouterOS commonly uses index 65536 (verify on your device).

## Status

Collector source is implemented but not yet live-tested in this repository. PVE status-path patch and rollback are not included yet; do not expect the GUI to change from installing the collector alone. The previous manual proof of concept targeted qemu-server 9.2.20. Review the installed source before patching.

To uninstall the collector: disable and stop the service, remove its unit and /opt/pve-snmp-memory, then run systemctl daemon-reload. Remove the configuration separately if no longer needed.
