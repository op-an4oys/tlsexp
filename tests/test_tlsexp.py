import tempfile
import unittest
from pathlib import Path

import tlsexp
from cache import ResultCache
from model import CertResult, Host


def write_hosts(text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    return Path(handle.name)


class ParserTest(unittest.TestCase):
    def test_defaults(self):
        args = tlsexp.build_parser().parse_args(["hosts.txt"])
        self.assertEqual(args.days, 21)
        self.assertEqual(args.timeout, 5.0)
        self.assertFalse(args.json)
        self.assertFalse(args.no_cache)

    def test_flags(self):
        args = tlsexp.build_parser().parse_args(["hosts.txt", "--days", "7", "--json", "--no-cache"])
        self.assertEqual(args.days, 7)
        self.assertTrue(args.json)
        self.assertTrue(args.no_cache)


class RenderTableTest(unittest.TestCase):
    def test_rows_show_status_and_error(self):
        text = tlsexp.render_table(
            [
                CertResult("api.internal.lan", 443, True, days_left=63, not_after="2025-04-02T11:20:00Z"),
                CertResult("old.internal.lan", 443, False, error="connection refused"),
            ]
        )
        lines = text.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("ok", lines[1])
        self.assertIn("connection refused", lines[2])


class MainTest(unittest.TestCase):
    def test_negative_days_exits_two(self):
        path = write_hosts("api.internal.lan\n")
        self.addCleanup(path.unlink)
        self.assertEqual(tlsexp.main([str(path), "--days", "-1"]), 2)

    def test_missing_host_list_exits_two(self):
        self.assertEqual(tlsexp.main(["/nonexistent/hosts.txt"]), 2)

    def test_unreachable_host_is_reported(self):
        result = tlsexp.check_host(Host("127.0.0.1", 1), 21, 0.5)
        self.assertFalse(result.ok)
        self.assertTrue(result.error)


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "results.sqlite3"

    def test_roundtrip(self):
        cache = ResultCache(self.path)
        self.addCleanup(cache.close)
        result = CertResult("api.internal.lan", 443, True, days_left=63, not_after="2025-04-02T11:20:00Z")
        cache.put(result, 21)
        self.assertEqual(cache.get("api.internal.lan", 21), result)

    def test_threshold_change_misses(self):
        cache = ResultCache(self.path)
        self.addCleanup(cache.close)
        cache.put(CertResult("api.internal.lan", 443, True, days_left=63), 21)
        self.assertIsNone(cache.get("api.internal.lan", 30))

    def test_stale_rows_are_ignored(self):
        cache = ResultCache(self.path)
        self.addCleanup(cache.close)
        cache.put(CertResult("api.internal.lan", 443, True, days_left=63), 21)
        cache.ttl = -1
        self.assertIsNone(cache.get("api.internal.lan", 21))
