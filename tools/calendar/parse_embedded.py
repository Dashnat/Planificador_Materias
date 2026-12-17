"""Lee los datos embebidos que la propia página carga (payload RSC de Next.js dentro del HTML).

Es un formato interno de la página y puede cambiar: si no se encuentra o no tiene la forma esperada devuelve
None (quien llama decide; POMA/PACE se excluye y se documenta). No consulta ninguna otra dirección.
"""
import json
import re

from .normalize import clean, valid_iso

_PUSH = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')
REQUIRED = ('label', 'date')


def flight_text(raw_html):
    parts = []
    for m in _PUSH.finditer(raw_html or ''):
        try:
            parts.append(json.loads('"' + m.group(1) + '"'))
        except ValueError:
            continue
    return ''.join(parts)


def find_items(raw_html):
    """Devuelve la lista de registros del calendario (dicts con 'label' y 'date') o None."""
    text = flight_text(raw_html)
    if not text:
        return None
    dec = json.JSONDecoder()
    best = None
    pos = 0
    while True:
        i = text.find('[{', pos)
        if i < 0:
            break
        pos = i + 1
        try:
            arr, _ = dec.raw_decode(text, i)
        except ValueError:
            continue
        if (isinstance(arr, list) and len(arr) >= 20 and all(isinstance(x, dict) for x in arr)
                and all(all(k in x for k in REQUIRED) for x in arr)):
            if best is None or len(arr) > len(best):
                best = arr
    return best


def record_problems(rec):
    """Lista de problemas de forma de un registro (vacía si está bien)."""
    p = []
    if not isinstance(rec.get('label'), str) or not clean(rec['label']):
        p.append('sin etiqueta')
    if not isinstance(rec.get('date'), str) or not valid_iso(rec['date']):
        p.append('fecha no válida')
    if rec.get('endDate') not in (None, '') and not (isinstance(rec['endDate'], str) and valid_iso(rec['endDate'])):
        p.append('fecha de fin no válida')
    if not isinstance(rec.get('id'), str) or not rec['id']:
        p.append('sin id')
    return p
