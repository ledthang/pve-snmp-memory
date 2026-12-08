#!/usr/bin/env python3
"""Conservative local PVE patch manager; refuses unknown layouts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import fcntl
import subprocess
import tempfile

TARGET = Path("/usr/share/perl5/PVE/QemuServer.pm")
STATE = Path("/var/lib/pve-snmp-memory")
MIN_VERSION = "9.2.20"
MAX_VERSION = "9.2.24"
MARK = "# pve-snmp-memory begin"
ANCHOR = re.compile(r"(?m)^([ \t]*)\$qmpclient->queue_execute\(undef, 2\);[ \t]*$")
BLOCK = r"""
# pve-snmp-memory begin
foreach my $rmem_id (keys %$res) {
    my $rmem_vm = $res->{$rmem_id};
    next unless $rmem_id =~ /\A[0-9]+\z/ && $rmem_vm->{pid};
    next unless defined($rmem_vm->{maxmem}) && $rmem_vm->{maxmem} > 0;
    my $rmem_path = "/run/proxmox-rmem/$rmem_id";
    if (open(my $rmem_fh, '<', $rmem_path)) {
        my @rmem_stat = stat($rmem_fh);
        my $rmem_age = @rmem_stat ? time() - $rmem_stat[9] : -1;
        my $rmem_value = <$rmem_fh>;
        my $rmem_ttl_line = <$rmem_fh>;
        close($rmem_fh);
        my $rmem_ttl = 30; # Legacy one-line cache records
        if (defined($rmem_ttl_line)) {
            next unless $rmem_ttl_line =~ /\A([0-9]{1,5})\n?\z/;
            $rmem_ttl = 0 + $1;
            next unless $rmem_ttl >= 2 && $rmem_ttl <= 86400;
        }
        next unless $rmem_age >= 0 && $rmem_age < $rmem_ttl;
        next unless defined($rmem_value) && $rmem_value =~ /\A([0-9]{1,16})\n?\z/;
        my $rmem_bytes = 0 + $1;
        next if $rmem_bytes > $rmem_vm->{maxmem};
        $rmem_vm->{mem} = $rmem_bytes;
    }
}
# pve-snmp-memory end
"""
def supported_version(version):
    return all(subprocess.run(["dpkg", "--compare-versions", version, op, bound]).returncode == 0
               for op, bound in (("ge", MIN_VERSION), ("le", MAX_VERSION)))

def prepare_patch(source):
    verify_package(source)
    try:
        return transform(source.decode()).encode()
    except (ValueError, UnicodeError) as exc:
        raise SystemExit(f"patch conflict: {exc}; source left unchanged") from exc

def digest(data):
    return hashlib.sha256(data).hexdigest()

def transform(source):
    if MARK in source:
        raise ValueError("already patched")
    matches = list(ANCHOR.finditer(source))
    if len(matches) != 1:
        raise ValueError("expected exactly one QMP anchor")
    m = matches[0]
    context = source[max(0, m.start()-2500):m.start()]
    if "query-status" not in context or "keys %$list" not in context:
        raise ValueError("unexpected QMP status context")
    fast = list(re.finditer(r"(?m)^([ \t]*)return \$res if !\$full;[ \t]*$", source))
    if len(fast) != 1 or fast[0].start() >= m.start():
        raise ValueError("unexpected fast status return")
    f = fast[0]
    body = BLOCK.strip().splitlines()[1:-1]
    helper = "\n".join([f[1] + MARK, f[1] + "my $rmem_override = sub {",
                        *[f[1] + "    " + line for line in body],
                        f[1] + "};", f[1] + "# pve-snmp-memory end",
                        f[1] + "$rmem_override->() if !$full;"]) + "\n"
    return (source[:f.start()] + helper + source[f.start():m.end()]
            + "\n" + m[1] + "$rmem_override->();" + source[m.end():])

def atomic_write(path, data, reference):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            st = reference.stat()
            os.fchown(f.fileno(), st.st_uid, st.st_gid)
            os.fchmod(f.fileno(), st.st_mode & 0o7777)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

def check(path):
    subprocess.run(["perl", "-c", str(path)], check=True)

def verify_package(data):
    manifest = Path("/var/lib/dpkg/info/qemu-server.md5sums")
    relative = str(TARGET).lstrip("/")
    matches = [line.split()[0] for line in manifest.read_text().splitlines()
               if len(line.split()) == 2 and line.split()[1] == relative]
    if len(matches) != 1 or hashlib.md5(data).hexdigest() != matches[0]:
        raise SystemExit("source differs from installed package checksum; refusing to patch or restore")

def save_backup(version, original):
    verify_package(original)
    directory = STATE / version
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / "original.pm"
    if path.exists():
        if path.read_bytes() != original:
            raise SystemExit("versioned backup differs; refusing overwrite")
    else:
        atomic_write(path, original, TARGET)
    return path

def save_metadata(path, meta):
    # The state directory is root-only; replace metadata atomically.
    if not path.exists():
        path.touch(mode=0o600)
    atomic_write(path, json.dumps(meta).encode(), path)

def main():
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    STATE.mkdir(mode=0o700, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run()

def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["apply", "remove", "status", "check"])
    parser.add_argument("--force", action="store_true", help="allow untested package versions; never bypass integrity checks")
    args = parser.parse_args()
    if args.force and args.action not in ("apply", "check"):
        parser.error("--force requires apply or check")
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    current = TARGET.read_bytes()
    metadata = STATE / "patch.json"
    version = subprocess.check_output(["dpkg-query", "-W", "-f=${Version}", "qemu-server"], text=True).strip()
    if not re.fullmatch(r"[0-9A-Za-z.+:~\-]+", version):
        raise SystemExit("invalid package version")
    backup = STATE / version / "original.pm"
    if not backup.exists():
        backup = STATE / "original.pm"  # legacy migration
    if args.action == "status":
        if MARK.encode() not in current:
            print("not patched")
        elif metadata.exists() and digest(current) == json.loads(metadata.read_text())["patched"]:
            print("patched (managed)")
        else:
            raise SystemExit("patched but unmanaged or modified")
        return
    if args.action == "remove":
        if MARK.encode() not in current:
            print("not patched; no restore needed")
            return
        meta = json.loads(metadata.read_text())
        if meta["version"] != version:
            raise SystemExit("installed version differs from backup")
        original = backup.read_bytes()
        verify_package(original)
        if digest(current) != meta["patched"] or digest(original) != meta["original"]:
            raise SystemExit("hash mismatch; refusing to overwrite changes")
        atomic_write(TARGET, original, TARGET)
        try:
            check(TARGET)
        except Exception:
            atomic_write(TARGET, current, TARGET)
            raise
        print("restored original; restart pvestatd and pvedaemon")
        return
    if not supported_version(version):
        warning = f"qemu-server {version} outside supported range {MIN_VERSION}–{MAX_VERSION}"
        if not args.force:
            raise SystemExit(warning + "; use --force to attempt guarded patching")
        print("WARNING: " + warning + "; runtime compatibility not guaranteed")
    if args.action == "check":
        original = current
        if MARK.encode() in current:
            if not metadata.exists() or not backup.exists():
                raise SystemExit("patch conflict: managed metadata or backup missing")
            meta = json.loads(metadata.read_text())
            original = backup.read_bytes()
            if (meta["version"] != version or digest(current) != meta["patched"]
                    or digest(original) != meta["original"]):
                raise SystemExit("patch conflict: managed version or hash mismatch")
        candidate = prepare_patch(original)
        versioned = STATE / version / "original.pm"
        if versioned.exists() and versioned.read_bytes() != original:
            raise SystemExit("patch conflict: versioned backup differs")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "QemuServer.pm"
            path.write_bytes(candidate)
            check(path)
        print("Preflight OK: no detected source or backup conflict; runtime compatibility not verified")
        return
    if MARK.encode() in current:
        if metadata.exists() and digest(current) == json.loads(metadata.read_text())["patched"]:
            original = backup.read_bytes()
            meta = json.loads(metadata.read_text())
            if meta["version"] != version:
                raise SystemExit("installed version differs from backup")
            if digest(original) != meta["original"]:
                raise SystemExit("backup hash mismatch")
            save_backup(version, original)
            updated = prepare_patch(original)
            if updated == current:
                print("already patched")
                return
            atomic_write(TARGET, updated, TARGET)
            try:
                check(TARGET)
            except Exception:
                atomic_write(TARGET, current, TARGET)
                raise
            meta["patched"] = digest(updated)
            save_metadata(metadata, meta)
            print("managed patch upgraded; original backup retained")
            return
        raise SystemExit("patch conflict: unmanaged or modified patch; investigate before applying")
    patched = prepare_patch(current)
    STATE.mkdir(mode=0o700, exist_ok=True)
    save_backup(version, current)
    save_metadata(metadata, {"original": digest(current), "patched": digest(patched), "version": version})
    atomic_write(TARGET, patched, TARGET)
    try:
        check(TARGET)
    except Exception:
        atomic_write(TARGET, current, TARGET)
        raise
    print("patched; no detected source conflict; restart pvestatd and pvedaemon")

if __name__ == "__main__":
    main()
