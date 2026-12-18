// Servidor propio: sirve el mapa (index.html + data/) y el intermediario de Kronh en /api.
// Requiere Node.js 20 o superior. Sin dependencias externas.
//
//   node --env-file=.env server.mjs
//
// Variables (archivo .env junto a este, ver .env.ejemplo):
//   PORT          puerto (8080 por omisión)
//   KRONH_USER    usuario de Kronh de solo consulta   (secreto)
//   KRONH_PASS    contraseña de ese usuario           (secreto)
//   KRONH_BASE    URL de la API de Kronh
//   CADA          segundos que se reutiliza una consulta a Kronh (10)
//   MAX_MIN       minutos sin reportar para ocultar una unidad (15)
//   ALLOWED_ORIGINS  otros sitios que pueden leer /api (opcional, separados por coma)

import http from "node:http";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PORT = Number(process.env.PORT) || 8080;

// Caché en memoria con la misma forma que la de Cloudflare (caches.default)
const store = new Map();
globalThis.caches = {
  default: {
    async match(req) {
      const e = store.get(req.url);
      if (!e || Date.now() > e.exp) { store.delete(req.url); return undefined; }
      return new Response(e.body, { status: e.status, headers: e.headers });
    },
    async put(req, res) {
      const age = Number(/max-age=(\d+)/.exec(res.headers.get("Cache-Control") || "")?.[1] || 0);
      store.set(req.url, { body: await res.arrayBuffer(), status: res.status, headers: [...res.headers], exp: Date.now() + age * 1000 });
    },
  },
};
const worker = (await import("../kronh-proxy/worker.js")).default;
const env = {
  KRONH_USER: process.env.KRONH_USER, KRONH_PASS: process.env.KRONH_PASS,
  KRONH_BASE: process.env.KRONH_BASE || "https://developer2.kronh.com/KRONHApi",
  CADA: process.env.CADA || "10", MAX_MIN: process.env.MAX_MIN || "15",
  ALLOWED_ORIGINS: process.env.ALLOWED_ORIGINS || "",
};

const TIPOS = { ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon" };

// Solo se publica el mapa: index.html y la carpeta data/. Nada más del disco.
function archivoPublico(urlPath) {
  let p = decodeURIComponent(urlPath.split("?")[0]);
  if (p === "/" || p === "") p = "/index.html";
  const abs = path.resolve(ROOT, "." + p);
  const ok = abs === path.join(ROOT, "index.html") || abs.startsWith(path.join(ROOT, "data") + path.sep);
  return ok ? abs : null;
}

const server = http.createServer(async (req, res) => {
  try {
    const u = new URL(req.url, `http://${req.headers.host || "localhost"}`);
    if (u.pathname.startsWith("/api/")) {
      const r = await worker.fetch(new Request("http://interno" + u.pathname.slice(4) + u.search, { method: req.method, headers: req.headers.origin ? { Origin: req.headers.origin } : {} }), env, { waitUntil: p => p });
      res.writeHead(r.status, Object.fromEntries(r.headers));
      return res.end(Buffer.from(await r.arrayBuffer()));
    }
    if (req.method !== "GET" && req.method !== "HEAD") { res.writeHead(405); return res.end(); }
    const f = archivoPublico(u.pathname);
    if (!f || !(await stat(f).catch(() => null))?.isFile()) { res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" }); return res.end("No encontrado"); }
    const body = await readFile(f);
    res.writeHead(200, {
      "Content-Type": TIPOS[path.extname(f)] || "application/octet-stream",
      "Cache-Control": f.endsWith("index.html") || f.endsWith("envivo.json") ? "no-cache" : "public, max-age=3600",
      "X-Content-Type-Options": "nosniff",
    });
    res.end(req.method === "HEAD" ? undefined : body);
  } catch (e) {
    console.error(e);
    res.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" }); res.end("Error del servidor");
  }
});
server.listen(PORT, () => {
  console.log(`Mapa de rutas en http://localhost:${PORT}`);
  console.log(env.KRONH_USER && env.KRONH_PASS ? "Kronh: credenciales cargadas" : "Kronh: SIN credenciales (los camiones en vivo no funcionarán)");
});
