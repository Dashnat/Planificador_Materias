"""parseCal (lector de fechas del importador de calendario personal) — la función REAL de index.html ejecutada con Node.

Ninguna prueba reimplementa el lector: el arnés (parsecal_harness.js) extrae de index.html, tal cual, el bloque
«lectura de texto del calendario» y las cuatro utilidades de fechas que usa. Año de referencia de los 13 casos: 2026.

Un texto como «Del 29 de marzo al 4 de abril de 2027» necesita un título para ser un evento; el importador toma el título
del resto de la línea (o de la línea anterior), así que los casos llevan el prefijo «Receso: »."""
import re
import unittest

from tests.importer.harness import INDEX, run_parsecal

CTX = 2026

# (n, texto, inicio, fin) — fin '' = sin fecha final; inicio None = rango rechazado
TRECE = [
    (1, 'Del 29 de marzo al 4 de abril de 2027', '2027-03-29', '2027-04-04'),
    (2, 'Del 29 de diciembre al 4 de enero', '2026-12-29', '2027-01-04'),
    (3, 'Del 29 de diciembre de 2026 al 4 de enero de 2027', '2026-12-29', '2027-01-04'),
    (4, 'Del 29 de diciembre de 2026 al 4 de enero', '2026-12-29', '2027-01-04'),
    (5, 'Del 29 de diciembre al 4 de enero de 2027', '2026-12-29', '2027-01-04'),
    (6, 'Del 28 de febrero al 3 de marzo', '2026-02-28', '2026-03-03'),
    (7, 'Del 2 al 4 de marzo', '2026-03-02', '2026-03-04'),
    (8, 'Del 28 de febrero al 1 de marzo de 2028', '2028-02-28', '2028-03-01'),
    (9, 'Del 28 de febrero al 1 de marzo de 2027', '2027-02-28', '2027-03-01'),
    (10, 'Del 29 de febrero al 1 de marzo de 2028', '2028-02-29', '2028-03-01'),
    (11, 'Del 29 de febrero al 1 de marzo de 2027', None, None),
    (12, 'Del 31 de abril al 2 de mayo de 2027', None, None),
    (13, 'Del 5 de marzo al 2 de marzo de 2026', None, None),
]


def parse(texto, anio=CTX):
    return run_parsecal([{'text': texto, 'year': anio}])[0]


def rango(texto, anio=CTX):
    """-> (inicio, fin) del único evento, o None si no hay exactamente uno."""
    r = parse(texto, anio)
    return (r['items'][0]['date'], r['items'][0]['endDate']) if len(r['items']) == 1 else None


class TrecesCasosObligatorios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_parsecal([{'text': 'Receso: ' + t, 'year': CTX} for _, t, _, _ in TRECE])

    def test_los_13_casos(self):
        for (n, texto, ini, fin), r in zip(TRECE, self.res):
            with self.subTest(caso=n, texto=texto):
                if ini is None:
                    self.assertEqual(r['items'], [], 'un rango imposible no puede crear ningún evento')
                    self.assertEqual(len(r['rejected']), 1, 'debe quedar identificado como rechazado')
                    self.assertTrue(r['rejected'][0]['reason'])
                else:
                    self.assertEqual(len(r['items']), 1)
                    self.assertEqual((r['items'][0]['date'], r['items'][0]['endDate']), (ini, fin))
                    self.assertEqual(r['rejected'], [])

    def test_rangos_rechazados_no_se_degradan_a_fecha_unica(self):
        """Ni el inicio solo ni el final solo: ninguna fecha de la línea acaba como evento."""
        for n, texto, ini, _ in TRECE:
            if ini is not None:
                continue
            with self.subTest(caso=n):
                r = self.res[n - 1]
                self.assertEqual([i['date'] for i in r['items']], [])

    def test_motivo_de_cada_rechazo(self):
        motivos = {n: self.res[n - 1]['rejected'][0]['reason'] for n, _, ini, _ in TRECE if ini is None}
        self.assertEqual(motivos[11], 'la fecha inicial no existe')
        self.assertEqual(motivos[12], 'la fecha inicial no existe')
        self.assertEqual(motivos[13], 'el final es anterior al inicio')
        for n in (11, 12, 13):
            self.assertIn('Receso', self.res[n - 1]['rejected'][0]['line'])


