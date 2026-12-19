// Casos de seguridad de firestore.rules: UNA sola lista, dos ejecutores.
//   · tests/firebase/node/test_reglas_ejecutadas.mjs  → los corre con el intérprete propio (sí corre en la suite; NO es el emulador oficial)
//   · tests/firebase/rules/firestore.rules.test.mjs   → los corre en el Emulador de Firestore (preparado; necesita Java 11+)
// Si algún día los dos ejecutores discrepan, el que manda es el emulador (y el intérprete tiene un defecto que corregir).
//
// Marcadores de valores (los traduce cada ejecutor): '@ts' = serverTimestamp() · '@fecha0' = una fecha puesta por el cliente (1970).
// Cada caso: {n, quien, op, ruta, datos|cambios, siembra, ok}
//   op: get · list (ruta = colección) · create (setDoc en documento nuevo) · set (setDoc: crea o reemplaza) · update (updateDoc con `cambios`) · delete
//   siembra: documentos que existen antes [{ruta, datos}] (se crean con las reglas desactivadas)

export const ACTORES = {
  ana: { uid: 'ana', email: 'Ana@Example.com' },          // el correo del token puede traer mayúsculas
  beto: { uid: 'beto', email: 'beto@example.com' },
  anaSinCorreo: { uid: 'ana', email: undefined },          // sesión sin correo en el token
  anon: null,
};

export const COLECCIONES = ['subjects', 'schedules', 'tasks', 'grades', 'attendance', 'academicPeriods', 'pensumProgress', 'userTools'];
export const INSTITUCIONALES = ['institutionalCalendar', 'academicPrograms', 'pensums', 'publishedResources'];

export const perfil = (x = {}) => ({ schemaVersion: 1, displayName: 'Ana', email: 'ana@example.com', career: 'Arquitectura', createdAt: '@ts', updatedAt: '@ts', preferences: {}, onboarding: { completed: false }, ...x });
export const sobre = (id, x = {}) => ({ id, schemaVersion: 1, updatedAt: '@ts', deleted: false, data: { n: 1 }, ...x });
const sin = (o, ...ks) => { const c = { ...o }; ks.forEach(k => delete c[k]); return c; };
const PERFIL_ANA = { ruta: 'users/ana', datos: perfil() };
const SOBRE_S1 = c => ({ ruta: `users/ana/${c}/s1`, datos: sobre('s1') });

export const CASOS = [];
const c = (n, quien, op, ruta, ok, extra = {}) => CASOS.push({ n, quien, op, ruta, ok, ...extra });

/* ---------- perfil: lectura ---------- */
c('perfil · el dueño lee su perfil', 'ana', 'get', 'users/ana', true, { siembra: [PERFIL_ANA] });
c('perfil · el dueño puede consultar su perfil aunque aún no exista', 'ana', 'get', 'users/ana', true);
c('perfil · otro estudiante NO lo lee', 'beto', 'get', 'users/ana', false, { siembra: [PERFIL_ANA] });
c('perfil · sin sesión NO lo lee', 'anon', 'get', 'users/ana', false, { siembra: [PERFIL_ANA] });
c('perfil · no se pueden listar perfiles (dueño)', 'ana', 'list', 'users', false, { siembra: [PERFIL_ANA] });
c('perfil · no se pueden listar perfiles (otro)', 'beto', 'list', 'users', false, { siembra: [PERFIL_ANA] });

