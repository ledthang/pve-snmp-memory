# pve-snmp-memory

[![CI](https://github.com/ledthang/pve-snmp-memory/actions/workflows/ci.yml/badge.svg)](https://github.com/ledthang/pve-snmp-memory/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![PVE package](https://img.shields.io/badge/qemu--server-9.2.20--9.2.24-orange)

**Guest-reported RAM usage for SNMP-enabled virtual machines on Proxmox VE.**

Proxmox may report QEMU process memory rather than actual guest memory usage when balloon statistics are unavailable. This is particularly noticeable with MikroTik RouterOS CHR, where a mostly idle VM can appear to consume all of its allocated RAM.

This project collects guest memory usage over SNMP and exposes it through the existing PVE VM status paths, without changing guest RAM allocation or hiding host-side memory consumption.

## Compatibility

| Component | Support |
| --- | --- |
| Proxmox VE | Installed `qemu-server` package **9.2.20 through 9.2.24 (inclusive)**; endpoints live-tested |
| Guest | RouterOS 7 verified; other HOST-RESOURCES-MIB agents may work |
| SNMP | v2c / v3 |
| Dependencies | Python 3, Net-SNMP CLI, Perl and systemd |

> [!WARNING]
> This project modifies the package-owned file `/usr/share/perl5/PVE/QemuServer.pm`. It is not an official Proxmox extension. Back up the node first, remove any previous unmanaged patch, and install during a maintenance window. The installer and uninstaller restart PVE management services, which may affect active API sessions or tasks. No guest restart is requested.

## Quick start

Use a PVE node within the supported package range and an SNMP-enabled guest. Back up the node first and run these commands on the PVE host as root during a maintenance window:

```bash
apt install -y git python3 snmp
git clone https://github.com/ledthang/pve-snmp-memory.git
cd pve-snmp-memory
sh install.sh
```

On a fresh install, the first invocation creates the example configuration and exits without patching PVE. If the configuration already exists, the installer can apply the patch immediately. For a fresh install, replace the example VM ID, guest address, and SNMP settings before rerunning:

```bash
nano /etc/pve-snmp-memory.json
sh install.sh
```

The installer verifies the package, applies the patch, enables the collector, and restarts the management services. After a successful poll, [verify both VM status paths and compare `mem` with the collector sample](#verify-installation).

### Compatibility preflight and experimental versions

The default version range is inclusive, using Debian package-version comparison. Versions between the tested endpoints are permitted but have not all been live-tested.

```bash
sh install.sh --check          # Check supported version, source, backup and candidate syntax
sh install.sh --check --force  # Same checks on an out-of-range version
sh install.sh --force          # Attempt installation on an out-of-range version
```

The check mode does not patch the installed module or restart services (it may create the patch state directory and lock). The force option bypasses **only** the version range, not package checksum verification, managed patch hashes, backup integrity, source anchors/context or Perl syntax checks. Detected conflicts abort rather than overwrite another patch. A successful preflight does not guarantee runtime compatibility. Use a maintenance window, verify both status paths after applying, and run `sh uninstall.sh` to restore the verified original if necessary. Rollback can refuse if the installed package or module has changed since patching.

The same options are available directly as `python3 patcher.py check --force` and `python3 patcher.py apply --force`; direct apply does not restart services.

## Features

- SNMPv2c and SNMPv3 through Net-SNMP; automatic RAM storage index discovery or explicit index.
- Configurable polling interval, cache TTL and parallel polling.
- Atomic local cache; no SNMP requests in the PVE status path.
- Shared override logic for fast and full VM status queries.
- Native memory fallback for missing, expired or invalid cache data.
- Preserves `memhost` and `maxmem`; does not reclaim RAM or modify VM configuration.
- Version-gated patching, package checksum verification, versioned backups and guarded rollback.
- In-place upgrades, idempotent installation and systemd lifecycle management.

## Configuration

Configuration file: `/etc/pve-snmp-memory.json` (root-owned, mode 0600 recommended).

```json
{
  "poll_interval_seconds": 10,
  "cache_ttl_seconds": 30,
  "max_workers": 8,
  "vms": {
    "120": {
      "host": "192.0.2.1",
      "snmp_args": ["-v2c", "-c", "REPLACE_ME"],
      "index": 65536
    }
  }
}
```

Replace the VM ID, address and SNMP credentials with your own values. Add another entry under `vms` for each monitored guest.

| Setting | Default | Description |
| --- | ---: | --- |
| `poll_interval_seconds` | 10 | Time between polling-cycle starts, 1–3600 seconds |
| `cache_ttl_seconds` | 30 | Maximum accepted sample age, 2–86400 seconds |
| `max_workers` | 8 | Concurrent VM polling workers, 1–64 |
| `vms.<vmid>.host` | Required | Reachable SNMP agent address |
| `vms.<vmid>.snmp_args` | Required | Net-SNMP authentication/version arguments |
| `vms.<vmid>.index` | Auto-discover | Optional RAM storage row index |

Global settings must be integers, and TTL must exceed the polling interval. A TTL at least three times the interval is a useful starting point; allow additional headroom for SNMP latency and multiple polling batches. If a polling cycle takes longer than the interval, the next cycle starts after it finishes.

The collector reloads configuration at the beginning of each cycle. No service restart is required for configuration changes after installing the current code. Updated TTL applies to the next successful sample; an existing sample retains its original TTL until replaced or expired. Older configurations containing only `vms` use the defaults.

### RouterOS: verify SNMP

Enable SNMP on the guest, restrict permitted source addresses to the PVE host, and verify connectivity from PVE:

```bash
snmpwalk -v2c -c 'COMMUNITY' ROUTER_IP .1.3.6.1.2.1.25.2.3.1.3
```

Find the RAM row and use its final OID component as the index. RouterOS often uses `65536`, but verify it on your device. Omit `index` to discover a unique `hrStorageRam` row automatically.

For example, inspect the allocation unit and used units:

```bash
snmpget -v2c -c 'COMMUNITY' -Oqv ROUTER_IP \
  .1.3.6.1.2.1.25.2.3.1.4.65536 \
  .1.3.6.1.2.1.25.2.3.1.6.65536
```

Their product is the guest-reported used memory in bytes. The collector also validates the total storage size.

### Security

Prefer SNMPv3 with authPriv where available. Pass the appropriate Net-SNMP arguments through `snmp_args`. Protect the configuration file and never commit real credentials. Command-line SNMP credentials may be visible to local processes/users; use a trusted management network and restrict SNMP access.

## Example

Observed on a running RouterOS 7 VM with 2 GiB allocated RAM:

| Metric | Native PVE | With pve-snmp-memory |
| --- | ---: | ---: |
| Guest memory (`mem`) | ~2,103 MiB | ~275 MiB |
| Host memory (`memhost`) | ~2,103 MiB | ~2,103 MiB |
| Allocated RAM (`maxmem`) | 2,048 MiB | 2,048 MiB |
| Reported guest utilization | ~103% | ~13.4% |

These are measurements from one test VM, not a reduction in physical memory consumption.

## How it works

```mermaid
flowchart TD
    A[SNMP-enabled guests] -->|Background polling| B[Python collector]
    B -->|Atomic publish| C["/run/proxmox-rmem/VMID"]
    D["PVE vmstatus()"] --> E{Fast or full status}
    E --> F[Native fast status]
    E --> G[Full status and QMP]
    F --> H{Fresh valid cache?}
    G --> H
    C --> H
    H -->|Yes| I[Override mem only]
    H -->|No| J[Keep native memory]
    I --> K[Return VM status]
    J --> K
```

The collector queries HOST-RESOURCES-MIB and publishes one file per VM. Each record contains used bytes on the first line and TTL seconds on the second. The modification time represents sample publication time. Legacy single-line records use the default 30-second TTL.

Both fast and full PVE status paths use the same cache-validation helper. Only running VMs with valid samples between zero and `maxmem` are overridden. A failed poll leaves the last sample available until its TTL expires. No network I/O occurs in the override itself.

## Operations

### Verify installation

```bash
systemctl status pve-snmp-memory
python3 /opt/pve-snmp-memory/patcher.py status
pvesh get /nodes/$(hostname)/qemu --output-format json-pretty
pvesh get /nodes/$(hostname)/qemu/120/status/current --output-format json-pretty
```

Replace `120` with the VM ID from your configuration. Compare `mem` with the cached sample; `memhost` continues to report native host memory.

### Monitor the collector

```bash
journalctl -u pve-snmp-memory -f
watch -n 1 'stat -c "%y" /run/proxmox-rmem/120; head -n 1 /run/proxmox-rmem/120'
```

The collector logs errors rather than every successful poll. Replace `120` with your VM ID.

### Upgrade

```bash
cd pve-snmp-memory
git pull --ff-only
sh install.sh
```

Managed patches are regenerated from the verified original backup, not stacked on the previous patch. Configuration and existing backups are retained.

After upgrading PVE itself, check the installed package version and patch status:

```bash
dpkg-query -W qemu-server
python3 /opt/pve-snmp-memory/patcher.py status
```

Package updates may replace the patched module. There is no automatic re-patching, and versions outside the supported range are rejected by default. Use the experimental preflight and force options above only after reviewing the new package.

### Uninstall

```bash
cd pve-snmp-memory
sh uninstall.sh
dpkg -V qemu-server
```

The uninstaller verifies and restores the original module, disables the collector, removes its installed code and unit, and restarts PVE management services. Configuration and backups remain for future reinstalls.

### Backup locations

| Path | Purpose |
| --- | --- |
| `/var/lib/pve-snmp-memory/<version>/original.pm` | Original package module, never overwritten with different content |
| `/var/lib/pve-snmp-memory/patch.json` | Original/patched SHA256 and package version |
| `/var/lib/pve-snmp-memory/lock` | Patch-operation lock |
| `/run/proxmox-rmem/<vmid>` | Volatile sample cache |

The patcher verifies the original against the installed dpkg checksum manifest, checks managed hashes, and runs a Perl syntax check after patching or restoring. A syntax-check failure restores the preceding module. If an unmanaged modification or checksum mismatch is detected, investigate rather than force an overwrite.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No cache file | SNMP reachability, credentials, RAM index and collector journal |
| Cache exists but memory is native | File age, VM ID, TTL, sample bounds and patch status |
| Memory returns to native during an outage | Expected fallback; check SNMP connectivity |
| Patch rejected | Run `sh install.sh --check`; inspect version, source anchors, package checksum, unmanaged edits or backup integrity |
| Subroutine redefined warnings during syntax check | Observed on both original and patched PVE modules in testing; confirm the final syntax result is OK |

To test fallback and recovery, stop the collector, query VM status, then start it again and wait for a successful poll. Stopping the service removes its runtime directory; this verifies missing-cache fallback, not stale-cache expiration independently.

## Development and validation

```bash
python3 -m compileall -q collector.py patcher.py tests
sh -n install.sh && sh -n uninstall.sh
python3 -m unittest discover -s tests -v
```

Live-tested on RouterOS 7 with `qemu-server 9.2.20`: polling, fast/full API override, host-memory preservation, stop/start fallback and recovery, managed upgrade, backup migration, uninstall and reinstall with uninterrupted guest uptime.

On `qemu-server 9.2.24`, source transformation, Perl syntax, installation, collector startup and the list API memory override with preserved host memory were verified on a live RouterOS VM. Full-status API, TTL expiry and rollback were not separately live-tested on this version.

Automated tests cover source transformation, cache validation, TTL and configuration settings. Live testing of configurable TTL, stale-cache expiry and compatibility with future PVE packages remains pending. See [CI](https://github.com/ledthang/pve-snmp-memory/actions) for the current automated test status and [CHANGELOG.md](CHANGELOG.md) for changes.

## License

[MIT](LICENSE). Not affiliated with Proxmox or MikroTik.
