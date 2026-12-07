# ixdtf-timestamp-check

Check RFC 9557 and RFC 3339 timestamps, suffix tags, and time zone offsets offline.

[![Checks](https://github.com/bde-labs/ixdtf-timestamp-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/ixdtf-timestamp-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero dependencies](https://img.shields.io/badge/dependencies-zero-green) ![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

```sh
uvx --from git+https://github.com/bde-labs/ixdtf-timestamp-check ixdtf-timestamp-check --value '2022-07-08T00:14:07Z[Europe/London]'
pipx install git+https://github.com/bde-labs/ixdtf-timestamp-check
python3 -B -m ixdtf_timestamp_check --value '2022-07-08T00:14:07Z'
```

The module command works from a checkout or after installation. Use `--json` for structured output and `--strict` to fail on warnings. Exit codes are 0 for success, 1 for failed records, and 2 for usage or input errors.

## Examples

The following commands run from the project directory. The failing sample exits 1.

```sh
$ python3 -B -m ixdtf_timestamp_check.cli --file samples/clean.txt
[PASS] line:2: 1996-12-19T16:39:57-08:00
  utc=1996-12-20T00:39:57Z
[PASS] line:3: 1996-12-19T16:39:57-08:00[America/Los_Angeles]
  utc=1996-12-20T00:39:57Z local=1996-12-19T16:39:57-08:00[America/Los_Angeles]
[PASS] line:4: 1996-12-19T16:39:57-08:00[America/Los_Angeles][u-ca=hebrew]
  utc=1996-12-20T00:39:57Z local=1996-12-19T16:39:57-08:00[America/Los_Angeles] tags=u-ca=hebrew
[PASS] line:5: 2022-07-08T00:14:07Z[!Europe/London]
  utc=2022-07-08T00:14:07Z local=2022-07-08T01:14:07+01:00[Europe/London]
[PASS] line:6: 2022-07-08T00:14:07Z[Europe/London]
  utc=2022-07-08T00:14:07Z local=2022-07-08T01:14:07+01:00[Europe/London]
[PASS] line:7: 2026-07-08T00:14:07+01:00[!Europe/London][u-ca=gregory]
  utc=2026-07-07T23:14:07Z local=2026-07-08T00:14:07+01:00[Europe/London] tags=u-ca=gregory
[PASS] line:8: 1990-12-31T15:59:60-08:00
  utc=1990-12-31T23:59:60Z
Summary: total=7 passed=7 warned=0 failed=0 errors=0 warnings=0 strict=false
```

```sh
$ python3 -B -m ixdtf_timestamp_check.cli --file samples/failing.txt
[FAIL] line:2: 2022-07-08T00:14:07+00:00[!Europe/London]
  utc=2022-07-08T00:14:07Z local=2022-07-08T01:14:07+01:00[Europe/London]
  ERROR TIME_ZONE_OFFSET_MISMATCH: base offset +00:00 disagrees with Europe/London offset +01:00 at 2022-07-08T00:14:07Z
[FAIL] line:3: 2022-07-08T00:14:07+01:00[!Europe/Paris]
  utc=2022-07-07T23:14:07Z local=2022-07-08T01:14:07+02:00[Europe/Paris]
  ERROR TIME_ZONE_OFFSET_MISMATCH: base offset +01:00 disagrees with Europe/Paris offset +02:00 at 2022-07-07T23:14:07Z
[WARN] line:4: 2022-07-08T00:14:07+01:00[Europe/Paris]
  utc=2022-07-07T23:14:07Z local=2022-07-08T01:14:07+02:00[Europe/Paris]
  WARN TIME_ZONE_OFFSET_MISMATCH: base offset +01:00 disagrees with Europe/Paris offset +02:00 at 2022-07-07T23:14:07Z
[FAIL] line:5: 2022-07-08T00:14:07Z[!knort=blargel]
  utc=2022-07-08T00:14:07Z
  ERROR UNKNOWN_CRITICAL_SUFFIX_KEY: unknown critical suffix key 'knort'
[FAIL] line:6: 2022-07-08T00:14:07Z[u-ca=chinese][!u-ca=japanese]
  utc=2022-07-08T00:14:07Z
  ERROR DUPLICATE_CRITICAL_SUFFIX_KEY: duplicate suffix key 'u-ca' with critical flag is invalid per RFC 9557 Section 3.3
[FAIL] line:7: 1996-12-19T16:39:57-08:00[_foo=bar]
  utc=1996-12-20T00:39:57Z
  ERROR EXPERIMENTAL_KEY_REJECTED: experimental suffix key '_foo' is rejected unless explicitly allowed
[FAIL] line:8: 2022-07-08T00:14:07Z[Europe/..]
  ERROR SYNTAX_ERROR: invalid time-zone-name segment
Summary: total=7 passed=0 warned=1 failed=6 errors=6 warnings=1 strict=false
```

```sh
$ python3 -B -m ixdtf_timestamp_check.cli --json-file samples/events.json --field created_at --field 'events[].scheduled_at' --target-tz America/New_York
[PASS] $.created_at: 2022-07-08T00:14:07Z[!Europe/London][u-ca=gregory]
  utc=2022-07-08T00:14:07Z local=2022-07-08T01:14:07+01:00[Europe/London] target=2022-07-07T20:14:07-04:00[America/New_York] tags=u-ca=gregory
[PASS] $.events[0].scheduled_at: 2022-07-08T01:14:07+01:00[Europe/London]
  utc=2022-07-08T00:14:07Z local=2022-07-08T01:14:07+01:00[Europe/London] target=2022-07-07T20:14:07-04:00[America/New_York]
[PASS] $.events[1].scheduled_at: 1996-12-19T16:39:57-08:00[America/Los_Angeles][u-ca=hebrew]
  utc=1996-12-20T00:39:57Z local=1996-12-19T16:39:57-08:00[America/Los_Angeles] target=1996-12-19T19:39:57-05:00[America/New_York] tags=u-ca=hebrew
Summary: total=3 passed=3 warned=0 failed=0 errors=0 warnings=0 strict=false
```

## What it checks

The parser validates ASCII timestamp syntax, dates, suffix ordering, and bounded input sizes. The validator checks critical and elective tags, CLDR calendar identifiers, and numeric offsets against the local `zoneinfo` database. It can project instants into a target zone. Experimental keys require an explicit `--allow-experimental` option. Line files and JSON field paths are supported.

## Scope and non-goals

Time zone results depend on the installed system time zone database. The tool does not download or update that database, validate whether a leap second occurred on a particular date, or convert calendar dates into other calendars. Fractional seconds are preserved as text rather than rounded.

## Contributing

Issues, fixtures, and pull requests are welcome. Run `bash check` before submitting changes.

Report bugs or request checks at https://github.com/bde-labs/ixdtf-timestamp-check/issues. Ask questions and share fixtures at https://github.com/bde-labs/ixdtf-timestamp-check/discussions.
