"""Preparación para la activación real en GitHub Actions: lo que se puede comprobar SIN red y sin la página oficial.

- La captura falla de forma controlada (CaptureError → aborto con código 3, publicación intacta) ante un navegador que no existe, y en Linux
  sin pantalla explica que hay que usar xvfb-run en vez de pasar a modo sin ventana (Cloudflare lo bloquea y no se intenta evadir).
- Lo que el flujo ejecuta es AUTOSUFICIENTE: con solo los archivos que el flujo necesita (y nada de tests/, index.html ni datos) el extractor
  construye y publica a partir de la captura real, igual que lo hará en la rama por defecto.
- El código de tools/ no depende de tests/ ni de nada fuera de su carpeta.
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.calendar.helpers import NOW_REAL, ROOT, load_real
from tests.calendar.test_publication import ENV, escribir_instantanea, leer, rmtree
from tools.calendar import publication as pub
from tools.calendar import run as run_mod
from tools.calendar import snapshot as snap


class PantallaYNavegador(unittest.TestCase):
    def test_en_linux_sin_pantalla_pide_xvfb_y_no_pasa_a_modo_sin_ventana(self):
        motivo = snap.display_problem('linux', {}, False)
        self.assertIn('xvfb-run', motivo)
        self.assertIn('Cloudflare', motivo)

    def test_con_pantalla_virtual_o_en_otros_sistemas_no_hay_problema(self):
        self.assertIsNone(snap.display_problem('linux', {'DISPLAY': ':99'}, False))
        self.assertIsNone(snap.display_problem('linux', {'WAYLAND_DISPLAY': 'wayland-0'}, False))
        self.assertIsNone(snap.display_problem('win32', {}, False))
        self.assertIsNone(snap.display_problem('darwin', {}, False))
        self.assertIsNone(snap.display_problem('linux', {}, True), 'el modo sin ventana lo decide quien llama; aquí solo se comprueba la pantalla')

    def test_un_navegador_inexistente_es_un_error_de_captura_no_un_traceback(self):
        d = tempfile.mkdtemp(prefix='cal-cap-')
        self.addCleanup(rmtree, d)
        with self.assertRaises(snap.CaptureError) as cm:
            snap.capture(d, channel='navegador-que-no-existe-xyz', timeout_ms=3000)
        self.assertRegex(str(cm.exception), r'captura|pantalla|Playwright')
        self.assertEqual(os.listdir(d), [], 'no se dejó ninguna captura a medias')

    def test_run_live_con_un_navegador_inexistente_aborta_con_3_y_conserva_lo_publicado(self):
        base = tempfile.mkdtemp(prefix='cal-live-')
        self.addCleanup(rmtree, base)
        root, work, previa = (os.path.join(base, n) for n in ('pub', 'work', 'previa'))
        escribir_instantanea(load_real(), previa)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(run_mod.main(['--snapshot', previa, '--out', work, '--publish', root, '--now', '2026-12-16T23:00:00Z']), 0)
        antes = {n: leer(os.path.join(root, n)) for n in ('current.json', 'latest.json')}
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_mod.main(['--live', '--channel', 'navegador-que-no-existe-xyz', '--out', work, '--publish', root, '--now', '2026-12-17T23:00:00Z'])
        self.assertEqual(code, 3)
        self.assertIn('ABORTADO', err.getvalue())
        self.assertIn('la última versión válida sigue vigente', err.getvalue())
        self.assertEqual({n: leer(os.path.join(root, n)) for n in antes}, antes)
        self.assertEqual(pub.check_pointer(root, deep=True), [])

    def test_una_instantanea_con_otra_forma_aborta_en_vez_de_caerse(self):
        base = tempfile.mkdtemp(prefix='cal-forma-')
        self.addCleanup(rmtree, base)
        d = os.path.join(base, 'snap')
        os.makedirs(d)
        with open(os.path.join(d, 'meta.json'), 'w') as f:
            f.write('[]')  # JSON válido pero no es un objeto
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = run_mod.main(['--snapshot', d, '--out', os.path.join(base, 'w'), '--publish', os.path.join(base, 'p')])
        self.assertEqual(code, 3, err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(base, 'p', 'current.json')))


class AutosuficienciaDelFlujo(unittest.TestCase):
    ARCHIVOS = ['tools/__init__.py', 'tools/calendar', 'data/calendar/decisions.json']

    def copiar_lo_que_necesita_el_flujo(self, destino):
        for rel in self.ARCHIVOS:
            origen = os.path.join(ROOT, *rel.split('/'))
            fin = os.path.join(destino, *rel.split('/'))
            os.makedirs(os.path.dirname(fin), exist_ok=True)
            if os.path.isdir(origen):
                shutil.copytree(origen, fin, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            else:
                shutil.copy(origen, fin)

    def test_con_solo_los_archivos_del_flujo_el_extractor_publica(self):
        base = tempfile.mkdtemp(prefix='cal-min-')
        self.addCleanup(rmtree, base)
        repo = os.path.join(base, 'repo')  # lo que habría tras el checkout de la rama por defecto, sin nada más
        self.copiar_lo_que_necesita_el_flujo(repo)
        previa = os.path.join(base, 'previa')
        escribir_instantanea(load_real(), previa)
        guion = ("import sys; sys.path.insert(0, %r); from tools.calendar import run; "
                 "sys.exit(run.main(['--snapshot', %r, '--out', %r, '--publish', %r, '--decisions', 'data/calendar/decisions.json', '--now', '2026-12-16T23:00:00Z']))"
                 % (repo, previa, os.path.join(base, 'trabajo'), os.path.join(base, 'publicacion')))
        for vuelta, esperado in ((1, 'PUBLISHED'), (2, 'UNCHANGED')):
            r = subprocess.run([sys.executable, '-B', '-I', '-X', 'utf8', '-c', guion], cwd=repo, capture_output=True, text=True, encoding='utf-8',
                               env=dict(os.environ, PYTHONIOENCODING='utf-8'))
            self.assertEqual(r.returncode, 0, 'vuelta %d: %s\n%s' % (vuelta, r.stdout, r.stderr))
            self.assertIn(esperado, r.stdout)
        self.assertEqual(pub.check_pointer(os.path.join(base, 'publicacion'), deep=True), [])
        self.assertFalse([n for n in os.listdir(repo) if n not in ('tools', 'data')], 'el extractor no escribió nada dentro del repositorio')

    def test_el_codigo_de_tools_no_depende_de_tests_ni_del_resto_del_repositorio(self):
        raiz = os.path.join(ROOT, 'tools')
        for d, dirs, files in os.walk(raiz):
            dirs[:] = [x for x in dirs if x != '__pycache__']
            for n in files:
                if not n.endswith('.py'):
                    continue
                with open(os.path.join(d, n), encoding='utf-8') as f:
                    codigo = f.read()
                for m in re.finditer(r'^\s*(?:from|import)\s+([\w.]+)', codigo, re.M):
                    self.assertNotRegex(m.group(1), r'^(tests|data|docs)(\.|$)', '%s importa %s' % (n, m.group(1)))
                self.assertNotRegex(codigo, r"os\.path\.join\([^)]*'(tests|index\.html|sw\.js)'", n)

    def test_el_flujo_solo_necesita_archivos_que_existen(self):
        with open(os.path.join(ROOT, '.github', 'workflows', 'calendario-institucional.yml'), encoding='utf-8') as f:
            flujo = f.read()
        rutas = set(re.findall(r'\b((?:tools|data)/[\w./-]+\.(?:txt|json))\b', flujo))
        self.assertIn('tools/calendar/requirements.txt', rutas)
        self.assertIn('data/calendar/decisions.json', rutas)
        for r in rutas:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, *r.split('/'))), r)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, 'tools', '__init__.py')))


if __name__ == '__main__':
    unittest.main()
