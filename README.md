# pve-snmp-memory

Guest-observed memory reporting for SNMP-enabled QEMU guests in Proxmox VE. Poll SNMP outside the PVE status path, publish atomic per-VM cache files, and fall back to native PVE memory reporting when measurements expire.

Development status: not yet validated on a live PVE host.
