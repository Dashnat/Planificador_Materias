"""Protección de URL y escritura segura de snapshot.capture(). Sin red ni navegador: se simula Playwright.
Alcance de la primera versión: solo la vista de Santo Domingo; cualquier acceso a La Vega se rechaza."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

from tests.calendar.helpers import ROOT  # noqa: F401  (prepara sys.path)
from tools.calendar import snapshot as snap
from tools.calendar.snapshot import CaptureError, url_problem

SD = 'https://unphu.edu.do/admisiones/calendario'
LV = SD + '?campus=la-vega'


class UrlsPermitidas(unittest.TestCase):
    def test_solo_se_acepta_la_vista_de_santo_domingo(self):
        self.assertIsNone(url_problem(SD, 'santo-domingo'))
        self.assertIsNone(url_problem('https://unphu.edu.do:443/admisiones/calendario', 'santo-domingo'))

    def test_no_hay_otra_vista_autorizada(self):
        self.assertEqual(list(snap.VIEWS), ['santo-domingo'])
        self.assertEqual(list(snap.ALLOWED_QUERY), ['santo-domingo'])
        self.assertIsNotNone(url_problem(SD, 'la-vega'))  # vista desconocida
        self.assertIsNotNone(url_problem(LV, 'la-vega'))

    def test_cualquier_parametro_se_rechaza_incluida_la_vega(self):
        for u in (LV, SD + '?', SD + '?campus=santo-domingo', SD + '?campus=la-vega&x=1', SD + '?year=2026', SD + '?section=pruebas',
                  SD + '?campus=LA-VEGA', SD + '?campus=la%2Dvega', SD + '?campus=la-vega&__cf_chl_rt_tk=abc', SD + '?__cf_chl_rt_tk=abc'):
            self.assertIsNotNone(url_problem(u, 'santo-domingo'), u)

    def test_exige_https(self):
        for u in ('http://unphu.edu.do/admisiones/calendario', 'ftp://unphu.edu.do/admisiones/calendario', '//unphu.edu.do/admisiones/calendario'):
            self.assertIn('HTTPS', url_problem(u, 'santo-domingo') or '', u)

    def test_dominio_exactamente_unphu_edu_do(self):
        for host in ('www.unphu.edu.do', 'innovacion.unphu.edu.do', 'unphu.edu.do.evil.com', 'evil.com', 'unphu.edu.do.', 'xunphu.edu.do',
                     'unphu-edu-do.com', 'unphu.edu.do@evil.com'):
            self.assertIsNotNone(url_problem('https://%s/admisiones/calendario' % host, 'santo-domingo'), host)

    def test_credenciales_y_puerto(self):
        for u in ('https://user@unphu.edu.do/admisiones/calendario', 'https://user:pw@unphu.edu.do/admisiones/calendario',
                  'https://unphu.edu.do:8443/admisiones/calendario', 'https://unphu.edu.do:80/admisiones/calendario',
                  'https://unphu.edu.do:abc/admisiones/calendario'):
            self.assertIsNotNone(url_problem(u, 'santo-domingo'), u)

    def test_ruta_exactamente_admisiones_calendario(self):
        for path in ('/', '/admisiones', '/admisiones/', '/admisiones/calendario/', '/admisiones/calendario2', '/admisiones/calendario/x',
                     '/Admisiones/calendario', '/admisiones/tarifas', '/admisiones/../calendario', '/documents/calendario/calendario-academico-2027.pdf',
                     '/cdn-cgi/challenge-platform/h/g/x'):
            self.assertIsNotNone(url_problem('https://unphu.edu.do' + path, 'santo-domingo'), path)

    def test_fragmento_rechazado(self):
        self.assertIsNotNone(url_problem(SD + '#pruebas', 'santo-domingo'))

    def test_entradas_invalidas(self):
        for bad in (None, '', 123, b'https://unphu.edu.do/admisiones/calendario', 'not a url'):
            self.assertIsNotNone(url_problem(bad, 'santo-domingo'), bad)
        self.assertIsNotNone(url_problem(SD, 'otra-vista'))

    def test_la_url_de_captura_configurada_es_la_autorizada(self):
        self.assertEqual(snap.SOURCE_URL + snap.VIEWS['santo-domingo'], SD)
        self.assertIsNone(url_problem(snap.SOURCE_URL + snap.VIEWS['santo-domingo'], 'santo-domingo'))


# ---------- navegador simulado ----------
class FakeRequest:
    def __init__(self, url, redirected_from=None):
        self.url, self.redirected_from = url, redirected_from


class FakeResp:
    def __init__(self, url, status=200, text='<html>raw SD</html>', chain=()):
        prev = None
        for u in chain:  # chain: URLs intermedias, de la primera a la última antes de la final
            prev = FakeRequest(u, prev)
        self.request = FakeRequest(url, prev)
        self.url, self.status, self._text = url, status, text

    def text(self):
        return self._text


class FakePage:
    def __init__(self, plan):
        self.plan, self.url = plan, ''
        self.gotos = []

    def goto(self, url, wait_until=None, timeout=None):
        self.gotos.append(url)
        sd = self.plan
        self.url = sd.get('page_url', sd.get('url', url))
        self._after = sd.get('after_url')
        return FakeResp(sd.get('url', url), sd.get('status', 200), chain=sd.get('chain', ()))

    def wait_for_selector(self, sel, timeout=None):
        if self.plan.get('sin_tablas'):
            raise RuntimeError('timeout')

    def wait_for_timeout(self, ms):
        if self._after:
            self.url = self._after  # simula una redirección hecha por un script de la página
            self._after = None

    def eval_on_selector(self, sel, js):
        return '<main>dom SD</main>'

    def get_by_role(self, *a, **k):
        raise AssertionError('no debe tocarse ninguna pestaña: La Vega está fuera de alcance')


class FakeBrowser:
    version = '999.0.1'

    def __init__(self, plan):
        self.plan, self.closed, self.pages = plan, False, []

    def new_context(self, **kw):
        return self

    def new_page(self):
        p = FakePage(self.plan)
        self.pages.append(p)
        return p

    def close(self):
        self.closed = True


class FakePW:
    def __init__(self, plan, holder):
        self.chromium = self
        self.plan, self.holder = plan, holder

    def launch(self, **kw):
        b = FakeBrowser(self.plan)
        self.holder.append(b)
        return b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class CapturaConRedirecciones(unittest.TestCase):
    def setUp(self):
        self.out = os.path.join(tempfile.mkdtemp(prefix='cal-snap-'), 'snap')
        self.addCleanup(shutil.rmtree, os.path.dirname(self.out), True)
        self.browsers = []

    def correr(self, plan, outdir=None):
        mod = types.ModuleType('playwright.sync_api')
        mod.sync_playwright = lambda: FakePW(plan, self.browsers)
        with mock.patch.dict(sys.modules, {'playwright': types.ModuleType('playwright'), 'playwright.sync_api': mod}):
            return snap.capture(outdir or self.out)

    def archivos(self):
        return sorted(os.listdir(self.out)) if os.path.isdir(self.out) else []

    def rechaza(self, plan, texto=''):
        with self.assertRaises(CaptureError) as cm:
            self.correr(plan)
        self.assertIn(texto, str(cm.exception))
        self.assertTrue(self.browsers[0].closed, 'el navegador debe cerrarse al abortar')
        self.assertEqual(self.archivos(), [])  # no se escribe nada si la captura falla
        return cm.exception

    # --- caso normal ---
    def test_captura_completa_de_santo_domingo(self):
        meta = self.correr({})
        self.assertEqual(self.archivos(), ['meta.json', 'santo-domingo.dom.html', 'santo-domingo.raw.html'])
        self.assertEqual(list(meta['views']), ['santo-domingo'])
        self.assertTrue(self.browsers[0].closed)
        self.assertEqual(len(self.browsers[0].pages), 1)
        self.assertEqual(self.browsers[0].pages[0].gotos, [SD], 'una sola navegación, a la URL de Santo Domingo')

    def test_meta_json_completo_y_verificable(self):
        meta = self.correr({})
        with open(os.path.join(self.out, 'meta.json'), encoding='utf-8') as f:
            en_disco = json.load(f)
        self.assertEqual(en_disco, meta)
        self.assertEqual(meta['sourceUrl'], SD)
        self.assertEqual(meta['scope'], 'santo-domingo')
        self.assertRegex(meta['capturedAtUtc'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual(meta['browserChannel'], 'msedge')
        self.assertEqual(meta['browserVersion'], '999.0.1')
        v = meta['views']['santo-domingo']
        self.assertEqual((v['url'], v['finalUrl'], v['httpStatus']), (SD, SD, 200))
        for capa in ('raw', 'dom'):
            with open(os.path.join(self.out, 'santo-domingo.%s.html' % capa), encoding='utf-8', newline='') as f:
                t = f.read()
            self.assertEqual(hashlib.sha256(t.encode('utf-8')).hexdigest(), v[capa + 'Sha256'])
            self.assertEqual(len(t.encode('utf-8')), v[capa + 'Bytes'])

    def test_no_se_intenta_la_vega(self):
        self.correr({})  # FakePage.get_by_role lanza AssertionError si alguien pulsa una pestaña
        pagina = self.browsers[0].pages[0]
        self.assertFalse([u for u in pagina.gotos if 'vega' in u.lower()])

    def test_no_sobrescribe_una_captura_existente(self):
        os.makedirs(self.out)
        previo = os.path.join(self.out, 'santo-domingo.raw.html')
        with open(previo, 'w', encoding='utf-8') as f:
            f.write('evidencia original')
        with self.assertRaises(CaptureError) as cm:
            self.correr({})
        self.assertIn('no se sobrescriben', str(cm.exception))
        self.assertEqual(self.browsers, [], 'ni siquiera se abre el navegador')
        with open(previo, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'evidencia original')
        self.assertEqual(self.archivos(), ['santo-domingo.raw.html'])

    def test_una_carpeta_vacia_o_nueva_es_valida(self):
        os.makedirs(self.out)
        self.correr({})
        self.assertIn('meta.json', self.archivos())

    # --- redirecciones de la navegación ---
    def test_redireccion_a_otro_dominio(self):
        self.rechaza({'url': 'https://evil.example/admisiones/calendario'}, 'dominio no autorizado')

    def test_redireccion_a_subdominio(self):
        self.rechaza({'url': 'https://innovacion.unphu.edu.do/admisiones/calendario'}, 'dominio no autorizado')

    def test_redireccion_a_http(self):
        self.rechaza({'url': 'http://unphu.edu.do/admisiones/calendario'}, 'HTTPS')

    def test_redireccion_a_otra_ruta(self):
        self.rechaza({'url': 'https://unphu.edu.do/admisiones'}, 'ruta no autorizada')

    def test_redireccion_a_la_vega_se_rechaza(self):
        self.rechaza({'url': LV}, 'parámetros no autorizados')

    def test_desafio_de_cloudflare_en_la_url(self):
        self.rechaza({'page_url': SD + '?__cf_chl_rt_tk=abc'}, 'parámetros no autorizados')

    def test_cadena_con_un_eslabon_en_otro_dominio(self):
        self.rechaza({'chain': ['https://evil.example/r', SD]}, 'cadena de redirecciones')

    def test_url_de_la_pagina_distinta_de_la_de_la_respuesta(self):
        self.rechaza({'page_url': 'https://evil.example/x'}, 'dominio no autorizado')

    def test_redireccion_de_un_script_tras_cargar(self):
        self.rechaza({'after_url': LV}, 'tras cargar')

    def test_http_distinto_de_200_aborta(self):
        self.rechaza({'status': 403}, 'HTTP 403')

    def test_sin_tablas_aborta(self):
        self.rechaza({'sin_tablas': True}, 'No aparecieron tablas')


if __name__ == '__main__':
    unittest.main()
