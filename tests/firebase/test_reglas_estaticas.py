"""firestore.rules: comprobaciones ESTÁTICAS de la política (leen el texto del archivo). No ejecutan las reglas: eso lo hace el emulador de Firebase
(ver tests/firebase/rules/README.md), que necesita Java 11 o superior y que no se pudo ejecutar en este entorno.

Lo que sí garantizan: nunca «allow … if true», nada de escritura abierta, cada acceso a datos de personas exige ser su dueño, los datos institucionales son de
solo lectura, existe la regla final que niega todo, y ni el perfil ni los registros admiten campos de rol o administrador."""
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
RUTA = os.path.join(ROOT, 'firestore.rules')


def _sin_comentarios(t):
    return re.sub(r'//[^\n]*', '', t)


def _bloque(texto, cabecera):
    """Texto de un bloque `match` (con llaves balanceadas) que empieza en `cabecera`."""
    i = texto.index(cabecera)
    j = i + re.search(r'[)}]\s+\{', texto[i:]).end() - 1  # la llave que abre el cuerpo (no las de {uid}, {docId}...)
    n, k = 0, j
    while True:
        if texto[k] == '{':
            n += 1
        elif texto[k] == '}':
            n -= 1
            if n == 0:
                return texto[i:k + 1]
        k += 1


class ReglasEstaticas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(RUTA, encoding='utf-8') as f:
            cls.crudo = f.read()
        cls.t = _sin_comentarios(cls.crudo)

    def test_version_y_servicio(self):
        self.assertTrue(self.t.lstrip().startswith("rules_version = '2';"))
        self.assertIn('service cloud.firestore', self.t)
        self.assertIn('match /databases/{database}/documents', self.t)

    def test_nunca_se_permite_todo(self):
        self.assertIsNone(re.search(r'if\s+true', self.t), 'hay un «if true»')
        self.assertNotRegex(self.t, r'allow\s+[a-z, ]+:\s*if\s+(request\.auth\s*!=\s*null|signedIn\(\))\s*;\s*\}\s*\}\s*$', 'comodín final abierto')

    def test_regla_final_niega_todo(self):
        final = _bloque(self.t, 'match /{document=**}')
        self.assertRegex(final, r'allow\s+read,\s*write:\s*if\s+false;')
        self.assertGreater(self.t.rindex('match /{document=**}'), self.t.rindex('match /publishedResources'), 'la regla final debe ir al último')

    def test_datos_de_personas_exigen_ser_el_dueno(self):
        usuarios = _bloque(self.t, 'match /users/{uid}')
        permisos = re.findall(r'allow\s+([a-z, ]+):\s*if\s+([^;]+);', usuarios)
        self.assertGreaterEqual(len(permisos), 7)
        for acciones, condicion in permisos:
            if condicion.strip() == 'false':
                continue
            self.assertIn('isOwner(uid)', condicion, 'permiso sin comprobar al dueño: %s' % acciones)
        self.assertIn('function isOwner(uid)', self.t)
        self.assertRegex(self.t, r'request\.auth\.uid\s*==\s*uid')

    def test_no_se_pueden_listar_perfiles(self):
        usuarios = _bloque(self.t, 'match /users/{uid}')
        self.assertRegex(usuarios, r'allow\s+list:\s*if\s+false;')

    def test_perfil_con_lista_cerrada_de_campos_y_sin_roles(self):
        self.assertIn('function profileKeysAllowed', self.t)
        m = re.search(r'hasOnly\(\[([^\]]*)\]\)', _bloque(self.t, 'function profileKeysAllowed'))
        campos = set(re.findall(r"'([^']+)'", m.group(1)))
        self.assertEqual(campos, {'schemaVersion', 'displayName', 'email', 'career', 'studentId', 'createdAt', 'updatedAt', 'preferences', 'onboarding'})
        for prohibido in ('role', 'roles', 'admin', 'isAdmin', 'claims', 'permissions', 'password'):
            self.assertNotIn("'%s'" % prohibido, self.t, 'campo privilegiado permitido: ' + prohibido)

    def test_el_correo_del_perfil_debe_ser_el_de_la_cuenta_y_createdAt_no_cambia(self):
        self.assertIn('request.auth.token.email', self.t)
        self.assertIn('request.resource.data.createdAt == resource.data.createdAt', self.t)
        self.assertIn('d.updatedAt == request.time', self.t)

    def test_registros_con_sobre_validado_y_colecciones_cerradas(self):
        sub = _bloque(self.t, 'match /{coll}/{docId}')
        m = re.search(r"coll in \[([^\]]*)\]", sub)
        self.assertEqual(set(re.findall(r"'([^']+)'", m.group(1))), {'subjects', 'schedules', 'tasks', 'grades', 'attendance', 'academicPeriods', 'pensumProgress', 'userTools'})
        self.assertIn('envelopeValid(request.resource.data, docId)', sub)
        self.assertIn('idValid(docId)', sub)
        env = _bloque(self.t, 'function envelopeValid')
        self.assertRegex(env, r"hasOnly\(\['id', 'schemaVersion', 'updatedAt', 'deleted', 'data'\]\)")
        self.assertIn('d.updatedAt == request.time', env)

    def test_instituciones_solo_lectura(self):
        for col in ('institutionalCalendar', 'academicPrograms', 'pensums', 'publishedResources'):
            b = _bloque(self.t, 'match /%s/' % col)
            self.assertRegex(b, r'allow\s+get,\s*list:\s*if\s+signedIn\(\);')
            self.assertRegex(b, r'allow\s+create,\s*update,\s*delete:\s*if\s+false;', col)
            self.assertNotRegex(b, r'allow\s+(write|create)[^;]*if\s+(?!false)', col)

    def test_no_hay_escrituras_fuera_de_users(self):
        fuera = self.t[self.t.index('match /institutionalCalendar'):]
        for acc, cond in re.findall(r'allow\s+([a-z, ]+):\s*if\s+([^;]+);', fuera):
            if re.search(r'\b(write|create|update|delete)\b', acc):
                self.assertEqual(cond.strip(), 'false', 'escritura fuera de users/: %s %s' % (acc, cond))

    def test_llaves_balanceadas(self):
        self.assertEqual(self.t.count('{'), self.t.count('}'))
        self.assertEqual(self.t.count('('), self.t.count(')'))

    def test_aviso_de_que_no_esta_publicado(self):
        self.assertIn('NO ESTÁ PUBLICADO', self.crudo)


if __name__ == '__main__':
    unittest.main()
