const { readdirSync, readFileSync, writeFileSync } = require("node:fs");
const { join } = require("node:path");
const { createHash } = require("node:crypto");
const { crc32, deflateSync } = require("node:zlib");

function chunk(name, data) {
  const type = Buffer.from(name);
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([type, data])));
  return Buffer.concat([length, type, data, crc]);
}
for (const size of [192, 512]) {
  const pixels = Buffer.alloc(size * (size * 3 + 1));
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const a = x / size, b = y / size;
      const white = b > .18 && b < .82 && ((a > .18 && a < .47) || (a > .54 && a < .82 && (b < .47 || b > .54)));
      const index = y * (size * 3 + 1) + 1 + x * 3;
      pixels.set(white ? [255, 255, 255] : [29, 78, 216], index);
    }
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 2, 0, 0, 0], 8);
  writeFileSync(join("dist", "icon-" + size + ".png"), Buffer.concat([
    Buffer.from([137,80,78,71,13,10,26,10]), chunk("IHDR", header),
    chunk("IDAT", deflateSync(pixels)), chunk("IEND", Buffer.alloc(0)),
  ]));
}
const files = [
  "index.html", "manifest.webmanifest", "icon.svg", "icon-192.png", "icon-512.png",
  ...readdirSync("dist/assets").filter(x => /\.(js|css)$/.test(x)).map(x => "assets/" + x),
].sort();
const hash = createHash("sha256");
for (const file of files) hash.update(file).update(readFileSync(join("dist", file)));
const version = hash.digest("hex").slice(0, 20);
writeFileSync("dist/sw.js", `const CACHE = "document-reviewer-pwa-${version}";
const SCOPE = self.registration.scope;
const ASSETS = ${JSON.stringify(files)}.map(path => new URL(path, SCOPE).href);
const INDEX = new URL("index.html", SCOPE).href;
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(ASSETS)));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("document-reviewer-pwa-") && key !== CACHE).map(key => caches.delete(key)))));
});
self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.search || url.origin !== self.location.origin) return;
  const key = request.mode === "navigate" && url.href === SCOPE ? INDEX : url.href;
  if (!ASSETS.includes(key)) return;
  event.respondWith(caches.open(CACHE).then(cache => cache.match(key)).then(hit => hit || fetch(request)));
});
`);
