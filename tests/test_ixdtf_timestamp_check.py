import contextlib
import io
import json
import random
import subprocess
import sys
import unittest
from ixdtf_timestamp_check.cli import main
from ixdtf_timestamp_check.inputs import read_lines, read_json
from ixdtf_timestamp_check.parser import parse, ParseError
from ixdtf_timestamp_check.validator import validate

BASE = '2022-07-08T00:14:07Z'
def opener(data):
    return lambda path: io.BytesIO(data)
def run(args, data=b''):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args, opener(data))
    return code, out.getvalue(), err.getvalue()
def codes(result):
    return [x['code'] for x in result['errors'] + result['warnings']]

class Tests(unittest.TestCase):
    def test_cli_missing_input_mode_exits_2(self): self.assertEqual(run([])[0], 2)
    def test_cli_conflicting_input_modes_exits_2(self): self.assertEqual(run(['--value', BASE, '--file', 'x'])[0], 2)
    def test_cli_json_file_without_field_exits_2(self): self.assertEqual(run(['--json-file', 'x'])[0], 2)
    def test_cli_field_without_json_file_exits_2(self): self.assertEqual(run(['--value', BASE, '--field', 'x'])[0], 2)
    def test_cli_invalid_field_segment_exits_2(self): self.assertEqual(run(['--json-file', 'x', '--field', 'x..y'])[0], 2)
    def test_cli_invalid_allow_experimental_key_and_length_exits_2(self):
        for key in ('Foo', '_' * 65): self.assertEqual(run(['--value', BASE, '--allow-experimental', key])[0], 2)
    def test_cli_unknown_target_tz_exits_2(self): self.assertEqual(run(['--value', BASE, '--target-tz', 'No/Such_Zone'])[0], 2)
    def test_cli_empty_value_is_syntax_error_exit_1(self): self.assertEqual(run(['--value', ''])[0], 1)
    def test_cli_unreadable_file_and_oserror_exit_2(self):
        def bad(path): raise OSError('no')
        with contextlib.redirect_stderr(io.StringIO()): self.assertEqual(main(['--file', 'x'], bad), 2)
    def test_cli_non_utf8_and_oversized_file_exit_2(self):
        for data in (b'\xff', b'a' * 4194305): self.assertEqual(run(['--file', 'x'], data)[0], 2)
    def test_cli_json_depth_limit_and_string_braces_ignored(self):
        self.assertEqual(run(['--json-file', 'x', '--field', 'x'], b'{"x":' + b'[' * 32 + b'0' + b']' * 32 + b'}')[0], 2)
        self.assertEqual(run(['--json-file', 'x', '--field', 'x'], b'{"x":"[[[["}')[0], 1)
    def test_cli_json_number_length_and_parse_float_1e999_exit_2(self):
        for n in (b'1' * 65, b'1e999'): self.assertEqual(run(['--json-file', 'x', '--field', 'x'], b'{"x":' + n + b'}')[0], 2)
    def test_cli_json_nonstandard_constants_nan_infinity_exit_2(self):
        for n in (b'NaN', b'Infinity', b'-Infinity'): self.assertEqual(run(['--json-file', 'x', '--field', 'x'], b'{"x":' + n + b'}')[0], 2)
    def test_cli_json_malformed_and_invalid_root_containers_exit_2(self):
        for data in (b'{', b'1', b'[{},1]'): self.assertEqual(run(['--json-file', 'x', '--field', 'x'], data)[0], 2)
    def test_cli_max_records_limit_exits_2(self): self.assertEqual(run(['--file', 'x'], (BASE + '\n').encode() * 10001)[0], 2)
    def test_abnf_gregorian_leap_year_and_invalid_dates(self):
        parse('2000-02-29T00:00:00Z')
        for date in ('1900-02-29', '2022-04-31', '2022-13-01'):
            with self.assertRaises(ParseError): parse(date + 'T00:00:00Z')
    def test_abnf_time_bounds_and_space_separator_rejected(self):
        for s in ('2022-01-01 00:00:00Z', '2022-01-01T24:00:00Z', '2022-01-01T00:60:00Z', '2022-01-01T00:00:61Z'):
            with self.assertRaises(ParseError): parse(s)
    def test_abnf_non_ascii_whitespace_and_control_chars_rejected(self):
        for s in (BASE + ' ', BASE + '\n', BASE + '\0', BASE + 'é'):
            with self.assertRaises(ParseError): parse(s)
    def test_abnf_suffix_ordering_duplicate_tz_and_malformed_brackets(self):
        for suffix in ('[]', '[!]', '[A][B]', '[a=b][A]', '[[A]]', '[A', '[A]x'):
            with self.assertRaises(ParseError): parse(BASE + suffix)
    def test_abnf_time_zone_part_dot_and_dotdot_rejected_while_dotted_name_parses(self):
        for name in ('.', '..', 'A/../B', 'A//B'):
            with self.assertRaises(ParseError): parse(BASE + '[' + name + ']')
        self.assertEqual(parse(BASE + '[A.b/C+d]').time_zone.value, 'A.b/C+d')
    def test_abnf_suffix_key_lowercase_only_and_values_hyphen_rules(self):
        for tag in ('A=b', 'a=-b', 'a=b-', 'a=b--c', 'a=b=c'):
            with self.assertRaises(ParseError): parse(BASE + '[' + tag + ']')
        parse(BASE + '[a=b-C]')
    def test_size_bounds_timestamp_secfrac_tz_and_tags(self):
        for s in ('x' * 1025, BASE.replace('07Z', '07.' + '1' * 65 + 'Z'), BASE + '[' + 'a' * 256 + ']', BASE + '[a=b]' * 33, BASE + '[' + 'a' * 65 + '=b]', BASE + '[a=' + 'b' * 129 + ']'):
            with self.assertRaises(ParseError) as cm: parse(s)
            self.assertIn(cm.exception.code, ('INPUT_TOO_LONG', 'SIZE_LIMIT_EXCEEDED'))
    def test_instant_out_of_range_year_0000_and_utc_overflow(self):
        for s in ('0000-01-01T00:00:00Z', '0001-01-01T00:00:00+01:00', '9999-12-31T23:59:59-01:00'):
            self.assertIn('INSTANT_OUT_OF_RANGE', codes(validate(s)))
        for base in ('9999-12-31T23:59:59+00:00', '9999-12-31T23:59:59-01:00'):
            for flag, level in (('!', 'errors'), ('', 'warnings')):
                result = validate(base + '[' + flag + '+01:00]')
                self.assertIn('INSTANT_OUT_OF_RANGE', codes(result))
                self.assertIn('TIME_ZONE_OFFSET_MISMATCH', [item['code'] for item in result[level]])
        for base in ('0000-01-01T00:00:00Z', '0000-01-01T00:00:00-00:00', '0000-01-01T00:00:00+00:00'):
            self.assertNotIn('TIME_ZONE_OFFSET_MISMATCH', codes(validate(base + '[!-00:00]')))
    def test_rfc9557_section_4_2_normative_examples(self): self.assertEqual(validate('1996-12-19T16:39:57-08:00[America/Los_Angeles][u-ca=hebrew]')['status'], 'pass')
    def test_rfc9557_section_3_4_z_and_neg_zero_vs_pos_zero_london(self):
        for off in ('Z', '-00:00'): self.assertNotIn('TIME_ZONE_OFFSET_MISMATCH', codes(validate(BASE[:-1] + off + '[Europe/London]')))
        self.assertIn('TIME_ZONE_OFFSET_MISMATCH', codes(validate(BASE[:-1] + '+00:00[Europe/London]')))
    def test_rfc9557_section_3_3_paris_elective_warn_and_critical_fail(self):
        for prefix, status in (('', 'warn'), ('!', 'fail')): self.assertEqual(validate(BASE[:-1] + '+01:00[' + prefix + 'Europe/Paris]')['status'], status)
    def test_rfc9557_unknown_iana_zone_elective_warn_and_critical_fail(self):
        for prefix, status in (('', 'warn'), ('!', 'fail')): self.assertEqual(validate(BASE + '[' + prefix + 'No/Such_Zone]')['status'], status)
    def test_rfc9557_offset_time_zone_consistent_mismatch_and_neg_zero(self):
        self.assertNotIn('TIME_ZONE_OFFSET_MISMATCH', codes(validate(BASE[:-1] + '+00:00[!-00:00]')))
        self.assertIn('TIME_ZONE_OFFSET_MISMATCH', codes(validate(BASE[:-1] + '+01:00[!+02:00]')))
        self.assertIn('NEGATIVE_ZERO_OFFSET', codes(validate(BASE + '[-00:00]')))
    def test_rfc9557_portability_warnings_neg_zero_and_lowercase_t_z_strict(self):
        self.assertEqual(validate('2022-07-08t00:14:07z', strict=True)['status'], 'fail')
        self.assertIn('NEGATIVE_ZERO_OFFSET', codes(validate(BASE[:-1] + '-00:00')))
    def test_rfc9557_unknown_suffix_key_elective_warn_and_critical_fail(self):
        for prefix, status in (('', 'warn'), ('!', 'fail')): self.assertEqual(validate(BASE + '[' + prefix + 'foo=bar]')['status'], status)
    def test_rfc9557_experimental_keys_rejected_by_default_and_allowed_via_flag(self):
        self.assertEqual(validate(BASE + '[_foo=bar]')['status'], 'fail')
        self.assertEqual(validate(BASE + '[_foo=bar]', allowed_experimental=['_foo'])['effective_tags'], {'_foo': 'bar'})
    def test_rfc9557_duplicate_keys_elective_first_wins_and_critical_rejected(self):
        self.assertEqual(validate(BASE + '[u-ca=hebrew][u-ca=gregory]')['effective_tags']['u-ca'], 'hebrew')
        self.assertIn('DUPLICATE_CRITICAL_SUFFIX_KEY', codes(validate(BASE + '[u-ca=hebrew][!u-ca=gregory]')))
    def test_rfc9557_u_ca_cldr_valid_deprecated_islamicc_and_unknown_values(self):
        self.assertEqual(validate(BASE + '[u-ca=gregory]')['status'], 'pass')
        self.assertIn('DEPRECATED_CALENDAR_ID', codes(validate(BASE + '[!u-ca=islamicc]')))
        self.assertIn('UNKNOWN_CRITICAL_CALENDAR', codes(validate(BASE + '[!u-ca=unknown]')))
    def test_leap_second_60_modern_utc_and_historical_subminute_lmt_projection(self):
        self.assertEqual(validate('1990-12-31T15:59:60-08:00')['utc'], '1990-12-31T23:59:60Z')
        self.assertEqual(validate('1900-01-01T00:00:60Z[Europe/Paris]')['projected_local'], '1900-01-01T00:10:21+00:09:21[Europe/Paris]')
    def test_secfrac_verbatim_preservation_and_target_tz_projection(self):
        r = validate('2022-07-08T00:14:07.1200Z', target_tz='America/New_York')
        self.assertEqual(r['projected_target'], '2022-07-07T20:14:07.1200-04:00[America/New_York]')
    def test_line_file_comments_blank_lines_crlf_and_padding_in_memory(self):
        self.assertEqual(read_lines('x', opener(b' # comment\r\n\t\r\n  x \r\n')), [('line:3', '  x ', None)])
    def test_json_file_nested_array_empty_list_missing_and_non_string_fields(self):
        records = read_json('x', ['a[].b', 'empty[]', 'missing', 'n'], opener(b'{"a":[{"b":"x"},{}],"empty":[],"n":1}'))
        self.assertEqual(records, [('$.a[0].b', 'x', None), ('$.a[1].b', None, 'MISSING_FIELD'), ('$.missing', None, 'MISSING_FIELD'), ('$.n', None, 'NON_STRING_FIELD')])
    def test_human_output_escaping_newlines_and_lone_surrogates(self):
        code, out, _ = run(['--value', 'x\n\ud800'])
        self.assertEqual(code, 1); self.assertIn(r'x\n\ud800', out)
    def test_json_output_schema_and_samples_expected_outputs(self):
        code, out, _ = run(['--value', BASE, '--json'])
        data = json.loads(out); self.assertEqual(code, 0); self.assertEqual(data['summary']['passed'], 1); self.assertEqual(data['results'][0]['utc'], BASE)
        with open('README.md', encoding='utf-8') as f: readme = f.read()
        examples = [(['--file', 'samples/clean.txt'], 0), (['--file', 'samples/failing.txt'], 1), (['--json-file', 'samples/events.json', '--field', 'created_at', '--field', 'events[].scheduled_at', '--target-tz', 'America/New_York'], 0)]
        for args, expected in examples:
            proc = subprocess.run([sys.executable, '-B', '-m', 'ixdtf_timestamp_check.cli'] + args, capture_output=True, text=True)
            self.assertEqual(proc.returncode, expected)
            self.assertIn(proc.stdout, readme)
    def test_fuzz_short_random_and_boundary_inputs_never_crash(self):
        rng = random.Random(1)
        for _ in range(500): validate(''.join(chr(rng.randrange(128)) for _ in range(rng.randrange(80))))

if __name__ == '__main__': unittest.main()
