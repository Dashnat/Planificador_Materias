"""Lee las tablas que la página muestra (capa DOM) y las convierte en filas y eventos.

Solo biblioteca estándar. Si la estructura no es la esperada se lanza StructureError: la extracción se aborta
(no se publica nada y se conserva la última versión válida).
"""
from html.parser import HTMLParser

from .normalize import (DateError, clean, fold, group_for, is_empty_cell, load_map, parse_dmy, safe_id,
                        short_hash)

CAMPUS_BY_TAB = {'santo domingo': 'santo-domingo', 'la vega': 'la-vega'}


class StructureError(RuntimeError):
    """La página ya no tiene la estructura que el extractor entiende."""


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.section = None
        self.tables = []
        self.tabs = []  # (texto, aria-selected)
        self._table = None
        self._row = None
        self._cell = None
        self._in_thead = False
        self._tab = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        sid = a.get('id') or ''
        if sid.startswith('section-'):
            self.section = sid[len('section-'):]
        if tag == 'button' and a.get('role') == 'tab':
            self._tab = {'text': '', 'sel': a.get('aria-selected')}
        if tag == 'table':
            self._table = {'section': self.section, 'rows': []}
        elif tag == 'thead':
            self._in_thead = True
        elif tag == 'tr' and self._table is not None:
            self._row = {'cells': [], 'th': [], 'green': [], 'thead': self._in_thead}
        elif tag in ('td', 'th') and self._row is not None:
            # indicador verde de la página: color #439441 en la clase (celdas) o rgb(67, 148, 65) en el estilo (encabezados)
            style = (a.get('style') or '').replace(' ', '').lower()
            green = '#439441' in (a.get('class') or '').lower() or 'rgb(67,148,65)' in style
            self._cell = {'text': '', 'th': tag == 'th', 'green': green}

    def handle_endtag(self, tag):
        if tag == 'button' and self._tab is not None:
            self.tabs.append((clean(self._tab['text']), self._tab['sel']))
            self._tab = None
        if tag in ('td', 'th') and self._cell is not None and self._row is not None:
            self._row['cells'].append(clean(self._cell['text']))
            self._row['th'].append(self._cell['th'])
            self._row['green'].append(self._cell['green'])
            self._cell = None
        elif tag == 'tr' and self._row is not None and self._table is not None:
            self._table['rows'].append(self._row)
            self._row = None
        elif tag == 'thead':
            self._in_thead = False
        elif tag == 'table' and self._table is not None:
            self.tables.append(self._table)
            self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell['text'] += data
        if self._tab is not None:
            self._tab['text'] += data


def parse_view(dom_html, cmap=None):
    """-> {'campus': recinto que la página muestra seleccionado (o None), 'tables': [{'section','periods','periods_green','rows':[{'label','cells','green'}]}]}"""
    cmap = cmap or load_map()
    p = _Parser()
    p.feed(dom_html)
    p.close()
    campus = None
    for text, sel in p.tabs:
        if sel == 'true' and fold(text) in CAMPUS_BY_TAB:
            campus = CAMPUS_BY_TAB[fold(text)]
    tables = []
    for t in p.tables:
        sec = t['section']
        if sec not in cmap['tabs']:
            raise StructureError('Tabla en una sección desconocida: %r' % sec)
        head = [r for r in t['rows'] if r['thead'] or (r['th'] and all(r['th']))]
        body = [r for r in t['rows'] if r not in head]
        if not head:
            raise StructureError('La tabla de %s no tiene encabezado.' % sec)
        periods = [c for c in head[0]['cells'][1:] if c]
        periods_green = [g for c, g in zip(head[0]['cells'][1:], head[0]['green'][1:]) if c]
        n = len(periods)
        if n == 0:
            raise StructureError('La tabla de %s no declara períodos.' % sec)
        if len(head) > 1 and len(head[1]['cells']) != 2 * n:
            raise StructureError('La tabla de %s: el segundo encabezado no tiene %d columnas (Inicio/Final).' % (sec, 2 * n))
        rows = []
        for r in body:
            if len(r['cells']) != 1 + 2 * n:
                raise StructureError('La tabla de %s: una fila tiene %d celdas y se esperaban %d (%r).'
                                     % (sec, len(r['cells']), 1 + 2 * n, r['cells'][:1]))
            rows.append({'label': r['cells'][0], 'cells': r['cells'][1:], 'green': r['green'][1:]})
        tables.append({'section': sec, 'periods': periods, 'periods_green': periods_green, 'rows': rows})
    return {'campus': campus, 'tables': tables}