/* ---------- perfil: creación ---------- */
c('perfil · el dueño crea un perfil válido', 'ana', 'create', 'users/ana', true, { datos: perfil() });
c('perfil · es válido sin career, preferences ni onboarding (opcionales)', 'ana', 'create', 'users/ana', true, { datos: sin(perfil(), 'career', 'preferences', 'onboarding') });
c('perfil · es válido con studentId', 'ana', 'create', 'users/ana', true, { datos: perfil({ studentId: '20-0001' }) });
c('perfil · es válido con displayName vacío', 'ana', 'create', 'users/ana', true, { datos: perfil({ displayName: '' }) });
c('perfil · el correo puede escribirse en minúsculas aunque el token traiga mayúsculas', 'ana', 'create', 'users/ana', true, { datos: perfil({ email: 'ANA@example.COM' }) });
c('perfil · otro estudiante NO crea el perfil de ana', 'beto', 'create', 'users/ana', false, { datos: perfil() });
c('perfil · sin sesión NO crea perfiles', 'anon', 'create', 'users/ana', false, { datos: perfil() });
c('perfil · beto no puede crear un perfil con su propio uid y el correo de ana', 'beto', 'create', 'users/beto', false, { datos: perfil() });
c('perfil · NO se puede crear con role', 'ana', 'create', 'users/ana', false, { datos: perfil({ role: 'admin' }) });
c('perfil · NO se puede crear con roles', 'ana', 'create', 'users/ana', false, { datos: perfil({ roles: ['admin'] }) });
c('perfil · NO se puede crear con admin', 'ana', 'create', 'users/ana', false, { datos: perfil({ admin: true }) });
c('perfil · NO se puede crear con isAdmin', 'ana', 'create', 'users/ana', false, { datos: perfil({ isAdmin: true }) });
c('perfil · NO se puede crear con claims', 'ana', 'create', 'users/ana', false, { datos: perfil({ claims: { admin: true } }) });
c('perfil · NO se admiten campos desconocidos', 'ana', 'create', 'users/ana', false, { datos: perfil({ extra: 1 }) });
c('perfil · el correo debe ser el de la cuenta', 'ana', 'create', 'users/ana', false, { datos: perfil({ email: 'otro@example.com' }) });
c('perfil · una sesión sin correo en el token no puede crear perfil', 'anaSinCorreo', 'create', 'users/ana', false, { datos: perfil() });
c('perfil · falta displayName', 'ana', 'create', 'users/ana', false, { datos: sin(perfil(), 'displayName') });
c('perfil · falta email', 'ana', 'create', 'users/ana', false, { datos: sin(perfil(), 'email') });
c('perfil · falta createdAt', 'ana', 'create', 'users/ana', false, { datos: sin(perfil(), 'createdAt') });
c('perfil · falta updatedAt', 'ana', 'create', 'users/ana', false, { datos: sin(perfil(), 'updatedAt') });
c('perfil · falta schemaVersion', 'ana', 'create', 'users/ana', false, { datos: sin(perfil(), 'schemaVersion') });
c('perfil · schemaVersion como texto', 'ana', 'create', 'users/ana', false, { datos: perfil({ schemaVersion: '1' }) });
c('perfil · schemaVersion 0', 'ana', 'create', 'users/ana', false, { datos: perfil({ schemaVersion: 0 }) });
c('perfil · schemaVersion 101', 'ana', 'create', 'users/ana', false, { datos: perfil({ schemaVersion: 101 }) });
c('perfil · schemaVersion decimal', 'ana', 'create', 'users/ana', false, { datos: perfil({ schemaVersion: 1.5 }) });
c('perfil · displayName numérico', 'ana', 'create', 'users/ana', false, { datos: perfil({ displayName: 5 }) });
c('perfil · displayName de 60 caracteres (límite)', 'ana', 'create', 'users/ana', true, { datos: perfil({ displayName: 'x'.repeat(60) }) });
c('perfil · displayName de 61 caracteres', 'ana', 'create', 'users/ana', false, { datos: perfil({ displayName: 'x'.repeat(61) }) });
c('perfil · career numérico', 'ana', 'create', 'users/ana', false, { datos: perfil({ career: 7 }) });
c('perfil · career de 121 caracteres', 'ana', 'create', 'users/ana', false, { datos: perfil({ career: 'x'.repeat(121) }) });
c('perfil · studentId de 31 caracteres', 'ana', 'create', 'users/ana', false, { datos: perfil({ studentId: 'x'.repeat(31) }) });
c('perfil · preferences como lista', 'ana', 'create', 'users/ana', false, { datos: perfil({ preferences: [] }) });
c('perfil · onboarding como texto', 'ana', 'create', 'users/ana', false, { datos: perfil({ onboarding: 'si' }) });
c('perfil · updatedAt puesto por el cliente', 'ana', 'create', 'users/ana', false, { datos: perfil({ updatedAt: '@fecha0' }) });
c('perfil · createdAt puesto por el cliente', 'ana', 'create', 'users/ana', false, { datos: perfil({ createdAt: '@fecha0' }) });
c('perfil · updatedAt como número', 'ana', 'create', 'users/ana', false, { datos: perfil({ updatedAt: 123 }) });

