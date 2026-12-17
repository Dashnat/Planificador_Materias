import { S } from './fake-state.js';

export function initializeApp(options) {
  S.inits++;
  const app = { name: '[DEFAULT]', options };
  S.apps.push(app);
  return app;
}
export const getApps = () => S.apps.slice();
export const getApp = () => S.apps[0];
