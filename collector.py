#!/usr/bin/env python3
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

BASE = ".1.3.6.1.2.1.25.2.3.1"
CACHE = Path("/run/proxmox-rmem")
CONFIG = Path("/etc/pve-snmp-memory.json")

def query(vm, operation, *oids):
    args = vm["snmp_args"]
    result = subprocess.run([operation, "-On", "-OQ", "-t", "2", "-r", "0",
                             *args, vm["host"], *oids],
                            capture_output=True, text=True, timeout=8, check=True)
    return dict(line.split(" = ", 1) for line in result.stdout.splitlines()
                if " = " in line)

def measure(vm):
    index = vm.get("index")
    if index is None:
        rows = query(vm, "snmpwalk", BASE + ".2")
        indexes = [oid.rsplit(".", 1)[1] for oid, value in rows.items()
                   if value.strip().lstrip(".") == "1.3.6.1.2.1.25.2.1.2"]
        if len(indexes) != 1:
            raise ValueError("expected exactly one RAM storage row; configure index")
        index = indexes[0]
    if not re.fullmatch(r"[0-9]+", str(index)):
        raise ValueError("invalid storage index")
    oids = [f"{BASE}.{column}.{index}" for column in (4, 5, 6)]
    rows = query(vm, "snmpget", *oids)
    unit, size, used = (int(rows[oid]) for oid in oids)
    if not (unit > 0 and size > 0 and 0 <= used <= size):
        raise ValueError("invalid storage counters")
    return unit * used

def publish(vmid, value):
    if not re.fullmatch(r"[1-9][0-9]*", str(vmid)):
        raise ValueError("invalid VM ID")
    with tempfile.NamedTemporaryFile(mode="w", dir=CACHE, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(f"{value}\n")
            f.flush()
            os.fchmod(f.fileno(), 0o644)
            os.replace(tmp, CACHE / str(vmid))
        finally:
            tmp.unlink(missing_ok=True)

def main():
    CACHE.mkdir(mode=0o755, parents=True, exist_ok=True)
    while True:
        start = time.monotonic()
        try:
            config = json.loads(CONFIG.read_text())
            from concurrent.futures import ThreadPoolExecutor
            def poll(item):
                vmid, vm = item
                try:
                    publish(vmid, measure(vm))
                except Exception as exc:
                    print(f"VM {vmid}: {type(exc).__name__}", flush=True)
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(poll, config["vms"].items()))
        except Exception as exc:
            print(f"Configuration: {type(exc).__name__}", flush=True)
        time.sleep(max(0, 10 - (time.monotonic() - start)))

if __name__ == "__main__":
    main()
