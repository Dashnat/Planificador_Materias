"""Utilidades comunes de las pruebas (sin red). Ejecutar desde la raíz del repositorio:
    python -m unittest discover -s tests/calendar -t . -v
"""
import copy
import datetime
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.calendar import snapshot as snap  # noqa: E402

# SINTÉTICA: datos artificiales generados por make_fixtures.py (meta.synthetic = true). Solo para pruebas; nunca es publicable.
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'calendar', 'web-sintetica-2026-12-16')
# REAL: captura completa de la vista de Santo Domingo hecha el 2026-12-16 (con meta.json).
REAL = os.path.join(ROOT, 'tests', 'fixtures', 'calendar', 'web-2026-12-16-santo-domingo')
# REAL, parcial: la primera captura (sin meta.json, anterior a REAL). Se conserva como evidencia; no es una instantánea.
REAL_PARCIAL = os.path.join(ROOT, 'tests', 'fixtures', 'calendar', 'web-2026-12-16')
NOW = datetime.datetime(2026, 12, 16, 21, 30, tzinfo=datetime.timezone.utc)
NOW_REAL = datetime.datetime(2026, 12, 16, 23, 0, tzinfo=datetime.timezone.utc)  # posterior a la captura real (22:46:07Z)


def load_snapshot():
    """La instantánea SINTÉTICA (solo Santo Domingo: las vistas fuera de alcance se ignoran)."""
    return snap.load(FIXTURE)


def load_real():
    """La captura REAL completa de Santo Domingo."""
    return snap.load(REAL)


def mutate(snapshot, view='santo-domingo', layer='dom', old=None, new=None, count=1):
    """Copia profunda de la instantánea con un reemplazo de texto en una capa; falla si old no existe."""
    s = copy.deepcopy(snapshot)
    text = s['views'][view][layer]
    assert old in text, 'el texto a reemplazar no está en la instantánea: %r' % old
    s['views'][view][layer] = text.replace(old, new, count)
    return s


def edit_items(snapshot, fn):
    """Aplica fn(lista_de_registros) a los datos embebidos de todas las vistas y los vuelve a embeber."""
    from tools.calendar.parse_embedded import find_items
    s = copy.deepcopy(snapshot)
    for v, layers in s['views'].items():
        items = find_items(layers['raw'])
        items = fn(items) if fn else items
        chunk = '0:' + json.dumps({'initialData': {'items': items}}, ensure_ascii=False) + '\n'
        layers['raw'] = '<html><script>self.__next_f.push([1,%s])</script></html>' % json.dumps(chunk, ensure_ascii=False)
    return s


def codes(cand, severity=None):
    return [i['code'] for i in cand['incidents'] if severity is None or i['severity'] == severity]
