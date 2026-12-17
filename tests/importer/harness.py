"""Ejecuta la parseCal real de index.html con Node (ver parsecal_harness.js). Sin red, sin navegador."""
import json
import os
import shutil
import subprocess
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
INDEX = os.path.join(ROOT, 'index.html')
HARNESS = os.path.join(os.path.dirname(__file__), 'parsecal_harness.js')

NODE = shutil.which('node')


def run_parsecal(cases, index=INDEX):
    """cases: [{'text': str, 'year': int}] -> [{'items': [...], 'rejected': [...] | None}] en el mismo orden."""
    if not NODE:
        raise RuntimeError('node no está disponible')
    d = tempfile.mkdtemp(prefix='parsecal-')
    try:
        p = os.path.join(d, 'casos.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(cases, f, ensure_ascii=False)
        r = subprocess.run([NODE, HARNESS, index, p], capture_output=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError('El arnés de parseCal falló: ' + r.stderr.decode('utf-8', 'replace'))
        return json.loads(r.stdout.decode('utf-8'))
    finally:
        shutil.rmtree(d, True)
