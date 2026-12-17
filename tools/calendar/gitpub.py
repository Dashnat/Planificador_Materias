"""Git de la publicación del calendario: preparar la rama, comprobar QUÉ se sube y subirla. Lo usa el flujo de GitHub Actions.

Existe como código (y no como líneas sueltas en el YAML) para poder PROBARLO con repositorios locales:

  prepare  DIR URL RAMA     deja en DIR la rama publicada. Distingue «la rama no existe» de «no pude consultar el remoto»:
                            solo la primera autoriza empezar una rama nueva; un fallo de red o de credenciales ABORTA y nunca inicia nada.
  stage    DIR              verifica a fondo la publicación y prepara el commit SOLO con lo permitido: archivos de la publicación y
                            generaciones NUEVAS. Rechaza cualquier generación modificada o borrada, archivos sueltos, enlaces simbólicos y submódulos.
  push     DIR RAMA         commit + git push normal (nunca forzado). Si la rama remota avanzó, el push se rechaza y no se pisa nada.

Las credenciales (GH_TOKEN) no se pasan en argumentos: van en variables de entorno de git (GIT_CONFIG_*), solo para https://github.com/.
Códigos de salida: 0 correcto · 10 (stage) sin cambios que publicar · 5 error (no se publica nada).
"""
import argparse
import base64
import os
import shutil
import subprocess
import sys

from . import publication as pub

PERMITIDOS = ('current.json', 'latest.json', '.gitignore', '.gitattributes', '.nojekyll', 'LEEME.txt')
GENERACIONES = pub.GENERATIONS + '/'
BOT = ('github-actions[bot]', '41898282+github-actions[bot]@users.noreply.github.com')


class GitError(RuntimeError):
    """Algo impide publicar con seguridad. No se publica nada."""


def auth_env(url, token, base=None):
    """Entorno de git: sin preguntas interactivas y, si hay token y la URL es de GitHub, con la cabecera de autorización (fuera de los argumentos)."""
    env = dict(os.environ if base is None else base)
    env['GIT_TERMINAL_PROMPT'] = '0'
    if token and url.startswith('https://github.com/'):
        cred = base64.b64encode(('x-access-token:%s' % token).encode('utf-8')).decode('ascii')
        env.update({'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.https://github.com/.extraheader',
                    'GIT_CONFIG_VALUE_0': 'AUTHORIZATION: basic %s' % cred})
    return env


def _git(git, args, cwd=None, env=None):
    r = subprocess.run([git, '-c', 'core.quotepath=false', '-c', 'status.renames=false'] + list(args), cwd=cwd, env=env,
                       capture_output=True, encoding='utf-8', errors='replace')
    return r


def _ok(git, args, cwd=None, env=None, que='git'):
    r = _git(git, args, cwd, env)
    if r.returncode != 0:
        raise GitError('%s falló (código %s): %s' % (que, r.returncode, (r.stderr or r.stdout).strip()[:400]))
    return r.stdout


def prepare(url, rama, dest, git='git', token=None):
    """-> 'existing' (rama descargada en dest) o 'new' (la rama NO existe en un remoto que sí respondió: se inicia vacía en dest)."""
    env = auth_env(url, token)
    if os.path.exists(dest) and os.listdir(dest):
        raise GitError('La carpeta %s ya existe y no está vacía.' % dest)
    r = _git(git, ['ls-remote', '--exit-code', '--heads', url, rama], env=env)
    if r.returncode == 0:
        _ok(git, ['clone', '--quiet', '--branch', rama, url, dest], env=env, que='git clone')
        return 'existing'
    if r.returncode == 2:  # «ninguna referencia coincide»: solo es ausencia real si el remoto responde a una consulta general
        general = _git(git, ['ls-remote', '--heads', url], env=env)
        if general.returncode != 0:
            raise GitError('No se pudo confirmar que la rama %s no existe: el remoto no responde (%s).' % (rama, general.stderr.strip()[:300]))
        if ('refs/heads/%s' % rama) in {l.split('\t')[-1] for l in general.stdout.splitlines()}:
            raise GitError('Respuestas contradictorias del remoto sobre la rama %s; no se publica.' % rama)
        _ok(git, ['init', '--quiet', '-b', rama, dest], que='git init')
        _ok(git, ['remote', 'add', 'origin', url], cwd=dest, que='git remote add')
        return 'new'
    raise GitError('No se pudo consultar el remoto (código %s): %s. No se interpreta como «la rama no existe»; no se publica nada.'
                   % (r.returncode, (r.stderr or r.stdout).strip()[:300]))


