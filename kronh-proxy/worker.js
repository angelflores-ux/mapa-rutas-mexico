// Intermediario entre el mapa público y la API de Kronh (Cloudflare Worker).
//
// Por qué existe: el mapa es una página pública. Si tuviera el usuario, la
// contraseña o el Token de Kronh, cualquiera podría verlos. Este Worker los
// guarda como secretos, consulta Kronh del lado del servidor y entrega al mapa
// solo lo mínimo: ruta, unidad, posición, velocidad, rumbo y antigüedad.
//
// Secretos (se cargan en Cloudflare, nunca en el código):
//   KRONH_USER, KRONH_PASS
// Variables (wrangler.toml):
//   KRONH_BASE        URL base de la API, sin "/" al final
//   ALLOWED_ORIGINS   sitios que pueden leer los datos, separados por coma
//   CADA              segundos que se reutiliza una consulta (mínimo 5)
//   MAX_MIN           minutos sin reportar para dejar de mostrar una unidad
//
// Rutas del Worker:
//   GET /vehiculos  -> { actualizado, vehiculos:[{id,ruta,lat,lng,vel,rumbo,hace}] }
//   GET /rutas      -> rutas de Kronh vistas ahora, con cuántas unidades (para emparejar)
//   GET /salud      -> { ok, login } para revisar la conexión

let token = null, tokenAt = 0;
const TOKEN_TTL = 30 * 60 * 1000; // vuelve a iniciar sesión cada 30 min

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    const origin = req.headers.get("Origin") || "";
    const allowed = (env.ALLOWED_ORIGINS || "").split(",").map(s => s.trim()).filter(Boolean);
    const cors = {
      "Access-Control-Allow-Origin": allowed.includes(origin) ? origin : (allowed[0] || ""),
      "Access-Control-Allow-Methods": "GET, OPTIONS",
      "Vary": "Origin",
    };
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (req.method !== "GET") return json({ error: "Método no permitido" }, 405, cors);

    try {
      if (url.pathname === "/vehiculos") return await cached(req, env, ctx, cors, "vehiculos", () => vehiculos(env));
      if (url.pathname === "/rutas") return await cached(req, env, ctx, cors, "rutas", () => rutas(env));
      if (url.pathname === "/salud") {
        if (!env.KRONH_USER || !env.KRONH_PASS) return json({ ok: false, login: "Faltan los secretos KRONH_USER y KRONH_PASS" }, 200, cors);
        await getToken(env, true);
        return json({ ok: true, login: "correcto" }, 200, cors);
      }
      return json({ error: "No encontrado", usa: ["/vehiculos", "/rutas", "/salud"] }, 404, cors);
    } catch (e) {
      // Nunca regresa detalles de Kronh ni credenciales al público
      console.log("Error:", e && e.message);
      return json({ error: "No se pudo consultar Kronh en este momento" }, 502, cors);
    }
  },
};

async function cached(req, env, ctx, cors, key, fn) {
  const cada = Math.max(5, Number(env.CADA) || 10);
  const cache = caches.default;
  const ck = new Request(`https://kronh-cache.local/${key}`);
  let res = await cache.match(ck);
  if (!res) {
    const body = await fn();
    res = new Response(JSON.stringify(body), {
      headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": `public, max-age=${cada}` },
    });
    ctx.waitUntil(cache.put(ck, res.clone()));
  }
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(cors)) out.headers.set(k, v);
  out.headers.set("Cache-Control", `public, max-age=${cada}`);
  return out;
}

