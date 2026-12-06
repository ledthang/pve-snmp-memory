import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from patcher import BLOCK

class TestCache(unittest.TestCase):
    def test_cache_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "101"
            script = 'my $res = {101 => {pid=>42, maxmem=>1000, mem=>900, memhost=>900}};' + BLOCK.replace("/run/proxmox-rmem", directory) + 'print "$res->{101}->{mem},$res->{101}->{memhost}";'
            for value, age, expected in [(None, 0, 900), ("123\n", 0, 123), ("123\n", 35, 900), ("123\n", -60, 900), ("bad\n", 0, 900), ("1001\n", 0, 900), ("0\n", 0, 0), ("123\n60\n", 35, 123), ("123\n5\n", 10, 900), ("123\nbad\n", 0, 900), ("123\n0\n", 0, 900), ("123\n99999\n", 0, 900)]:
                with self.subTest(value=value, age=age):
                    path.unlink(missing_ok=True)
                    if value is not None:
                        path.write_text(value)
                        stamp = time.time() - age
                        os.utime(path, (stamp, stamp))
                    output = subprocess.check_output(["perl", "-e", script], text=True)
                    self.assertEqual(output, f"{expected},900")