def is_poma(label):
    return fold(label).startswith('poma/pace')


def row_columns(table, row):
    """Genera (período, inicio_iso|None, fin_iso|None, problema|None) por cada columna de período."""
    return [c[:4] for c in row_columns_k(table, row)]


def row_green(table, row, k):
    """Indicador verde que la página dibuja en la columna de período k: {'inicio', 'final', 'encabezado'} (booleanos)."""
    g = row.get('green') or []
    gh = table.get('periods_green') or []
    return {'inicio': bool(g[2 * k]) if len(g) > 2 * k else False,
            'final': bool(g[2 * k + 1]) if len(g) > 2 * k + 1 else False,
            'encabezado': bool(gh[k]) if len(gh) > k else False}


def row_columns_k(table, row):
    """Como row_columns pero con el índice de la columna de período: (período, inicio, fin, problema, k)."""
    out = []
    for k, period in enumerate(table['periods']):
        a, b = row['cells'][2 * k], row['cells'][2 * k + 1]
        if is_empty_cell(a) and is_empty_cell(b):
            continue
        try:
            sa = None if is_empty_cell(a) else parse_dmy(a)
            sb = None if is_empty_cell(b) else parse_dmy(b)
        except DateError as e:
            out.append((period, None, None, str(e), k))
            continue
        if sa is None or sb is None:
            # una sola de las dos celdas tiene fecha: no se adivina cuál es el inicio
            out.append((period, sa, sb, 'celda incompleta: solo una de las dos fechas', k))
            continue
        out.append((period, sa, sb, None, k))
    return out


def view_events(view_name, parsed, cmap=None):
    """Eventos de las tablas de la vista de Santo Domingo, sin POMA/PACE (esos vienen de los datos embebidos).

    Devuelve (eventos, incidencias). Cada evento: dict con title, category, section, period, start, end, origin.
    El título es exactamente el de la fila de la página. No se asigna recinto: la tabla de la vista no lo declara.
    """
    cmap = cmap or load_map()
    events, incidents = [], []
    placeholders = {fold(x) for x in cmap.get('placeholders', [])}
    scope = 'sd'  # parte de los ids; se conserva tal cual para que no cambien
    for t in parsed['tables']:
        for row in t['rows']:
            label = row['label']
            if is_poma(label):
                continue
            if fold(label) in placeholders:
                incidents.append({'code': 'placeholder_excluido', 'severity': 'info', 'where': view_name,
                                  'message': 'Registro de prueba de la página excluido: %r.' % label})
                continue
            for period, sa, sb, problem, k in row_columns_k(t, row):
                if problem:
                    incidents.append({'code': 'celda_invalida', 'severity': 'bloquea', 'where': '%s/%s/%s' % (view_name, t['section'], label[:60]),
                                      'message': '%s (período %s).' % (problem, period)})
                    continue
                if sb < sa:
                    incidents.append({'code': 'fin_anterior_inicio', 'severity': 'bloquea', 'where': '%s/%s/%s' % (view_name, t['section'], label[:60]),
                                      'message': 'El fin %s es anterior al inicio %s (período %s).' % (sb, sa, period)})
                    continue
                eid = safe_id('web-%s-%s' % (t['section'], short_hash(t['section'], fold(label), fold(period), scope)))
                events.append({
                    'id': eid, 'title': label, 'category': cmap['tabs'][t['section']],
                    'section': group_for(t['section'], label, cmap), 'period': period,
                    'start': sa, 'end': '' if sb == sa else sb,
                    'origin': {'type': 'tabla', 'view': view_name, 'tab': t['section'], 'rowLabel': label, 'column': period,
                               'indicadorVerde': row_green(t, row, k)},
                })
    return events, incidents