class ReglasDeAnio(unittest.TestCase):
    def test_a_ambos_con_anio_se_respetan(self):
        self.assertEqual(rango('Beca: del 1 de marzo de 2026 al 4 de abril de 2028'), ('2026-03-01', '2028-04-04'))
        self.assertEqual(rango('Beca: del 1 de marzo de 2027 al 4 de abril de 2027', 2020), ('2027-03-01', '2027-04-04'))

    def test_a_final_antes_del_inicio_se_rechaza(self):
        for t in ('Beca: del 4 de abril de 2027 al 1 de marzo de 2026', 'Beca: del 1 de marzo de 2027 al 1 de marzo de 2026'):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertEqual(r['rejected'][0]['reason'], 'el final es anterior al inicio')

    def test_a_fecha_inexistente_con_ambos_anios(self):
        r = parse('Beca: del 1 de marzo de 2027 al 31 de abril de 2027')
        self.assertEqual(r['items'], [])
        self.assertEqual(r['rejected'][0]['reason'], 'la fecha final no existe')

    def test_b_solo_inicio_con_anio(self):
        self.assertEqual(rango('Receso: del 29 de marzo de 2027 al 4 de abril'), ('2027-03-29', '2027-04-04'))
        self.assertEqual(rango('Receso: del 29 de diciembre de 2026 al 4 de enero'), ('2026-12-29', '2027-01-04'))
        self.assertEqual(rango('Receso: del 29 de diciembre de 2030 al 4 de enero', 2026), ('2030-12-29', '2031-01-04'))

    def test_c_solo_final_con_anio(self):
        self.assertEqual(rango('Receso: del 29 de diciembre al 4 de enero de 2027'), ('2026-12-29', '2027-01-04'))
        self.assertEqual(rango('Receso: del 20 de enero al 5 de febrero de 2027'), ('2027-01-20', '2027-02-05'))
        self.assertEqual(rango('Receso: del 1 de marzo al 4 de abril de 2031', 2026), ('2031-03-01', '2031-04-04'))

    def test_d_sin_anio_se_usa_el_de_referencia(self):
        self.assertEqual(rango('Receso: del 20 de enero al 5 de febrero', 2029), ('2029-01-20', '2029-02-05'))
        self.assertEqual(rango('Receso: del 29 de diciembre al 4 de enero', 2029), ('2029-12-29', '2030-01-04'))
        self.assertEqual(rango('Receso: del 15 de noviembre al 10 de febrero', 2026), ('2026-11-15', '2027-02-10'))

    def test_e_mismo_mes(self):
        self.assertEqual(rango('Examen: del 2 al 4 de marzo'), ('2026-03-02', '2026-03-04'))
        self.assertEqual(rango('Examen: del 2 al 4 de marzo de 2027'), ('2027-03-02', '2027-03-04'))
        self.assertEqual(rango('Examen: del 2 y 3 de marzo'), ('2026-03-02', '2026-03-03'))
        self.assertEqual(rango('Examen: 2-4 de marzo de 2028'), ('2028-03-02', '2028-03-04'))

    def test_e_mismo_mes_con_final_antes_del_inicio_se_rechaza(self):
        r = parse('Examen: del 9 al 4 de marzo')
        self.assertEqual(r['items'], [])
        self.assertEqual(r['rejected'][0]['reason'], 'el final es anterior al inicio')

    def test_e_mismo_mes_con_dia_imposible_se_rechaza(self):
        for t, motivo in (('Examen: del 29 al 31 de febrero de 2028', 'la fecha final no existe'),
                          ('Examen: del 30 al 31 de abril de 2027', 'la fecha final no existe'),
                          ('Examen: del 29 al 30 de febrero de 2027', 'la fecha inicial no existe')):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertEqual(r['rejected'][0]['reason'], motivo)

    def test_bisiestos_segun_el_anio_que_corresponde(self):
        self.assertEqual(rango('Beca: del 29 de febrero al 1 de marzo', 2028), ('2028-02-29', '2028-03-01'))
        r = parse('Beca: del 29 de febrero al 1 de marzo', 2026)
        self.assertEqual((r['items'], len(r['rejected'])), ([], 1))
        # un rango que cruza el año: el 29 de febrero final cae en el año siguiente
        self.assertEqual(rango('Beca: del 15 de diciembre de 2027 al 29 de febrero'), ('2027-12-15', '2028-02-29'))
        self.assertEqual(rango('Beca: del 15 de diciembre al 29 de febrero de 2028'), ('2027-12-15', '2028-02-29'))
        r = parse('Beca: del 15 de diciembre al 29 de febrero de 2027')
        self.assertEqual((r['items'], len(r['rejected'])), ([], 1))

    def test_formato_numerico_con_dos_fechas(self):
        self.assertEqual(rango('Receso: 28/02/2027 al 03/03/2027'), ('2027-02-28', '2027-03-03'))
        self.assertEqual(rango('Receso: 29/12/2026 - 04/01/2027'), ('2026-12-29', '2027-01-04'))
        for t, motivo in (('Receso: 28/02/2027 al 31/04/2027', 'la fecha final no existe'),
                          ('Receso: 29/02/2027 al 03/03/2027', 'la fecha inicial no existe'),
                          ('Receso: 05/03/2026 al 02/03/2026', 'el final es anterior al inicio')):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertEqual(r['rejected'][0]['reason'], motivo)

    def test_f_nunca_se_inventan_fechas(self):
        """Ninguna entrada imposible produce un evento con fecha: ni el inicio, ni el final, ni una fecha corregida."""
        malas = ['Receso: del 29 de febrero al 1 de marzo de 2027', 'Receso: del 31 de abril al 2 de mayo de 2027',
                 'Receso: del 5 de marzo al 2 de marzo de 2026', 'Receso: del 30 de febrero al 3 de marzo de 2028',
                 'Receso: del 1 de marzo al 31 de noviembre de 2027', 'Receso: del 31 de junio al 2 de julio']
        for t in malas:
            with self.subTest(t=t):
                self.assertEqual(parse(t)['items'], [])


