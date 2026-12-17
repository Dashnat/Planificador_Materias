"""Captura de la instantánea de la página oficial del calendario (única fuente autorizada).

Alcance de la primera versión: SOLO la vista de Santo Domingo (la que la página muestra por defecto):
    https://unphu.edu.do/admisiones/calendario
No se captura ni se procesa la vista de La Vega.

La instantánea tiene dos capas, más meta.json:
  - santo-domingo.raw.html : la respuesta HTML tal como la sirvió el servidor (incluye los datos embebidos).
  - santo-domingo.dom.html : el <main> ya renderizado por el navegador (lo que ve la persona).
  - meta.json              : URL, URL final, fecha de captura, estado HTTP, navegador (canal y versión) y SHA-256.
Requiere Playwright y un navegador real con ventana (Cloudflare devuelve 403 a los que no lo son). Las pruebas
NO usan la red: corren sobre instantáneas ya guardadas.
"""
import datetime
import hashlib
import json
import os
import sys
from urllib.parse import urlsplit

SOURCE_URL = 'https://unphu.edu.do/admisiones/calendario'
VIEWS = {  # vista -> parámetro de la URL (solo Santo Domingo en esta primera versión)
    'santo-domingo': '',
}


def sha256_text(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


class CaptureError(RuntimeError):
    """La captura falló (red, desafío de Cloudflare, redirección no autorizada, estructura, carpeta ya usada)."""


ALLOWED_HOST = 'unphu.edu.do'
ALLOWED_PATH = '/admisiones/calendario'
# Consulta permitida por vista, exactamente: Santo Domingo no lleva ninguna. Cualquier parámetro se rechaza
# (incluido campus=la-vega: esa vista queda fuera de esta versión).
ALLOWED_QUERY = {'santo-domingo': ''}


def url_problem(url, view='santo-domingo'):
    """None si la URL es exactamente la autorizada para esa vista; si no, el motivo del rechazo.

    Exige HTTPS, dominio exactamente unphu.edu.do (sin usuario, sin otro puerto que el 443), ruta exactamente
    /admisiones/calendario, sin fragmento y sin ningún parámetro de consulta.
    """
    if view not in ALLOWED_QUERY:
        return 'vista desconocida: %r' % (view,)
    if not isinstance(url, str) or not url:
        return 'URL vacía'
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return 'URL mal formada'
    if u.scheme != 'https':
        return 'no es HTTPS (%r)' % u.scheme
    if u.username is not None or u.password is not None:
        return 'la URL lleva credenciales'
    if u.hostname != ALLOWED_HOST:
        return 'dominio no autorizado (%r)' % u.hostname
    if port not in (None, 443):
        return 'puerto no autorizado (%r)' % port
    if u.path != ALLOWED_PATH:
        return 'ruta no autorizada (%r)' % u.path
    if u.fragment:
        return 'la URL lleva fragmento'
    # comparación exacta del texto: cualquier otra forma se rechaza (incluido un '?' sin parámetros, que urlsplit no distingue)
    if u.query != ALLOWED_QUERY[view] or ('?' in url and not u.query):
        return 'parámetros no autorizados para la vista %s (%r)' % (view, u.query)
    return None


def check_url(url, view, where):
    """Lanza CaptureError si la URL no está autorizada para la vista."""
    motivo = url_problem(url, view)
    if motivo:
        raise CaptureError('Redirección o URL no autorizada (%s) en %s: %s -> %s' % (view, where, motivo, url))


def _check_navigation(resp, page, view):
    """Comprueba la URL final y toda la cadena de redirecciones de una navegación."""
    hop = resp.request if resp is not None else None
    n = 0
    while hop is not None and n < 20:  # cada eslabón de la cadena debe ser una URL autorizada
        check_url(hop.url, view, 'cadena de redirecciones')
        hop = hop.redirected_from
        n += 1
    if resp is not None:
        check_url(resp.url, view, 'respuesta final')
    check_url(page.url, view, 'página')


def _target_files(outdir):
    names = ['meta.json'] + [v + ext for v in VIEWS for ext in ('.raw.html', '.dom.html')]
    return [os.path.join(outdir, n) for n in names]


def display_problem(platform, env, headless):
    """En Linux un navegador con ventana necesita una pantalla (en GitHub Actions: xvfb-run). Sin ella, motivo; con ella (o en otros sistemas), None.
    No se cambia a modo sin ventana: Cloudflare lo bloquea y no se intenta evadirlo."""
    if headless or not str(platform).startswith('linux') or env.get('DISPLAY') or env.get('WAYLAND_DISPLAY'):
        return None
    return 'No hay pantalla (DISPLAY) para el navegador con ventana: en Linux ejecuta la captura con «xvfb-run -a». No se usa el modo sin ventana porque Cloudflare lo bloquea.'


def capture(outdir, channel='msedge', timeout_ms=45000, headless=False):
    """Captura la vista de Santo Domingo con un navegador real y escribe la instantánea en outdir.

    Seguridad:
    - No sobrescribe: si en outdir ya existe alguno de los archivos de la instantánea se lanza CaptureError ANTES de
      abrir el navegador (la evidencia anterior no se toca; usa una carpeta nueva).
    - Se usa un navegador con ventana (headless=False) porque Cloudflare responde 403 con un desafío a los
      navegadores sin ventana. Nunca se intenta saltar un CAPTCHA o desafío: si aparece, se lanza CaptureError.
    - Tras el page.goto() se comprueba la URL final y toda la cadena de redirecciones: solo se acepta
      https://unphu.edu.do/admisiones/calendario sin parámetros. Cualquier otro dominio, ruta o parámetro aborta.
    - Nada se escribe hasta que la vista está capturada y validada; los archivos se escriben en un orden que deja
      meta.json de último (sin meta.json no hay instantánea utilizable).
    """
    existing = [p for p in _target_files(outdir) if os.path.exists(p)]
    if existing:
        raise CaptureError('La carpeta %s ya contiene archivos de una captura (%s); no se sobrescriben. Usa una carpeta nueva.'
                           % (outdir, ', '.join(os.path.basename(p) for p in existing)))
    motivo = display_problem(sys.platform, os.environ, headless)
    if motivo:
        raise CaptureError(motivo)
    try:
        from playwright.sync_api import sync_playwright  # import tardío: solo la captura lo necesita
    except ImportError as e:
        raise CaptureError('Playwright no está instalado (pip install -r tools/calendar/requirements.txt): %s' % e)
    meta = {
        'sourceUrl': SOURCE_URL,
        'scope': 'santo-domingo',
        'capturedAtUtc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'tool': 'tools/calendar/snapshot.py',
        'browserChannel': channel,
        'views': {},
    }
    view = 'santo-domingo'
    try:  # cualquier fallo del navegador (no se encuentra, sin pantalla, tiempo agotado, red) es un aborto limpio, no un error sin controlar
        with sync_playwright() as p:
            browser = p.chromium.launch(channel=channel, headless=headless)
            try:
                meta['browserVersion'] = getattr(browser, 'version', None)
                ctx = browser.new_context(locale='es-DO', viewport={'width': 1400, 'height': 1000})
                page = ctx.new_page()
                url = SOURCE_URL + VIEWS[view]
                check_url(url, view, 'URL solicitada')
                resp = page.goto(url, wait_until='domcontentloaded', timeout=timeout_ms)
                _check_navigation(resp, page, view)  # antes de leer nada de la respuesta
                status = resp.status if resp else None
                if status != 200:
                    raise CaptureError('La página respondió HTTP %s para %s (¿desafío de Cloudflare?). No se intenta saltar.' % (status, url))
                raw = resp.text()
                try:
                    page.wait_for_selector('main table', timeout=timeout_ms)
                except Exception as e:  # noqa: BLE001
                    raise CaptureError('No aparecieron tablas en %s (¿desafío de Cloudflare o cambio de la página?): %s' % (url, str(e).splitlines()[0][:200]))
                page.wait_for_timeout(800)
                check_url(page.url, view, 'página tras cargar')  # por si un script de la página redirigió
                dom = page.eval_on_selector('main', 'e => e.outerHTML')
                final_url = page.url
            finally:
                browser.close()
    except CaptureError:
        raise
    except Exception as e:  # noqa: BLE001
        lineas = str(e).strip().splitlines()
        raise CaptureError('La captura con el navegador falló (%s): %s' % (type(e).__name__, lineas[0][:300] if lineas else 'sin detalle'))

    os.makedirs(outdir, exist_ok=True)
    meta['views'][view] = {
        'url': url, 'finalUrl': final_url, 'httpStatus': status,
        'rawSha256': sha256_text(raw), 'domSha256': sha256_text(dom),
        'rawBytes': len(raw.encode('utf-8')), 'domBytes': len(dom.encode('utf-8')),
    }
    for layer, text in (('raw', raw), ('dom', dom)):
        with open(os.path.join(outdir, '%s.%s.html' % (view, layer)), 'x', encoding='utf-8', newline='\n') as f:  # 'x': nunca sobrescribe
            f.write(text)
    with open(os.path.join(outdir, 'meta.json'), 'x', encoding='utf-8', newline='\n') as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return meta


def load(snapdir):
    """Lee una instantánea ya guardada: {meta, views:{vista:{raw,dom}}}. No toca la red.

    Solo las vistas de VIEWS (Santo Domingo) son parte del alcance; si un meta.json trae otras (p. ej. la fixture
    sintética antigua con La Vega) se ignoran y ni siquiera se leen.
    """
    with open(os.path.join(snapdir, 'meta.json'), encoding='utf-8') as f:
        meta = json.load(f)
    views = {}
    for view in meta['views']:
        if view not in VIEWS:
            continue
        with open(os.path.join(snapdir, view + '.raw.html'), encoding='utf-8') as f:
            raw = f.read()
        with open(os.path.join(snapdir, view + '.dom.html'), encoding='utf-8') as f:
            dom = f.read()
        views[view] = {'raw': raw, 'dom': dom}
    return {'meta': meta, 'views': views}
