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

## PVE integration (experimental)

Supported package: qemu-server 9.2.20 only. Back up the node and remove any previous manual patch before installation. Run `apt install python3 snmp`, then `sh install.sh`. On first invocation the example config is installed; edit it and rerun. Review the patch with `python3 /opt/pve-snmp-memory/patcher.py status`, The installer restarts pvestatd, pvedaemon and pveproxy; run during a maintenance window.

The patch changes only mem for running VMs with a fresh valid cache value no greater than maxmem; memhost is unchanged. Cache expires after 30 seconds. No SNMP calls occur in the PVE API path. The patcher checks the package version and source anchor, backs up the original, checks Perl syntax and restores on failure. It refuses to restore over unrelated modifications.

After package upgrades, run status again; do not apply to new versions without reviewing the changed source. No automatic re-patching is enabled.

Validate with `pvesh get /nodes/$(hostname)/qemu --output-format json`, compare mem with SNMP values and run a guest memory stress test. Stop the collector and verify fallback after 30 seconds. Use `sh uninstall.sh` for rollback, which also restarts PVE services. Configuration and original backup are retained.

Run source-transform unit tests with `python3 -m unittest discover -s tests`. Live integration verified on RouterOS 7 and qemu-server 9.2.20: fast/full API, collector stop/start fallback and recovery, and in-place upgrade. Stale-cache expiry and uninstall remain to be verified on a live node. This is an experimental patch to a package-owned file.

Managed patches can be upgraded in place by rerunning install.sh; the original backup is retained. Both fast and full VM status paths apply the same cached memory override.

## Backup and upgrade safety

The original module must match the installed qemu-server package MD5 manifest. The patcher retains an immutable-by-policy versioned backup under `/var/lib/pve-snmp-memory/<version>/original.pm`, migrating a verified legacy backup without deleting it. Managed patches are checked using SHA256. If the package checksum, version or managed hash differs, stop and investigate; no automatic package-upgrade patching. The installer and uninstaller restart management services, not guest VMs. Schedule a maintenance window because active API sessions/tasks may be affected.