class Compatibilidad(unittest.TestCase):
    def test_fecha_unica(self):
        casos = [('Inicio de clases: 12 de enero de 2027', '2027-01-12'), ('Pago de cuota: 5 de febrero', '2026-02-05'),
                 ('Examen final: 28/04/2027', '2027-04-28'), ('Pago: 3/1/27', '2027-01-03'),
                 ('Feriado: 29 de febrero de 2028', '2028-02-29')]
        for t, d in casos:
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(len(r['items']), 1)
                self.assertEqual((r['items'][0]['date'], r['items'][0]['endDate']), (d, ''))
                self.assertEqual(r['rejected'], [])

    def test_fecha_unica_imposible_no_crea_evento_y_se_informa(self):
        for t in ('Feriado: 29 de febrero de 2027', 'Pago: 31 de abril', 'Examen: 31/04/2027'):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertEqual(r['rejected'][0]['reason'], 'la fecha no existe')

    def test_rangos_validos_dan_date_y_endDate_y_la_misma_forma_de_siempre(self):
        r = parse('Primer acumulado: del 22 al 26 de febrero')
        self.assertEqual(r['items'], [{'title': 'Primer acumulado', 'type': r['items'][0]['type'], 'date': '2026-02-22', 'endDate': '2026-02-26', 'note': ''}])
        self.assertEqual(set(r['items'][0]), {'title', 'type', 'date', 'endDate', 'note'})
        self.assertEqual(r['items'][0]['type'], 'acumulado')
        r = parse('Receso de Semana Santa: del 29 de marzo al 4 de abril de 2027')
        self.assertEqual((r['items'][0]['title'], r['items'][0]['date'], r['items'][0]['endDate']), ('Receso de Semana Santa', '2027-03-29', '2027-04-04'))

    def test_inicio_igual_al_final_es_fecha_unica(self):
        self.assertEqual(rango('Examen: del 4 al 4 de marzo'), ('2026-03-04', ''))
        self.assertEqual(rango('Examen: del 4 de marzo de 2027 al 4 de marzo de 2027'), ('2027-03-04', ''))

    def test_un_titulo_en_la_linea_anterior_sigue_funcionando(self):
        r = parse('Receso de fin de año\nDel 29 de diciembre al 4 de enero')
        self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']], [('Receso de fin de año', '2026-12-29', '2027-01-04')])

    def test_el_anio_de_un_encabezado_sigue_orientando_las_lineas_siguientes(self):
        r = parse('Calendario 2027\nInicio de clases: 12 de enero\nReceso: del 29 de diciembre al 4 de enero')
        self.assertEqual([(i['date'], i['endDate']) for i in r['items']], [('2027-01-12', ''), ('2027-12-29', '2028-01-04')])

    def test_una_linea_rechazada_no_cambia_el_anio_de_referencia_ni_el_titulo_previo(self):
        r = parse('Receso falso: del 29 de febrero al 1 de marzo de 2027\nPago de cuota: 5 de febrero')
        self.assertEqual([(i['title'], i['date']) for i in r['items']], [('Pago de cuota', '2026-02-05')])
        self.assertEqual(len(r['rejected']), 1)

    def test_lineas_validas_e_imposibles_mezcladas(self):
        # Orden original. «Receso uno» (válido, con año 2027) fija el año de las líneas siguientes sin año: Pago y Receso tres quedan en 2027.
        # Las dos líneas rechazadas (rango imposible y rango al revés, ambas con año escrito) NO cambian ese año: «Al revés» dice 2026
        # y, si lo cambiara, «Receso tres» saldría en 2026.
        texto = '\n'.join(['Receso uno: del 29 de marzo al 4 de abril de 2027', 'Receso falso: del 29 de febrero al 1 de marzo de 2027',
                           'Pago de cuota: 5 de febrero', 'Receso tres: del 2 al 4 de marzo', 'Al revés: del 5 de marzo al 2 de marzo de 2026'])
        r = parse(texto)
        self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']],
                         [('Receso uno', '2027-03-29', '2027-04-04'), ('Pago de cuota', '2027-02-05', ''), ('Receso tres', '2027-03-02', '2027-03-04')])
        self.assertEqual([x['reason'] for x in r['rejected']], ['la fecha inicial no existe', 'el final es anterior al inicio'])
        # y un evento ANTERIOR al rango con año escrito conserva el año de referencia
        r = parse('Inscripción previa: 5 de enero\n' + texto)
        self.assertEqual([(i['title'], i['date']) for i in r['items']][:2], [('Inscripción previa', '2026-01-05'), ('Receso uno', '2027-03-29')])

    def test_sin_fechas_devuelve_lista_vacia_y_sin_rechazos(self):
        r = parse('Hola mundo\n\nSin fechas aquí')
        self.assertEqual((r['items'], r['rejected']), ([], []))

    def test_duplicados_se_siguen_descartando(self):
        r = parse('Receso: del 2 al 4 de marzo\nReceso: del 2 al 4 de marzo')
        self.assertEqual(len(r['items']), 1)

    def test_el_resultado_sigue_siendo_un_arreglo(self):
        """Los llamadores usan items.length / map / filter; rejected es una propiedad extra, no otra forma de retorno."""
        r = parse('Receso: del 2 al 4 de marzo')
        self.assertIsInstance(r['items'], list)
        self.assertIsInstance(r['rejected'], list)


def lista(texto, anio=CTX):
    """-> [(título, inicio, fin)] de todos los eventos del texto."""
    return [(i['title'], i['date'], i['endDate']) for i in parse(texto, anio)['items']]


