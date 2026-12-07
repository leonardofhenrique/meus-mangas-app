// Guarda a tela "Ligando o painel…" para quando o Python estiver desligado.
// Se abrir o app (menu Iniciar / barra de tarefas) sem o painel ligado, em vez de
// "não foi possível acessar" aparece essa tela, que liga o painel pelo link meusmangas://.
const CACHE = 'meus-mangas-v1';
const GUARDAR = ['/ligando.html', '/icone/icone_128.png?v=3'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(GUARDAR)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.mode === 'navigate') {
    // abrir o painel: tenta o Python; se estiver desligado, mostra a tela de ligar
    e.respondWith(fetch(req).catch(() => caches.match('/ligando.html')));
  } else if (new URL(req.url).pathname.startsWith('/icone/')) {
    e.respondWith(fetch(req).catch(() => caches.match(req, { ignoreSearch: false })));
  }
});
