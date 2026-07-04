"""Host list parsing and result models for the expiry checker."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PORT = 443
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class HostListError(ValueError):
    """Raised when a host list is missing, empty, or malformed."""


@dataclass(frozen=True)
class Host:
    hostname: str
    port: int = DEFAULT_PORT

    @property
    def label(self) -> str:
        if self.port == DEFAULT_PORT:
            return self.hostname
        return f"{self.hostname}:{self.port}"


@dataclass
class CertResult:
    host: str
    port: int
    ok: bool
    days_left: int | None = None
    not_after: str | None = None
    error: str | None = None

    @property
    def label(self) -> str:
        if self.port == DEFAULT_PORT:
            return self.host
        return f"{self.host}:{self.port}"

    @property
    def status(self) -> str:
        if not self.ok:
            return "error"
        if self.days_left is None:
            return "unknown"
        if self.days_left < 0:
            return "expired"
        return "ok"

    def to_row(self) -> dict[str, object]:
        return {
            "host": self.label,
            "status": self.status,
            "days_left": self.days_left,
            "not_after": self.not_after,
            "error": self.error,
        }

    def as_json(self) -> str:
        return json.dumps(self.to_row(), sort_keys=True)


def parse_host_line(line: str) -> Host | None:
    """Turn one host list line into a Host, or None for blanks and comments."""
    text = line.split("#", 1)[0].strip()
    if not text:
        return None
    hostname, port = text, DEFAULT_PORT
    if ":" in text:
        hostname, _, raw_port = text.rpartition(":")
        if not hostname:
            raise HostListError(f"missing hostname in {text!r}")
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise HostListError(f"bad port in {text!r}") from exc
        if not 0 < port < 65536:
            raise HostListError(f"port out of range in {text!r}")
    if " " in hostname:
        raise HostListError(f"bad hostname in {text!r}")
    return Host(hostname, port)


def load_hosts(path: Path) -> list[Host]:
    """Read a host list file, skipping blanks and comments."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HostListError(f"cannot read {path}: {exc}") from exc
    hosts = [host for host in (parse_host_line(line) for line in raw.splitlines()) if host]
    if not hosts:
        raise HostListError(f"no hosts found in {path}")
    return hosts


def summarize(results: list[CertResult], threshold: int) -> dict[str, object]:
    """Build the report the CLI prints in table and JSON mode."""
    failing = [r for r in results if not r.ok or (r.days_left is not None and r.days_left < threshold)]
    dated = [r for r in results if r.days_left is not None]
    soonest = min(dated, key=lambda r: r.days_left, default=None)
    return {
        "checked": len(results),
        "failing": len(failing),
        "threshold_days": threshold,
        "soonest": soonest.label if soonest else None,
        "soonest_days": soonest.days_left if soonest else None,
        "generated_at": datetime.now(timezone.utc).strftime(STAMP_FORMAT),
        "results": [r.to_row() for r in results],
    }
