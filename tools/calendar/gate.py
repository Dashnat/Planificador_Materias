"""Compuerta de publicación y escritura atómica.

Reglas:
  - Incidencia 'bloquea' (contradicción, extracción incompleta, recinto sin procesar, pérdida masiva...) -> no se publica.
  - POMA/PACE excluido ('excluye_poma') NO bloquea: se publica el resto y se documenta.
  - Error de captura o de estructura -> aborta; latest.json queda intacto.
  - Nunca se sobrescribe la última versión válida sin antes guardarla en history/.
"""
import datetime
import json
import os
import re
import tempfile
import time

from .normalize import valid_iso

MAX_BYTES, MAX_EVENTS = 2_000_000, 5000
_GEN = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{3})?Z$')
_ID = re.compile(r'^[A-Za-z0-9_.:\-]{1,80}$')


def _gen_ok(s):
    """Forma estricta ISO 8601 UTC y, además, fecha y hora que existan de verdad (29 de febrero incluido)."""
    m = _GEN.match(s) if isinstance(s, str) else None
    if not m:
        return False
    try:
        datetime.datetime(*[int(x) for x in m.groups()])
    except ValueError:
        return False
    return True


def validate_contract(doc):
    """Comprobaciones equivalentes a instValidate (index.html). Devuelve la lista de problemas."""
    p = []
    if not isinstance(doc, dict) or doc.get('schema') != 'unphu-calendar/1':
        return ['esquema distinto de unphu-calendar/1']
    if not str(doc.get('version') or '').strip():
        p.append('falta version')
    if not _gen_ok(doc.get('generatedAt')):
        p.append('generatedAt no cumple AAAA-MM-DDTHH:mm:ssZ con fecha y hora reales')
    ev = doc.get('events')
    if not isinstance(ev, list) or not ev:
        return p + ['events vacío o ausente']
    if len(ev) > MAX_EVENTS:
        p.append('demasiados eventos')
    ids = set()
    for i, e in enumerate(ev):
        if not isinstance(e, dict):
            p.append('evento %d no es objeto' % i)
            continue
        if not _ID.match(str(e.get('id', ''))):
            p.append('evento %d: id no válido' % i)
        elif e['id'] in ids:
            p.append('id repetido: %s' % e['id'])
        ids.add(e.get('id'))
        if not str(e.get('title') or '').strip() or len(e['title']) > 200:
            p.append('evento %s: título vacío o > 200' % e.get('id'))
        if not valid_iso(e.get('start')):
            p.append('evento %s: start no válido' % e.get('id'))
        if e.get('end') not in (None, ''):
            if not valid_iso(e['end']):
                p.append('evento %s: end no válido' % e.get('id'))
            elif valid_iso(e.get('start')) and e['end'] < e['start']:
                p.append('evento %s: end anterior a start' % e.get('id'))
        if e.get('affectsClasses') is not False:
            p.append('evento %s: affectsClasses debe ser false en esta fase' % e.get('id'))
        if e.get('status') not in ('pending', 'validated'):
            p.append('evento %s: status inesperado' % e.get('id'))
        if str(e.get('id', '')).startswith('poma-') and e.get('status') != 'pending':
            p.append('evento %s: POMA/PACE debe ser pending' % e.get('id'))
    if len(dump(doc).encode('utf-8')) > MAX_BYTES:
        p.append('el archivo supera 2 MB')
    return p


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + '\n'


def atomic_write(path, text):
    """Escribe en un temporal del mismo directorio y lo mueve con os.replace (o queda el archivo anterior, o el nuevo)."""
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for intento in range(50):  # en Windows os.replace falla un instante si alguien tiene el destino abierto; en Linux nunca ocurre
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if intento == 49:
                    raise
                time.sleep(0.02)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _same_content(a, b):
    """Mismo contenido: misma fuente y mismos eventos (extractedAt es solo la fecha de captura y se ignora)."""
    def key(d):
        evs = [{k: v for k, v in e.items() if k != 'extractedAt'} for e in d.get('events', []) if isinstance(e, dict)]
        return (d.get('source'), sorted(evs, key=lambda e: e.get('id', '')))
    return key(a) == key(b)


