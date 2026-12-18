"""La app REAL (index.html desde disco, Playwright, sin red): identidad UniTrack y las funciones de estudio que más usa un estudiante.

Se comprueba con la app abierta y manejada desde su propia página (sus funciones y su interfaz), nunca con copias de la lógica:
- identidad: nombre, lema, aviso de herramienta independiente (no oficial de la UNPHU), manifiesto, claves de almacenamiento intactas;
- horario: choques de horario (terminar justo cuando empieza otra clase no es choque);
- notas: suma de las cuatro evaluaciones, letra según la escala, índice ponderado por créditos y la nota que falta;
- asistencia: horas de falta contra el límite, estados y que un día sin clase no cuente;
- pensum: los pensums de la biblioteca se muestran con nombres claros, sin avisos internos, y su estado de revisión se conserva en los datos;
- móvil: ninguna sección desborda a 375 px y los botones pequeños son tocables;
- ninguna sección lanza errores de JavaScript.
Se omiten si no hay Playwright o un navegador."""
import json
import os
import unittest

from tests.importer.harness import INDEX, ROOT
from tests.importer.test_app_real import KEY, SEED, URI, Sesion, _lanzar, sync_playwright

RUTAS = ['inicio', 'calendario', 'horario', 'periodos', 'materias', 'notas', 'asistencia', 'pensum', 'actividades', 'estudio', 'ayuda', 'configuracion']
TAG = 'Tu vida universitaria, bajo control.'


def materia(id, nombre, sesiones, **k):
    return dict({'id': id, 'name': nombre, 'code': '', 'credits': 3, 'periodId': 'p1', 'color': '#1d5fd6', 'sessions': sesiones, 'grades': [], 'att': {}}, **k)


def sesion(dia, ini, fin):
    return {'day': dia, 'start': ini, 'end': fin, 'room': ''}