class EncabezadosConAnio(unittest.TestCase):
    """Un año que aparece en la línea fuera de la fecha («Calendario 2027 - 15 de marzo») no se lee como día."""

    def test_encabezado_con_anio_y_fecha(self):
        self.assertEqual(lista('Calendario 2027 - 15 de marzo'), [('Calendario 2027', '2027-03-15', '')])
        self.assertEqual(lista('Calendario 2027 - 31 de marzo'), [('Calendario 2027', '2027-03-31', '')])
        self.assertEqual(parse('Calendario 2027 - 15 de marzo')['rejected'], [])

    def test_los_digitos_del_anio_no_forman_parte_de_la_fecha(self):
        for t in ('Calendario 2027 - 15 de marzo', 'Calendario 2027 - 31 de marzo', 'Grupo 1234 - 10 de marzo', 'Periodo 2027-1 - 15 de marzo'):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(len(r['items']), 1)
                self.assertEqual(r['items'][0]['endDate'], '', 'no se inventa un rango con los dígitos del año')
                self.assertEqual(r['rejected'], [])
        self.assertEqual(lista('Grupo 1234 - 10 de marzo'), [('Grupo 1234', '2026-03-10', '')])
        self.assertEqual(lista('Periodo 2027-1 - 15 de marzo'), [('Periodo 2027-1', '2027-03-15', '')])

    def test_el_anio_del_encabezado_rige_las_fechas_de_la_misma_linea(self):
        self.assertEqual(lista('Inicio de clases 2027: 12 de enero'), [('Inicio de clases 2027', '2027-01-12', '')])
        self.assertEqual(lista('Cuatrimestre 2027-1: 12 de enero'), [('Cuatrimestre 2027-1', '2027-01-12', '')])
        self.assertEqual(lista('Calendario 2029 - 15 de marzo', 2026), [('Calendario 2029', '2029-03-15', '')])

    def test_encabezado_con_anio_y_varias_fechas_posteriores(self):
        t = '\n'.join(['Calendario 2027 - 15 de marzo', 'Fin de clases: 20 de julio', 'Examen final: del 22 al 26 de julio', 'Receso: del 20 de diciembre al 4 de enero'])
        self.assertEqual(lista(t), [('Calendario 2027', '2027-03-15', ''), ('Fin de clases', '2027-07-20', ''),
                                    ('Examen final', '2027-07-22', '2027-07-26'), ('Receso', '2027-12-20', '2028-01-04')])

    def test_encabezado_en_su_propia_linea_orienta_a_las_siguientes(self):
        t = '\n'.join(['Calendario 2027', 'Inicio de clases: 15 de marzo', 'Fin de clases: 20 de julio'])
        self.assertEqual(lista(t), [('Inicio de clases', '2027-03-15', ''), ('Fin de clases', '2027-07-20', '')])

    def test_encabezado_sin_anio_usa_el_de_referencia(self):
        self.assertEqual(lista('Calendario - 15 de marzo'), [('Calendario', '2026-03-15', '')])
        self.assertEqual(lista('Calendario general - 15 de marzo', 2030), [('Calendario general', '2030-03-15', '')])
        self.assertEqual(lista('Calendario\nInicio de clases: 15 de marzo'), [('Inicio de clases', '2026-03-15', '')])

    def test_cambio_de_anio_entre_encabezados(self):
        t = '\n'.join(['Calendario 2027 - 15 de marzo', 'Fin de clases: 20 de julio', 'Calendario 2028 - 10 de enero', 'Fin de clases: 20 de mayo',
                       'Calendario 2026 - 5 de febrero', 'Pago de cuota: 7 de abril'])
        self.assertEqual(lista(t), [('Calendario 2027', '2027-03-15', ''), ('Fin de clases', '2027-07-20', ''), ('Calendario 2028', '2028-01-10', ''),
                                    ('Fin de clases', '2028-05-20', ''), ('Calendario 2026', '2026-02-05', ''), ('Pago de cuota', '2026-04-07', '')])

    def test_un_anio_explicito_en_la_fecha_prevalece_sobre_el_del_encabezado(self):
        self.assertEqual(lista('Calendario 2027 - 15 de marzo de 2028'), [('Calendario 2027', '2028-03-15', '')])
        self.assertEqual(lista('Calendario 2027 - del 29 de diciembre al 4 de enero de 2028'), [('Calendario 2027', '2027-12-29', '2028-01-04')])
        self.assertEqual(lista('Calendario 2027 - del 29 de diciembre de 2026 al 4 de enero de 2027'), [('Calendario 2027', '2026-12-29', '2027-01-04')])

    def test_rangos_tras_un_encabezado_con_anio_siguen_las_reglas_de_anio(self):
        self.assertEqual(lista('Calendario 2027 - del 29 de diciembre al 4 de enero'), [('Calendario 2027', '2027-12-29', '2028-01-04')])
        self.assertEqual(lista('Calendario 2027 - del 2 al 4 de marzo'), [('Calendario 2027', '2027-03-02', '2027-03-04')])
        self.assertEqual(lista('Calendario 2027 - del 28 de febrero al 3 de marzo'), [('Calendario 2027', '2027-02-28', '2027-03-03')])

    def test_titulos_con_numeros_que_no_son_fechas(self):
        casos = [('Primer acumulado 2: 15 de marzo', 'Primer acumulado 2', '2026-03-15'), ('Semana 3 de clases: 10 de marzo', 'Semana 3 de clases', '2026-03-10'),
                 ('Grupo 1234 - 10 de marzo', 'Grupo 1234', '2026-03-10'), ('Resolución 2045: 15 de marzo', 'Resolución 2045', '2026-03-15'),
                 ('Sección 12: 3 de abril', 'Sección 12', '2026-04-03')]
        for t, titulo, fecha in casos:
            with self.subTest(t=t):
                self.assertEqual(lista(t), [(titulo, fecha, '')])
                self.assertEqual(parse(t)['rejected'], [])

    def test_un_numero_que_parece_anio_pero_no_lo_es_no_orienta_a_nadie(self):
        """2045 queda a 19 años del año de referencia: es un código, no un año de calendario (ni en la línea ni hacia las siguientes)."""
        self.assertEqual(lista('Resolución 2045: 15 de marzo\nPago de cuota: 5 de febrero'),
                         [('Resolución 2045', '2026-03-15', ''), ('Pago de cuota', '2026-02-05', '')])

    def test_un_anio_despues_de_la_fecha_se_comporta_como_antes(self):
        """Solo orienta a las líneas siguientes (comportamiento de siempre); no cambia la fecha de su propia línea."""
        self.assertEqual(lista('Pago de cuota 5 de febrero (2027)\nExamen final: 10 de marzo'),
                         [('Pago de cuota (2027)', '2026-02-05', ''), ('Examen final', '2027-03-10', '')])

    def test_fechas_imposibles_tras_un_encabezado_con_anio_se_siguen_rechazando(self):
        for t, motivo in (('Calendario 2027 - 29 de febrero', 'la fecha no existe'), ('Calendario 2027 - 31 de abril', 'la fecha no existe'),
                          ('Calendario 2027 - del 29 de febrero al 1 de marzo', 'la fecha inicial no existe'),
                          ('Calendario 2027 - del 5 de marzo al 2 de marzo', 'el final es anterior al inicio')):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertEqual(r['rejected'][0]['reason'], motivo)
        self.assertEqual(lista('Calendario 2028 - 29 de febrero'), [('Calendario 2028', '2028-02-29', '')])

    def test_los_13_casos_dan_lo_mismo_con_un_encabezado_del_anio_de_referencia(self):
        res = run_parsecal([{'text': 'Calendario 2026 - ' + t, 'year': CTX} for _, t, _, _ in TRECE])
        for (n, texto, ini, fin), r in zip(TRECE, res):
            with self.subTest(caso=n):
                if ini is None:
                    self.assertEqual(r['items'], [])
                    self.assertEqual(len(r['rejected']), 1)
                else:
                    self.assertEqual([(i['date'], i['endDate']) for i in r['items']], [(ini, fin)])


