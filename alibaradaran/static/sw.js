// فقط برای نمایش صفحهٔ «اتصال قطع/کند است» هنگام شکست باز شدن صفحه. هیچ صفحهٔ دیگری کش نمی‌شود.
var CACHE = "offline-v1", OFFLINE = "/offline", TIMEOUT = 30000;
self.addEventListener("install", function (e) {
  e.waitUntil((async function () {
    var c = await caches.open(CACHE), r = await fetch(OFFLINE, { cache: "reload" });
    await c.put(OFFLINE, r.clone());
    var t = await r.text(), m = t.match(/(?:href|src)="\/static\/[^"]+"/g) || [];
    await Promise.all(m.map(function (x) { return c.add(x.replace(/^[^"]+"|"$/g, "")).catch(function () {}); }));
    await self.skipWaiting();
  })().catch(function () {}));
});
self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (ks) { return Promise.all(ks.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); })); }).then(function () { return self.clients.claim(); }));
});
self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.mode !== "navigate" || req.method !== "GET") return;
  var u = new URL(req.url);
  if (u.origin !== location.origin || /\.(pdf|xlsx|csv|zip)$/i.test(u.pathname) || /(export|download|dl=|^\/admin|^\/api|^\/offline)/i.test(u.pathname + u.search)) return;
  e.respondWith(
    Promise.race([fetch(req), new Promise(function (_, rej) { setTimeout(rej, TIMEOUT); })])
      .catch(function () { return caches.match(OFFLINE).then(function (r) { return r || Response.error(); }); })
  );
});
