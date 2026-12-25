// Direct play test v0.1.0: answers <video> range requests with bytes the page gets from the PC (WebRTC data channel)
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url);
  if (u.origin === location.origin && u.pathname.includes('/dp-media/')) e.respondWith(media(e));
});
async function media(e) {
  const client = await self.clients.get(e.clientId);
  if (!client) return new Response('no page', { status: 503 });
  const m = /bytes=(\d+)-(\d*)/.exec(e.request.headers.get('range') || '') || [0, '0', ''];
  const r = await new Promise((done) => {
    const ch = new MessageChannel();
    ch.port1.onmessage = (ev) => done(ev.data);
    client.postMessage({ t: 'range', start: +m[1], end: m[2] ? +m[2] : null }, [ch.port2]);
  });
  if (!r.ok) return new Response(r.error || 'error', { status: r.status || 503 });
  return new Response(r.buf, { status: 206, headers: {
    'Content-Type': r.type, 'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store',
    'Content-Length': String(r.buf.byteLength), 'Content-Range': `bytes ${r.start}-${r.start + r.buf.byteLength - 1}/${r.total}`,
  } });
}
