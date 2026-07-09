"""Check TLS certificate expiry for a host list."""

from __future__ import annotations

import argparse
import json
import socket
import ssl
import sys
from datetime import datetime, timezone
from pathlib import Path

from cache import ResultCache
from model import CertResult, Host, HostListError, load_hosts, summarize

STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
CERT_FORMAT = "%b %d %H:%M:%S %Y %Z"


def fetch_not_after(host: str, port: int, timeout: float) -> datetime:
    """Open a TLS connection and return the peer certificate expiry."""
    context = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            cert = tls.getpeercert()
    if not cert or "notAfter" not in cert:
        raise ValueError("peer returned no certificate")
    return datetime.strptime(cert["notAfter"], CERT_FORMAT).replace(tzinfo=timezone.utc)


def check_host(host: Host, threshold: int, timeout: float, cache: ResultCache | None = None) -> CertResult:
    """Check one host, using the cache when it has a fresh row."""
    if cache is not None:
        cached = cache.get(host.label, threshold)
        if cached is not None:
            return cached
    try:
        not_after = fetch_not_after(host.hostname, host.port, timeout)
    except (OSError, ssl.SSLError, ValueError) as exc:
        result = CertResult(host.hostname, host.port, False, error=str(exc) or exc.__class__.__name__)
    else:
        days_left = (not_after - datetime.now(timezone.utc)).days
        result = CertResult(
            host.hostname,
            host.port,
            True,
            days_left=days_left,
            not_after=not_after.strftime(STAMP_FORMAT),
        )
    if cache is not None:
        cache.put(result, threshold)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tlsexp", description="Check TLS certificate expiry for a host list.")
    parser.add_argument("hosts", type=Path, help="file with one host or host:port per line")
    parser.add_argument("--days", type=int, default=21, help="fail when a certificate has fewer days left (default: 21)")
    parser.add_argument("--timeout", type=float, default=5.0, help="connect timeout per host in seconds")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--no-cache", action="store_true", help="skip the sqlite cache")
    return parser


def render_table(results: list[CertResult]) -> str:
    lines = [f"{'host':<32} {'status':<8} {'days':>5}  not_after"]
    for result in results:
        days = "-" if result.days_left is None else str(result.days_left)
        note = result.not_after or result.error or ""
        lines.append(f"{result.label:<32} {result.status:<8} {days:>5}  {note}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.days < 0:
        print("tlsexp: --days must be zero or greater", file=sys.stderr)
        return 2
    try:
        hosts = load_hosts(args.hosts)
    except HostListError as exc:
        print(f"tlsexp: {exc}", file=sys.stderr)
        return 2
    cache = None if args.no_cache else ResultCache()
    try:
        results = [check_host(host, args.days, args.timeout, cache) for host in hosts]
    finally:
        if cache is not None:
            cache.close()
    report = summarize(results, args.days)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(render_table(results))
        print()
        print(f"{report['failing']} of {report['checked']} hosts below {args.days} days or unreachable")
    return 1 if report["failing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