def _entradas_staged(git, root):
    """[(estado, modo_nuevo, ruta)] de lo que irá en el commit."""
    salida = _ok(git, ['diff', '--cached', '--raw', '-z', '--no-renames'], cwd=root, que='git diff')
    t, out, i = salida.split('\0'), [], 0
    while i < len(t) and t[i].startswith(':'):
        meta = t[i][1:].split()
        out.append((meta[4][:1], meta[1], t[i + 1]))
        i += 2
    return out


def stage(root, git='git'):
    """Verifica y prepara el commit. -> lista de rutas preparadas ([] = nada que publicar). Lanza GitError si algo no es seguro."""
    if not os.path.isdir(os.path.join(root, '.git')):
        raise GitError('%s no es un repositorio de git.' % root)
    if os.path.exists(os.path.join(root, pub.POINTER)):
        problemas = pub.check_pointer(root, deep=True)
        if problemas:
            raise GitError('La publicación no supera la verificación completa; no se sube nada: ' + '; '.join(problemas[:4]))
    tracked_top = {t.split('/')[0] for t in _ok(git, ['ls-files'], cwd=root).splitlines()}
    rutas = sorted(p for p in PERMITIDOS + (pub.GENERATIONS,) if os.path.lexists(os.path.join(root, p)) or p in tracked_top)
    if rutas:  # --all también prepara los borrados: así se ven (y se rechazan) en vez de pasar desapercibidos
        _ok(git, ['add', '--all', '--'] + rutas, cwd=root, que='git add')
    raros = [l for l in _ok(git, ['status', '--porcelain=v1', '-z', '--untracked-files=all'], cwd=root).split('\0') if l and l[1:2] != ' ']
    if raros:
        raise GitError('Hay archivos que no son de la publicación y no se suben: ' + ', '.join(l[3:] for l in raros[:5]))
    elegidos = []
    for estado, modo, ruta in _entradas_staged(git, root):
        enlace = modo in ('120000', '160000')
        if enlace:
            raise GitError('%s es un enlace simbólico o un submódulo: no se publica.' % ruta)
        if ruta.startswith(GENERACIONES):
            if estado != 'A':
                raise GitError('Una generación ya publicada no puede modificarse ni borrarse (%s %s). Las generaciones son inmutables.' % (estado, ruta))
        elif ruta in PERMITIDOS:
            if estado == 'D':
                raise GitError('No se puede borrar %s de la publicación.' % ruta)
        else:
            raise GitError('Archivo fuera de la publicación: %s' % ruta)
        elegidos.append(ruta)
    return elegidos


def push(root, rama, mensaje, git='git', token=None):
    """Commit de lo preparado y push NORMAL. Comprueba después que el remoto quedó en ese commit. -> sha."""
    url = _ok(git, ['remote', 'get-url', 'origin'], cwd=root).strip()
    env = auth_env(url, token)
    _ok(git, ['-c', 'user.name=%s' % BOT[0], '-c', 'user.email=%s' % BOT[1], 'commit', '--quiet', '-m', mensaje], cwd=root, que='git commit')
    sha = _ok(git, ['rev-parse', 'HEAD'], cwd=root).strip()
    _ok(git, ['push', 'origin', 'HEAD:refs/heads/%s' % rama], cwd=root, env=env, que='git push (normal, nunca forzado)')
    remoto = _ok(git, ['ls-remote', '--heads', url, rama], env=env, que='git ls-remote').split()
    if not remoto or remoto[0] != sha:
        raise GitError('Tras el push, el remoto no está en el commit %s.' % sha)
    return sha


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--git', default=shutil.which('git') or 'git')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('prepare')
    a.add_argument('dest')
    a.add_argument('url')
    a.add_argument('rama')
    b = sub.add_parser('stage')
    b.add_argument('dir')
    c = sub.add_parser('push')
    c.add_argument('dir')
    c.add_argument('rama')
    c.add_argument('--message', required=True)
    x = ap.parse_args(argv)
    token = os.environ.get('GH_TOKEN')
    try:
        if x.cmd == 'prepare':
            print(prepare(x.url, x.rama, x.dest, x.git, token))
        elif x.cmd == 'stage':
            elegidos = stage(x.dir, x.git)
            for r in elegidos:
                print(r)
            return 0 if elegidos else 10
        else:
            print(push(x.dir, x.rama, x.message, x.git, token))
    except (GitError, OSError) as e:
        print('ERROR: %s' % e, file=sys.stderr)
        return 5
    return 0


if __name__ == '__main__':
    sys.exit(main())
