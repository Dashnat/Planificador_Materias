"""Construye el candidato: JSON del contrato unphu-calendar/1 + archivo lateral de evidencia + incidencias.

Única fuente: https://unphu.edu.do/admisiones/calendario (tablas visibles y datos embebidos de esa misma página).
Todos los eventos salen con affectsClasses=false. status=pending salvo aprobación explícita en decisions.json
(nunca para POMA/PACE). No decide si se publica: eso lo hace gate.py.
"""
import datetime

from . import poma as poma_mod
from .normalize import fold, load_map
from .parse_dom import StructureError, is_poma, parse_view, row_columns, view_events
from .parse_embedded import find_items
from .snapshot import SOURCE_URL

SCHEMA = 'unphu-calendar/1'
SOURCE_NAME = 'UNPHU - Calendario Académico (página oficial)'
SCOPE = 'santo-domingo'  # primera versión: solo la vista de Santo Domingo (La Vega queda fuera de alcance)
SCOPE_TEXT = 'Primera versión: solo la vista de Santo Domingo de la página oficial. La Vega no está incluida.'


def _utc(now):
    return now.strftime('%Y-%m-%dT%H:%M:%SZ')


def _inc(code, severity, message, where=''):
    return {'code': code, 'severity': severity, 'where': where, 'message': message}