class AniosPorEstructura(unittest.TestCase):
    """Sin distancia máxima: un año se reconoce por la palabra que lo precede, no por lo cerca que esté del año de referencia."""

    def test_anios_lejanos_tras_una_palabra_de_encabezado(self):
        for y in (2037, 2040, 2010, 2000):
            with self.subTest(y=y):
                self.assertEqual(lista('Calendario %d - 15 de marzo' % y), [('Calendario %d' % y, '%d-03-15' % y, '')])
                self.assertEqual(parse('Calendario %d - 15 de marzo' % y)['rejected'], [])
        self.assertEqual(lista('Cuatrimestre 2045-1: 12 de enero'), [('Cuatrimestre 2045-1', '2045-01-12', '')])
        self.assertEqual(lista('Calendario 2040\nInicio de clases: 12 de enero'), [('Inicio de clases', '2040-01-12', '')])

    def test_el_anio_explicito_de_la_fecha_prevalece(self):
        self.assertEqual(lista('Calendario 2027 - 15 de marzo de 2035'), [('Calendario 2027', '2035-03-15', '')])
        self.assertEqual(lista('Pago 2045: 15 de marzo de 2027'), [('Pago 2045', '2027-03-15', '')])

    def test_un_numero_descriptivo_no_se_toma_como_anio(self):
        for t, titulo in (('Resolución 2045: 15 de marzo', 'Resolución 2045'), ('Resolución N.º 2045: 15 de marzo', 'Resolución N.º 2045'),
                          ('Ley 2030 - 15 de marzo', 'Ley 2030'), ('Grupo 2025: 15 de marzo', 'Grupo 2025'), ('Resolución 2027: 15 de marzo', 'Resolución 2027')):
            with self.subTest(t=t):
                self.assertEqual(lista(t), [(titulo, '2026-03-15', '')])
                self.assertEqual(parse(t)['rejected'], [])
        # y tampoco orienta a las líneas siguientes
        self.assertEqual(lista('Resolución 2045: 15 de marzo\nPago de cuota: 5 de febrero')[1], ('Pago de cuota', '2026-02-05', ''))

    def test_un_anio_lejano_tras_una_palabra_desconocida_se_informa_en_vez_de_adivinar(self):
        r = parse('Pago 2045: 15 de marzo')
        self.assertEqual(r['items'], [])
        self.assertEqual(len(r['rejected']), 1)
        self.assertIn('no se puede asegurar que «2045» sea un año', r['rejected'][0]['reason'])
        r = parse('Pago 2045: del 2 al 4 de marzo')
        self.assertEqual((r['items'], len(r['rejected'])), ([], 1))
        # la línea dudosa no cambia el año de referencia de las siguientes
        self.assertEqual(lista('Pago 2045: 15 de marzo\nExamen final: 10 de abril'), [('Examen final', '2026-04-10', '')])

    def test_un_anio_cercano_tras_una_palabra_desconocida_se_sigue_aceptando(self):
        self.assertEqual(lista('Inicio de clases 2027: 12 de enero'), [('Inicio de clases 2027', '2027-01-12', '')])
        self.assertEqual(lista('Pago 2030: 15 de marzo'), [('Pago 2030', '2030-03-15', '')])

    def test_los_cambios_no_alteran_las_reglas_a_f(self):
        self.assertEqual(lista('Calendario 2040 - del 29 de diciembre al 4 de enero'), [('Calendario 2040', '2040-12-29', '2041-01-04')])
        self.assertEqual(lista('Calendario 2040 - del 29 de febrero al 1 de marzo'), [('Calendario 2040', '2040-02-29', '2040-03-01')])
        self.assertEqual(parse('Calendario 2039 - del 29 de febrero al 1 de marzo')['items'], [])
        r = parse('Calendario 2040 - 31 de abril')
        self.assertEqual((r['items'], r['rejected'][0]['reason']), ([], 'la fecha no existe'))
        self.assertEqual(lista('Calendario 2040 - 29 de febrero'), [('Calendario 2040', '2040-02-29', '')])  # 2040 es bisiesto


