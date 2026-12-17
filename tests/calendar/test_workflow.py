"""El flujo de GitHub Actions (.github/workflows/calendario-institucional.yml) y el flujo de git de la publicación.

- Comprobaciones estáticas del archivo del flujo (sin PyYAML: texto): frecuencia, ejecución manual, concurrencia, permisos mínimos,
  acciones fijadas, sin secretos propios, sin inyección desde datos externos, sin empujes forzados, una sola fuente.
- Flujo de git (si hay `git`; se busca en el PATH o en los lugares habituales): publicar una generación en un clon, subirla a un
  repositorio remoto local, comprobar que sin cambios no hay nada que subir, que lo publicado no se modifica y que dos publicaciones
  concurrentes no pueden dejar la rama en un estado mezclado (la segunda subida se rechaza).
"""
import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.calendar.helpers import NOW_REAL, ROOT, load_real
from tests.calendar.test_publication import DIA, ENV, con_cambio, escribir_instantanea, mover_inicio, quitar_uno, rmtree
from tools.calendar import publication as pub
from tools.calendar import run as run_mod
from tools.calendar.build import build

WORKFLOW = os.path.join(ROOT, '.github', 'workflows', 'calendario-institucional.yml')
REQS = os.path.join(ROOT, 'tools', 'calendar', 'requirements.txt')


def buscar_git():
    """git del PATH; si no está, la variable GIT_EXE (opcional) o los lugares habituales de Windows (GitHub Desktop, Git for Windows)."""
    git = shutil.which('git')
    if git:
        return git
    candidatos = [os.environ.get('GIT_EXE', '')]
    for base in (os.environ.get('LOCALAPPDATA'), os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)')):
        if base:
            candidatos += sorted(glob.glob(os.path.join(base, 'GitHubDesktop', 'app-*', 'resources', 'app', 'git', 'cmd', 'git.exe')), reverse=True)
            candidatos += [os.path.join(base, 'Git', 'cmd', 'git.exe'), os.path.join(base, 'Programs', 'Git', 'cmd', 'git.exe')]
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


GIT = buscar_git()


def texto():
    with open(WORKFLOW, encoding='utf-8') as f:
        return f.read()


def sin_comentarios(t):
    return '\n'.join(re.sub(r'(^|\s)#.*$', '', l) for l in t.splitlines())


class FlujoDeActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = texto()
        cls.c = sin_comentarios(cls.t)

    def test_se_ejecuta_una_vez_al_dia_y_se_puede_lanzar_a_mano(self):
        crons = re.findall(r"^\s*-\s*cron:\s*'([^']+)'", self.c, re.M)
        self.assertEqual(len(crons), 1, 'un solo horario programado')
        m, h, dom, mon, dow = crons[0].split()
        self.assertTrue(m.isdigit() and h.isdigit() and (dom, mon, dow) == ('*', '*', '*'), 'una vez al día, a una hora fija')
        self.assertRegex(self.c, r'(?m)^\s{2}workflow_dispatch:')

    def test_solo_se_dispara_por_horario_o_a_mano(self):
        on = re.search(r'(?ms)^on:\n(.*?)(?=^\S)', self.c).group(1)
        self.assertEqual(sorted(re.findall(r'(?m)^  (\w+):', on)), ['schedule', 'workflow_dispatch'])
        for peligroso in ('pull_request', 'pull_request_target', 'push:', 'issue_comment', 'workflow_run'):
            self.assertNotIn(peligroso, self.c)

    def test_no_permite_ejecuciones_concurrentes_ni_cancela_una_publicacion(self):
        self.assertRegex(self.c, r'(?ms)^concurrency:\n\s+group:\s*calendario-institucional\n\s+cancel-in-progress:\s*false')

    def test_permisos_minimos(self):
        self.assertRegex(self.c, r'(?m)^permissions:\s*\{\}\s*$', 'sin permisos por defecto')
        bloques = re.findall(r'(?m)^(\s*)permissions:\s*\n((?:\1\s+\S.*\n)+)', self.c)
        self.assertEqual(len(bloques), 1)
        self.assertEqual([l.strip() for l in bloques[0][1].splitlines() if l.strip()], ['contents: write'])
        for p in ('id-token', 'pages', 'actions: write', 'pull-requests', 'issues', 'packages', 'write-all'):
            self.assertNotIn(p, self.c)

    def test_tiene_limite_de_tiempo_y_entorno_controlado(self):
        self.assertRegex(self.c, r'timeout-minutes:\s*\d+')
        self.assertRegex(self.c, r'runs-on:\s*ubuntu-\d+\.\d+')  # versión fija, no «latest»

    def test_las_acciones_externas_son_las_oficiales_fijadas_a_una_sha_de_commit(self):
        usos = re.findall(r'uses:\s*(\S+)', self.c)
        self.assertEqual(len(usos), 3, 'solo checkout, setup-python y upload-artifact')
        for u in usos:
            self.assertRegex(u, r'^actions/(checkout|setup-python|upload-artifact)@[0-9a-f]{40}$', u)
        # cada SHA lleva al lado la versión que se verificó (para poder actualizarla con criterio)
        self.assertEqual(len(re.findall(r'uses:\s*\S+@[0-9a-f]{40} # v\d+\.\d+\.\d+', self.t)), 3)

    def test_solo_usa_el_token_del_propio_flujo(self):
        self.assertNotIn('secrets.', self.c)
        self.assertEqual(set(re.findall(r'\$\{\{\s*([^}]+?)\s*\}\}', self.c)) - {'github.token', 'steps.extraer.outputs.codigo', 'runner.temp'}, set())

    def test_ningun_dato_externo_entra_en_los_comandos(self):
        for bloque in re.findall(r'run:\s*[|>]-?\n((?:\s{10}.*\n|\n)+)', self.c):
            self.assertNotRegex(bloque, r'github\.event|github\.head_ref|inputs\.')

    def test_el_flujo_no_toca_git_directamente_solo_usa_el_modulo_probado(self):
        for crudo in ('git push', 'git init', 'git clone', 'git commit', 'git config', 'ls-remote', 'git add', 'extraheader', '--force', '--mirror'):
            self.assertNotIn(crudo, self.c, 'la lógica de git vive en tools/calendar/gitpub.py (con pruebas)')
        self.assertEqual(len(re.findall(r'tools\.calendar\.gitpub (prepare|stage|push)', self.c)), 3)
        self.assertRegex(self.c, r'RAMA_PUBLICACION:\s*calendario-publicado')

    def test_gitpub_nunca_fuerza_ni_toca_otra_rama_que_la_de_publicacion(self):
        with open(os.path.join(ROOT, 'tools', 'calendar', 'gitpub.py'), encoding='utf-8') as f:
            codigo = f.read()
        self.assertNotRegex(codigo, r"--force|'-f'|\+HEAD|--mirror|--delete|--prune|force-with-lease")
        pushes = re.findall(r"\['push'[^\]]*\]", codigo)
        self.assertEqual(pushes, ["['push', 'origin', 'HEAD:refs/heads/%s' % rama]"])

    def test_la_rama_nueva_solo_se_inicia_si_el_remoto_confirma_que_no_existe(self):
        with open(os.path.join(ROOT, 'tools', 'calendar', 'gitpub.py'), encoding='utf-8') as f:
            codigo = f.read()
        self.assertIn("r.returncode == 2", codigo)
        self.assertRegex(codigo, r"raise GitError\('No se pudo consultar el remoto")

    def test_ejecuta_el_extractor_existente_y_valida_antes_y_despues_de_publicar(self):
        self.assertIn('xvfb-run -a python -m tools.calendar.run --live --channel chrome', self.c)
        self.assertIn('--publish publicacion', self.c)
        self.assertIn('--decisions data/calendar/decisions.json', self.c)
        self.assertEqual(len(re.findall(r'tools\.calendar\.run', self.c)), 1, 'no hay un segundo extractor')
        orden = [self.c.index(x) for x in ('gitpub prepare', 'publication verify publicacion --deep', 'tools.calendar.run --live', 'gitpub stage', 'gitpub push')]
        self.assertEqual(orden, sorted(orden), 'preparar → verificar lo existente → extraer → comprobar lo que se sube → subir')

    def test_solo_sube_si_la_extraccion_termino_bien_y_stage_lo_autoriza(self):
        m = re.search(r'- name: Preparar y subir los cambios a la rama de publicación\n\s+if: ([^\n]+)', self.c)
        self.assertTrue(m)
        self.assertEqual(m.group(1).strip(), "steps.extraer.outputs.codigo == '0'")
        # 10 = sin cambios (no se sube); cualquier otro código distinto de 0 = error (no se sube)
        self.assertRegex(self.c, r'estado" = "10"\s*\]; then\s+echo "Sin cambios reales')
        self.assertRegex(self.c, r'estado" != "0"\s*\]; then[^\n]*\n\s+echo "::error[^\n]*\n\s+exit 1')
        self.assertLess(self.c.index('gitpub stage'), self.c.index('gitpub push'))

    def test_un_fallo_deja_el_flujo_en_rojo_y_con_resumen(self):
        self.assertIn('GITHUB_STEP_SUMMARY', self.c)
        self.assertRegex(self.c, r"if: steps\.extraer\.outputs\.codigo != '0'\n\s+run: exit 1")
        self.assertIn('::error', self.c)

    def test_una_sola_fuente_y_sin_la_vega(self):
        self.assertNotRegex(self.t.lower(), r'la-vega|la vega\b.*\bextra')
        urls = set(re.findall(r'https?://[^\s"\'`)]+', self.t))
        for u in urls:
            self.assertRegex(u, r'^https://(github\.com|unphu\.edu\.do|raw\.githubusercontent\.com)[/$<A-Za-z]', u)
        self.assertNotIn('curl', self.c)
        self.assertNotIn('wget', self.c)

    def test_dependencias_fijadas_con_huellas_y_se_instalan_exigiendolas(self):
        self.assertIn('pip install --disable-pip-version-check --require-hashes -r tools/calendar/requirements.txt', self.c)
        with open(REQS, encoding='utf-8') as f:
            texto_reqs = f.read()
        bloques = re.findall(r'(?m)^([A-Za-z0-9_.-]+)==([0-9][^\s\\]*)((?: \\\n\s+--hash=sha256:[0-9a-f]{64})+)\s*$', texto_reqs)
        self.assertEqual([b[0] for b in bloques], ['playwright', 'greenlet'])
        self.assertEqual(bloques[0][1], '1.66.0')
        sueltas = [l for l in texto_reqs.splitlines() if l.strip() and not l.startswith('#') and not l.strip().startswith('--hash') and '==' not in l]
        self.assertEqual(sueltas, [], 'ninguna dependencia sin versión ni huella')

    def test_el_navegador_corre_con_pantalla_virtual_en_linux(self):
        self.assertIn('apt-get install -y xvfb', self.c)
        self.assertIn('playwright install --with-deps chrome', self.c)
        self.assertRegex(self.c, r"runs-on:\s*ubuntu-24\.04")
        self.assertRegex(self.c, r"python-version:\s*'3\.11'")