/* ---------- perfil: actualización y borrado ---------- */
c('perfil · el dueño actualiza career', 'ana', 'update', 'users/ana', true, { siembra: [PERFIL_ANA], cambios: { career: 'Medicina', updatedAt: '@ts' } });
c('perfil · el dueño actualiza displayName', 'ana', 'update', 'users/ana', true, { siembra: [PERFIL_ANA], cambios: { displayName: 'Ana M.', updatedAt: '@ts' } });
c('perfil · el dueño actualiza preferences y onboarding', 'ana', 'update', 'users/ana', true, { siembra: [PERFIL_ANA], cambios: { preferences: { tema: 'oscuro' }, onboarding: { completed: true }, updatedAt: '@ts' } });
c('perfil · NO se puede agregar role al actualizar', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { role: 'admin', updatedAt: '@ts' } });

/* ---------- perfil: foto de la cuenta (dentro del perfil, sin Storage) ---------- */
const foto = (x = {}) => ({ data: 'AAAA', type: 'image/webp', w: 512, h: 512, ...x });
const upd = (cambios, quien = 'ana') => ({ siembra: [PERFIL_ANA], cambios: { ...cambios, updatedAt: '@ts' } });
c('foto · el dueño agrega una foto válida (WebP 512 × 512)', 'ana', 'update', 'users/ana', true, upd({ photo: foto() }));
c('foto · JPEG también es válido', 'ana', 'update', 'users/ana', true, upd({ photo: foto({ type: 'image/jpeg' }) }));
c('foto · medidas pequeñas válidas (1 × 1)', 'ana', 'update', 'users/ana', true, upd({ photo: foto({ w: 1, h: 1 }) }));
c('foto · exactamente 120 000 caracteres (límite)', 'ana', 'update', 'users/ana', true, upd({ photo: foto({ data: 'A'.repeat(120000) }) }));
c('foto · 120 001 caracteres se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ data: 'A'.repeat(120001) }) }));
c('foto · una imagen enorme (500 000 caracteres) se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ data: 'A'.repeat(500000) }) }));
c('foto · datos vacíos se rechazan', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ data: '' }) }));
c('foto · datos numéricos se rechazan', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ data: 5 }) }));
c('foto · tipo image/png se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ type: 'image/png' }) }));
c('foto · tipo image/gif se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ type: 'image/gif' }) }));
c('foto · tipo image/svg+xml se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ type: 'image/svg+xml' }) }));
c('foto · ancho 513 se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ w: 513 }) }));
c('foto · alto 513 se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ h: 513 }) }));
c('foto · ancho 0 se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ w: 0 }) }));
c('foto · ancho decimal se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ w: 100.5 }) }));
c('foto · ancho como texto se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ w: '512' }) }));
c('foto · campo extra dentro de photo se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: foto({ url: 'https://x' }) }));
c('foto · falta type', 'ana', 'update', 'users/ana', false, upd({ photo: sin(foto(), 'type') }));
c('foto · falta w', 'ana', 'update', 'users/ana', false, upd({ photo: sin(foto(), 'w') }));
c('foto · photo como texto se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: 'AAAA' }));
c('foto · photo como lista se rechaza', 'ana', 'update', 'users/ana', false, upd({ photo: [] }));
c('foto · al crear el perfil con una foto válida', 'ana', 'create', 'users/ana', true, { datos: perfil({ photo: foto() }) });
c('foto · al crear el perfil con una foto enorme', 'ana', 'create', 'users/ana', false, { datos: perfil({ photo: foto({ data: 'A'.repeat(120001) }) }) });
c('foto · otro estudiante NO cambia la foto de ana', 'beto', 'update', 'users/ana', false, upd({ photo: foto() }));
c('foto · sin sesión NO cambia la foto', 'anon', 'update', 'users/ana', false, upd({ photo: foto() }));
c('foto · el dueño lee su perfil con foto', 'ana', 'get', 'users/ana', true, { siembra: [{ ruta: 'users/ana', datos: perfil({ photo: foto() }) }] });
c('foto · otro estudiante NO lee el perfil con foto', 'beto', 'get', 'users/ana', false, { siembra: [{ ruta: 'users/ana', datos: perfil({ photo: foto() }) }] });
c('foto · sin sesión NO lee el perfil con foto', 'anon', 'get', 'users/ana', false, { siembra: [{ ruta: 'users/ana', datos: perfil({ photo: foto() }) }] });
c('foto · NO se puede listar perfiles con foto', 'beto', 'list', 'users', false, { siembra: [{ ruta: 'users/ana', datos: perfil({ photo: foto() }) }] });
c('foto · el dueño reemplaza la foto por otra válida', 'ana', 'update', 'users/ana', true, { siembra: [{ ruta: 'users/ana', datos: perfil({ photo: foto() }) }], cambios: { photo: foto({ type: 'image/jpeg', w: 256, h: 256 }), updatedAt: '@ts' } });
c('foto · cambiar solo el nombre con foto ya guardada sigue permitido', 'ana', 'update', 'users/ana', true, { siembra: [{ ruta: 'users/ana', datos: perfil({ photo: foto() }) }], cambios: { displayName: 'Ana M.', updatedAt: '@ts' } });
c('foto · no existe una ruta de fotos fuera del perfil (users/ana/photo/avatar)', 'ana', 'create', 'users/ana/photo/avatar', false, { datos: sobre('avatar') });
c('perfil · NO se puede agregar admin al actualizar', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { admin: true, updatedAt: '@ts' } });
c('perfil · NO se puede cambiar el correo', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { email: 'otro@example.com', updatedAt: '@ts' } });
c('perfil · NO se puede cambiar createdAt', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { createdAt: '@fecha0', updatedAt: '@ts' } });
c('perfil · actualizar sin renovar updatedAt', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { career: 'Medicina' } });
c('perfil · actualizar con updatedAt del cliente', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { career: 'Medicina', updatedAt: '@fecha0' } });
c('perfil · actualizar con tipos incorrectos', 'ana', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { displayName: 12, updatedAt: '@ts' } });
c('perfil · otro estudiante NO actualiza', 'beto', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { career: 'x', updatedAt: '@ts' } });
c('perfil · sin sesión NO actualiza', 'anon', 'update', 'users/ana', false, { siembra: [PERFIL_ANA], cambios: { career: 'x', updatedAt: '@ts' } });
c('perfil · reemplazar el perfil con setDoc cambia createdAt: se rechaza (carrera entre dispositivos)', 'ana', 'set', 'users/ana', false, { siembra: [PERFIL_ANA], datos: perfil() });
c('perfil · el dueño borra su perfil', 'ana', 'delete', 'users/ana', true, { siembra: [PERFIL_ANA] });
c('perfil · otro estudiante NO borra el perfil', 'beto', 'delete', 'users/ana', false, { siembra: [PERFIL_ANA] });
c('perfil · sin sesión NO borra el perfil', 'anon', 'delete', 'users/ana', false, { siembra: [PERFIL_ANA] });

/* ---------- registros del estudiante (8 colecciones) ---------- */
for (const col of COLECCIONES) {
  const r = id => `users/ana/${col}/${id}`;
  const s1 = SOBRE_S1(col);
  c(`${col} · el dueño crea un registro válido`, 'ana', 'create', r('s1'), true, { datos: sobre('s1') });
  c(`${col} · el dueño crea un borrado lógico (deleted:true, data vacío)`, 'ana', 'create', r('s1'), true, { datos: sobre('s1', { deleted: true, data: {} }) });
  c(`${col} · el dueño reescribe con setDoc (crea o reemplaza)`, 'ana', 'set', r('s1'), true, { siembra: [s1], datos: sobre('s1', { data: { n: 2 } }) });
  c(`${col} · el dueño lee un registro`, 'ana', 'get', r('s1'), true, { siembra: [s1] });
  c(`${col} · el dueño lista la colección`, 'ana', 'list', `users/ana/${col}`, true, { siembra: [s1] });
  c(`${col} · el dueño actualiza con updatedAt nuevo`, 'ana', 'update', r('s1'), true, { siembra: [s1], cambios: { data: { n: 3 }, updatedAt: '@ts' } });
  c(`${col} · el dueño elimina`, 'ana', 'delete', r('s1'), true, { siembra: [s1] });
  c(`${col} · otro estudiante NO lee`, 'beto', 'get', r('s1'), false, { siembra: [s1] });
  c(`${col} · otro estudiante NO lista`, 'beto', 'list', `users/ana/${col}`, false, { siembra: [s1] });
  c(`${col} · otro estudiante NO crea`, 'beto', 'create', r('s2'), false, { datos: sobre('s2') });
  c(`${col} · otro estudiante NO modifica`, 'beto', 'update', r('s1'), false, { siembra: [s1], cambios: { data: { n: 9 }, updatedAt: '@ts' } });
  c(`${col} · otro estudiante NO borra`, 'beto', 'delete', r('s1'), false, { siembra: [s1] });
  c(`${col} · sin sesión NO lee`, 'anon', 'get', r('s1'), false, { siembra: [s1] });
  c(`${col} · sin sesión NO lista`, 'anon', 'list', `users/ana/${col}`, false, { siembra: [s1] });
  c(`${col} · sin sesión NO escribe`, 'anon', 'create', r('s2'), false, { datos: sobre('s2') });
  c(`${col} · el id del sobre debe ser el del documento`, 'ana', 'create', r('s1'), false, { datos: sobre('otro') });
  c(`${col} · NO admite campos extra en el sobre`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { role: 'admin' }) });
  c(`${col} · falta deleted`, 'ana', 'create', r('s1'), false, { datos: sin(sobre('s1'), 'deleted') });
  c(`${col} · falta data`, 'ana', 'create', r('s1'), false, { datos: sin(sobre('s1'), 'data') });
  c(`${col} · falta schemaVersion`, 'ana', 'create', r('s1'), false, { datos: sin(sobre('s1'), 'schemaVersion') });
  c(`${col} · falta updatedAt`, 'ana', 'create', r('s1'), false, { datos: sin(sobre('s1'), 'updatedAt') });
  c(`${col} · schemaVersion como texto`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { schemaVersion: '1' }) });
  c(`${col} · schemaVersion 0`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { schemaVersion: 0 }) });
  c(`${col} · deleted como texto`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { deleted: 'no' }) });
  c(`${col} · data como lista`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { data: [1] }) });
  c(`${col} · data como texto`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { data: 'x' }) });
  c(`${col} · updatedAt del cliente`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { updatedAt: '@fecha0' }) });
  c(`${col} · actualizar sin renovar updatedAt`, 'ana', 'update', r('s1'), false, { siembra: [s1], cambios: { data: { n: 4 } } });
  c(`${col} · NO se puede cambiar el id en una actualización`, 'ana', 'update', r('s1'), false, { siembra: [s1], cambios: { id: 'otro', updatedAt: '@ts' } });
  /* «comparar y cambiar» del motor v2: rev (revisión) y device (dispositivo) */
  const r1 = { ruta: `users/ana/${col}/s1`, datos: sobre('s1', { rev: 1, device: 'd-aaaaaaaaaaaa' }) };
  c(`${col} · v2: crea con rev 1 y device`, 'ana', 'create', r('s1'), true, { datos: sobre('s1', { rev: 1, device: 'd-aaaaaaaaaaaa' }) });
  c(`${col} · v2: crea con rev 2 (no es la primera revisión)`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: 2, device: 'd-a' }) });
  c(`${col} · v2: crea con rev 0`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: 0, device: 'd-a' }) });
  c(`${col} · v2: rev como texto`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: '1', device: 'd-a' }) });
  c(`${col} · v2: rev decimal`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: 1.5, device: 'd-a' }) });
  c(`${col} · v2: device vacío`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: 1, device: '' }) });
  c(`${col} · v2: device de 41 caracteres`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: 1, device: 'x'.repeat(41) }) });
  c(`${col} · v2: device como número`, 'ana', 'create', r('s1'), false, { datos: sobre('s1', { rev: 1, device: 5 }) });
  c(`${col} · v2: actualiza con la revisión siguiente (2 sobre 1)`, 'ana', 'set', r('s1'), true, { siembra: [r1], datos: sobre('s1', { rev: 2, device: 'd-b', data: { n: 2 } }) });
  c(`${col} · v2: actualiza repitiendo la revisión (otro dispositivo escribió antes)`, 'ana', 'set', r('s1'), false, { siembra: [r1], datos: sobre('s1', { rev: 1, device: 'd-b', data: { n: 2 } }) });
  c(`${col} · v2: actualiza saltando una revisión`, 'ana', 'set', r('s1'), false, { siembra: [r1], datos: sobre('s1', { rev: 3, device: 'd-b' }) });
  c(`${col} · v2: la lápida también sube de revisión`, 'ana', 'set', r('s1'), true, { siembra: [r1], datos: sobre('s1', { rev: 2, device: 'd-b', deleted: true, data: {} }) });
  c(`${col} · v2: la lápida repitiendo la revisión se rechaza`, 'ana', 'set', r('s1'), false, { siembra: [r1], datos: sobre('s1', { rev: 1, device: 'd-b', deleted: true, data: {} }) });
  c(`${col} · v2: un documento anterior al motor (sin rev) acepta rev 1`, 'ana', 'set', r('s1'), true, { siembra: [s1], datos: sobre('s1', { rev: 1, device: 'd-b' }) });
  c(`${col} · v2: un documento anterior al motor (sin rev) NO acepta rev 2`, 'ana', 'set', r('s1'), false, { siembra: [s1], datos: sobre('s1', { rev: 2, device: 'd-b' }) });
  c(`${col} · v2: beto NO escribe revisiones en el árbol de ana`, 'beto', 'set', r('s1'), false, { siembra: [r1], datos: sobre('s1', { rev: 2, device: 'd-b' }) });
  c(`${col} · id de 80 caracteres (límite)`, 'ana', 'create', r('x'.repeat(80)), true, { datos: sobre('x'.repeat(80)) });
  c(`${col} · id de 81 caracteres`, 'ana', 'create', r('x'.repeat(81)), false, { datos: sobre('x'.repeat(81)) });
  c(`${col} · id con punto`, 'ana', 'create', r('a.b'), false, { datos: sobre('a.b') });
  c(`${col} · id con espacio`, 'ana', 'create', r('a b'), false, { datos: sobre('a b') });
  c(`${col} · id con acento`, 'ana', 'create', r('añ'), false, { datos: sobre('añ') });
  c(`${col} · id con guiones (formato UUID)`, 'ana', 'create', r('0b9c1a6e-4f2d-4c3a-9d1e-5a7b8c9d0e1f'), true, { datos: sobre('0b9c1a6e-4f2d-4c3a-9d1e-5a7b8c9d0e1f') });
}
c('registros · id con prefijo acad- y hist- (formato real de UniTrack)', 'ana', 'create', 'users/ana/tasks/acad-0b9c1a6e', true, { datos: sobre('acad-0b9c1a6e') });
c('registros · un uid cualquiera en la ruta no da acceso (beto escribe en su propio árbol)', 'beto', 'create', 'users/beto/subjects/s1', true, { datos: sobre('s1') });
c('registros · beto NO escribe en el árbol de ana aunque el sobre sea válido', 'beto', 'create', 'users/ana/subjects/s1', false, { datos: sobre('s1') });

