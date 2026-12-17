"""Normalización: fechas, textos, identificadores. Sin red, sin estado."""
import datetime
import hashlib
import json
import os
import re
import unicodedata

_HERE = os.path.dirname(os.path.abspath(__file__))
_DMY = re.compile(r'^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$')
_ISO = re.compile(r'^(\d{4})-(\d{2})-(\d{2})$')
EMPTY_CELLS = {'', '/', '-', '–', '—'}


class DateError(ValueError):
    pass


def clean(s):
    """Espacios colapsados y recortados (incluye espacios duros)."""
    return re.sub(r'\s+', ' ', (s or '').replace(' ', ' ')).strip()


def fold(s):
    """Minúsculas sin tildes ni signos de espaciado raros; para comparar títulos."""
    t = unicodedata.normalize('NFD', clean(s).lower())
    return re.sub(r'\s+', ' ', ''.join(c for c in t if unicodedata.category(c) != 'Mn')).strip()


def is_empty_cell(t):
    return clean(t) in EMPTY_CELLS


def valid_iso(s):
    """True si s es una fecha AAAA-MM-DD real."""
    m = _ISO.match(s or '')
    if not m:
        return False
    try:
        datetime.date(int(m[1]), int(m[2]), int(m[3]))
        return True
    except ValueError:
        return False


def parse_dmy(token):
    """'05/01/27' | '5/4/2027' -> '2027-04-05'. Día/mes/año; el año de 2 dígitos es 20AA."""
    m = _DMY.match(clean(token))
    if not m:
        raise DateError('Formato de fecha no reconocido: %r' % token)
    d, mo, y = int(m[1]), int(m[2]), int(m[3])
    if y < 100:
        y += 2000
    try:
        return datetime.date(y, mo, d).isoformat()
    except ValueError:
        raise DateError('Fecha inexistente: %r' % token)


def short_hash(*parts, n=10):
    return hashlib.sha1('|'.join(parts).encode('utf-8')).hexdigest()[:n]


def safe_id(raw, prefix='', maxlen=80):
    """Identificador compatible con el contrato ([A-Za-z0-9_.:-], <= 80)."""
    s = re.sub(r'[^A-Za-z0-9_.:\-]', '-', raw)
    return (prefix + s)[:maxlen]


def load_map():
    with open(os.path.join(_HERE, 'category_map.json'), encoding='utf-8') as f:
        return json.load(f)


def group_for(section_id, title, cmap=None):
    """Subgrupo informativo (campo 'section' del contrato). Si no hay regla, el nombre original de la pestaña."""
    cmap = cmap or load_map()
    t = fold(title)
    for pat, name in cmap['groups'].get(section_id, []):
        if re.search(pat, t):
            return name
    return cmap['tabs'].get(section_id, section_id)