@unittest.skipUnless(sync_playwright and os.path.exists(INDEX), 'Playwright no está disponible')
class AppReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._pw = sync_playwright().start()
        cls.browser = _lanzar(cls._pw)
        if cls.browser is None:
            cls._pw.stop()
            raise unittest.SkipTest('no hay un navegador Chromium/Edge/Chrome para las pruebas de la app')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()

    def abrir(self, seed=SEED, **kw):
        s = Sesion(self.browser, seed=seed, inst_url='', espera_ms=200, **kw)
        self.addCleanup(s.cerrar)
        return s

    def ir(self, s, ruta):
        s.page.evaluate('h => location.hash = h', '#' + ruta)
        s.page.wait_for_selector('#v-%s' % ruta, state='attached')
        s.page.wait_for_timeout(250)

    # ---- identidad ----
    def test_identidad_unitrack_y_lema(self):
        s = self.abrir(dict(SEED, settings=dict(SEED['settings'], career='', university='UNPHU')))
        p = s.page
        self.assertIn('UniTrack', p.title())
        self.assertEqual(p.inner_text('#nav .brand b'), 'UniTrack')
        self.assertEqual(p.inner_text('#navSub'), TAG, 'sin carrera, el lema')
        s2 = self.abrir(dict(SEED, settings=dict(SEED['settings'], career='Medicina', university='UNPHU')))
        self.assertEqual(s2.page.inner_text('#navSub'), 'Medicina · UNPHU', 'con datos del estudiante se conserva lo personalizado')

    def test_el_lema_aparece_en_la_bienvenida(self):
        s = self.abrir(dict(SEED, settings={}, periods=[], currentPeriodId='', activities=[], acad=[]))
        s.page.goto(URI + '?bienvenida=1#welcome', wait_until='load')
        s.page.wait_for_selector('#wzT')
        self.assertIn(TAG, s.page.inner_text('#wzT ~ .wzl'))
        self.assertEqual(s.page.inner_text('#wzT'), 'Bienvenido a UniTrack')

    def test_aviso_de_herramienta_independiente_una_sola_vez_en_recursos_y_configuracion(self):
        s = self.abrir()
        for _ in range(2):  # al volver a entrar no se duplica
            for ruta in ('ayuda', 'configuracion'):
                self.ir(s, ruta)
                self.assertEqual(s.page.locator('#v-%s .indep' % ruta).count(), 1, ruta)
                t = s.page.inner_text('#v-%s .indep' % ruta)
                self.assertIn('No es una aplicación oficial de la UNPHU', t)
                self.assertIn('independiente', t)

    def test_manifiesto_con_el_nombre_y_sin_cambiar_lo_demas(self):
        with open(os.path.join(ROOT, 'manifest.webmanifest'), encoding='utf-8') as f:
            m = json.load(f)
        self.assertEqual(m['short_name'], 'UniTrack')
        self.assertIn('UniTrack', m['name'])
        self.assertEqual((m['start_url'], m['scope'], m['display']), ('./', './', 'standalone'))
        self.assertEqual(len(m['icons']), 3)

    def test_las_claves_de_almacenamiento_y_el_contrato_no_cambiaron(self):
        s = self.abrir()
        self.assertTrue(s.ls(KEY), 'la clave personal sigue siendo planificador-universitario:v2')
        with open(os.path.join(ROOT, 'index.html'), encoding='utf-8') as f:
            html = f.read()
        for clave in ('planificador-universitario:inst-v1', 'planificador-universitario:v2', 'unphu-calendar/1'):
            self.assertIn(clave, html, clave)

    # ---- horario ----
    def conflictos(self, s, materias):
        return s.page.evaluate('ms => conflicts(ms).map(c => [c.a.s.id, c.b.s.id, c.day, c.from, c.to, c.same])', materias)

    def test_horario_detecta_choques_y_no_confunde_clases_contiguas(self):
        s = self.abrir()
        a = materia('a', 'Calculo', [sesion(0, 480, 600)])
        b = materia('b', 'Fisica', [sesion(0, 540, 660)])      # se traslapa con a
        c = materia('c', 'Quimica', [sesion(0, 600, 720)])     # empieza justo cuando termina a
        d = materia('d', 'Otra', [sesion(1, 480, 600)])        # otro día
        self.assertEqual(self.conflictos(s, [a, b]), [['a', 'b', 0, 540, 600, False]])
        self.assertEqual(self.conflictos(s, [a, c]), [], 'terminar justo cuando empieza otra clase no es choque')
        self.assertEqual(self.conflictos(s, [a, d]), [])
        self.assertEqual(len(self.conflictos(s, [a, b, c, d])), 2, 'b y c también chocan (600-660)')

    # ---- notas ----
    def texto(self, s, ruta):
        self.ir(s, ruta)
        return ' '.join(s.page.inner_text('#v-' + ruta).split())

    def test_notas_suma_letra_indice_ponderado_y_nota_que_falta(self):
        seed = dict(SEED, subjects=[
            materia('a', 'Calculo', [sesion(0, 480, 600)], grades=[20, 25, 20, 25], credits=4),       # 90 -> A (4 puntos)
            materia('b', 'Fisica', [sesion(1, 480, 600)], grades=[10, 10, 10, 10], credits=2),        # 40 -> F (0 puntos)
            materia('c', 'Quimica', [sesion(2, 480, 600)], grades=[20, 25, None, None], credits=3),   # faltan 2 evaluaciones
            materia('d', 'Retirada', [sesion(3, 480, 600)], grades=[], credits=3, lit='R')])          # R: no entra en el índice
        s = self.abrir(seed)
        t = self.texto(s, 'notas')
        self.assertRegex(t, r'Calculo .*?90 /100 A Aprobada')
        self.assertRegex(t, r'Fisica .*?40 /100 F Reprobada')
        self.assertIn('45 pts', t, 'Quimica suma 20 + 25 mientras faltan las otras dos')
        self.assertIn('24.5 pts más', t, 'para una C (70, con 0,5 de margen) faltan 69,5 - 45')
        self.assertIn('Índice actual 2.67 16 puntos ÷ 6 créditos', t, '(4 x 4 + 2 x 0) / 6 créditos; la R y la materia sin terminar no entran')
        self.assertEqual(s.errores, [])

    def test_notas_los_valores_fuera_de_rango_se_acotan(self):
        seed = dict(SEED, subjects=[materia('a', 'Extremo', [sesion(0, 480, 600)], grades=[150, -5, 'abc', ''], credits=3)])
        s = self.abrir(seed)
        t = self.texto(s, 'notas')
        self.assertIn('100 pts', t, '150 se acota a 100 y los valores inválidos no suman')
        self.assertNotIn('NaN', t)
        self.assertEqual(s.errores, [])

    # ---- asistencia ----
    def test_asistencia_horas_de_falta_contra_el_limite_y_estados(self):
        lunes = ['2027-01-11', '2027-01-18', '2027-01-25', '2027-02-01', '2027-02-08', '2027-02-15']

        def con_faltas(id, n, extra=None):
            att = {d: 'a' for d in lunes[:n]}
            att.update(extra or {})
            return materia(id, 'Materia ' + id, [sesion(0, 480, 540)], credits=1, attLim=4, att=att)  # clases de 1 h, límite de 4 h
        seed = dict(SEED, subjects=[con_faltas('a', 0), con_faltas('b', 2), con_faltas('c', 3), con_faltas('d', 4), con_faltas('e', 5),
                                    con_faltas('f', 0, {lunes[0]: 'p', lunes[1]: 't', lunes[2]: 'j'})])
        s = self.abrir(seed)
        t = self.texto(s, 'asistencia')
        for nombre, esperado in (('a', 'Puedes faltar 4 h más 0 h de falta'),
                                 ('b', 'Puedes faltar 2 h más 2 h de falta (2 clases) de 4 h permitidas'),
                                 ('c', 'Cuidado: te quedan 1 h de falta 3 h de falta (3 clases)'),
                                 ('d', 'Estás en el límite: otra falta lo supera 4 h de falta (4 clases)'),
                                 ('e', 'Superaste el límite por 1 h: reprobarías por inasistencia (FI) 5 h de falta (5 clases)'),
                                 ('f', 'Puedes faltar 4 h más 0 h de falta (0 clases) de 4 h permitidas · 1 presente · 1 tardanza · 1 justificada')):
            self.assertIn('Materia %s %s' % (nombre, esperado), t, nombre)
        self.assertEqual(s.errores, [])

    def test_asistencia_el_limite_automatico_son_tres_horas_por_credito(self):
        s = self.abrir(dict(SEED, subjects=[materia('a', 'Calculo', [sesion(0, 480, 600)], credits=3)]))
        self.assertIn('0 h de falta (0 clases) de 9 h permitidas', self.texto(s, 'asistencia'))

    # ---- inicio ----
    def test_inicio_avisa_de_los_choques_de_horario(self):
        seed = dict(SEED, subjects=[materia('a', 'Calculo', [sesion(0, 480, 600)]), materia('b', 'Fisica', [sesion(0, 540, 660)])])
        s = self.abrir(seed)
        self.assertIn('1 conflicto de horario', self.texto(s, 'inicio'))

    # ---- pensum ----
    def test_pensum_de_la_biblioteca_no_muestra_avisos_internos_pero_conserva_su_estado_de_revision(self):
        """El estudiante ve nombres claros («Pensum 2024-1»), sin «pendiente de revisión» ni avisos de PDF; el estado interno de cada pensum sigue en los datos."""
        s = self.abrir()
        prohibidos = ('pendiente de revisión', 'pendientes de revisión', 'Extraído', 'extraído', 'no está verificado', 'Compáralo', 'Confirma siempre', 'documentos oficiales verificados')
        for ruta in ('pensum', 'cuenta', 'ayuda'):
            self.ir(s, ruta)
            t = s.page.inner_text('#v-' + ruta)
            for frag in prohibidos:
                self.assertNotIn(frag, t, '%s: %s' % (ruta, frag))
            self.assertNotRegex(t, r'(?i)documento oficial|verificado por')
        # el estado de revisión NO se borró: sigue en la biblioteca (informe interno)
        info = s.page.evaluate('() => ({pend: window.__libReport.pending, total: window.__libReport.pensums})')
        self.assertGreater(info['pend'], 0)
        self.assertEqual(info['pend'], info['total'], 'ningún pensum se declara verificado sin comprobarlo')

    # ---- móvil y errores ----
    def recorrer(self, s):
        malas = {}
        for ruta in RUTAS:
            self.ir(s, ruta)
            d = s.page.evaluate('document.documentElement.scrollWidth - innerWidth')
            if d > 0:
                malas[ruta] = d
        return malas

    def test_ninguna_seccion_desborda_en_movil_ni_lanza_errores(self):
        seed = dict(SEED, subjects=[materia('a', 'Calculo', [sesion(0, 480, 600), sesion(2, 480, 600)], grades=[20, 25, None, None]),
                                    materia('b', 'Fisica', [sesion(0, 540, 660)])])
        s = self.abrir(seed, viewport={'width': 375, 'height': 800})
        self.assertEqual(self.recorrer(s), {})
        self.assertEqual(s.errores, [])

    def test_ninguna_seccion_desborda_en_escritorio_ni_lanza_errores(self):
        s = self.abrir()
        self.assertEqual(self.recorrer(s), {})
        self.assertEqual(s.errores, [])

    def test_en_pantalla_tactil_los_botones_pequenos_son_tocables(self):
        s = self.abrir(viewport={'width': 375, 'height': 800})
        self.ir(s, 'periodos')
        alturas = s.page.evaluate("[...document.querySelectorAll('#v-periodos .btn.sm')].filter(b => b.getBoundingClientRect().width).map(b => b.getBoundingClientRect().height)")
        self.assertTrue(alturas)
        self.assertGreaterEqual(min(alturas), 39.5)


if __name__ == '__main__':
    unittest.main()
