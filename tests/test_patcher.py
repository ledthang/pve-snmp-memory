import unittest
from patcher import transform, MARK

SOURCE = """    return $res if !$full;
    foreach my $vmid (keys %$list) {
        $qmpclient->queue_cmd(vm_qmp_peer($vmid), $statuscb, 'query-status');
    }
    $qmpclient->queue_execute(undef, 2);
    return $res;
"""

class TestTransform(unittest.TestCase):
    def test_insert(self):
        result = transform(SOURCE)
        self.assertIn(MARK, result)
        self.assertLess(result.index(MARK), result.index("return $res"))
        self.assertNotIn("->{memhost} =", result)
        self.assertLess(result.index("$rmem_override->() if !$full;"), result.index("return $res if !$full;"))
        self.assertIn("queue_execute(undef, 2);\n    $rmem_override->();", result)
    def test_missing(self):
        with self.assertRaises(ValueError):
            transform("return 1;")
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            transform(SOURCE + SOURCE)
    def test_already(self):
        with self.assertRaises(ValueError):
            transform(transform(SOURCE))
    def test_wrong_context(self):
        with self.assertRaises(ValueError):
            transform("$qmpclient->queue_execute(undef, 2);")

if __name__ == "__main__":
    unittest.main()
