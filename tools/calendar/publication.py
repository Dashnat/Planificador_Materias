"""Publicación del calendario institucional por GENERACIONES INMUTABLES.

Estructura de una carpeta de publicación (la raíz de la rama `calendario-publicado`, o cualquier carpeta en las pruebas):

    current.json                       PUNTERO de publicación: dice cuál es la generación vigente (única fuente de verdad)
    latest.json                        copia byte a byte del calendar.json de la generación vigente: es la URL estable que lee la app
    generations/<id>/calendar.json     contrato unphu-calendar/1 (sin campos nuevos)
    generations/<id>/evidence.json     archivo lateral de procedencia (unphu-calendar-evidence/1)
    generations/<id>/manifest.json     manifiesto: huellas SHA-256, versión del contrato, fecha, procedencia y estado de validación
    .lock/  .staging/                  trabajo interno (no se publican; .gitignore)

Reglas:
  - Una generación se escribe UNA vez, completa, en .staging/ y solo entonces se mueve (os.rename, atómico) a generations/<id>/.
    Nunca se sobrescribe ni se edita: si el destino ya existe con otro contenido, se aborta (ImmutableError).
  - Antes de moverla se verifica entera: archivos completos, huellas, contrato válido, evidencia coherente con el calendario,
    manifiesto coherente con ambos. Una generación que no pasa NO se publica.
  - Publicar = cambiar el puntero current.json con os.replace (atómico). Después se actualiza latest.json. Si el proceso muere entre
    los dos pasos, `reconcile` (que corre al principio de cada publicación y en `verify --repair`) lo reconstruye desde el puntero.
  - La app solo lee latest.json, que es siempre un calendario completo y verificado de una sola generación: nunca una mezcla.
  - Un candidato bloqueado, incompleto, igual al vigente o más antiguo no crea nada. La última generación válida sigue vigente.
  - Un bloqueo de directorio (.lock, os.mkdir atómico) serializa a los publicadores; además se comprueba, dentro del bloqueo,
    que nadie publicó mientras se extraía (`based_on`).

Línea de comandos (desde la raíz del repositorio):
    python -m tools.calendar.publication status  DIR
    python -m tools.calendar.publication verify  DIR [--deep] [--repair]
    python -m tools.calendar.publication restore DIR ID_DE_GENERACION [--now AAAA-MM-DDTHH:mm:ssZ]
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import re
import shutil
import socket
import stat
import sys
import time
import uuid

from . import snapshot as snap
from .gate import _gen_ok, atomic_write, dump, evaluate, validate_contract

POINTER, LATEST, GENERATIONS = 'current.json', 'latest.json', 'generations'
FILES = ('calendar.json', 'evidence.json', 'manifest.json')
S_CONTRACT, S_MANIFEST, S_POINTER, S_EVIDENCE = 'unphu-calendar/1', 'unphu-calendar-manifest/1', 'unphu-calendar-pointer/1', 'unphu-calendar-evidence/1'
SCOPE = 'santo-domingo'
_GEN_ID = re.compile(r'^\d{8}T\d{6}Z-[0-9a-f]{8}$')
_UNSET = object()
_SHA = re.compile(r'^[0-9a-f]{64}$')
CHECKS = ['archivos completos', 'huellas SHA-256 del manifiesto', 'contrato unphu-calendar/1 válido', 'evidencia coherente con el calendario',
          'manifiesto coherente con calendario y evidencia', 'solo Santo Domingo y solo la página oficial', 'sin incidencias que bloqueen']


class PublicationError(RuntimeError):
    """El estado de la publicación no es fiable o la operación no se puede completar de forma segura."""


class LockBusy(PublicationError):
    """Otra ejecución está publicando."""


class ImmutableError(PublicationError):
    """Se intentó reescribir una generación ya publicada con otro contenido."""


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def _bytes(obj):
    return dump(obj).encode('utf-8')


def _load(raw):
    try:
        return json.loads(raw.decode('utf-8')), None
    except (ValueError, UnicodeDecodeError) as e:
        return None, str(e)


def make_id(contract, calendar_bytes):
    return '%s-%s' % (re.sub(r'[-:]', '', contract['generatedAt']), sha256(calendar_bytes)[:8])


def gen_path(root, gid):
    return os.path.join(root, GENERATIONS, gid)


# ----------------------------------------------------------------------------- verificación
def validate_evidence(ev, contract):
    """Problemas de la evidencia frente al calendario al que acompaña ([] = coherente)."""
    p = []
    if not isinstance(ev, dict) or ev.get('schema') != S_EVIDENCE:
        return ['evidencia: esquema distinto de %s' % S_EVIDENCE]
    if ev.get('version') != contract.get('version'):
        p.append('evidencia: versión distinta de la del calendario')
    if ev.get('generatedAt') != contract.get('generatedAt'):
        p.append('evidencia: generatedAt distinto del del calendario')
    if ev.get('scope') != SCOPE:
        p.append('evidencia: alcance distinto de %s' % SCOPE)
    if ev.get('synthetic') is not False:
        p.append('evidencia: instantánea sintética o sin declarar')
    src = ev.get('source') if isinstance(ev.get('source'), dict) else {}
    if snap.url_problem(src.get('url')):
        p.append('evidencia: la fuente no es la página oficial (%s)' % snap.url_problem(src.get('url')))
    views = src.get('views') if isinstance(src.get('views'), dict) else {}
    if set(views) - {SCOPE}:
        p.append('evidencia: trae vistas fuera de alcance: %s' % ', '.join(sorted(set(views) - {SCOPE})))
    evs = ev.get('events')
    ids = {e.get('id') for e in contract.get('events', []) if isinstance(e, dict)}
    if not isinstance(evs, dict) or set(evs) != ids:
        falta = sorted(ids - set(evs or {}))[:3]
        sobra = sorted(set(evs or {}) - ids)[:3]
        p.append('evidencia: no corresponde a los eventos del calendario (sin procedencia: %s; sin evento: %s)' % (falta, sobra))
    if any(isinstance(i, dict) and i.get('severity') == 'bloquea' for i in ev.get('incidents') or []):
        p.append('evidencia: trae incidencias que bloquean la publicación')
    return p


def check_generation(gdir, expect_id=None):
    """Verifica una carpeta de generación. -> (problemas, datos|None). No modifica nada."""
    gid = expect_id or os.path.basename(os.path.normpath(gdir))
    p = []
    if not _GEN_ID.match(gid):
        p.append('identificador de generación no válido: %r' % gid)
    raw = {}
    for f in FILES:
        try:
            with open(os.path.join(gdir, f), 'rb') as fh:
                raw[f] = fh.read()
        except OSError:
            p.append('falta %s' % f)
    try:
        extra = sorted(set(os.listdir(gdir)) - set(FILES))
    except OSError:
        return p + ['la carpeta de la generación no existe'], None
    if extra:
        p.append('archivos inesperados: %s' % ', '.join(extra))
    if p:
        return p, None
    man, e1 = _load(raw['manifest.json'])
    con, e2 = _load(raw['calendar.json'])
    evi, e3 = _load(raw['evidence.json'])
    for nombre, err in (('manifest.json', e1), ('calendar.json', e2), ('evidence.json', e3)):
        if err:
            p.append('%s no es JSON válido: %s' % (nombre, err))
    if p:
        return p, None
    if not isinstance(man, dict) or man.get('schema') != S_MANIFEST:
        return ['manifiesto: esquema distinto de %s' % S_MANIFEST], None
    if man.get('generation') != gid:
        p.append('manifiesto: la identificación (%r) no coincide con la generación (%r)' % (man.get('generation'), gid))
    files = man.get('files') if isinstance(man.get('files'), dict) else {}
    for f in ('calendar.json', 'evidence.json'):
        ent = files.get(f)
        if not isinstance(ent, dict):
            p.append('manifiesto: falta la entrada de %s' % f)
        elif ent.get('sha256') != sha256(raw[f]) or ent.get('bytes') != len(raw[f]):
            p.append('manifiesto: la huella o el tamaño de %s no coinciden con el archivo' % f)
    cp = validate_contract(con)
    p += ['calendario: ' + x for x in cp]
    if not cp:
        if make_id(con, raw['calendar.json']) != gid:
            p.append('la identificación de la generación no corresponde al contenido del calendario')
        mc = man.get('contract') if isinstance(man.get('contract'), dict) else {}
        if (mc.get('schema'), mc.get('version'), mc.get('generatedAt')) != (con.get('schema'), con.get('version'), con.get('generatedAt')):
            p.append('manifiesto: versión del contrato, versión o fecha distintas de las del calendario')
        if (man.get('counts') or {}).get('events') != len(con['events']):
            p.append('manifiesto: el número de eventos no coincide')
        p += validate_evidence(evi, con)
        for e in con['events']:
            if snap.url_problem(e.get('sourceUrl')):
                p.append('evento %s: sourceUrl no es la página oficial' % e.get('id'))
                break
    val = man.get('validation') if isinstance(man.get('validation'), dict) else {}
    if val.get('status') != 'valid':
        p.append('manifiesto: el estado de validación no es «valid»')
    return p, ({'manifest': man, 'contract': con, 'evidence': evi, 'raw': raw} if not p else None)


# ----------------------------------------------------------------------------- puntero
def read_pointer(root):
    """-> puntero (dict) o None si todavía no hay publicación. Lanza PublicationError si existe pero no es legible."""
    path = os.path.join(root, POINTER)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding='utf-8') as f:
            ptr = json.load(f)
    except (OSError, ValueError) as e:
        raise PublicationError('El puntero %s no se puede leer: %s' % (POINTER, e))
    problems = _pointer_shape(ptr)
    if problems:
        raise PublicationError('El puntero %s está incompleto o tiene un formato desconocido: %s' % (POINTER, '; '.join(problems[:4])))
    return ptr


def _pointer_shape(ptr):
    """Problemas de FORMA del puntero (campos, tipos, formatos). No mira las generaciones: eso lo hace _pointer_problems."""
    if not isinstance(ptr, dict) or ptr.get('schema') != S_POINTER:
        return ['esquema distinto de %s' % S_POINTER]
    p = []
    if not _GEN_ID.match(str(ptr.get('generation', ''))):
        p.append('generation no válida')
    if ptr.get('previous') is not None and not _GEN_ID.match(str(ptr.get('previous'))):
        p.append('previous no válida')
    if not _gen_ok(ptr.get('publishedAt')):
        p.append('publishedAt no válida')
    c = ptr.get('contract')
    if not isinstance(c, dict) or c.get('schema') != S_CONTRACT or not isinstance(c.get('version'), str) or not _gen_ok(c.get('generatedAt')):
        p.append('contract incompleto')
    for k in ('manifest', 'calendar', 'evidence'):
        e = ptr.get(k)
        if not isinstance(e, dict) or not isinstance(e.get('path'), str) or not _SHA.match(str(e.get('sha256', ''))):
            p.append('%s incompleto' % k)
        elif k != 'manifest' and (not isinstance(e.get('bytes'), int) or isinstance(e.get('bytes'), bool)):
            p.append('%s sin tamaño' % k)
    return p


def _pointer_problems(ptr, data):
    """El puntero frente a la generación que señala (ya verificada por check_generation): huellas, rutas, contrato y cadena."""
    gid, p = ptr['generation'], []
    for clave, f in (('manifest', 'manifest.json'), ('calendar', 'calendar.json'), ('evidence', 'evidence.json')):
        ent = ptr[clave]
        if ent['sha256'] != sha256(data['raw'][f]) or ent['path'] != '%s/%s/%s' % (GENERATIONS, gid, f):
            p.append('el puntero no coincide con %s de la generación vigente' % f)
        elif clave != 'manifest' and ent['bytes'] != len(data['raw'][f]):
            p.append('el puntero declara otro tamaño para %s' % f)
    if ptr['contract'] != data['manifest']['contract']:
        p.append('el puntero declara otra versión del contrato u otra fecha que el manifiesto')
    if ptr['previous'] != data['manifest'].get('previous'):
        p.append('la generación anterior del puntero no es la del manifiesto')
    return p


def _pointer_for(gid, data, previous, now_iso):
    man, raw = data['manifest'], data['raw']
    base = '%s/%s/' % (GENERATIONS, gid)
    return {'schema': S_POINTER, 'generation': gid, 'previous': previous, 'publishedAt': now_iso,
            'contract': dict(man['contract']),
            'manifest': {'path': base + 'manifest.json', 'sha256': sha256(raw['manifest.json'])},
            'calendar': {'path': base + 'calendar.json', 'sha256': sha256(raw['calendar.json']), 'bytes': len(raw['calendar.json'])},
            'evidence': {'path': base + 'evidence.json', 'sha256': sha256(raw['evidence.json']), 'bytes': len(raw['evidence.json'])}}


def check_pointer(root, deep=False):
    """Problemas de la publicación completa: puntero, generación vigente y latest.json. [] = todo coherente."""
    try:
        ptr = read_pointer(root)
    except PublicationError as e:
        return [str(e)]
    if ptr is None:
        return ['todavía no hay ninguna generación publicada']
    gid = ptr['generation']
    p, data = check_generation(gen_path(root, gid), gid)
    if p:
        return ['generación vigente %s: %s' % (gid, x) for x in p]
    p += _pointer_problems(ptr, data)
    try:
        with open(os.path.join(root, LATEST), 'rb') as f:
            if f.read() != data['raw']['calendar.json']:
                p.append('latest.json no es el calendario de la generación vigente')
    except OSError:
        p.append('falta latest.json')
    if deep:
        gens = os.path.join(root, GENERATIONS)
        for n in sorted(os.listdir(gens)) if os.path.isdir(gens) else []:
            q, _ = check_generation(os.path.join(gens, n))
            p += ['generación %s: %s' % (n, x) for x in q]
        if ptr.get('previous') and not os.path.isdir(gen_path(root, ptr['previous'])):
            p.append('la generación anterior %s no existe' % ptr['previous'])
    return p


def _vigente_verificada(root, ptr):
    """La generación que el puntero declara vigente, verificada entera Y frente al puntero. Lanza PublicationError si algo no cuadra."""
    p, data = check_generation(gen_path(root, ptr['generation']), ptr['generation'])
    if not p:
        p = _pointer_problems(ptr, data)
    if p:
        raise PublicationError('La generación vigente %s no supera la verificación: %s' % (ptr['generation'], '; '.join(p[:4])))
    return data


def current_state(root):
    """-> (id, contrato, evidencia) de la generación vigente, verificada; (None, None, None) si no hay publicación.

    Lanza PublicationError si el puntero o la generación vigente no son fiables: en ese caso no se publica nada encima.
    """
    ptr = read_pointer(root)
    if ptr is None:
        return None, None, None
    data = _vigente_verificada(root, ptr)
    return ptr['generation'], data['contract'], data['evidence']


def reconcile(root):
    """Si latest.json no es el de la generación vigente (corte entre el puntero y latest.json), lo rehace desde el puntero.
    -> True si lo reparó. Lanza PublicationError si la generación vigente no es fiable."""
    ptr = read_pointer(root)
    if ptr is None:
        return False
    data = _vigente_verificada(root, ptr)
    try:
        with open(os.path.join(root, LATEST), 'rb') as f:
            if f.read() == data['raw']['calendar.json']:
                return False
    except OSError:
        pass
    atomic_write(os.path.join(root, LATEST), data['raw']['calendar.json'].decode('utf-8'))
    return True


# ----------------------------------------------------------------------------- bloqueo
class Lock:
    """Bloqueo exclusivo de la publicación: os.mkdir es atómico. Un bloqueo más viejo que `stale` segundos se considera huérfano."""

    def __init__(self, root, wait=0, stale=1800):
        self.path, self.wait, self.stale, self.token = os.path.join(root, '.lock'), wait, stale, uuid.uuid4().hex

    def _age(self):
        try:
            return time.time() - os.path.getmtime(os.path.join(self.path, 'owner.json') if os.path.exists(os.path.join(self.path, 'owner.json')) else self.path)
        except OSError:
            return 0

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fin = time.monotonic() + self.wait
        while True:
            try:
                os.mkdir(self.path)
                break
            except FileExistsError:
                if self._age() > self.stale:
                    try:  # solo uno gana el renombrado; el resto vuelve a intentar mkdir
                        os.rename(self.path, '%s.stale-%s' % (self.path, uuid.uuid4().hex[:8]))
                    except OSError:
                        pass
                    continue
                if time.monotonic() >= fin:
                    raise LockBusy('Otra ejecución está publicando (bloqueo %s).' % self.path)
                time.sleep(0.05)
        with open(os.path.join(self.path, 'owner.json'), 'w', encoding='utf-8') as f:
            json.dump({'token': self.token, 'pid': os.getpid(), 'host': socket.gethostname(),
                       'since': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, f)
        return self

    def __exit__(self, *exc):
        try:
            with open(os.path.join(self.path, 'owner.json'), encoding='utf-8') as f:
                mine = json.load(f).get('token') == self.token
        except (OSError, ValueError):
            mine = False
        if mine:
            shutil.rmtree(self.path, ignore_errors=True)
        return False


# ----------------------------------------------------------------------------- publicar
def _fsync_write(path, data):
    with open(path, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _readonly(path):
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    except OSError:
        pass


def _provenance(evidence, env):
    src = evidence.get('source') if isinstance(evidence.get('source'), dict) else {}
    runner = {k: env[v] for k, v in (('repository', 'GITHUB_REPOSITORY'), ('workflow', 'GITHUB_WORKFLOW'), ('runId', 'GITHUB_RUN_ID'),
                                      ('runAttempt', 'GITHUB_RUN_ATTEMPT'), ('commit', 'GITHUB_SHA'), ('event', 'GITHUB_EVENT_NAME')) if env.get(v)}
    con_indicador = sum(1 for o in (evidence.get('events') or {}).values()
                        if isinstance(o, dict) and any((o.get('indicadorVerde') or {}).values()))
    return {'tool': 'tools/calendar', 'sourceUrl': src.get('url'), 'scope': evidence.get('scope'), 'capturedAtUtc': src.get('capturedAtUtc'),
            'browser': src.get('browser'), 'views': src.get('views'), 'runner': runner or None,
            'vigencia': {'indicador': 'indicadorVerde: lo que la página pinta de verde (#439441) en las celdas y encabezados',
                         'interpretacion': 'ninguna: se conserva como procedencia y no se infiere que un evento esté vigente',
                         'eventosConIndicador': con_indicador, 'detalle': 'evidence.json#events.<id>.indicadorVerde'}}


def _manifest(gid, contract, raw, evidence, previous, env, restored_from):
    cats = {}
    for e in contract['events']:
        cats[e.get('category') or ''] = cats.get(e.get('category') or '', 0) + 1
    inc = [i for i in evidence.get('incidents') or [] if isinstance(i, dict)]
    prov = _provenance(evidence, env)
    if restored_from:
        prov['restauradaDe'] = restored_from
    return {'schema': S_MANIFEST, 'generation': gid, 'previous': previous,
            'contract': {'schema': contract['schema'], 'version': contract['version'], 'generatedAt': contract['generatedAt']},
            'createdAt': contract['generatedAt'],
            'files': {f: {'sha256': sha256(raw[f]), 'bytes': len(raw[f])} for f in ('calendar.json', 'evidence.json')},
            'counts': {'events': len(contract['events']), 'byCategory': dict(sorted(cats.items()))},
            'provenance': prov,
            'validation': {'status': 'valid', 'checks': list(CHECKS),
                           'incidents': {s: sum(1 for i in inc if i.get('severity') == s) for s in ('bloquea', 'excluye_poma', 'info')},
                           'pomaIncluded': bool((evidence.get('poma') or {}).get('included')),
                           'pomaExcluded': [i.get('message') for i in inc if i.get('severity') == 'excluye_poma']}}


_GITIGNORE = '# Trabajo interno de la publicación: no se versiona.\n.lock/\n.lock.stale-*/\n.staging/\n.tmp-*\n'
# Los archivos publicados se comparan por huella (SHA-256): ninguna conversión de saltos de línea puede tocarlos al clonar (Windows, autocrlf).
_GITATTRIBUTES = '* -text\n'
_LEEME = ('Publicación automática del calendario institucional de UniTrack (solo lectura, generada por tools/calendar).\n\n'
          'latest.json                 calendario vigente (contrato unphu-calendar/1): la dirección estable que lee la app\n'
          'current.json                puntero: qué generación está vigente y sus huellas SHA-256\n'
          'generations/<id>/           generaciones inmutables: calendar.json, evidence.json, manifest.json\n\n'
          'No edites estos archivos a mano. Ver docs/CALENDARIO-FUENTE-CENTRAL.md.\n')


def _scaffold(root):
    for name, text in (('.gitignore', _GITIGNORE), ('.gitattributes', _GITATTRIBUTES), ('.nojekyll', ''), ('LEEME.txt', _LEEME)):
        p = os.path.join(root, name)
        # .gitignore y .gitattributes protegen las huellas y el trabajo interno: se mantienen exactos aunque alguien los haya cambiado
        if not os.path.exists(p) or (name in ('.gitignore', '.gitattributes') and _read(p) != text.encode('utf-8')):
            atomic_write(p, text)


def _clean_staging(root, older_than=3600):
    """Borra el trabajo interno abandonado por una ejecución que murió: .staging/*, bloqueos huérfanos retirados y temporales sueltos."""
    d = os.path.join(root, '.staging')
    candidatos = [os.path.join(d, n) for n in os.listdir(d)] if os.path.isdir(d) else []
    candidatos += [os.path.join(root, n) for n in os.listdir(root) if n.startswith('.lock.stale-') or n.startswith('.tmp-')]
    for p in candidatos:
        try:
            if time.time() - os.path.getmtime(p) > older_than:
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    os.remove(p)
        except OSError:
            pass


def publish_generation(root, cand, based_on=_UNSET, env=None, fault=None, wait=0, restored_from=None, stale=1800):
    """Publica `cand` (resultado de build) como una generación nueva, solo si supera todas las comprobaciones.

    based_on: id de la generación vigente que se vio al construir el candidato (None = no había ninguna). Si dentro del bloqueo la vigente
    es otra, no se publica ('conflict'): el candidato se comparó con una versión que ya no es la vigente.
    fault: función(nombre) para probar cortes ('staged', 'moved', 'pointer'); en producción no se usa.
    -> {'action': 'published'|'unchanged'|'blocked'|'conflict', 'reasons': [...], 'generation': id vigente tras la llamada, 'previous': ...}
    Lanza LockBusy, ImmutableError o PublicationError (estado no fiable); en esos casos no se publica nada y la vigente sigue igual.
    """
    fault = fault or (lambda name: None)
    env = os.environ if env is None else env
    os.makedirs(root, exist_ok=True)
    with Lock(root, wait=wait, stale=stale):
        _scaffold(root)
        _clean_staging(root)
        reconcile(root)
        cur, prev_c, _prev_e = current_state(root)
        if based_on is not _UNSET and based_on != cur:
            return {'action': 'conflict', 'generation': cur, 'previous': None,
                    'reasons': ['La publicación cambió mientras se extraía (vigente: %s, esperada: %s): no se publica sobre una versión que ya no es la vigente.' % (cur, based_on)]}
        action, reasons = evaluate(cand, prev_c)
        if action != 'published':
            return {'action': action, 'reasons': reasons, 'generation': cur, 'previous': None}

        contract, evidence = cand['contract'], cand['evidence']
        raw = {'calendar.json': _bytes(contract), 'evidence.json': _bytes(evidence)}
        gid = make_id(contract, raw['calendar.json'])
        raw['manifest.json'] = _bytes(_manifest(gid, contract, raw, evidence, cur, env, restored_from))

        stg = os.path.join(root, '.staging', '%s.%d.%s' % (gid, os.getpid(), uuid.uuid4().hex[:6]))
        os.makedirs(stg)
        try:
            for f in FILES:
                _fsync_write(os.path.join(stg, f), raw[f])
            problems, data = check_generation(stg, gid)
            if problems:
                shutil.rmtree(stg, ignore_errors=True)
                return {'action': 'blocked', 'generation': cur, 'previous': None,
                        'reasons': ['La generación nueva no superó la verificación y no se publicó: ' + '; '.join(problems[:5])]}
            fault('staged')
            dest = gen_path(root, gid)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.exists(dest):  # p. ej. un corte anterior dejó la generación movida pero sin puntero: se reutiliza solo si es idéntica
                same = all(_read(os.path.join(dest, f)) == raw[f] for f in FILES)
                if not same:
                    raise ImmutableError('La generación %s ya existe con otro contenido: las generaciones publicadas no se reescriben.' % gid)
                shutil.rmtree(stg, ignore_errors=True)
            else:
                os.rename(stg, dest)
                for f in FILES:
                    _readonly(os.path.join(dest, f))
            fault('moved')
        except BaseException:
            shutil.rmtree(stg, ignore_errors=True)
            raise
        now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        ptr = _pointer_for(gid, data, cur, now)
        atomic_write(os.path.join(root, POINTER), dump(ptr))  # el único punto de conmutación
        fault('pointer')
        atomic_write(os.path.join(root, LATEST), raw['calendar.json'].decode('utf-8'))
        return {'action': 'published', 'reasons': [], 'generation': gid, 'previous': cur, 'pointer': ptr}


def _read(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return None


def restore(root, gid, now=None, env=None, wait=0):
    """Publica de nuevo el contenido de una generación anterior como una generación NUEVA (con versión y fecha actuales).

    Así la app, que no acepta un calendario más antiguo que el que ya tiene, lo adopta; la historia no se reescribe.
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    problems, data = check_generation(gen_path(root, gid), gid)
    if problems:
        raise PublicationError('La generación %s no es válida y no se puede restaurar: %s' % (gid, '; '.join(problems[:4])))
    con, evi = copy.deepcopy(data['contract']), copy.deepcopy(data['evidence'])
    con['version'], con['generatedAt'] = now.strftime('%Y%m%d.%H%M'), now.strftime('%Y-%m-%dT%H:%M:%SZ')
    evi['version'], evi['generatedAt'] = con['version'], con['generatedAt']
    evi['restoredFrom'] = gid
    cand = {'contract': con, 'evidence': evi, 'incidents': [i for i in evi.get('incidents') or [] if isinstance(i, dict)], 'status': 'publishable'}
    return publish_generation(root, cand, env=env, wait=wait, restored_from=gid)


def summary(root):
    """Texto de una línea sobre el estado de la publicación."""
    ptr = read_pointer(root)
    if ptr is None:
        return 'Sin publicación todavía.'
    c = ptr['contract']
    return 'Vigente: %s | versión %s | generada %s | publicada %s | anterior: %s' % (ptr['generation'], c['version'], c['generatedAt'], ptr['publishedAt'], ptr['previous'] or '-')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('status')
    s.add_argument('dir')
    v = sub.add_parser('verify')
    v.add_argument('dir')
    v.add_argument('--deep', action='store_true', help='verifica también todas las generaciones anteriores')
    v.add_argument('--repair', action='store_true', help='rehace latest.json desde el puntero si quedó desfasado')
    r = sub.add_parser('restore')
    r.add_argument('dir')
    r.add_argument('generation')
    r.add_argument('--now', help='instante UTC ISO (solo pruebas)')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'status':
            print(summary(a.dir))
            return 0
        if a.cmd == 'verify':
            if a.repair:
                print('latest.json reparado desde el puntero.' if reconcile(a.dir) else 'latest.json ya coincidía con el puntero.')
            problems = check_pointer(a.dir, deep=a.deep)
            for p in problems:
                print('PROBLEMA: ' + p, file=sys.stderr)
            print('Publicación válida: ' + summary(a.dir) if not problems else 'Publicación NO válida (%d problema(s)).' % len(problems))
            return 0 if not problems else 4
        if a.cmd == 'restore':
            now = (datetime.datetime.strptime(a.now, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc) if a.now else None)
            res = restore(a.dir, a.generation, now)
            print('%s | generación vigente: %s' % (res['action'].upper(), res['generation']))
            for x in res['reasons']:
                print('  - ' + x)
            return 0 if res['action'] in ('published', 'unchanged') else 2
    except PublicationError as e:
        print('ERROR: %s' % e, file=sys.stderr)
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
