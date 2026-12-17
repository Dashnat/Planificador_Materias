"""Módulos de js/unitrack/ (validadores, errores en español, modelo de datos, motor de sincronización, SDK, autenticación, Firestore,
sesión y sincronización de punta a punta) probados con Node y un Firebase FALSO en memoria (tests/firebase/fake_sdk/).

No usan red ni cuentas reales: comprueban la lógica de UniTrack, no el servicio de Google. Se omiten solo si no hay Node 18 o superior."""
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
NODO = shutil.which('node')


def _version_node():
    try:
        salida = subprocess.run([NODO, '--version'], capture_output=True, text=True, timeout=30).stdout
        return int(re.match(r'v(\d+)', salida.strip()).group(1))
    except Exception:
        return 0


@unittest.skipUnless(NODO and _version_node() >= 18, 'Node 18 o superior no está disponible')
class ModulosNode(unittest.TestCase):
    def _correr(self, archivo):
        r = subprocess.run([NODO, '--test', os.path.join('tests', 'firebase', 'node', archivo)], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=300)
        resumen = {k: int(v) for k, v in re.findall(r'^# (pass|fail|skipped|cancelled) (\d+)', r.stdout, re.M)}
        self.assertEqual(r.returncode, 0, 'fallaron pruebas de %s:\n%s\n%s' % (archivo, r.stdout[-6000:], r.stderr[-2000:]))
        self.assertEqual(resumen.get('fail', 1), 0)
        self.assertGreater(resumen.get('pass', 0), 10, 'se esperaban más pruebas en %s' % archivo)
        self.assertEqual(resumen.get('skipped', 0), 0)

    def test_modulos_puros(self):
        self._correr('test_puros.mjs')

    def test_servicios_con_firebase_falso(self):
        self._correr('test_servicios.mjs')


if __name__ == '__main__':
    unittest.main()
