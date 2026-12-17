"""tools/calendar/gitpub.py con repositorios de git REALES y locales (un remoto «bare» en una carpeta temporal): preparar la rama, decidir qué se
sube y subirla. Es la lógica que usa el flujo de GitHub Actions. Se hace con core.autocrlf=true (el valor habitual en Windows) para comprobar que
las huellas sobreviven a un clon. Sin red."""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest

from tests.calendar.helpers import NOW_REAL, load_real
from tests.calendar.test_publication import DIA, ENV, con_cambio, mover_inicio, rmtree
from tests.calendar.test_workflow import GIT
from tools.calendar import gitpub
from tools.calendar import publication as pub
from tools.calendar.build import build

RAMA = 'calendario-publicado'


def g(cwd, *args, check=True):
    r = subprocess.run([GIT, '-c', 'user.name=prueba', '-c', 'user.email=prueba@example.invalid', '-c', 'core.autocrlf=true', '-c', 'commit.gpgsign=false', *args],
                       cwd=cwd, capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1'))
    if check and r.returncode != 0:
        raise AssertionError('git %s: %s' % (' '.join(args), r.stderr))
    return r


@unittest.skipUnless(GIT, 'git no está disponible (ni en el PATH ni en los lugares habituales)')
class GitDeLaPublicacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = build(load_real(), now=NOW_REAL)

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='cal-gitpub-')
        self.addCleanup(rmtree, self.d)
        self.remoto = os.path.join(self.d, 'remoto.git')
        g(self.d, 'init', '--bare', '-b', 'main', self.remoto)
        # el remoto ya tiene OTRA rama (main), como el repositorio real: «la rama de publicación no existe» sin que el remoto esté vacío
        sem = os.path.join(self.d, 'semilla')
        g(self.d, 'init', '-q', '-b', 'main', sem)
        with open(os.path.join(sem, 'x.txt'), 'w') as f:
            f.write('x')
        g(sem, 'add', '-A')
        g(sem, 'commit', '-q', '-m', 'semilla')
        g(sem, 'push', '-q', self.remoto, 'main')

    def dest(self, nombre):
        return os.path.join(self.d, nombre)

    def preparar(self, nombre='a'):
        return gitpub.prepare(self.remoto, RAMA, self.dest(nombre), GIT), self.dest(nombre)

    def publicar_y_subir(self, clon, dias=0, cambio=None):
        cand = con_cambio(self.base, NOW_REAL + dias * DIA, cambio) if (dias or cambio) else self.base
        r = pub.publish_generation(clon, cand, env=ENV)
        self.assertEqual(r['action'], 'published')
        staged = gitpub.stage(clon, GIT)
        self.assertTrue(staged)
        return r, staged, gitpub.push(clon, RAMA, 'Calendario institucional: ' + r['generation'], GIT)

    def remoto_sha(self):
        return g(self.d, 'ls-remote', '--heads', self.remoto, RAMA).stdout.split()[:1]

    # ---- preparar la rama ----
    def test_si_la_rama_no_existe_se_inicia_una_nueva(self):
        estado, clon = self.preparar()
        self.assertEqual(estado, 'new')
        self.assertEqual(g(clon, 'branch', '--show-current').stdout.strip(), RAMA)
        self.assertEqual(g(clon, 'remote', 'get-url', 'origin').stdout.strip(), self.remoto)
        self.assertEqual(os.listdir(clon), ['.git'])

    def test_si_la_rama_existe_se_descarga_con_todo_su_historial(self):
        _, a = self.preparar('a')
        self.publicar_y_subir(a)
        estado, b = self.preparar('b')
        self.assertEqual(estado, 'existing')
        self.assertEqual(pub.check_pointer(b, deep=True), [])
        self.assertEqual(g(b, 'rev-parse', 'HEAD').stdout, g(a, 'rev-parse', 'HEAD').stdout)

    def test_un_remoto_que_no_responde_NO_se_toma_por_rama_inexistente(self):
        for url in (os.path.join(self.d, 'no-existe.git'), 'https://127.0.0.1:1/no/hay/nada.git'):
            with self.subTest(url=url):
                with self.assertRaises(gitpub.GitError) as cm:
                    gitpub.prepare(url, RAMA, self.dest('x'), GIT)
                self.assertIn('No se pudo consultar el remoto', str(cm.exception))
                self.assertIn('no se publica nada', str(cm.exception))
                self.assertFalse(os.path.exists(self.dest('x')), 'no se inició ninguna rama local')

    def test_una_autenticacion_rechazada_tampoco_autoriza_a_empezar_de_cero(self):
        # un «remoto» que es un archivo, no un repositorio: git falla con un código distinto de 2
        falso = os.path.join(self.d, 'falso.git')
        with open(falso, 'w') as f:
            f.write('no soy un repositorio')
        with self.assertRaises(gitpub.GitError):
            gitpub.prepare(falso, RAMA, self.dest('y'), GIT)
        self.assertFalse(os.path.exists(self.dest('y')))

    def test_no_prepara_sobre_una_carpeta_con_contenido(self):
        os.makedirs(self.dest('z'))
        with open(os.path.join(self.dest('z'), 'algo.txt'), 'w') as f:
            f.write('x')
        with self.assertRaises(gitpub.GitError):
            gitpub.prepare(self.remoto, RAMA, self.dest('z'), GIT)

    def test_el_token_va_en_el_entorno_de_git_y_solo_para_github(self):
        env = gitpub.auth_env('https://github.com/Dashnat/Planificador_Universitario.git', 'SECRETO123', base={})
        self.assertEqual(env['GIT_CONFIG_COUNT'], '1')
        self.assertEqual(env['GIT_CONFIG_KEY_0'], 'http.https://github.com/.extraheader')
        self.assertTrue(env['GIT_CONFIG_VALUE_0'].startswith('AUTHORIZATION: basic '))
        self.assertEqual(env['GIT_TERMINAL_PROMPT'], '0')
        self.assertNotIn('SECRETO123', ' '.join(env.values()), 'el token va codificado, nunca en claro')
        otro = gitpub.auth_env('https://example.com/x.git', 'SECRETO123', base={})
        self.assertNotIn('GIT_CONFIG_COUNT', otro, 'el token no se envía a otros servidores')
        self.assertNotIn('GIT_CONFIG_COUNT', gitpub.auth_env('https://github.com/x/y.git', None, base={}))

    # ---- qué se sube ----
    def test_primera_publicacion_solo_sube_los_archivos_de_la_publicacion(self):
        _, a = self.preparar()
        r, staged, sha = self.publicar_y_subir(a)
        gid = r['generation']
        self.assertEqual(sorted(staged), sorted(['.gitattributes', '.gitignore', '.nojekyll', 'LEEME.txt', 'current.json', 'latest.json'] +
                                                ['generations/%s/%s' % (gid, f) for f in pub.FILES]))
        self.assertEqual(self.remoto_sha(), [sha])
        self.assertEqual(sorted(g(self.remoto, 'ls-tree', '-r', '--name-only', RAMA).stdout.split()), sorted(staged), 'el remoto tiene exactamente lo preparado')

    def test_los_clones_con_autocrlf_conservan_las_huellas(self):
        _, a = self.preparar('a')
        self.publicar_y_subir(a)
        _, b = self.preparar('b')
        for rel in ('latest.json', 'current.json'):
            with open(os.path.join(a, rel), 'rb') as fa, open(os.path.join(b, rel), 'rb') as fb:
                self.assertEqual(fa.read(), fb.read(), rel)
        self.assertEqual(pub.check_pointer(b, deep=True), [])

    def test_sin_cambios_no_hay_nada_que_subir(self):
        _, a = self.preparar('a')
        self.publicar_y_subir(a)
        _, b = self.preparar('b')
        self.assertEqual(pub.publish_generation(b, con_cambio(self.base, NOW_REAL + DIA), env=ENV)['action'], 'unchanged')
        self.assertEqual(gitpub.stage(b, GIT), [])
        self.assertEqual(gitpub.main(['--git', GIT, 'stage', b]), 10)
        self.assertEqual(g(b, 'status', '--porcelain').stdout.strip(), '')

    def test_un_cambio_real_sube_solo_la_generacion_nueva_y_los_dos_archivos_de_vigencia(self):
        _, a = self.preparar('a')
        r1, _, _ = self.publicar_y_subir(a)
        r2, staged, _ = self.publicar_y_subir(a, 1, mover_inicio)
        self.assertEqual(sorted(staged), sorted(['current.json', 'latest.json'] + ['generations/%s/%s' % (r2['generation'], f) for f in pub.FILES]))
        self.assertFalse([s for s in staged if r1['generation'] in s], 'la generación anterior no se toca')

    def test_un_archivo_suelto_impide_subir(self):
        _, a = self.preparar()
        pub.publish_generation(a, self.base, env=ENV)
        with open(os.path.join(a, 'notas.txt'), 'w') as f:
            f.write('no soy de la publicación')
        with self.assertRaises(gitpub.GitError) as cm:
            gitpub.stage(a, GIT)
        self.assertIn('notas.txt', str(cm.exception))

    def test_los_temporales_ignorados_no_se_suben(self):
        _, a = self.preparar()
        pub.publish_generation(a, self.base, env=ENV)
        for n in ('.tmp-abc123.json',):
            with open(os.path.join(a, n), 'w') as f:
                f.write('{}')
        os.makedirs(os.path.join(a, '.staging', 'x'))
        with open(os.path.join(a, '.staging', 'x', 'calendar.json'), 'w') as f:
            f.write('{}')
        staged = gitpub.stage(a, GIT)
        self.assertFalse([s for s in staged if s.startswith(('.tmp-', '.staging'))])

    def test_una_generacion_ya_publicada_no_puede_cambiar(self):
        _, a = self.preparar()
        r, _, _ = self.publicar_y_subir(a)
        p = os.path.join(a, 'generations', r['generation'], 'evidence.json')
        os.chmod(p, 0o666)
        with open(p, 'ab') as f:
            f.write(b' ')
        with self.assertRaises(gitpub.GitError):
            gitpub.stage(a, GIT)
        self.assertEqual(g(a, 'diff', '--cached', '--name-only').stdout.strip(), '', 'no quedó nada preparado')

    def test_aunque_la_verificacion_pase_un_cambio_respecto_a_lo_ya_publicado_en_una_generacion_se_rechaza(self):
        # la rama remota ya tiene una generación ALTERADA (commit previo); el equipo de trabajo trae los bytes originales y válidos:
        # la verificación de huellas pasa, pero respecto a lo publicado la generación cambia, y las generaciones son inmutables
        _, a = self.preparar()
        r, _, _ = self.publicar_y_subir(a)
        p = os.path.join(a, 'generations', r['generation'], 'evidence.json')
        os.chmod(p, 0o666)
        with open(p, 'rb') as f:
            original = f.read()
        with open(p, 'wb') as f:
            f.write(original + b' ')
        g(a, 'commit', '-q', '-am', 'alteración previa')
        with open(p, 'wb') as f:
            f.write(original)
        self.assertEqual(pub.check_pointer(a, deep=True), [], 'el equipo de trabajo es válido')
        with self.assertRaises(gitpub.GitError) as cm:
            gitpub.stage(a, GIT)
        self.assertIn('inmutables', str(cm.exception))

    def test_borrar_una_generacion_o_un_archivo_de_la_publicacion_impide_subir(self):
        _, a = self.preparar()
        r, _, _ = self.publicar_y_subir(a)
        os.remove(os.path.join(a, 'LEEME.txt'))
        with self.assertRaises(gitpub.GitError) as cm:
            gitpub.stage(a, GIT)
        self.assertIn('LEEME.txt', str(cm.exception))
        g(a, 'reset', '-q')
        g(a, 'checkout', '--', 'LEEME.txt')
        # una generación completa borrada: la verificación profunda (puntero → anterior) o la regla de inmutabilidad lo detienen
        _, b = self.preparar('b')
        self.publicar_y_subir(b, 1, mover_inicio)
        rmtree(os.path.join(b, 'generations', r['generation']))
        with self.assertRaises(gitpub.GitError):
            gitpub.stage(b, GIT)
        self.assertEqual(g(b, 'diff', '--cached', '--name-only').stdout.strip(), '', 'no quedó nada preparado')

    def test_una_publicacion_danada_no_se_sube(self):
        _, a = self.preparar()
        self.publicar_y_subir(a)
        with open(os.path.join(a, 'latest.json'), 'w') as f:
            f.write('{}')
        with self.assertRaises(gitpub.GitError) as cm:
            gitpub.stage(a, GIT)
        self.assertIn('no supera la verificación completa', str(cm.exception))

    def test_un_puntero_manipulado_no_se_sube(self):
        _, a = self.preparar()
        r, _, _ = self.publicar_y_subir(a)
        with open(os.path.join(a, 'current.json'), 'w') as f:
            f.write('{"schema": "unphu-calendar-pointer/1", "generation": "%s"}' % r['generation'])
        with self.assertRaises(gitpub.GitError):
            gitpub.stage(a, GIT)

    # ---- subir ----
    def test_si_la_rama_remota_avanzo_el_push_se_rechaza_y_no_se_pisa_nada(self):
        _, a = self.preparar('a')
        _, b = self.preparar('b')  # ambas parten de «rama inexistente»
        self.publicar_y_subir(a)
        antes = self.remoto_sha()
        pub.publish_generation(b, self.base, env=ENV)
        gitpub.stage(b, GIT)
        with self.assertRaises(gitpub.GitError):
            gitpub.push(b, RAMA, 'segunda', GIT)
        self.assertEqual(self.remoto_sha(), antes, 'el remoto quedó exactamente como lo dejó la primera ejecución')
        _, c = self.preparar('c')
        self.assertEqual(pub.check_pointer(c, deep=True), [])

    def test_cada_commit_remoto_es_una_publicacion_completa(self):
        _, a = self.preparar()
        self.publicar_y_subir(a)
        self.publicar_y_subir(a, 1, mover_inicio)
        commits = g(a, 'rev-list', '--reverse', 'HEAD').stdout.split()
        self.assertEqual(len(commits), 2)
        for c in commits:
            v = self.dest('v-' + c[:7])
            g(self.d, 'clone', '-q', a, v)
            g(v, 'checkout', '-q', c)
            self.assertEqual(pub.check_pointer(v, deep=True), [], c)

    def test_la_linea_de_comandos_devuelve_los_codigos_documentados(self):
        def cli(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                return gitpub.main(['--git', GIT, *args]), out.getvalue(), err.getvalue()
        code, out, _ = cli('prepare', self.dest('a'), self.remoto, RAMA)
        self.assertEqual((code, out.strip()), (0, 'new'))
        code, _, err = cli('prepare', self.dest('b'), os.path.join(self.d, 'nada.git'), RAMA)
        self.assertEqual(code, 5)
        self.assertIn('ERROR', err)
        pub.publish_generation(self.dest('a'), self.base, env=ENV)
        code, out, _ = cli('stage', self.dest('a'))
        self.assertEqual(code, 0)
        self.assertIn('current.json', out)
        code, out, _ = cli('push', self.dest('a'), RAMA, '--message', 'primera')
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), g(self.dest('a'), 'rev-parse', 'HEAD').stdout.strip())
        self.assertEqual(cli('stage', self.dest('a'))[0], 10)
        self.assertEqual(cli('stage', os.path.join(self.d, 'no-es-un-repo'))[0], 5)


if __name__ == '__main__':
    unittest.main()
