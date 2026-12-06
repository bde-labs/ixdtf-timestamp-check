"""Bounded readers for line and JSON inputs."""
import json
import math
import re
from typing import BinaryIO, Callable, List, Optional, Sequence, Tuple

Opener = Optional[Callable[[str], BinaryIO]]
Record = Tuple[str, Optional[str], Optional[str]]

MAX_FILE_BYTES = 4194304
MAX_RECORDS = 10000
MAX_JSON_DEPTH = 32
MAX_JSON_NUMBER_LEN = 64
FIELD = re.compile(r'[A-Za-z0-9_-]+(?:\[\])?\Z')

class InputReadError(ValueError):
    pass

def read_bytes(path: str, opener: Opener = None) -> str:
    try:
        with (opener(path) if opener else open(path, 'rb')) as f:
            data = f.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES: raise InputReadError('input exceeds file size limit')
        return data.decode('utf-8', 'strict')
    except (OSError, UnicodeDecodeError) as exc:
        raise InputReadError('cannot read UTF-8 input') from exc

def append(records, item):
    if len(records) >= MAX_RECORDS: raise InputReadError('input exceeds record limit')
    records.append(item)

def read_lines(path: str, opener: Opener = None) -> List[Record]:
    lines = read_bytes(path, opener).split('\n')
    if lines[-1] == '': lines.pop()
    records = []
    for i, line in enumerate(lines, 1):
        if line.endswith('\r'): line = line[:-1]
        if not line.strip(' \t') or line.lstrip(' \t').startswith('#'): continue
        append(records, ('line:{}'.format(i), line, None))
    return records

def parse_fields(fields: Sequence[str]) -> List[List[str]]:
    paths = []
    for field in fields:
        parts = field.split('.')
        if not all(FIELD.fullmatch(p) for p in parts): raise InputReadError('invalid field path')
        paths.append(parts)
    return paths

def scan_depth(text):
    depth = 0
    in_string = False
    escaped = False
    for c in text:
        if in_string:
            if escaped: escaped = False
            elif c == '\\': escaped = True
            elif c == '"': in_string = False
        elif c == '"': in_string = True
        elif c in '[{':
            depth += 1
            if depth > MAX_JSON_DEPTH: raise InputReadError('JSON exceeds depth limit')
        elif c in ']}': depth -= 1

def number_int(value):
    if len(value) > MAX_JSON_NUMBER_LEN: raise ValueError()
    return int(value)

def number_float(value):
    if len(value) > MAX_JSON_NUMBER_LEN: raise ValueError()
    number = float(value)
    if not math.isfinite(number): raise ValueError()
    return number

def bad_constant(value):
    raise ValueError()

def read_json(path: str, fields: Sequence[str], opener: Opener = None) -> List[Record]:
    paths = parse_fields(fields)
    data = read_bytes(path, opener)
    scan_depth(data)
    try:
        root = json.loads(data, parse_int=number_int, parse_float=number_float, parse_constant=bad_constant)
    except (ValueError, RecursionError) as exc:
        raise InputReadError('malformed JSON input') from exc
    if isinstance(root, dict): roots = [('$', root)]
    elif isinstance(root, list) and all(isinstance(x, dict) for x in root): roots = [('$[{}]'.format(i), x) for i, x in enumerate(root)]
    else: raise InputReadError('JSON root must be an object or array of objects')
    records = []
    def walk(obj, source, parts):
        if not parts:
            append(records, (source, obj if isinstance(obj, str) else None, None if isinstance(obj, str) else 'NON_STRING_FIELD'))
            return
        part = parts[0]
        array = part.endswith('[]')
        key = part[:-2] if array else part
        dest = source + '.' + key
        if not isinstance(obj, dict): append(records, (dest, None, 'NON_STRING_FIELD')); return
        if key not in obj: append(records, (dest, None, 'MISSING_FIELD')); return
        value = obj[key]
        if array:
            if not isinstance(value, list): append(records, (dest, None, 'NON_STRING_FIELD')); return
            for i, item in enumerate(value): walk(item, dest + '[{}]'.format(i), parts[1:])
        else: walk(value, dest, parts[1:])
    for source, obj in roots:
        for parts in paths: walk(obj, source, parts)
    return records
