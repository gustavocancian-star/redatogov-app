/* Avisos do Gold TFM no sistema (Windows, Android). Nao guarda paginas nem precos: nada antigo e mostrado como atual. */
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (ev) { ev.waitUntil(self.clients.claim()); });
self.addEventListener('notificationclick', function (ev) {
  ev.notification.close();
  ev.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (abas) {
    var painel = abas.filter(function (c) { return new URL(c.url).pathname === '/'; })[0];
    if (!painel) return self.clients.openWindow('/#alertas');
    painel.postMessage({ abrir: 'alertas' });
    return painel.focus();
  }));
});
