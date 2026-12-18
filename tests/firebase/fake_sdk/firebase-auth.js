import { S, cargar, guardar, huella, error } from './fake-state.js';

export const browserLocalPersistence = { type: 'LOCAL' };

const usuario = uid => {
  const u = cargar('users', {})[uid];
  return u ? { uid: u.uid, email: u.email, displayName: u.displayName || '', emailVerified: false } : null;
};
/* Igual que Firebase real: el aviso de «sesión nueva» lleva al usuario TAL COMO ESTABA al crearse (sin nombre todavía); el nombre llega después, con updateProfile. */
const avisar = snap => {
  if (snap && S.current !== snap.uid) return; // aviso retrasado de una sesión que ya no existe (p. ej. de una prueba anterior)
  S.listeners.slice().forEach(f => f(snap !== undefined ? snap : (S.current ? usuario(S.current) : null)));
};

export function getAuth(app) {
  if (!S.auth) {
    if (S.current === undefined) S.current = cargar('session', null);
    S.auth = { app, get currentUser() { return S.current ? usuario(S.current) : null; } };
  }
  return S.auth;
}

export async function setPersistence() {}

export async function createUserWithEmailAndPassword(auth, correo, clave) {
  if (S.opts.offline) throw error('auth/network-request-failed');
  const email = String(correo).toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw error('auth/invalid-email');
  if (String(clave).length < 6) throw error('auth/weak-password');
  const us = cargar('users', {});
  if (Object.values(us).some(u => u.email === email)) throw error('auth/email-already-in-use');
  const uid = 'u' + (Object.keys(us).length + 1) + Math.random().toString(36).slice(2, 8);
  us[uid] = { uid, email, displayName: '', h: huella(clave) };
  guardar('users', us); S.current = uid; guardar('session', uid);
  const r = { user: usuario(uid) };
  const snap = usuario(uid);
  setTimeout(() => avisar(snap), 0);
  return r;
}

export async function updateProfile(user, cambios) {
  if (S.opts.updateProfileDemora) await new Promise(res => setTimeout(res, S.opts.updateProfileDemora));
  const us = cargar('users', {});
  if (us[user.uid]) { us[user.uid].displayName = cambios.displayName || ''; guardar('users', us); }
}

export async function signInWithEmailAndPassword(auth, correo, clave) {
  if (S.opts.offline) throw error('auth/network-request-failed');
  const email = String(correo).toLowerCase();
  const u = Object.values(cargar('users', {})).find(x => x.email === email);
  if (!u) throw error('auth/invalid-credential');
  if (u.h !== huella(clave)) throw error('auth/invalid-credential');
  S.current = u.uid; guardar('session', u.uid);
  setTimeout(avisar, 0);
  return { user: usuario(u.uid) };
}

export const EmailAuthProvider = { credential: (email, password) => ({ providerId: 'password', email: String(email).toLowerCase(), password }) };

/* Reautenticación: comprueba la contraseña actual (como Firebase) y deja constancia de que el inicio de sesión es reciente. */
export async function reauthenticateWithCredential(user, cred) {
  if (S.opts.offline) throw error('auth/network-request-failed');
  const u = cargar('users', {})[user && user.uid];
  if (!u || S.current !== u.uid) throw error('auth/user-token-expired');
  if (u.email !== cred.email || u.h !== huella(cred.password)) throw error('auth/invalid-credential');
  S.reautenticadoEn = Date.now();
}

const exigirLoginReciente = () => {
  if (S.opts.requiereLoginReciente && !(S.reautenticadoEn && Date.now() - S.reautenticadoEn < 300000)) throw error('auth/requires-recent-login');
};

export async function updatePassword(user, nueva) {
  if (S.opts.offline) throw error('auth/network-request-failed');
  exigirLoginReciente();
  if (String(nueva).length < 6) throw error('auth/weak-password');
  const us = cargar('users', {});
  if (!us[user.uid]) throw error('auth/user-token-expired');
  us[user.uid].h = huella(nueva); guardar('users', us);
}

export async function deleteUser(user) {
  if (S.opts.offline) throw error('auth/network-request-failed');
  exigirLoginReciente();
  if (S.opts.deleteUserFalla) throw error('auth/internal-error');
  const us = cargar('users', {});
  delete us[user.uid]; guardar('users', us);
  S.current = null; guardar('session', null);
  setTimeout(() => avisar(), 0);
}

export async function signOut() {
  S.current = null; guardar('session', null);
  setTimeout(avisar, 0);
}

export async function sendPasswordResetEmail(auth, correo) {
  if (S.opts.offline) throw error('auth/network-request-failed');
  const email = String(correo).toLowerCase();
  const existe = Object.values(cargar('users', {})).some(x => x.email === email);
  if (!existe && S.opts.resetThrowsNotFound) throw error('auth/user-not-found');
  S.resets.push({ email, existe });
}

export function onAuthStateChanged(auth, cb) {
  const f = u => cb(u);
  S.listeners.push(f);
  setTimeout(() => f(S.current ? usuario(S.current) : null), 0);
  return () => { const i = S.listeners.indexOf(f); if (i >= 0) S.listeners.splice(i, 1); };
}