class ContextoPosterior(unittest.TestCase):
    """Una fecha válida con año escrito fija el año de las líneas siguientes."""

    def test_el_anio_de_una_fecha_rige_las_siguientes(self):
        self.assertEqual(lista('Pago: 15 de marzo de 2027\nExamen: 10 de abril'), [('Pago', '2027-03-15', ''), ('Examen', '2027-04-10', '')])
        self.assertEqual(lista('Pago: 15/03/2027\nExamen: 10 de abril'), [('Pago', '2027-03-15', ''), ('Examen', '2027-04-10', '')])

    def test_un_encabezado_posterior_actualiza_el_contexto(self):
        self.assertEqual(lista('Pago: 15 de marzo de 2027\nCalendario 2028\nExamen: 10 de abril'),
                         [('Pago', '2027-03-15', ''), ('Examen', '2028-04-10', '')])

    def test_otra_fecha_con_anio_explicito_prevalece_y_actualiza(self):
        self.assertEqual(lista('Pago: 15 de marzo de 2027\nExamen: 10 de abril de 2029\nOtro pago: 5 de mayo'),
                         [('Pago', '2027-03-15', ''), ('Examen', '2029-04-10', ''), ('Otro pago', '2029-05-05', '')])
        self.assertEqual(lista('Calendario 2030\nPago: 15 de marzo de 2027\nExamen: 10 de abril'),
                         [('Pago', '2027-03-15', ''), ('Examen', '2027-04-10', '')])

    def test_un_rango_con_anio_explicito_fija_el_anio_de_su_final(self):
        self.assertEqual(lista('Receso: del 29 de diciembre de 2026 al 4 de enero de 2027\nExamen: 10 de febrero'),
                         [('Receso', '2026-12-29', '2027-01-04'), ('Examen', '2027-02-10', '')])

    def test_una_fecha_invalida_con_anio_explicito_no_cambia_el_contexto(self):
        casos = ['Pago: 29 de febrero de 2027', 'Pago: 31/04/2027', 'Pago: del 29 de febrero al 1 de marzo de 2027',
                 'Pago: del 5 de marzo al 2 de marzo de 2027', 'Pago: del 1 de marzo de 2027 al 31 de abril de 2027']
        for primera in casos:
            with self.subTest(primera=primera):
                r = parse(primera + '\nExamen: 10 de abril')
                self.assertEqual([(i['title'], i['date']) for i in r['items']], [('Examen', '2026-04-10')])
                self.assertEqual(len(r['rejected']), 1)

    def test_lo_que_ya_funcionaba_no_cambia(self):
        self.assertEqual(lista('Pago: 5 de febrero\nExamen: 10 de abril'), [('Pago', '2026-02-05', ''), ('Examen', '2026-04-10', '')])
        self.assertEqual(lista('Pago de cuota 5 de febrero (2027)\nExamen final: 10 de marzo'),
                         [('Pago de cuota (2027)', '2026-02-05', ''), ('Examen final', '2027-03-10', '')])


class AmbiguosTituloRango(unittest.TestCase):
    """«Examen 2 - 15 de marzo» y «Receso 2 - 4 de marzo» se escriben igual: se conserva la lectura de rango y se avisa."""

    def test_se_conserva_el_rango_y_se_marca_para_revision(self):
        casos = [('Examen 2 - 15 de marzo', 'Examen', '2026-03-02', '2026-03-15'), ('Acumulado 1 al 15 de marzo', 'Acumulado', '2026-03-01', '2026-03-15'),
                 ('Semana 3 - 15 de marzo', 'Semana', '2026-03-03', '2026-03-15'), ('Receso 2 - 4 de marzo', 'Receso', '2026-03-02', '2026-03-04')]
        for t, titulo, ini, fin in casos:
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']], [(titulo, ini, fin)])
                self.assertEqual(set(r['items'][0]), {'title', 'type', 'date', 'endDate', 'note'}, 'la estructura del evento no cambia')
                self.assertEqual(r['rejected'], [])
                self.assertEqual(len(r['review']), 1)
                self.assertEqual(r['review'][0]['line'], t)
                self.assertIn('dos puntos', r['review'][0]['reason'])

    def test_los_rangos_bien_marcados_no_generan_aviso(self):
        for t, esperado in (('Receso: del 2 al 4 de marzo', ('Receso', '2026-03-02', '2026-03-04')), ('Exámenes del 2 al 4 de marzo', ('Exámenes', '2026-03-02', '2026-03-04')),
                            ('Receso, 2 al 4 de marzo', ('Receso', '2026-03-02', '2026-03-04')), ('Calendario 2027 - 2 al 4 de marzo', ('Calendario 2027', '2027-03-02', '2027-03-04')),
                            ('Examen: 2-4 de marzo', ('Examen', '2026-03-02', '2026-03-04'))):
            with self.subTest(t=t):
                self.assertEqual(lista(t), [esperado])
                self.assertEqual(parse(t)['review'], [])

    def test_con_dos_puntos_el_numero_es_del_titulo_y_la_fecha_es_unica(self):
        for t, titulo, fecha in (('Examen 2: 15 de marzo', 'Examen 2', '2026-03-15'), ('Semana 3: 15 de marzo', 'Semana 3', '2026-03-15'),
                                 ('Acumulado 1: 15 de marzo', 'Acumulado 1', '2026-03-15')):
            with self.subTest(t=t):
                self.assertEqual(lista(t), [(titulo, fecha, '')])
                self.assertEqual(parse(t)['review'], [])

    def test_del_2_al_4_de_marzo_con_titulo_en_la_linea_anterior_no_es_ambiguo(self):
        r = parse('Receso de fin de año\nDel 2 al 4 de marzo')
        self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']], [('Receso de fin de año', '2026-03-02', '2026-03-04')])
        self.assertEqual(r['review'], [])

    def test_un_aviso_de_revision_no_es_un_rechazo_y_una_linea_rechazada_no_se_marca(self):
        r = parse('Examen 2 - 15 de marzo\nExamen 9 - 4 de marzo')  # el segundo es un rango al revés: se rechaza
        self.assertEqual(len(r['items']), 1)
        self.assertEqual([x['line'] for x in r['review']], ['Examen 2 - 15 de marzo'])
        self.assertEqual(len(r['rejected']), 1)


