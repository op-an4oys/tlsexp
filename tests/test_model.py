import json
import tempfile
import unittest
from pathlib import Path

from model import CertResult, Host, HostListError, load_hosts, parse_host_line, summarize


class ParseHostLineTest(unittest.TestCase):
    def test_plain_host_uses_default_port(self):
        host = parse_host_line("api.internal.lan")
        self.assertEqual(host, Host("api.internal.lan", 443))
        self.assertEqual(host.label, "api.internal.lan")

    def test_port_is_split_off(self):
        host = parse_host_line("mail.internal.lan:8443")
        self.assertEqual(host.port, 8443)
        self.assertEqual(host.label, "mail.internal.lan:8443")

    def test_comments_and_blanks_are_skipped(self):
        self.assertIsNone(parse_host_line("   "))
        self.assertIsNone(parse_host_line("# staging is allowed to rot"))

    def test_trailing_comment_is_stripped(self):
        self.assertEqual(parse_host_line("api.internal.lan  # primary").hostname, "api.internal.lan")

    def test_bad_port_raises(self):
        with self.assertRaises(HostListError):
            parse_host_line("api.internal.lan:not-a-port")

    def test_port_out_of_range_raises(self):
        with self.assertRaises(HostListError):
            parse_host_line("api.internal.lan:70000")


class LoadHostsTest(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return Path(handle.name)

    def test_reads_hosts_and_skips_comments(self):
        path = self.write("# comment\napi.internal.lan\nmail.internal.lan:8443\n")
        self.assertEqual([h.label for h in load_hosts(path)], ["api.internal.lan", "mail.internal.lan:8443"])

    def test_empty_file_is_an_error(self):
        with self.assertRaises(HostListError):
            load_hosts(self.write("# nothing here\n"))

    def test_missing_file_is_an_error(self):
        with self.assertRaises(HostListError):
            load_hosts(Path("/nonexistent/hosts.txt"))


class SummarizeTest(unittest.TestCase):
    def test_counts_failing_hosts_and_finds_soonest(self):
        results = [
            CertResult("api.internal.lan", 443, True, days_left=63, not_after="2025-04-02T11:20:00Z"),
            CertResult("mail.internal.lan", 8443, True, days_left=12, not_after="2025-02-10T08:01:00Z"),
            CertResult("old.internal.lan", 443, False, error="connection refused"),
        ]
        report = summarize(results, 21)
        self.assertEqual(report["checked"], 3)
        self.assertEqual(report["failing"], 2)
        self.assertEqual(report["soonest"], "mail.internal.lan:8443")
        self.assertEqual(report["soonest_days"], 12)
        self.assertEqual(len(report["results"]), 3)

    def test_status_marks_expired_and_error(self):
        self.assertEqual(CertResult("a.lan", 443, True, days_left=-2).status, "expired")
        self.assertEqual(CertResult("a.lan", 443, False, error="boom").status, "error")
        self.assertEqual(json.loads(CertResult("a.lan", 443, True, days_left=5).as_json())["status"], "ok")
