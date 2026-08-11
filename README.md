# tlsexp

Certificates expire quietly. This walks a host list, reads the peer
certificate for every entry, and exits non-zero when something falls inside
the window you care about. Built to sit in cron next to the other boring
checks.

## Run it

python tlsexp.py hosts.txt --days 21

hosts.txt:

    api.internal.lan
    mail.internal.lan:8443
    # staging is allowed to rot
    staging.internal.lan

output:

    host                         status    days  not_after
    api.internal.lan             ok          63  2025-04-02T11:20:00Z
    mail.internal.lan:8443       ok          12  2025-02-10T08:01:00Z
    staging.internal.lan         error        -  [Errno -2] Name or service not known

    1 of 3 hosts below 21 days or unreachable

## Options

| flag | default | effect |
| --- | --- | --- |
| `--days N` | `21` | fail when a certificate has fewer than N days left |
| `--timeout S` | `5.0` | connect timeout per host, in seconds |
| `--json` | off | print the whole report as JSON |
| `--no-cache` | off | skip the sqlite cache and hit the network every run |

Exit codes: `0` all inside the window, `1` at least one host expiring or
unreachable, `2` bad arguments or an unreadable host list.

## Host list rules

One `host` or `host:port` per line. Blank lines and everything after `#` is
ignored. Ports default to 443. An empty file is an error, not a pass.

## Cache

Results land in `~/.cache/tlsexp/results.sqlite3` for fifteen minutes, keyed
by host label and threshold. Cron every minute stays cheap; pass `--no-cache`
while you are actually debugging a certificate.

## JSON mode

python tlsexp.py hosts.txt --days 30 --json

Report keys: `checked`, `failing`, `threshold_days`, `soonest`,
`soonest_days`, `generated_at`, `results`. Pipe it into whatever alerting you
already have.

## Tests

python -m unittest discover -s tests -v

## Known limits

- SNI only, no client certificates.
- Cached rows carry a days-left value, so they can be up to fifteen minutes stale.
- The default ssl context verifies chains, so self-signed hosts show up as errors.
