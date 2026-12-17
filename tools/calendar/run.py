"""Ejecuta la extracción completa. Desde la raíz del repositorio:

    python -m tools.calendar.run --snapshot tests/fixtures/calendar/web-2026-12-16-santo-domingo --out data/calendar
    python -m tools.calendar.run --live --out data/calendar        # captura con un navegador real y luego construye
    python -m tools.calendar.run --live --channel chrome --out trabajo --publish publicacion --decisions data/calendar/decisions.json

Con --publish DIR el resultado se publica como una generación inmutable en DIR (ver publication.py) y --out es solo la carpeta de trabajo
(candidatos, revisión, instantáneas). Sin --publish se mantiene el comportamiento anterior (data/calendar/latest.json).

Alcance de la primera versión: SOLO la vista de Santo Domingo de https://unphu.edu.do/admisiones/calendario.
Códigos de salida: 0 publicado o sin cambios, 2 bloqueado por la compuerta (o la publicación cambió mientras se extraía),
3 abortado (captura, estructura, publicación ilegible o bloqueada por otra ejecución). Siempre queda vigente la última versión válida.
Solo escribe en --out y --publish; no despliega y no toca ningún otro componente del proyecto.
"""
import argparse
import datetime
import json
import os
import sys

from . import publication as pub
from . import snapshot as snap
from .build import build
from .gate import atomic_write, publish, read_json, save_candidate, save_review
from .parse_dom import StructureError


def _abort(cdir, motivo, intacto):
    motivo = snap.redact(motivo)  # defensa extra: nunca se escribe el valor de un token temporal de Cloudflare
    os.makedirs(cdir, exist_ok=True)
    atomic_write(os.path.join(cdir, 'abort.json'), json.dumps({'abortado': True, 'motivo': str(motivo)}, ensure_ascii=False, indent=2) + '\n')
    print('ABORTADO: %s (%s)' % (motivo, intacto), file=sys.stderr)
    return 3


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--snapshot', help='carpeta con una instantánea ya capturada (sin red)')
    g.add_argument('--live', action='store_true', help='captura la página oficial ahora (requiere Playwright y un navegador)')
    ap.add_argument('--out', default='data/calendar')
    ap.add_argument('--publish', help='carpeta de publicación: se publica una generación inmutable ahí (en vez de data/calendar/latest.json)')
    ap.add_argument('--decisions', help='decisions.json (por defecto <out>/decisions.json)')
    ap.add_argument('--channel', default='msedge', help='navegador de Playwright para --live (msedge, chrome…)')
    ap.add_argument('--now', help='instante UTC ISO (AAAA-MM-DDTHH:mm:ssZ), solo para pruebas')
    a = ap.parse_args(argv)

    now = (datetime.datetime.strptime(a.now, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
           if a.now else datetime.datetime.now(datetime.timezone.utc))
    stamp = now.strftime('%Y%m%dT%H%M%SZ')
    out = a.out
    cdir = os.path.join(out, 'candidates', stamp)
    intacto = 'la última versión válida sigue vigente'
    try:
        if a.publish:
            based_on, prev_c, prev_e = pub.current_state(a.publish)
        else:
            prev_c, prev_e = read_json(os.path.join(out, 'latest.json')), read_json(os.path.join(out, 'latest.evidence.json'))
        if a.live:
            sdir = os.path.join(out, 'snapshots', stamp)
            snap.capture(sdir, channel=a.channel)
        else:
            sdir = a.snapshot
        snapshot = snap.load(sdir)
        cand = build(snapshot, prev_c, prev_e, read_json(a.decisions or os.path.join(out, 'decisions.json')), now)
    except (snap.CaptureError, StructureError, pub.PublicationError, OSError, ValueError, KeyError, TypeError) as e:
        # KeyError/TypeError: una instantánea o un archivo con otra forma de la esperada. Ante la duda se aborta sin publicar nada.
        return _abort(cdir, '%s: %s' % (type(e).__name__, e) if isinstance(e, (KeyError, TypeError)) else e, intacto)

    if a.publish:
        cdir = save_candidate(cand, out, stamp)
        try:
            res = pub.publish_generation(a.publish, cand, based_on=based_on)
        except pub.PublicationError as e:  # bloqueo ocupado, generación inmutable, estado no fiable
            return _abort(cdir, e, intacto)
        save_review(cand, cdir, stamp, res['action'], res['reasons'],
                    'Generación vigente: %s' % res['generation'] + (' (nueva; anterior: %s)' % res['previous'] if res['action'] == 'published' else ''))
    else:
        res = publish(cand, out, stamp)
    s = cand['summary']
    print('%s | eventos=%d (tablas=%d, POMA/PACE=%d, incluido=%s) | bloqueos=%d' % (
        res['action'].upper(), s['eventos'], s['eventosTabla'], s['eventosPoma'], s['pomaIncluido'], s['bloqueos']))
    if a.publish:
        print('Generación vigente: %s' % res['generation'])
    for r in res['reasons']:
        print('  - ' + r)
    print('Revisión: ' + os.path.join(cdir, 'review.md'))
    return 0 if res['action'] in ('published', 'unchanged') else 2


if __name__ == '__main__':
    sys.exit(main())
