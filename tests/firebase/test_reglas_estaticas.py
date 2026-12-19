"""firestore.rules: comprobaciones ESTÁTICAS de la política (leen el texto del archivo). No ejecutan las reglas: eso lo hace el emulador de Firebase
(ver tests/firebase/rules/README.md), que necesita Java 11 o superior y no forma parte de la suite por defecto.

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
        self.assertEqual(campos, {'schemaVersion', 'displayName', 'email', 'career', 'studentId', 'createdAt', 'updatedAt', 'preferences', 'onboarding', 'photo'})
        for prohibido in ('role', 'roles', 'admin', 'isAdmin', 'claims', 'permissions', 'password'):
            self.assertNotIn("'%s'" % prohibido, self.t, 'campo privilegiado permitido: ' + prohibido)

    def test_la_foto_de_perfil_va_dentro_del_perfil_con_limites_estrictos_y_sin_storage(self):
        b = _bloque(self.t, 'function photoValid')
        self.assertIn("p.keys().hasOnly(['data', 'type', 'w', 'h'])", b)
        self.assertIn("p.type in ['image/webp', 'image/jpeg']", b)
        self.assertIn('p.data.size() <= 120000', b)
        self.assertIn('p.w <= 512', b)
        self.assertIn('p.h <= 512', b)
        self.assertIn("photoValid(d.photo)", _bloque(self.t, 'function profileValuesValid'))
        self.assertNotIn('service firebase.storage', self.t, 'no hay reglas de Storage: la foto no usa Storage')
        self.assertEqual(self.t.count('match /users/{uid}'), 1, 'la foto no abre ninguna ruta nueva: solo el perfil del dueño')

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
        self.assertRegex(env, r"hasOnly\(\['id', 'schemaVersion', 'updatedAt', 'deleted', 'data', 'rev', 'device'\]\)")
        self.assertRegex(env, r"hasAll\(\['id', 'schemaVersion', 'updatedAt', 'deleted', 'data'\]\)", 'rev y device son opcionales: los sobres anteriores al motor siguen siendo válidos')
        self.assertIn('revCreate(request.resource.data)', sub, 'crear: la primera revisión es 1')
        self.assertIn('revUpdate(request.resource.data, resource.data)', sub, 'actualizar: «comparar y cambiar» (rev anterior + 1)')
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


    def test_dependencias_del_emulador_son_coherentes(self):
        import json
        with open(os.path.join(ROOT, 'tests', 'firebase', 'rules', 'package.json'), encoding='utf-8') as f:
            dev = json.load(f)['devDependencies']
        with open(os.path.join(ROOT, 'js', 'unitrack', 'config.js'), encoding='utf-8') as f:
            version = re.search(r"FIREBASE_VERSION\s*=\s*'([^']+)'", f.read()).group(1)
        self.assertEqual(dev['firebase'], version, 'el emulador debe probar con el mismo SDK que usa la app')
        # @firebase/rules-unit-testing 6.x es la serie que declara «firebase ^13» como dependencia par (comprobado en npm)
        self.assertTrue(dev['@firebase/rules-unit-testing'].startswith('^6'), dev['@firebase/rules-unit-testing'])

    def test_las_pruebas_del_emulador_usan_la_lista_unica_de_casos(self):
        with open(os.path.join(ROOT, 'tests', 'firebase', 'rules', 'firestore.rules.test.mjs'), encoding='utf-8') as f:
            emu = f.read()
        self.assertIn("from './casos.mjs'", emu)
        self.assertIn('EMULADOR OFICIAL', emu)
        self.assertIn('demo-unitrack', emu)   # solo el emulador local, nunca el proyecto real
        self.assertNotIn('unitrack-8e9ff', emu)
        with open(os.path.join(ROOT, 'tests', 'firebase', 'rules', 'contrato.emulador.test.mjs'), encoding='utf-8') as f:
            self.assertNotIn('unitrack-8e9ff', f.read())


    def test_compatible_con_spark_sin_functions_storage_ni_servicios_de_pago(self):
        """UniTrack solo carga firebase-app, firebase-auth y firebase-firestore (todos disponibles en el plan Spark)."""
        import glob
        prohibido = re.compile(r'firebase-(storage|functions|messaging|analytics|app-check|performance|ai|data-connect|database)|getStorage|httpsCallable|getFunctions|cloudfunctions\.net', re.I)
        archivos = glob.glob(os.path.join(ROOT, 'js', 'unitrack', '*.js')) + [os.path.join(ROOT, 'index.html'), os.path.join(ROOT, 'sw.js')]
        for ruta in archivos:
            with open(ruta, encoding='utf-8') as f:
                m = prohibido.search(f.read())
            self.assertIsNone(m, '%s usa un servicio que no es del plan Spark: %s' % (os.path.basename(ruta), m and m.group(0)))
        with open(os.path.join(ROOT, 'js', 'unitrack', 'sdk.js'), encoding='utf-8') as f:
            sdk = f.read()
        self.assertEqual(sorted(set(re.findall(r"urlDelSdk\('([a-z-]+)'\)", sdk))), ['firebase-app', 'firebase-auth', 'firebase-firestore'])
        for archivo in ('firebase.json', '.firebaserc'):
            self.assertFalse(os.path.exists(os.path.join(ROOT, archivo)), archivo + ' en la raíz podría hacer un despliegue sin querer')


if __name__ == '__main__':
    unittest.main()
