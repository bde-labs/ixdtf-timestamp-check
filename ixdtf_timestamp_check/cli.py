"""Command line interface."""
import argparse
import json
import re
import sys
from typing import Optional, Sequence
from .inputs import InputReadError, Opener, read_lines, read_json, parse_fields
from .validator import validate, get_zone

def escape(value):
    return json.dumps(str(value), ensure_ascii=True)[1:-1]

class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, '{}: error: {}\n'.format(self.prog, escape(message)))

def main(argv: Optional[Sequence[str]] = None, opener: Opener = None) -> int:
    parser = SafeArgumentParser(prog='ixdtf-timestamp-check')
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--value')
    modes.add_argument('--file')
    modes.add_argument('--json-file')
    parser.add_argument('--field', action='append', default=[])
    parser.add_argument('--strict', action='store_true')
    parser.add_argument('--allow-experimental', action='append', default=[])
    parser.add_argument('--target-tz')
    parser.add_argument('--json', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code
    try:
        if bool(args.field) != (args.json_file is not None): raise InputReadError('--field requires --json-file and vice versa')
        parse_fields(args.field)
        if any(len(k) > 64 or not re.fullmatch(r'_[a-z0-9_-]*', k) for k in args.allow_experimental): raise InputReadError('invalid experimental key')
        if args.target_tz is not None and not get_zone(args.target_tz): raise InputReadError('unknown target time zone')
        if args.value is not None: records = [('value', args.value, None)]
        elif args.file is not None: records = read_lines(args.file, opener)
        else: records = read_json(args.json_file, args.field, opener)
    except InputReadError as exc:
        print('error: ' + escape(exc), file=sys.stderr)
        return 2
    results = [validate(raw, source, args.strict, args.allow_experimental, args.target_tz, error) for source, raw, error in records]
    summary = dict(total=len(results), passed=sum(r['status'] == 'pass' for r in results), warned=sum(r['status'] == 'warn' for r in results), failed=sum(r['status'] == 'fail' for r in results), error_count=sum(len(r['errors']) for r in results), warning_count=sum(len(r['warnings']) for r in results))
    if args.json:
        print(json.dumps(dict(tool='ixdtf-timestamp-check', strict=args.strict, target_tz=args.target_tz, allowed_experimental=args.allow_experimental, summary=summary, results=results), ensure_ascii=True, indent=2))
    else:
        for r in results:
            print('[{}] {}: {}'.format(r['status'].upper(), escape(r['source']), escape(r['raw']) if r['raw'] is not None else 'null'))
            details = []
            for key, label in [('utc', 'utc'), ('projected_local', 'local'), ('projected_target', 'target')]:
                if r[key] is not None: details.append(label + '=' + escape(r[key]))
            if r['effective_tags']: details.append('tags=' + ','.join(escape(k) + '=' + escape(v) for k, v in r['effective_tags'].items()))
            if details: print('  ' + ' '.join(details))
            for level, label in [('errors', 'ERROR'), ('warnings', 'WARN')]:
                for item in r[level]: print('  {} {}: {}'.format(label, item['code'], escape(item['message'])))
        print('Summary: total={total} passed={passed} warned={warned} failed={failed} errors={error_count} warnings={warning_count} strict={strict}'.format(strict=str(args.strict).lower(), **summary))
    return 1 if summary['failed'] else 0

if __name__ == '__main__':
    sys.exit(main())