/* ---------- colecciones no autorizadas ---------- */
for (const col of ['admins', 'users', 'roles', 'secretos', 'subjectsX']) {
  c(`desconocida · users/ana/${col}: el dueño NO lee`, 'ana', 'get', `users/ana/${col}/x`, false, { siembra: [{ ruta: `users/ana/${col}/x`, datos: sobre('x') }] });
  c(`desconocida · users/ana/${col}: el dueño NO lista`, 'ana', 'list', `users/ana/${col}`, false);
  c(`desconocida · users/ana/${col}: el dueño NO crea`, 'ana', 'create', `users/ana/${col}/x`, false, { datos: sobre('x') });
}
c('desconocida · subcolección de segundo nivel NO se puede crear', 'ana', 'create', 'users/ana/subjects/s1/extra/x', false, { datos: sobre('x') });
c('desconocida · colección raíz admins: NO se lee', 'ana', 'get', 'admins/ana', false, { siembra: [{ ruta: 'admins/ana', datos: { admin: true } }] });
c('desconocida · colección raíz admins: NO se crea (hacerse administrador)', 'ana', 'create', 'admins/ana', false, { datos: { admin: true } });
c('desconocida · colección raíz cualquiera NO se lista', 'ana', 'list', 'cualquierCosa', false);
c('desconocida · colección raíz config NO se escribe', 'ana', 'create', 'config/app', false, { datos: { x: 1 } });
c('desconocida · sin sesión tampoco', 'anon', 'get', 'config/app', false, { siembra: [{ ruta: 'config/app', datos: { x: 1 } }] });

