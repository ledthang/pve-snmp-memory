# Changelog

## 0.1.0 (release candidate)

- Background SNMP polling with atomic cache and 30-second TTL.
- Fast and full PVE VM status override with native fallback and preserved memhost.
- Verified live collector stop/start recovery and managed patch upgrade on qemu-server 9.2.20.
- Package checksum verification, versioned backups, guarded restore and management-service restart.
- CI source-transform and Perl cache regression tests.

Pending: CI results, live uninstall/restore, stale-cache and package upgrade validation.

- Configurable polling interval, per-record cache TTL and worker concurrency, with backward-compatible defaults and configuration validation.