def git(cwd, *args, check=True):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1')
    r = subprocess.run([GIT, '-c', 'user.name=prueba', '-c', 'user.email=prueba@example.invalid', '-c', 'core.autocrlf=true', '-c', 'commit.gpgsign=false', *args],
                       cwd=cwd, capture_output=True, text=True, encoding='utf-8', env=env)
    if check and r.returncode != 0:
        raise AssertionError('git %s falló: %s' % (' '.join(args), r.stderr))
    return r


@unittest.skipUnless(GIT, 'git no está disponible (ni en el PATH ni en los lugares habituales)')
class FlujoDeGit(unittest.TestCase):
    """Reproduce, con un remoto local, lo que hace el flujo: clonar la rama, publicar, comprobar y subir."""

    @classmethod
    def setUpClass(cls):
        cls.snap = load_real()
        cls.base = build(cls.snap, now=NOW_REAL)

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='cal-git-')
        self.addCleanup(rmtree, self.d)
        self.remoto = os.path.join(self.d, 'remoto.git')
        git(self.d, 'init', '--bare', '-b', 'calendario-publicado', self.remoto)
        self.instantanea = os.path.join(self.d, 'snap')
        escribir_instantanea(self.snap, self.instantanea)

    def clon(self, nombre):
        p = os.path.join(self.d, nombre)
        if git(self.d, 'ls-remote', '--exit-code', '--heads', self.remoto, 'calendario-publicado', check=False).returncode == 0:
            git(self.d, 'clone', '--quiet', '--branch', 'calendario-publicado', self.remoto, p)
        else:
            git(self.d, 'init', '--quiet', '-b', 'calendario-publicado', p)
            git(p, 'remote', 'add', 'origin', self.remoto)
        return p

    def extraer(self, clon, now):
        return run_mod.main(['--snapshot', self.instantanea, '--out', os.path.join(self.d, 'trabajo-' + os.path.basename(clon)), '--publish', clon, '--now', now])

    def subir(self, clon, mensaje='Calendario institucional'):
        git(clon, 'add', '-A')
        git(clon, 'commit', '--quiet', '-m', mensaje)
        return git(clon, 'push', 'origin', 'HEAD:refs/heads/calendario-publicado', check=False)

    def test_primera_publicacion_segunda_sin_cambios_y_cambio_real(self):
        a = self.clon('a')
        self.assertEqual(self.extraer(a, '2026-12-16T23:00:00Z'), 0)
        self.assertEqual(self.subir(a).returncode, 0)
        g1 = pub.read_pointer(a)['generation']
        # lo que se versiona: puntero, latest, LEEME y la generación; nunca el trabajo interno
        tracked = set(git(a, 'ls-files').stdout.split())
        self.assertIn('current.json', tracked)
        self.assertIn('latest.json', tracked)
        self.assertEqual({t for t in tracked if t.startswith('generations/')}, {'generations/%s/%s' % (g1, f) for f in pub.FILES})
        self.assertFalse([t for t in tracked if t.startswith('.lock') or t.startswith('.staging')])
        self.assertIn('.gitattributes', tracked)
        self.assertEqual(open(os.path.join(a, '.gitattributes'), encoding='utf-8').read(), '* -text\n')
        # los clones se hacen con autocrlf=true (el valor habitual en Windows): sin `* -text` los saltos de línea cambiarían y las huellas no coincidirían
        c = self.clon('c')
        self.assertEqual(pub.check_pointer(c, deep=True), [])
        self.assertEqual(open(os.path.join(c, 'latest.json'), 'rb').read(), open(os.path.join(a, 'latest.json'), 'rb').read())
        # el día siguiente, mismo contenido: el flujo no encuentra nada que subir
        b = self.clon('b')
        self.assertEqual(self.extraer(b, '2026-12-17T23:00:00Z'), 0)
        self.assertEqual(git(b, 'status', '--porcelain').stdout.strip(), '', 'sin cambios reales no hay commit')
        # un cambio real: se agrega una generación y nada de lo anterior se toca
        cand = con_cambio(self.base, NOW_REAL + 2 * DIA, mover_inicio)
        self.assertEqual(pub.publish_generation(b, cand, env=ENV)['action'], 'published')
        self.assertEqual(git(b, 'diff', '--name-only', 'HEAD', '--', 'generations').stdout.strip(), '', 'no se modificó ninguna generación existente')
        self.assertEqual(self.subir(b).returncode, 0)
        self.assertEqual(git(b, 'log', '--format=%s').stdout.count('Calendario institucional'), 2)
        # la historia conserva la generación anterior y el calendario anterior
        g2 = pub.read_pointer(b)['generation']
        self.assertNotEqual(g1, g2)
        self.assertEqual(git(b, 'show', 'HEAD~1:latest.json').stdout.count('"events"'), 1)
        self.assertIn(g1, git(b, 'show', 'HEAD~1:current.json').stdout)
        self.assertIn(g2, git(b, 'show', 'HEAD:current.json').stdout)
        self.assertEqual(pub.check_pointer(b, deep=True), [])

    def test_si_alguien_altera_una_generacion_publicada_el_flujo_lo_detecta(self):
        a = self.clon('a')
        self.assertEqual(self.extraer(a, '2026-12-16T23:00:00Z'), 0)
        self.assertEqual(self.subir(a).returncode, 0)
        g1 = pub.read_pointer(a)['generation']
        p = os.path.join(a, 'generations', g1, 'evidence.json')
        os.chmod(p, 0o666)
        with open(p, 'ab') as f:
            f.write(b' ')
        self.assertIn(g1, git(a, 'diff', '--name-only', 'HEAD', '--', 'generations').stdout)  # la comprobación del flujo
        self.assertTrue(pub.check_pointer(a, deep=True))  # y la verificación profunda

    def test_dos_ejecuciones_concurrentes_no_dejan_la_rama_en_un_estado_mezclado(self):
        a, b = self.clon('a'), self.clon('b')  # ambas parten de la misma rama vacía
        self.assertEqual(self.extraer(a, '2026-12-16T23:00:00Z'), 0)
        self.assertEqual(self.extraer(b, '2026-12-16T23:00:00Z'), 0)
        self.assertEqual(self.subir(a).returncode, 0)
        r = self.subir(b)
        self.assertNotEqual(r.returncode, 0, 'la segunda subida se rechaza (no es avance rápido); nunca se fuerza')
        # la rama remota quedó exactamente como la dejó la primera ejecución y es válida
        c = self.clon('c')
        self.assertEqual(pub.check_pointer(c, deep=True), [])
        self.assertEqual(pub.read_pointer(c)['generation'], pub.read_pointer(a)['generation'])

    def test_la_publicacion_remota_es_consistente_en_cada_commit(self):
        a = self.clon('a')
        self.assertEqual(self.extraer(a, '2026-12-16T23:00:00Z'), 0)
        self.assertEqual(self.subir(a).returncode, 0)
        for i, fn in enumerate((mover_inicio, quitar_uno)):
            pub.publish_generation(a, con_cambio(self.base, NOW_REAL + (i + 1) * DIA, fn), env=ENV)
            self.assertEqual(self.subir(a).returncode, 0)
        commits = git(a, 'rev-list', '--reverse', 'HEAD').stdout.split()
        self.assertEqual(len(commits), 3)
        for c in commits:  # cada commit, por separado, es una publicación completa y verificable
            v = os.path.join(self.d, 'v-' + c[:7])
            git(self.d, 'clone', '--quiet', a, v)
            git(v, 'checkout', '--quiet', c)
            self.assertEqual(pub.check_pointer(v, deep=True), [], c)


if __name__ == '__main__':
    unittest.main()