def evaluate(cand, prev):
    """Decide qué hacer con un candidato frente a la última versión válida (prev, o None).

    -> (action, reasons) con action 'published' (se puede publicar), 'unchanged' (mismo contenido) o 'blocked'.
    Es la misma compuerta para la carpeta data/calendar (publish) y para las generaciones inmutables (publication.py).
    """
    reasons = [i['message'] for i in cand['incidents'] if i['severity'] == 'bloquea']
    problems = validate_contract(cand['contract'])
    if problems:
        reasons += ['El candidato no cumple el contrato: ' + '; '.join(problems[:5])]
    if prev and not reasons:
        pg, cg = prev.get('generatedAt', ''), cand['contract']['generatedAt']
        if cg < pg:
            reasons.append('El candidato (%s) es más antiguo que la última versión (%s).' % (cg, pg))
        elif cg == pg and not _same_content(prev, cand['contract']):
            reasons.append('Misma fecha de generación que la última versión pero con contenido distinto.')
    if reasons:
        return 'blocked', reasons
    return ('unchanged' if prev and _same_content(prev, cand['contract']) else 'published'), []


def save_candidate(cand, outdir, stamp):
    """Guarda el candidato (contrato + evidencia) en outdir/candidates/<stamp>/ y devuelve esa carpeta. No publica nada."""
    cdir = os.path.join(outdir, 'candidates', stamp)
    os.makedirs(cdir, exist_ok=True)
    atomic_write(os.path.join(cdir, 'candidate.json'), dump(cand['contract']))
    atomic_write(os.path.join(cdir, 'candidate.evidence.json'), dump(cand['evidence']))
    return cdir


def save_review(cand, cdir, stamp, action, reasons, extra=''):
    from .build import render_review
    cand_for_review = dict(cand, status='blocked' if reasons else cand['status'])
    with open(os.path.join(cdir, 'review.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(render_review(cand_for_review, 'Revisión de la extracción (%s)' % stamp))
        if action == 'unchanged':
            f.write('\nSin cambios respecto a la última versión publicada: no se escribió una versión nueva.\n')
        if reasons:
            f.write('\nMotivos por los que NO se publicó:\n\n' + ''.join('- %s\n' % r for r in reasons))
        if extra:
            f.write('\n' + extra + '\n')


def publish(cand, outdir, stamp):
    """Aplica la compuerta. -> {'action': 'published'|'unchanged'|'blocked', 'reasons': [...], 'candidateDir': ...}"""
    cdir = save_candidate(cand, outdir, stamp)

    latest_p = os.path.join(outdir, 'latest.json')
    ev_p = os.path.join(outdir, 'latest.evidence.json')
    prev = read_json(latest_p)
    action, reasons = evaluate(cand, prev)
    save_review(cand, cdir, stamp, action, reasons)

    if action == 'published':
        if prev is not None:  # conservar la anterior antes de reemplazarla
            hist = os.path.join(outdir, 'history')
            os.makedirs(hist, exist_ok=True)
            name = re.sub(r'[^0-9A-Za-z]', '', prev.get('generatedAt', 'previa')) + '-' + re.sub(r'[^0-9A-Za-z.]', '', str(prev.get('version', '')))
            hp = os.path.join(hist, name + '.json')
            if not os.path.exists(hp):
                atomic_write(hp, dump(prev))
            pe = read_json(ev_p)
            if pe is not None and not os.path.exists(os.path.join(hist, name + '.evidence.json')):
                atomic_write(os.path.join(hist, name + '.evidence.json'), dump(pe))
        atomic_write(ev_p, dump(cand['evidence']))  # primero la evidencia, al final el contrato
        atomic_write(latest_p, dump(cand['contract']))
    return {'action': action, 'reasons': reasons, 'candidateDir': cdir}