/* ---------- datos institucionales: lectura con sesión, nunca escritura ---------- */
for (const col of INSTITUCIONALES) {
  const sd = { ruta: `${col}/2026`, datos: { titulo: 'x' } };
  c(`institucional · ${col}: un estudiante lee`, 'ana', 'get', `${col}/2026`, true, { siembra: [sd] });
  c(`institucional · ${col}: un estudiante lista`, 'ana', 'list', col, true, { siembra: [sd] });
  c(`institucional · ${col}: sin sesión NO lee`, 'anon', 'get', `${col}/2026`, false, { siembra: [sd] });
  c(`institucional · ${col}: sin sesión NO lista`, 'anon', 'list', col, false, { siembra: [sd] });
  c(`institucional · ${col}: un estudiante NO crea`, 'ana', 'create', `${col}/nuevo`, false, { datos: { titulo: 'y' } });
  c(`institucional · ${col}: un estudiante NO modifica`, 'ana', 'update', `${col}/2026`, false, { siembra: [sd], cambios: { titulo: 'z' } });
  c(`institucional · ${col}: un estudiante NO reemplaza`, 'ana', 'set', `${col}/2026`, false, { siembra: [sd], datos: { titulo: 'z' } });
  c(`institucional · ${col}: un estudiante NO borra`, 'ana', 'delete', `${col}/2026`, false, { siembra: [sd] });
  c(`institucional · ${col}: sin sesión NO escribe`, 'anon', 'create', `${col}/nuevo`, false, { datos: { titulo: 'y' } });
}
c('institucional · documentos anidados: se leen', 'ana', 'get', 'institutionalCalendar/2026/eventos/e1', true, { siembra: [{ ruta: 'institutionalCalendar/2026/eventos/e1', datos: { x: 1 } }] });
c('institucional · documentos anidados: NO se escriben', 'ana', 'create', 'institutionalCalendar/2026/eventos/e1', false, { datos: { x: 1 } });
c('institucional · el pensum personal NO está en la colección institucional pensums', 'ana', 'create', 'pensums/mio', false, { datos: sobre('mio') });