class RangosSinTitulo(unittest.TestCase):
    def test_un_rango_sin_titulo_se_rechaza_con_su_motivo(self):
        r = parse('Del 2 al 4 de marzo')
        self.assertEqual(r['items'], [])
        self.assertEqual(r['rejected'], [{'line': 'Del 2 al 4 de marzo', 'text': '2 al 4 de marzo', 'reason': 'rango detectado sin título'}])

    def test_sin_titulo_tras_una_linea_con_fecha(self):
        r = parse('Pago de cuota: 5 de febrero\nDel 2 al 4 de marzo')
        self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']], [('Pago de cuota', '2026-02-05', '')])
        self.assertEqual([x['reason'] for x in r['rejected']], ['rango detectado sin título'])

    def test_sin_titulo_junto_a_otro_evento_valido(self):
        r = parse('Del 2 al 4 de marzo\nPago de cuota: 5 de febrero\nReceso: del 10 al 12 de abril')
        self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']], [('Pago de cuota', '2026-02-05', ''), ('Receso', '2026-04-10', '2026-04-12')])
        self.assertEqual([x['text'] for x in r['rejected']], ['2 al 4 de marzo'])

    def test_si_la_linea_anterior_tiene_un_titulo_se_conserva_la_regla_existente(self):
        r = parse('Receso de fin de año\nDel 2 al 4 de marzo')
        self.assertEqual([(i['title'], i['date'], i['endDate']) for i in r['items']], [('Receso de fin de año', '2026-03-02', '2026-03-04')])
        self.assertEqual(r['rejected'], [])

    def test_nunca_hay_eventos_incompletos(self):
        for t in ('Del 2 al 4 de marzo', 'Del 29 de diciembre al 4 de enero', '5 de febrero', 'Del 2 y 3 de marzo', '28/02/2027 al 03/03/2027'):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertEqual(len(r['rejected']), 1)

    def test_una_fecha_unica_sin_titulo_tambien_se_informa(self):
        self.assertEqual(parse('5 de febrero')['rejected'][0]['reason'], 'fecha detectada sin título')


class LineaRechazadaNoCambiaElContexto(unittest.TestCase):
    """Solo una línea reconocida y aceptada, o un encabezado válido sin fecha, actualiza el año de referencia."""

    def test_fecha_con_anio_sin_titulo_seguida_de_fecha_sin_anio(self):
        r = parse('15 de marzo de 2027\nExamen: 10 de abril')
        self.assertEqual([(i['title'], i['date']) for i in r['items']], [('Examen', '2026-04-10')])
        self.assertEqual([x['reason'] for x in r['rejected']], ['fecha detectada sin título'])

    def test_rango_sin_titulo_seguido_de_fecha_sin_anio(self):
        for t in ('Del 2 al 4 de marzo de 2027', 'Del 29 de diciembre de 2026 al 4 de enero de 2027', '28/02/2027 al 03/03/2027'):
            with self.subTest(t=t):
                r = parse(t + '\nExamen: 10 de abril')
                self.assertEqual([(i['title'], i['date']) for i in r['items']], [('Examen', '2026-04-10')])
                self.assertEqual([x['reason'] for x in r['rejected']], ['rango detectado sin título'])

    def test_encabezado_valido_sin_fecha_seguido_de_fecha_sin_anio(self):
        self.assertEqual(lista('Calendario 2027\nExamen: 10 de abril'), [('Examen', '2027-04-10', '')])
        self.assertEqual(lista('Calendario 2100\nExamen: 10 de abril'), [('Examen', '2100-04-10', '')])
        self.assertEqual(lista('Calendario 2027\nCalendario 2028\nExamen: 10 de abril'), [('Examen', '2028-04-10', '')])

    def test_fecha_invalida_con_anio_explicito_seguida_de_fecha_sin_anio(self):
        for t in ('Pago: 29 de febrero de 2027', 'Pago: 31/04/2027', 'Pago: del 29 de febrero al 1 de marzo de 2027', 'Pago: del 5 de marzo al 2 de marzo de 2027'):
            with self.subTest(t=t):
                r = parse(t + '\nExamen: 10 de abril')
                self.assertEqual([(i['title'], i['date']) for i in r['items']], [('Examen', '2026-04-10')])
                self.assertEqual(len(r['rejected']), 1)

    def test_una_linea_sin_titulo_tampoco_cambia_el_titulo_heredado(self):
        """Un rechazo no deja su texto como «título previo» de la línea siguiente."""
        r = parse('5 de febrero\nDel 2 al 4 de marzo')
        self.assertEqual(r['items'], [])
        self.assertEqual([x['reason'] for x in r['rejected']], ['fecha detectada sin título', 'rango detectado sin título'])
        r = parse('Pago de cuota: 5 de febrero\nDel 2 al 4 de marzo\nDel 6 al 8 de marzo')
        self.assertEqual([i['title'] for i in r['items']], ['Pago de cuota'])
        self.assertEqual(len(r['rejected']), 2)

    def test_una_linea_sin_titulo_recuperado_de_la_linea_anterior_si_es_aceptada_y_actualiza(self):
        self.assertEqual(lista('Receso de fin de año\n15 de marzo de 2027\nExamen: 10 de abril'),
                         [('Receso de fin de año', '2027-03-15', ''), ('Examen', '2027-04-10', '')])

    def test_lineas_aceptadas_siguen_actualizando(self):
        self.assertEqual(lista('Pago: 15 de marzo de 2027\nExamen: 10 de abril'), [('Pago', '2027-03-15', ''), ('Examen', '2027-04-10', '')])
        self.assertEqual(lista('Pago: 15 de marzo de 2027\nPago: 15 de marzo de 2027\nExamen: 10 de abril')[-1], ('Examen', '2027-04-10', ''))  # duplicado aceptado