async function getToken(env, force = false) {
  if (!force && token && Date.now() - tokenAt < TOKEN_TTL) return token;
  const u = `${base(env)}/api/Login?user=${encodeURIComponent(env.KRONH_USER)}&password=${encodeURIComponent(env.KRONH_PASS)}`;
  const r = await fetch(u, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(`Login HTTP ${r.status}`);
  const j = await r.json();
  const t = j && j.User && j.User.Token;
  if (!j.Status || !t) throw new Error(`Login rechazado (Code ${j && j.Code})`);
  token = t; tokenAt = Date.now();
  return token;
}

// Llama a Kronh con el Token; si caducó, inicia sesión otra vez y reintenta una vez
async function kronh(env, path) {
  for (let intento = 0; intento < 2; intento++) {
    const t = await getToken(env, intento > 0);
    const sep = path.includes("?") ? "&" : "?";
    const r = await fetch(`${base(env)}/${path}${sep}Token=${encodeURIComponent(t)}`, { headers: { Accept: "application/json" } });
    if (r.status === 401 || r.status === 403) continue;
    if (!r.ok) throw new Error(`${path.split("?")[0]} HTTP ${r.status}`);
    const j = await r.json();
    if (j && j.Status === false && intento === 0) continue; // token vencido
    return j;
  }
  throw new Error("Kronh rechazó el Token");
}

const base = env => (env.KRONH_BASE || "https://developer2.kronh.com/KRONHApi").replace(/\/+$/, "");

function lista(j) {
  if (Array.isArray(j)) return j;
  for (const k of ["Vehicles", "vehicles", "Data", "data", "Result", "result", "Items", "items"]) if (Array.isArray(j && j[k])) return j[k];
  return [];
}
// Lee un campo sin importar mayúsculas/minúsculas
function campo(o, ...nombres) {
  const m = {};
  for (const k in o) m[k.toLowerCase()] = o[k];
  for (const n of nombres) { const v = m[n.toLowerCase()]; if (v !== undefined && v !== null && v !== "") return v; }
  return null;
}
function segundosDesde(v) {
  if (v === null) return null;
  const s = String(v);
  const ms = /^\/Date\((\d+)/.exec(s) ? Number(/^\/Date\((\d+)/.exec(s)[1]) : Date.parse(s);
  return Number.isFinite(ms) ? Math.max(0, Math.round((Date.now() - ms) / 1000)) : null;
}
async function hash(s) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(s)));
  return [...new Uint8Array(d)].slice(0, 4).map(b => b.toString(16).padStart(2, "0")).join("");
}

async function vehiculos(env) {
  const maxSeg = (Number(env.MAX_MIN) || 15) * 60;
  const vs = lista(await kronh(env, "Transit/GetVehicles"));
  const out = [];
  for (const v of vs) {
    const lat = Number(campo(v, "Latitude", "Lat", "Latitud"));
    const lng = Number(campo(v, "Longitude", "Lng", "Lon", "Longitud"));
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || (lat === 0 && lng === 0)) continue;
    const hace = segundosDesde(campo(v, "LastReport", "LastReportDate", "GPSDate", "Fecha", "Date"));
    if (hace !== null && hace > maxSeg) continue;
    const alias = campo(v, "Alias", "Economico", "NoEconomico");
    const vid = campo(v, "VehicleID", "Vehicle_ID", "Id");
    out.push({
      // Número económico si existe; si no, una clave corta que no revela el ID interno
      id: alias ? String(alias) : "u" + await hash(vid ?? `${lat},${lng}`),
      ruta: String(campo(v, "RouteID", "Route", "Ruta", "RouteName") ?? ""),
      lat: Math.round(lat * 1e5) / 1e5,
      lng: Math.round(lng * 1e5) / 1e5,
      vel: Math.round(Number(campo(v, "Speed", "Velocidad")) || 0),
      rumbo: Math.round(Number(campo(v, "Course", "Heading", "Rumbo")) || 0),
      hace,
    });
  }
  return { actualizado: new Date().toISOString(), vehiculos: out };
}

async function rutas(env) {
  const { vehiculos: vs } = await vehiculos(env);
  const c = {};
  for (const v of vs) c[v.ruta] = (c[v.ruta] || 0) + 1;
  return { rutas: Object.entries(c).map(([ruta, unidades]) => ({ ruta, unidades })).sort((a, b) => a.ruta.localeCompare(b.ruta, "es", { numeric: true })) };
}

function json(o, status, headers) {
  return new Response(JSON.stringify(o), { status, headers: { ...headers, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
}
