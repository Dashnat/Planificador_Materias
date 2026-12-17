"""POMA/PACE desde los datos embebidos de la página oficial (única fuente), con validación previa.

La tabla visible es un resumen; las convocatorias completas están en los datos embebidos. Solo se publican si
pasan las seis comprobaciones. Si falla cualquiera, POMA/PACE se excluye de la actualización (lista vacía) y se
documenta la incidencia: nunca se publica una lista parcial como si fuera completa. No bloquea las demás categorías.
"""
import re

from .normalize import fold, safe_id
from .parse_dom import is_poma, row_columns, row_columns_k, row_green
from .parse_embedded import record_problems

SCOPE = 'santo-domingo'  # primera versión: solo la vista de Santo Domingo
# Nombres de recinto que pueden aparecer entre paréntesis en un título; sirven para reconocer (y descartar) los de otros recintos.
CAMPUS_LABEL = {'santo domingo': 'santo-domingo', 'la vega': 'la-vega'}
_TITLE = re.compile(r'^POMA/PACE\s+(.+?)\s*\(([^()]+)\)\s*$', re.I)


def parse_title(label):
    """'POMA/PACE Carreras generales (La Vega)' -> ('Carreras generales', 'la-vega') | None."""
    m = _TITLE.match(label.strip())
    if not m:
        return None
    campus = CAMPUS_LABEL.get(fold(m.group(2)))
    return (m.group(1).strip(), campus) if campus else None


def previous_counts(evidence):
    """Conteos 'recinto|programa' de la última versión publicada (de su archivo lateral), o None."""
    if not evidence:
        return None
    c = evidence.get('poma', {}).get('counts')
    return dict(c) if isinstance(c, dict) else None


def extract(items, parsed_views, page_years, prev_counts=None, extracted_at=''):
    """-> {'ok', 'events', 'incidents', 'counts'}. Si ok es False, events queda vacío."""
    inc = []

    def fail(code, msg, where='poma'):
        inc.append({'code': code, 'severity': 'excluye_poma', 'where': where, 'message': msg})

    # 1. datos embebidos disponibles
    if items is None:
        fail('poma_sin_datos_embebidos', 'La página no trae los datos embebidos esperados; POMA/PACE se excluye.')
        return {'ok': False, 'events': [], 'incidents': inc, 'counts': {}}

    # Alcance: solo Santo Domingo. Los registros de otros recintos (La Vega) están en los mismos datos embebidos,
    # pero no se examinan ni se incorporan. Un registro se considera de Santo Domingo si su campo recinto o el
    # recinto de su título lo dicen; si dicen cosas distintas es una incoherencia y POMA/PACE se excluye.
    recs = []
    for r in items:
        if not (isinstance(r.get('label'), str) and is_poma(r['label'])):
            continue
        pt = parse_title(r['label'])
        if r.get('campus') == SCOPE or (pt and pt[1] == SCOPE):
            recs.append(r)
        elif r.get('campus') is None and pt is None:
            recs.append(r)  # sin recinto ni título reconocible: no se puede descartar, se valida (y fallará)
    if not recs:
        fail('poma_sin_registros', 'Los datos embebidos no contienen registros POMA/PACE de Santo Domingo.')
        return {'ok': False, 'events': [], 'incidents': inc, 'counts': {}}

    green = {}  # (título, fecha) -> indicador verde de la celda visible que la muestra
    for parsed in parsed_views.values():
        for t in parsed['tables']:
            for row in t['rows']:
                if is_poma(row['label']):
                    for _p, sa, sb, _problem, k in row_columns_k(t, row):
                        for d in (sa, sb):
                            if d:
                                green[(fold(row['label']), d)] = row_green(t, row, k)

    events, counts, seen = [], {}, set()
    for r in recs:
        # 2. forma, categoría, programa y recinto coherentes con el título
        probs = record_problems(r)
        if probs:
            fail('poma_registro_invalido', 'Registro %r: %s.' % (r.get('id'), ', '.join(probs)))
            continue
        pt = parse_title(r['label'])
        if not pt:
            fail('poma_titulo_no_reconocido', 'Título POMA/PACE sin programa o recinto reconocible: %r.' % r['label'])
            continue
        program, campus_t = pt
        if r.get('campus') != campus_t or campus_t != SCOPE:
            fail('poma_recinto_incoherente', 'El registro %s dice recinto %r pero su título dice %r.' % (r['id'], r.get('campus'), campus_t))
            continue
        if fold(r.get('category') or '') != 'pruebas':
            fail('poma_categoria_inesperada', 'El registro %s tiene categoría %r (se esperaba Pruebas).' % (r['id'], r.get('category')))
            continue
        # 3. mismo año que muestra la página
        if int(r['date'][:4]) not in page_years:
            fail('poma_anio_distinto', 'La fecha %s del registro %s no corresponde a los años que muestra la página (%s).'
                 % (r['date'], r['id'], sorted(page_years)))
            continue
        # 5. sin repetidas
        key = (campus_t, fold(program), r['date'], r.get('endDate') or '')
        if key in seen:
            fail('poma_duplicada', 'Convocatoria repetida: %s %s %s.' % (campus_t, program, r['date']))
            continue
        seen.add(key)
        counts['%s|%s' % (campus_t, program)] = counts.get('%s|%s' % (campus_t, program), 0) + 1
        end = r.get('endDate') or ''
        events.append({
            'id': safe_id(str(r['id']), 'poma-'), 'title': r['label'].strip(), 'category': 'Pruebas',
            'section': 'POMA/PACE', 'period': '', 'start': r['date'], 'end': '' if end == r['date'] else end,
            'origin': {'type': 'datos-embebidos', 'recordId': r['id'], 'campus': campus_t, 'program': program,
                       'createdAt': r.get('createdAt'), 'updatedAt': r.get('updatedAt'), 'featured': bool(r.get('featured')),
                       # indicador verde de la celda de la tabla visible que muestra esta misma fecha (None si la tabla no la muestra)
                       'indicadorVerde': green.get((fold(r['label']), r['date']))},
        })

    # 4. cada fecha POMA/PACE visible en una tabla debe existir en los datos embebidos
    by_label = {}
    for r in recs:
        if isinstance(r.get('date'), str):
            by_label.setdefault(fold(r['label']), set()).update({r['date'], r.get('endDate') or r['date']})
    for view, parsed in parsed_views.items():
        for t in parsed['tables']:
            for row in t['rows']:
                if not is_poma(row['label']):
                    continue
                for _period, sa, sb, problem in row_columns(t, row):
                    if problem:
                        fail('poma_celda_invalida', 'La tabla (%s) trae una celda POMA/PACE inválida en %r: %s.' % (view, row['label'], problem), where=view)
                        continue
                    for d in (sa, sb):
                        if d and d not in by_label.get(fold(row['label']), set()):
                            fail('poma_fecha_visible_sin_registro',
                                 'La tabla (%s) muestra %s para %r pero los datos embebidos no tienen ese registro.' % (view, d, row['label']),
                                 where=view)

    # 6. sin pérdida frente a la última versión publicada
    for k, n in (prev_counts or {}).items():
        if not k.startswith(SCOPE + '|'):
            continue  # conteos de otros recintos de versiones anteriores: fuera del alcance
        if counts.get(k, 0) < n:
            fail('poma_perdida', 'Hay menos convocatorias que en la última versión para %s: %d frente a %d.' % (k, counts.get(k, 0), n))

    if inc:
        return {'ok': False, 'events': [], 'incidents': inc, 'counts': {}}
    return {'ok': True, 'events': events, 'incidents': [], 'counts': counts}
