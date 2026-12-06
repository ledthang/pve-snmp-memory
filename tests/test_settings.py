import unittest
from collector import settings

class TestSettings(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(settings({}), {"poll_interval_seconds": 10, "cache_ttl_seconds": 30, "max_workers": 8})

    def test_custom(self):
        self.assertEqual(settings({"poll_interval_seconds": 5, "cache_ttl_seconds": 20, "max_workers": 4}),
                         {"poll_interval_seconds": 5, "cache_ttl_seconds": 20, "max_workers": 4})

    def test_invalid(self):
        for config in [{"poll_interval_seconds": 0}, {"cache_ttl_seconds": 10},
                       {"max_workers": True}, {"max_workers": 65}, {"cache_ttl_seconds": 86401},
                       {"poll_interval_seconds": "5"}]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                settings(config)