class AvisosDeAmbiguedadSinFalsosPositivos(unittest.TestCase):
    def test_titulos_descriptivos_no_generan_aviso_y_siguen_siendo_rango(self):
        casos = [('Receso de Semana Santa 29 al 31 de marzo', 'Receso de Semana Santa', '2026-03-29', '2026-03-31'),
                 ('Receso de Navidad 20 al 31 de diciembre', 'Receso de Navidad', '2026-12-20', '2026-12-31'),
                 ('Vacaciones de verano 1 al 15 de agosto', 'Vacaciones de verano', '2026-08-01', '2026-08-15')]
        for t, titulo, ini, fin in casos:
            with self.subTest(t=t):
                self.assertEqual(lista(t), [(titulo, ini, fin)])
                self.assertEqual(parse(t)['review'], [])
                self.assertEqual(parse(t)['rejected'], [])

    def test_los_avisos_utiles_se_conservan(self):
        for t in ('Examen 2 - 15 de marzo', 'Acumulado 1 al 15 de marzo', 'Semana 3 - 15 de marzo', 'Receso 2 - 4 de marzo', 'Segundo examen 2 - 15 de marzo',
                  'Primer parcial 1 al 15 de marzo', 'Examen de Cálculo - Parcial 2 - 15 de marzo'):
            with self.subTest(t=t):
                self.assertEqual(len(parse(t)['items']), 1)
                self.assertEqual(len(parse(t)['review']), 1)

    def test_la_interpretacion_de_rango_no_cambia(self):
        self.assertEqual(lista('Receso de Semana Santa 29 al 31 de marzo\nExamen 2 - 15 de marzo'),
                         [('Receso de Semana Santa', '2026-03-29', '2026-03-31'), ('Examen', '2026-03-02', '2026-03-15')])


class AniosDeEncabezadoSinLimite(unittest.TestCase):
    def test_anios_historicos_y_futuros_con_palabra_de_encabezado(self):
        casos = [('Calendario 1999 - 15 de marzo', 'Calendario 1999', '1999-03-15'), ('Calendario 2100 - 15 de marzo', 'Calendario 2100', '2100-03-15'),
                 ('Calendario académico lectivo 2045 - 15 de marzo', 'Calendario académico lectivo 2045', '2045-03-15'),
                 ('Cronograma académico 2035 - 10 de abril', 'Cronograma académico 2035', '2035-04-10'),
                 ('Plan general del semestre 2040 - 12 de mayo', 'Plan general del semestre 2040', '2040-05-12')]
        for t, titulo, fecha in casos:
            with self.subTest(t=t):
                self.assertEqual(lista(t), [(titulo, fecha, '')])
                self.assertEqual(parse(t)['rejected'], [])

    def test_numeros_descriptivos_siguen_distinguiendose(self):
        for t, titulo, fecha in (('Resolución 2045: 15 de marzo', 'Resolución 2045', '2026-03-15'), ('Ley 2035: 10 de abril', 'Ley 2035', '2026-04-10'),
                                 ('Grupo 2100: 12 de mayo', 'Grupo 2100', '2026-05-12'), ('Decreto 1999: 12 de mayo', 'Decreto 1999', '2026-05-12'),
                                 ('Código 1234 - 12 de mayo', 'Código 1234', '2026-05-12')):
            with self.subTest(t=t):
                self.assertEqual(lista(t), [(titulo, fecha, '')])
                self.assertEqual(parse(t)['rejected'], [])
        # y no orientan a las líneas siguientes
        self.assertEqual(lista('Ley 2035: 10 de abril\nExamen final: 5 de mayo')[1], ('Examen final', '2026-05-05', ''))

    def test_los_casos_realmente_ambiguos_se_marcan_para_revision(self):
        for t in ('Pago 1999: 15 de marzo', 'Pago 2100: 15 de marzo', 'Pago 2045: del 2 al 4 de marzo'):
            with self.subTest(t=t):
                r = parse(t)
                self.assertEqual(r['items'], [])
                self.assertIn('no se puede asegurar', r['rejected'][0]['reason'])

    def test_un_numero_que_no_parece_anio_no_se_trata_como_tal(self):
        self.assertEqual(lista('Pago 5678: 15 de marzo'), [('Pago 5678', '2026-03-15', '')])
        self.assertEqual(lista('1000 estudiantes: 15 de marzo')[0][1], '2026-03-15')

    def test_el_anio_explicito_de_la_fecha_sigue_prevaleciendo(self):
        self.assertEqual(lista('Calendario 2100 - 15 de marzo de 2035'), [('Calendario 2100', '2035-03-15', '')])
        self.assertEqual(lista('Pago 1999: 15 de marzo de 2027'), [('Pago 1999', '2027-03-15', '')])

    def test_reglas_de_rangos_y_bisiestos_con_anios_de_encabezado_extremos(self):
        self.assertEqual(lista('Calendario 2100 - del 29 de diciembre al 4 de enero'), [('Calendario 2100', '2100-12-29', '2101-01-04')])
        self.assertEqual(parse('Calendario 2100 - 29 de febrero')['items'], [])  # 2100 no es bisiesto
        self.assertEqual(lista('Calendario 2096 - 29 de febrero'), [('Calendario 2096', '2096-02-29', '')])
        self.assertEqual(parse('Calendario 1999 - 31 de abril')['rejected'][0]['reason'], 'la fecha no existe')


class SobreElCodigo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(INDEX, encoding='utf-8') as f:
            cls.html = f.read()

    def test_parsecal_esta_una_sola_vez_y_el_arnes_la_ejecuta_de_ahi(self):
        self.assertEqual(len(re.findall(r'function parseCal\(', self.html)), 1)
        self.assertEqual(len(re.findall(r'/\* --- lectura de texto del calendario --- \*/', self.html)), 1)

    def test_parsecal_es_pura(self):
        """El lector solo recibe texto y devuelve eventos: no lee ni escribe datos personales ni el calendario institucional."""
        a = self.html.index('const calYears=')
        b = self.html.index('/* --- importar --- */')
        src = self.html[a:b]
        for prohibido in ('S.acad', 'S.', 'localStorage', 'INST', 'commit(', 'persist(', 'makeBackup', 'S=', 'document.', 'fetch('):
            self.assertNotIn(prohibido, src, prohibido)


if __name__ == '__main__':
    unittest.main()
