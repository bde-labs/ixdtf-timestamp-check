"""Semantic checks and offline time zone projections."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, Optional, Sequence, Set
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones
from .calendars import CLDR_ACTIVE_CALENDARS, CLDR_DEPRECATED_CALENDARS
from .parser import parse, ParseError

@lru_cache(maxsize=1)
def zones() -> Set[str]:
    return available_timezones()

def get_zone(name: str) -> Optional[ZoneInfo]:
    try:
        return ZoneInfo(name) if name in zones() else None
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None

def format_offset_seconds(seconds: int) -> str:
    sign = '-' if seconds < 0 else '+'
    seconds = abs(seconds)
    h, remainder = divmod(seconds, 3600)
    m, s = divmod(remainder, 60)
    return '{}{:02d}:{:02d}'.format(sign, h, m) + (':{:02d}'.format(s) if s else '')

def format_dt(dt: datetime, frac: str, leap: bool, suffix: str) -> str:
    second = 60 if leap else dt.second
    return '{:04d}-{:02d}-{:02d}T{:02d}:{:02d}:{:02d}{}{}'.format(dt.year, dt.month, dt.day, dt.hour, dt.minute, second, '.' + frac if frac else '', suffix)

def validate(raw: Optional[str], source: str = 'value', strict: bool = False,
             allowed_experimental: Sequence[str] = (), target_tz: Optional[str] = None,
             field_error: Optional[str] = None) -> Dict[str, Any]:
    result = dict(source=source, raw=raw, parsed=None, effective_tags={}, utc=None, projected_local=None, projected_target=None, errors=[], warnings=[])
    def add(level, code, message):
        result[level].append(dict(code=code, message=message))
    def finish():
        result['status'] = 'fail' if result['errors'] or (strict and result['warnings']) else ('warn' if result['warnings'] else 'pass')
        return result
    if field_error:
        add('errors', field_error, 'missing field' if field_error == 'MISSING_FIELD' else 'field is not a string')
        return finish()
    try:
        p = parse(raw)
    except ParseError as exc:
        add('errors', exc.code, str(exc))
        return finish()
    result['parsed'] = p.to_dict()
    if p.separator == 't': add('warnings', 'LOWERCASE_SEPARATOR', 'lowercase date-time separator')
    if p.offset == 'z': add('warnings', 'LOWERCASE_Z', 'lowercase UTC designator')
    if p.offset == '-00:00': add('warnings', 'NEGATIVE_ZERO_OFFSET', 'negative zero offset is not portable')
    grouped = {}
    for tag in p.tags: grouped.setdefault(tag.key, []).append(tag)
    for key, items in grouped.items():
        chosen = items[0]
        if key.startswith('_') and key not in allowed_experimental:
            add('errors', 'EXPERIMENTAL_KEY_REJECTED', "experimental suffix key '{}' is rejected unless explicitly allowed".format(key))
            continue
        if len(items) > 1 and any(t.critical for t in items):
            add('errors', 'DUPLICATE_CRITICAL_SUFFIX_KEY', "duplicate suffix key '{}' with critical flag is invalid per RFC 9557 Section 3.3".format(key))
            continue
        if len(items) > 1: add('warnings', 'DUPLICATE_SUFFIX_KEY', "duplicate suffix key '{}'; first value used".format(key))
        if key == 'u-ca':
            if chosen.value in CLDR_ACTIVE_CALENDARS or chosen.value in CLDR_DEPRECATED_CALENDARS:
                result['effective_tags'][key] = chosen.value
                if chosen.value in CLDR_DEPRECATED_CALENDARS: add('warnings', 'DEPRECATED_CALENDAR_ID', "deprecated calendar identifier '{}'".format(chosen.value))
            else:
                add('errors' if chosen.critical else 'warnings', 'UNKNOWN_CRITICAL_CALENDAR' if chosen.critical else 'UNKNOWN_ELECTIVE_CALENDAR', "unknown calendar identifier '{}'".format(chosen.value))
        elif key.startswith('_'):
            result['effective_tags'][key] = chosen.value
        else:
            add('errors' if chosen.critical else 'warnings', 'UNKNOWN_CRITICAL_SUFFIX_KEY' if chosen.critical else 'UNKNOWN_ELECTIVE_SUFFIX_KEY', "unknown {} suffix key '{}'".format('critical' if chosen.critical else 'elective', key))
    tz = p.time_zone
    zone = None
    if tz:
        if tz.kind == 'offset':
            add('warnings', 'OFFSET_TIME_ZONE', 'numeric offset used as time zone')
            if tz.value == '-00:00': add('warnings', 'NEGATIVE_ZERO_OFFSET', 'negative zero offset is not portable')
            if p.offset_kind == 'numeric' and p.offset_minutes != tz.offset_minutes:
                add('errors' if tz.critical else 'warnings', 'TIME_ZONE_OFFSET_MISMATCH',
                    'base offset {} disagrees with {} offset {}'.format(p.offset, tz.value, format_offset_seconds(tz.offset_minutes * 60)))
            zone = timezone(timedelta(minutes=tz.offset_minutes))
        else:
            zone = get_zone(tz.value)
            if zone is None:
                add('errors' if tz.critical else 'warnings', 'UNKNOWN_CRITICAL_TIME_ZONE' if tz.critical else 'UNKNOWN_ELECTIVE_TIME_ZONE', "unknown time zone '{}'".format(tz.value))
    try:
        dt = datetime(p.year, p.month, p.day, p.hour, p.minute, min(p.second, 59), tzinfo=timezone(timedelta(minutes=p.offset_minutes))).astimezone(timezone.utc)
        result['utc'] = format_dt(dt, p.secfrac, p.second == 60, 'Z')
    except (ValueError, OverflowError):
        add('errors', 'INSTANT_OUT_OF_RANGE', 'instant is outside the supported datetime range')
        return finish()
    def project(z, label):
        try:
            local = dt.astimezone(z)
            seconds = int(local.utcoffset().total_seconds())
            leap = p.second == 60
            if leap and seconds % 60 and local.second != 59:
                local += timedelta(seconds=1)
                leap = False
            return format_dt(local, p.secfrac, leap, format_offset_seconds(seconds) + '[' + label + ']'), seconds
        except (OverflowError, ValueError):
            add('errors', 'INSTANT_OUT_OF_RANGE', 'projection is outside the supported datetime range')
            return None, None
    if zone:
        result['projected_local'], seconds = project(zone, tz.value)
        if tz.kind == 'iana' and seconds is not None and p.offset_kind == 'numeric' and p.offset_minutes * 60 != seconds:
            add('errors' if tz.critical else 'warnings', 'TIME_ZONE_OFFSET_MISMATCH', 'base offset {} disagrees with {} offset {} at {}'.format(p.offset, tz.value, format_offset_seconds(seconds), result['utc']))
    if target_tz:
        target = get_zone(target_tz)
        if target: result['projected_target'], _ = project(target, target_tz)
    return finish()
