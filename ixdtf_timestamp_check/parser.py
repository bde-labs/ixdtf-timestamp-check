"""Bounded ASCII parser for timestamp strings."""
import re
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional, List, NoReturn

MAX_TIMESTAMP_LEN = 1024
MAX_SECFRAC_DIGITS = 64
MAX_TZ_NAME_LEN = 255
MAX_TZ_SEGMENTS = 16
MAX_SUFFIX_TAGS = 32
MAX_KEY_LEN = 64
MAX_VALUE_LEN = 128

class ParseError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

@dataclass
class Zone:
    value: str
    critical: bool
    kind: str
    offset_minutes: Optional[int] = None

@dataclass
class Tag:
    key: str
    value: str
    critical: bool

@dataclass
class Parsed:
    year: int
    month: int
    day: int
    hour: int
    minute: int
    second: int
    secfrac: str
    separator: str
    offset: str
    offset_kind: str
    offset_minutes: int
    time_zone: Optional[Zone]
    tags: List[Tag]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

BASE = re.compile(r'([0-9]{4})-([0-9]{2})-([0-9]{2})([Tt])([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?([Zz]|[+-][0-9]{2}:[0-9]{2})')
OFFSET = re.compile(r'[+-][0-9]{2}:[0-9]{2}\Z')
PART = re.compile(r'[A-Za-z._][A-Za-z0-9._+-]*\Z')
KEY = re.compile(r'[a-z_][a-z0-9_-]*\Z')
VALUE = re.compile(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\Z')

def fail(message: str = 'invalid timestamp syntax') -> NoReturn:
    raise ParseError('SYNTAX_ERROR', message)

def limit(message: str) -> NoReturn:
    raise ParseError('SIZE_LIMIT_EXCEEDED', message)

def offset_minutes(value: str) -> int:
    if not OFFSET.fullmatch(value):
        fail('invalid numeric offset')
    h, m = int(value[1:3]), int(value[4:6])
    if h > 23 or m > 59:
        fail('invalid numeric offset')
    return (1 if value[0] == '+' else -1) * (h * 60 + m)

def parse(raw: str) -> Parsed:
    if len(raw) > MAX_TIMESTAMP_LEN:
        raise ParseError('INPUT_TOO_LONG', 'timestamp exceeds maximum length')
    if any(ord(c) < 0x21 or ord(c) > 0x7e for c in raw):
        fail('timestamp contains non-printable or non-ASCII characters')
    m = BASE.match(raw)
    if not m:
        fail()
    year, month, day = map(int, m.group(1, 2, 3))
    sep = m.group(4)
    hour, minute, second = map(int, m.group(5, 6, 7))
    frac, offset = m.group(8) or '', m.group(9)
    if len(frac) > MAX_SECFRAC_DIGITS:
        limit('fractional seconds exceed maximum length')
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if not 1 <= month <= 12 or not 1 <= day <= days[month-1] or hour > 23 or minute > 59 or second > 60:
        fail('invalid date or time')
    mins = 0 if offset in ('Z', 'z') else offset_minutes(offset)
    kind = 'unknown_local' if offset in ('Z', 'z', '-00:00') else 'numeric'
    zone, tags = None, []
    rest = raw[m.end():]
    while rest:
        if not rest.startswith('[') or ']' not in rest:
            fail('invalid suffix brackets')
        end = rest.index(']')
        content, rest = rest[1:end], rest[end+1:]
        critical = content.startswith('!')
        if critical:
            content = content[1:]
        if not content or '[' in content:
            fail('invalid suffix brackets')
        if '=' in content:
            key, value = content.split('=', 1)
            if not KEY.fullmatch(key) or not VALUE.fullmatch(value):
                fail('invalid suffix tag')
            if len(key) > MAX_KEY_LEN or len(value) > MAX_VALUE_LEN or len(tags) >= MAX_SUFFIX_TAGS:
                limit('suffix tag exceeds size limit')
            tags.append(Tag(key, value, critical))
        else:
            if zone is not None or tags:
                fail('time zone must occur once before tags')
            if content.startswith(('+', '-')):
                zone = Zone(content, critical, 'offset', offset_minutes(content))
            else:
                parts = content.split('/')
                if any(p in ('', '.', '..') or not PART.fullmatch(p) for p in parts):
                    fail('invalid time-zone-name segment')
                if len(content) > MAX_TZ_NAME_LEN or len(parts) > MAX_TZ_SEGMENTS:
                    limit('time-zone name exceeds size limit')
                zone = Zone(content, critical, 'iana')
    return Parsed(year, month, day, hour, minute, second, frac, sep, offset, kind, mins, zone, tags)
