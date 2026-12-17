"""Fase temporal de la comprobación de seguridad de Cloudflare (fallo de la primera ejecución real en GitHub Actions).

En esa ejecución la captura abortó con «parámetros no autorizados» en la URL de la PÁGINA: Cloudflare deja en ella, un momento, un parámetro
temporal («__cf_chl_rt_tk=<token>»). Aquí se comprueba, SIN red ni navegador (Playwright se simula), que:
- solo esa forma exacta se tolera, y solo para la URL de la página mientras la comprobación está en curso;
- antes de leer nada la página tiene que volver a la URL canónica sin parámetros;
- cualquier otra cosa (otro dominio, ruta, puerto, HTTP, parámetros, duplicados, credenciales, URL mal formada…) sigue rechazada;
- el valor del token no aparece en mensajes, abort.json, informes, meta.json, capturas ni en la publicación.
No prueban que Cloudflare deje pasar a GitHub: eso solo lo demuestra una ejecución real.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

from tests.calendar.helpers import load_real
from tests.calendar.test_publication import rmtree
from tests.calendar.test_snapshot_urls import FakeBrowser, FakePage, FakePW, FakeResp
from tools.calendar import publication as pub
from tools.calendar import run as run_mod
from tools.calendar import snapshot as snap
from tools.calendar.snapshot import CF_PARAM, CaptureError, redact, safe_url, url_problem

SD = 'https://unphu.edu.do/admisiones/calendario'
TOK = 'AbCdEfGhIjKlMnOpQrStUv.12345_xyz-1700000000-0-gaNycGzNCxA'  # inventado, con la forma de un token temporal
CF = SD + '?%s=%s' % (CF_PARAM, TOK)


def fase(u):
    return url_problem(u, 'santo-domingo', fase_cloudflare=True)


class UrlsDeLaFaseDeCloudflare(unittest.TestCase):
    def test_el_parametro_es_exactamente_el_observado(self):
        self.assertEqual(CF_PARAM, '__cf_chl_rt_tk')

    def test_permitidas_en_la_fase(self):
        self.assertIsNone(fase(SD))
        self.assertIsNone(fase('https://unphu.edu.do:443/admisiones/calendario'))
        self.assertIsNone(fase(CF))
        self.assertIsNone(fase('https://unphu.edu.do:443/admisiones/calendario?%s=%s' % (CF_PARAM, TOK)))

    def test_fuera_de_la_fase_el_parametro_sigue_rechazado(self):
        self.assertIsNotNone(url_problem(CF, 'santo-domingo'))
        self.assertIsNotNone(url_problem(CF))
        self.assertIsNone(url_problem(SD))

    def test_otros_dominios_rutas_puertos_y_esquemas_se_rechazan_aunque_lleven_el_token(self):
        q = '?%s=%s' % (CF_PARAM, TOK)
        for u in ('https://evil.example/admisiones/calendario' + q, 'https://www.unphu.edu.do/admisiones/calendario' + q,
                  'https://innovacion.unphu.edu.do/admisiones/calendario' + q, 'https://unphu.edu.do.evil.com/admisiones/calendario' + q,
                  'http://unphu.edu.do/admisiones/calendario' + q, 'https://unphu.edu.do:8443/admisiones/calendario' + q,
                  'https://unphu.edu.do:80/admisiones/calendario' + q, 'https://unphu.edu.do/admisiones' + q, 'https://unphu.edu.do/' + q,
                  'https://unphu.edu.do/admisiones/calendario/' + q, 'https://unphu.edu.do/admisiones/calendario/x' + q,
                  'https://unphu.edu.do/cdn-cgi/challenge-platform/h/g/x' + q, '//unphu.edu.do/admisiones/calendario' + q):
            self.assertIsNotNone(fase(u), u)

    def test_credenciales_fragmento_y_urls_mal_formadas_se_rechazan(self):
        q = '?%s=%s' % (CF_PARAM, TOK)
        for u in ('https://user@unphu.edu.do/admisiones/calendario' + q, 'https://user:pw@unphu.edu.do/admisiones/calendario' + q,
                  SD + q + '#x', SD + '#x', 'https://unphu.edu.do:abc/admisiones/calendario' + q, 'not a url', '', None, 123, b'https://unphu.edu.do/'):
            self.assertIsNotNone(fase(u), u)

    def test_espacios_y_caracteres_de_control_se_rechazan_tambien_en_la_url_canonica(self):
        # urlsplit descarta \t \r \n en silencio; aquí cualquier carácter de control o espacio es una URL no válida.
        for u in (SD + '\n', SD + '\t', SD + ' ', ' ' + SD, 'https://unphu.edu.do/admisiones/calen\ndario', CF + '\n', CF + '\r', SD + '\x00', SD + '\x7f'):
            self.assertIsNotNone(url_problem(u, 'santo-domingo'), repr(u))
            self.assertIsNotNone(fase(u), repr(u))

    def test_parametros_desconocidos_se_rechazan(self):
        for u in (SD + '?x=1', SD + '?campus=la-vega', SD + '?campus=la-vega&%s=%s' % (CF_PARAM, TOK), SD + '?__cf_chl_tk=' + TOK,
                  SD + '?__cf_chl_f_tk=' + TOK, SD + '?__cf_chl_rt=' + TOK, SD + '?__CF_CHL_RT_TK=' + TOK, SD + '?%s_x=%s' % (CF_PARAM, TOK),
                  SD + '?x%s=%s' % (CF_PARAM, TOK), SD + '?cf_chl_rt_tk=' + TOK):
            self.assertIsNotNone(fase(u), u)

    def test_el_parametro_legitimo_con_otro_parametro_se_rechaza(self):
        for u in (CF + '&x=1', SD + '?x=1&%s=%s' % (CF_PARAM, TOK), CF + '&campus=la-vega', CF + '&', CF + '&__cf_chl_f_tk=' + TOK,
                  CF + ';x=1', CF + '%26x=1'):
            self.assertIsNotNone(fase(u), u)

    def test_duplicado_vacio_o_sin_valor_se_rechaza(self):
        for u in (CF + '&%s=%s' % (CF_PARAM, TOK), CF + '&%s=otro-valor-largo-0123456789' % CF_PARAM, SD + '?%s=' % CF_PARAM, SD + '?' + CF_PARAM,
                  SD + '?%s=&%s=%s' % (CF_PARAM, CF_PARAM, TOK), SD + '?', SD + '?&', SD + '?=' + TOK):
            self.assertIsNotNone(fase(u), u)

    def test_el_valor_tiene_que_tener_una_estructura_razonable(self):
        self.assertIsNone(fase(SD + '?%s=%s' % (CF_PARAM, 'a' * 16)))
        self.assertIsNone(fase(SD + '?%s=%s' % (CF_PARAM, 'a' * 512)))
        for valor in ('abc', 'a' * 15, 'a' * 513, 'a' * 8 + ' ' + 'b' * 12, 'a' * 20 + '%2B', 'a' * 20 + '+', 'a' * 20 + '/', 'a' * 20 + '=', 'a' * 20 + '<script>',
                      'a' * 20 + '\n', 'ñ' * 20, ('a' * 20) + '..%2F..', 'a' * 20 + ';'):
            self.assertIsNotNone(fase(SD + '?%s=%s' % (CF_PARAM, valor)), repr(valor))

    def test_el_mensaje_de_rechazo_no_contiene_valores_de_parametros(self):
        for u in (SD + '?__cf_chl_tk=' + TOK, CF + '&x=SECRETO123456', SD + '?%s=%s&%s=%s' % (CF_PARAM, TOK, CF_PARAM, TOK), SD + '?campus=SECRETO123456'):
            motivo = url_problem(u, 'santo-domingo', True) or ''
            self.assertNotIn(TOK, motivo)
            self.assertNotIn('SECRETO123456', motivo)
            self.assertIn('parámetros no autorizados', motivo)


class RedaccionDeTokens(unittest.TestCase):
    def test_redact_quita_el_valor_de_cualquier_parametro_de_cloudflare(self):
        for t in ('https://x/y?__cf_chl_rt_tk=%s&z=1' % TOK, 'fallo: %s' % CF, '__cf_chl_tk=%s' % TOK, "url='%s'" % CF, '"%s"' % CF, '%s#f' % CF):
            r = redact(t)
            self.assertNotIn(TOK, r, t)
            self.assertIn('<redactado>', r)
        self.assertEqual(redact('sin token'), 'sin token')

    def test_safe_url_nunca_muestra_valores_ni_credenciales(self):
        for u in (CF, CF + '&x=SECRETO123456', 'https://user:clave@unphu.edu.do/admisiones/calendario?%s=%s' % (CF_PARAM, TOK), SD + '#SECRETO123456'):
            s = safe_url(u)
            for prohibido in (TOK, 'SECRETO123456', 'clave', 'user'):
                self.assertNotIn(prohibido, s)
        self.assertEqual(safe_url(SD), SD)
        self.assertEqual(safe_url(None), '<URL no válida>')
        self.assertIn('__cf_chl_rt_tk', safe_url(CF))

    def test_el_error_de_captura_siempre_sale_redactado(self):
        self.assertNotIn(TOK, str(CaptureError('algo con %s' % CF)))
        self.assertNotIn(TOK, str(CaptureError(ValueError('algo con %s' % CF))))


# ---------- navegador simulado con fase de Cloudflare ----------
class PaginaConFase(FakePage):
    """FakePage cuya URL va pasando por 'seq' cada vez que el código espera (page.wait_for_timeout)."""

    def __init__(self, plan):
        super().__init__(plan)
        self.seq = list(plan.get('seq', ()))
        self.esperas = 0

    def goto(self, url, wait_until=None, timeout=None):
        self.gotos.append(url)
        p = self.plan
        self.url = p.get('page_url', p.get('url', url))
        self._after = p.get('after_url')
        return FakeResp(p.get('url', url), p.get('status', 200), text=p.get('raw', '<html>raw SD</html>'), chain=p.get('chain', ()))

    def wait_for_timeout(self, ms):
        self.esperas += 1
        if self.seq:
            self.url = self.seq.pop(0)
        super().wait_for_timeout(ms)

    def eval_on_selector(self, sel, js):
        return self.plan.get('dom', '<main>dom SD</main>')


class NavegadorConFase(FakeBrowser):
    def new_page(self):
        p = PaginaConFase(self.plan)
        self.pages.append(p)
        return p


class PWConFase(FakePW):
    def launch(self, **kw):
        b = NavegadorConFase(self.plan)
        self.holder.append(b)
        return b


def playwright_falso(plan, holder):
    mod = types.ModuleType('playwright.sync_api')
    mod.sync_playwright = lambda: PWConFase(plan, holder)
    return mock.patch.dict(sys.modules, {'playwright': types.ModuleType('playwright'), 'playwright.sync_api': mod})


def texto_de_todo(carpeta):
    """Todo el contenido (texto) de una carpeta, para comprobar que un valor no quedó escrito en ningún archivo."""
    partes = []
    for raiz, _, nombres in os.walk(carpeta):
        for n in nombres:
            with open(os.path.join(raiz, n), 'rb') as f:
                partes.append(f.read().decode('utf-8', 'replace'))
    return '\n'.join(partes)


class CapturaConFaseDeCloudflare(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix='cal-cf-')
        self.addCleanup(rmtree, self.base)
        self.out = os.path.join(self.base, 'snap')
        self.browsers = []

    def correr(self, plan, timeout_ms=45000):
        with playwright_falso(plan, self.browsers):
            return snap.capture(self.out, timeout_ms=timeout_ms)

    def rechaza(self, plan, texto, timeout_ms=45000):
        with self.assertRaises(CaptureError) as cm:
            self.correr(plan, timeout_ms)
        self.assertIn(texto, str(cm.exception))
        self.assertNotIn(TOK, str(cm.exception), 'el token no puede aparecer en el mensaje')
        self.assertTrue(self.browsers[0].closed, 'el navegador se cierra al abortar')
        self.assertFalse(os.path.exists(self.out) and os.listdir(self.out), 'no se escribe nada si la captura falla')
        return cm.exception

    # --- permitido ---
    def test_la_pagina_sale_de_la_fase_de_cloudflare_y_termina_en_la_url_canonica(self):
        meta = self.correr({'page_url': CF, 'seq': [CF, CF, SD]})
        v = meta['views']['santo-domingo']
        self.assertEqual((v['url'], v['finalUrl'], v['httpStatus']), (SD, SD, 200))
        self.assertGreaterEqual(self.browsers[0].pages[0].esperas, 3)
        self.assertEqual(self.browsers[0].pages[0].gotos, [SD], 'una sola navegación: no se vuelve a pedir nada')
        self.assertTrue(self.browsers[0].closed)
        self.assertEqual(sorted(os.listdir(self.out)), ['meta.json', 'santo-domingo.dom.html', 'santo-domingo.raw.html'])

    def test_el_token_no_se_guarda_en_la_captura(self):
        self.correr({'page_url': CF, 'seq': [CF, SD]})
        todo = texto_de_todo(self.out)
        self.assertNotIn(TOK, todo)
        self.assertNotIn(CF_PARAM, todo)
        with open(os.path.join(self.out, 'meta.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['views']['santo-domingo']['finalUrl'], SD)

    def test_sin_fase_el_comportamiento_es_el_de_siempre(self):
        meta = self.correr({})
        self.assertEqual(meta['views']['santo-domingo']['finalUrl'], SD)
        self.assertEqual(self.browsers[0].pages[0].esperas, 1, 'solo la espera de 800 ms de siempre')

    # --- la fase tiene que terminar en la URL canónica ---
    def test_si_la_pagina_se_queda_en_la_fase_se_aborta_sin_capturar(self):
        self.rechaza({'page_url': CF, 'seq': []}, 'siguió en la comprobación de seguridad', timeout_ms=3000)

    def test_si_la_fase_va_a_otro_dominio_se_aborta(self):
        self.rechaza({'page_url': CF, 'seq': ['https://evil.example/admisiones/calendario']}, 'dominio no autorizado')

    def test_si_la_fase_va_a_otra_ruta_se_aborta(self):
        self.rechaza({'page_url': CF, 'seq': ['https://unphu.edu.do/admisiones/tarifas?%s=%s' % (CF_PARAM, TOK)]}, 'ruta no autorizada')

    def test_si_la_fase_a_otro_estado_con_parametros_extra_se_aborta(self):
        self.rechaza({'page_url': CF, 'seq': [CF + '&x=1']}, 'parámetros no autorizados')
        self.rechaza({'page_url': CF, 'seq': ['%s?campus=la-vega' % SD]}, 'parámetros no autorizados')

    def test_si_la_pagina_vuelve_a_la_fase_tras_cargar_se_aborta(self):
        # Ya en la URL canónica, un script la lleva a la URL con el token: la comprobación final es estricta.
        self.rechaza({'after_url': CF}, 'tras cargar')

    # --- lo que NO se tolera ---
    def test_el_token_en_la_url_de_la_respuesta_se_rechaza(self):
        self.rechaza({'url': CF}, 'cadena de redirecciones')  # la respuesta final es el último eslabón de la cadena

    def test_el_token_en_un_eslabon_de_la_cadena_de_redirecciones_se_rechaza(self):
        self.rechaza({'chain': [CF, SD]}, 'cadena de redirecciones')

    def test_el_token_en_la_pagina_con_otro_dominio_o_parametros_se_rechaza(self):
        self.rechaza({'page_url': 'https://evil.example/admisiones/calendario?%s=%s' % (CF_PARAM, TOK)}, 'dominio no autorizado')
        self.rechaza({'page_url': CF + '&x=1'}, 'parámetros no autorizados')
        self.rechaza({'page_url': SD + '?%s=' % CF_PARAM}, 'parámetros no autorizados')
        self.rechaza({'page_url': CF + '&%s=%s' % (CF_PARAM, TOK)}, 'parámetros no autorizados')
        self.rechaza({'page_url': SD + '?__cf_chl_tk=' + TOK}, 'parámetros no autorizados')

    def test_ningun_valor_de_parametro_ni_credencial_sale_en_los_mensajes(self):
        for plan in ({'page_url': SD + '?campus=SECRETO123456'}, {'url': 'https://usr:SECRETO123456@unphu.edu.do/admisiones/calendario'},
                     {'page_url': CF + '&x=SECRETO123456'}, {'chain': [SD + '?token=SECRETO123456', SD]}):
            self.browsers = []
            exc = self.rechaza(plan, 'no autorizada' if 'url' in plan or 'chain' in plan else 'parámetros no autorizados')
            self.assertNotIn('SECRETO123456', str(exc))

    def test_una_redireccion_a_otro_dominio_o_ruta_sigue_rechazada(self):
        self.rechaza({'url': 'https://evil.example/admisiones/calendario'}, 'dominio no autorizado')
        self.rechaza({'url': 'https://unphu.edu.do/admisiones'}, 'ruta no autorizada')
        self.rechaza({'url': 'http://unphu.edu.do/admisiones/calendario'}, 'HTTPS')
        self.rechaza({'url': 'https://unphu.edu.do:8443/admisiones/calendario'}, 'puerto no autorizado')
        self.rechaza({'url': 'https://u:p@unphu.edu.do/admisiones/calendario'}, 'credenciales')

    def test_un_bloqueo_http_403_aborta_aunque_haya_fase_de_cloudflare(self):
        exc = self.rechaza({'status': 403, 'page_url': CF, 'seq': [SD]}, 'HTTP 403')
        self.assertIn('no se intenta saltar'.lower(), str(exc).lower())
        self.assertIn('bloqueado', str(exc))
        self.assertEqual(self.browsers[0].pages[0].esperas, 0, 'con un bloqueo no se espera ni se reintenta')
        self.assertEqual(self.browsers[0].pages[0].gotos, [SD], 'no se vuelve a navegar')

    def test_un_403_sin_fase_de_cloudflare_tambien_aborta(self):
        self.rechaza({'status': 403}, 'HTTP 403')
        self.rechaza({'status': 503}, 'HTTP 503')

    def test_la_fase_sin_tablas_aborta(self):
        self.rechaza({'page_url': CF, 'seq': [SD], 'sin_tablas': True}, 'No aparecieron tablas')

    def test_en_ningun_caso_se_toca_la_vega_ni_se_interactua_con_la_pagina(self):
        self.correr({'page_url': CF, 'seq': [SD]})  # get_by_role lanza AssertionError si alguien pulsa algo
        self.assertFalse([u for u in self.browsers[0].pages[0].gotos if 'vega' in u.lower()])


class SinFiltracionesEnLaEjecucionCompleta(unittest.TestCase):
    """run.py --live con el navegador simulado: abort.json, salida estándar y archivos de trabajo sin el token; lo publicado, intacto."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix='cal-cf-run-')
        self.addCleanup(rmtree, self.base)
        self.work, self.pub = os.path.join(self.base, 'work'), os.path.join(self.base, 'pub')
        self.browsers = []

    def ejecutar(self, plan, now='2026-12-17T10:00:00Z'):
        out, err = io.StringIO(), io.StringIO()
        with playwright_falso(plan, self.browsers), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_mod.main(['--live', '--out', self.work, '--publish', self.pub, '--now', now])
        return code, out.getvalue(), err.getvalue()

    def publicado(self):
        return {n: open(os.path.join(self.pub, n), 'rb').read() for n in ('current.json', 'latest.json') if os.path.exists(os.path.join(self.pub, n))}

    def test_la_pagina_que_no_sale_de_la_fase_aborta_con_3_y_no_deja_el_token_en_ningun_sitio(self):
        code, out, err = self.ejecutar({'page_url': CF, 'seq': []})
        self.assertEqual(code, 3, err)
        self.assertIn('ABORTADO', err)
        self.assertNotIn(TOK, out + err)
        self.assertNotIn(TOK, texto_de_todo(self.work), 'ni abort.json ni capturas ni informes')
        self.assertFalse(os.path.exists(os.path.join(self.pub, 'current.json')), 'no se publicó nada')

    def test_el_bloqueo_403_con_token_aborta_con_3_sin_filtrar_y_conserva_lo_publicado(self):
        # Primero una publicación válida (captura simulada correcta), luego la ejecución bloqueada.
        real = load_real()['views']['santo-domingo']
        code, _, err = self.ejecutar({'raw': real['raw'], 'dom': real['dom']})
        self.assertEqual(code, 0, err)
        antes = self.publicado()
        self.assertTrue(antes)
        code, out, err = self.ejecutar({'status': 403, 'page_url': CF, 'seq': [SD]}, now='2026-12-17T11:00:00Z')
        self.assertEqual(code, 3, err)
        self.assertIn('HTTP 403', err)
        self.assertIn('la última versión válida sigue vigente', err)
        self.assertNotIn(TOK, out + err)
        self.assertNotIn(TOK, texto_de_todo(self.work))
        self.assertEqual(self.publicado(), antes, 'la última versión válida no se tocó')
        self.assertEqual(pub.check_pointer(self.pub, deep=True), [])

    def test_con_fase_de_cloudflare_y_contenido_valido_se_publica_sin_el_token(self):
        real = load_real()['views']['santo-domingo']
        code, out, err = self.ejecutar({'page_url': CF, 'seq': [CF, SD], 'raw': real['raw'], 'dom': real['dom']})
        self.assertEqual(code, 0, err)
        self.assertNotIn(TOK, out + err)
        self.assertNotIn(TOK, texto_de_todo(self.work))
        self.assertNotIn(TOK, texto_de_todo(self.pub), 'ni en la publicación ni en las generaciones')
        self.assertNotIn(CF_PARAM, texto_de_todo(self.pub))
        self.assertEqual(pub.check_pointer(self.pub, deep=True), [])

    def test_abort_json_redacta_cualquier_token_aunque_llegue_por_otro_camino(self):
        d = os.path.join(self.base, 'c')
        code = run_mod._abort(d, 'error con %s' % CF, 'intacto')
        self.assertEqual(code, 3)
        with open(os.path.join(d, 'abort.json'), encoding='utf-8') as f:
            self.assertNotIn(TOK, f.read())


if __name__ == '__main__':
    unittest.main()