def build(snapshot, previous_contract=None, previous_evidence=None, decisions=None, now=None, allow_synthetic=False):
    """-> dict con status ('publishable'|'blocked'), contract, evidence, incidents, summary.

    Alcance de la primera versión: SOLO la vista de Santo Domingo. Cualquier otra vista que traiga la instantánea
    (p. ej. La Vega en las fixtures sintéticas antiguas) se ignora: no es obligatoria, no se lee y no bloquea.
    Una instantánea marcada como sintética (meta.synthetic) nunca es publicable salvo allow_synthetic (solo pruebas).
    Lanza StructureError si falta la vista de Santo Domingo o su estructura ya no es la esperada (el llamador aborta).
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cmap = load_map()
    incidents = []

    meta = snapshot['meta']
    synthetic = bool(meta.get('synthetic'))
    if synthetic and not allow_synthetic:
        incidents.append(_inc('instantanea_sintetica', 'bloquea', 'La instantánea es sintética (datos artificiales de prueba): no se publica.'))

    # --- vista de Santo Domingo: única vista del alcance ---
    if SCOPE not in snapshot['views']:
        raise StructureError('La instantánea no trae la vista de Santo Domingo.')
    layers = snapshot['views'][SCOPE]
    views = {SCOPE: layers}
    parsed = {SCOPE: parse_view(layers['dom'], cmap)}
    if parsed[SCOPE]['campus'] != SCOPE:
        incidents.append(_inc('recinto_no_coincide', 'bloquea',
                              'La vista mostraba el recinto %r y se esperaba Santo Domingo.' % parsed[SCOPE]['campus'], SCOPE))
    have = {t['section'] for t in parsed[SCOPE]['tables'] if t['rows']}
    for sec in cmap['required_sections_santo_domingo']:
        if sec not in have:
            raise StructureError('Falta la sección %r en la vista de Santo Domingo.' % sec)

    # --- datos embebidos (misma página) ---
    items = find_items(layers['raw'])
    recinto_en_datos = {}  # (título plegado, fecha) -> recintos que declaran los datos embebidos (None = sin recinto)
    for r in items or []:
        if isinstance(r.get('label'), str) and isinstance(r.get('date'), str):
            for d in {r['date'], r.get('endDate') or r['date']}:
                recinto_en_datos.setdefault((fold(r['label']), d), set()).add(r.get('campus'))

    # --- eventos de las tablas (sin POMA/PACE) ---
    table_events, seen = [], {}
    visible_years = set()
    for v, p in parsed.items():
        evs, inc = view_events(v, p, cmap)
        incidents.extend(inc)
        for e in evs:
            prev = seen.get(e['id'])
            if prev is None:
                seen[e['id']] = e
                table_events.append(e)
            elif (prev['start'], prev['end']) == (e['start'], e['end']):
                incidents.append(_inc('fila_repetida', 'info', 'Fila repetida con las mismas fechas: %r.' % e['title'], v))
            else:
                incidents.append(_inc('contradiccion_fechas', 'bloquea',
                                      'La misma actividad aparece con fechas distintas en la página: %r (%s%s frente a %s%s).'
                                      % (e['title'], prev['start'], '–' + prev['end'] if prev['end'] else '', e['start'], '–' + e['end'] if e['end'] else ''), v))
        for t in p['tables']:
            if t['section'] != 'pruebas':
                continue
            for row in t['rows']:
                if is_poma(row['label']):
                    continue
                for _p, sa, sb, problem in row_columns(t, row):
                    visible_years.update(int(d[:4]) for d in (sa, sb) if d)
    if not visible_years:
        for p in parsed.values():
            for t in p['tables']:
                for row in t['rows']:
                    for _p, sa, sb, problem in row_columns(t, row):
                        visible_years.update(int(d[:4]) for d in (sa, sb) if d)

    # --- coherencia tabla visible / datos embebidos (todas las categorías excepto POMA/PACE, que valida poma.py) ---
    if items is None:
        incidents.append(_inc('sin_datos_embebidos_para_cotejo', 'info', 'Sin datos embebidos: no se pudo cotejar la tabla.'))
    else:
        idx = {}
        for r in items:
            if isinstance(r.get('label'), str) and isinstance(r.get('date'), str):
                idx.setdefault(fold(r['label']), set()).update({r['date'], r.get('endDate') or r['date']})
        placeholders = {fold(x) for x in cmap.get('placeholders', [])}
        for v, p in parsed.items():
            for t in p['tables']:
                for row in t['rows']:
                    if is_poma(row['label']) or fold(row['label']) in placeholders:
                        continue
                    for period, sa, sb, problem in row_columns(t, row):
                        for d in (sa, sb):
                            if d and d not in idx.get(fold(row['label']), set()):
                                incidents.append(_inc('fecha_visible_sin_registro', 'bloquea',
                                                      'La tabla (%s) muestra %s para %r (%s) pero los datos embebidos no tienen ese registro.'
                                                      % (v, d, row['label'], period), v))

    # --- POMA/PACE desde los datos embebidos ---
    result = poma_mod.extract(items, parsed, visible_years, poma_mod.previous_counts(previous_evidence))
    incidents.extend(result['incidents'])

    # --- pérdida masiva frente a la última versión (sin contar POMA/PACE, que tiene su propia regla) ---
    if previous_contract:
        prev_ids = {e['id'] for e in previous_contract.get('events', []) if not e['id'].startswith('poma-')}
        new_ids = {e['id'] for e in table_events}
        lost = prev_ids - new_ids
        if prev_ids and len(lost) > 0.2 * len(prev_ids):
            incidents.append(_inc('perdida_masiva', 'bloquea', 'Faltan %d de %d eventos de la última versión publicada.' % (len(lost), len(prev_ids))))
        elif lost:
            incidents.append(_inc('eventos_retirados', 'info', 'La página ya no muestra %d evento(s) de la última versión.' % len(lost)))

    # --- decisiones humanas (validated solo por aprobación explícita; nunca POMA/PACE) ---
    approved = {}
    for d in (decisions or {}).get('validate', []):
        if isinstance(d, dict) and d.get('id') and d.get('by') and d.get('at'):
            approved[d['id']] = d
    events_all = table_events + result['events']
    ids = {e['id'] for e in events_all}
    for eid in approved:
        if eid not in ids or eid.startswith('poma-'):
            incidents.append(_inc('decision_ignorada', 'info', 'La aprobación de %r no se aplica (no existe o es POMA/PACE).' % eid))

    extracted = snapshot['meta']['capturedAtUtc'][:10]
    out_events, ev_evidence = [], {}
    for e in sorted(events_all, key=lambda x: (x['start'], fold(x['title']), x['id'])):
        status = 'validated' if (e['id'] in approved and not e['id'].startswith('poma-')) else 'pending'
        ce = {'id': e['id'], 'title': e['title'], 'category': e['category'], 'section': e['section'],
              'start': e['start'], 'year': int(e['start'][:4]), 'sourceUrl': SOURCE_URL,
              'extractedAt': extracted, 'status': status, 'affectsClasses': False}
        if e['period']:
            ce['period'] = e['period']
        if e['end']:
            ce['end'] = e['end']
        out_events.append(ce)
        origin = dict(e['origin'])
        if origin.get('type') == 'tabla':
            # Recinto que declaran los datos embebidos para esa fila y fecha; None = la página no declara recinto (no se inventa uno).
            camp = sorted(recinto_en_datos.get((fold(origin['rowLabel']), e['start']), set()), key=lambda c: (c is not None, str(c)))
            origin['recintoEnDatos'] = camp
            origin['alcance'] = ('vista Santo Domingo; recinto no declarado por la página' if camp in ([], [None])
                                 else 'vista Santo Domingo; los datos embebidos declaran %s' % ', '.join(str(c) for c in camp))
        ev_evidence[e['id']] = origin

    blocks = [i for i in incidents if i['severity'] == 'bloquea']
    contract = {
        'schema': SCHEMA, 'version': now.strftime('%Y%m%d.%H%M'), 'generatedAt': _utc(now),
        'source': {'name': SOURCE_NAME, 'url': SOURCE_URL}, 'events': out_events,
    }
    evidence = {
        'schema': 'unphu-calendar-evidence/1', 'version': contract['version'], 'generatedAt': contract['generatedAt'],
        'scope': SCOPE, 'scopeNote': SCOPE_TEXT, 'synthetic': synthetic,
        'source': {'url': SOURCE_URL, 'capturedAtUtc': meta['capturedAtUtc'],
                   'browser': {'channel': meta.get('browserChannel'), 'version': meta.get('browserVersion')},
                   'views': {v: m for v, m in meta['views'].items() if v == SCOPE}},
        'poma': {'included': result['ok'], 'counts': result['counts'], 'origin': 'datos embebidos de la página oficial'},
        'events': ev_evidence, 'incidents': incidents,
    }
    summary = {
        'eventos': len(out_events), 'eventosTabla': len(table_events), 'eventosPoma': len(result['events']),
        'pomaIncluido': result['ok'], 'bloqueos': len(blocks),
        'incidencias': {s: sum(1 for i in incidents if i['severity'] == s) for s in ('bloquea', 'excluye_poma', 'info')},
    }
    return {'status': 'blocked' if blocks else 'publishable', 'contract': contract, 'evidence': evidence,
            'incidents': incidents, 'summary': summary}


def render_review(cand, title='Revisión de la extracción'):
    s = cand['summary']
    lines = ['# %s' % title, '',
             'Fuente única: %s' % SOURCE_URL, '',
             '- Estado: **%s**' % {'publishable': 'publicable', 'blocked': 'BLOQUEADO'}.get(cand['status'], cand['status']),
             '- Eventos: %d (tablas: %d, POMA/PACE: %d)' % (s['eventos'], s['eventosTabla'], s['eventosPoma']),
             '- POMA/PACE incluido: %s' % ('sí' if s['pomaIncluido'] else 'NO (excluido de esta actualización)'), '']
    for sev, head in (('bloquea', 'Bloqueos (impiden publicar la versión)'),
                      ('excluye_poma', 'POMA/PACE excluido (no bloquea las demás categorías)'),
                      ('info', 'Informativas')):
        items = [i for i in cand['incidents'] if i['severity'] == sev]
        if not items:
            continue
        lines += ['## %s' % head, '']
        lines += ['- `%s`%s: %s' % (i['code'], ' (%s)' % i['where'] if i['where'] else '', i['message']) for i in items]
        lines.append('')
    return '\n'.join(lines) + '\n'
