"""Descarga rutas de transporte de OpenStreetMap (Overpass) y las convierte al formato del mapa.

Uso: python osm_rutas.py <carpeta_salida>
Genera <ciudad>.json con [{ruta, ramal, sentido, nombre, km, red, c:[[ [lon,lat],... ], ...]}]
"""
import json, math, sys, time, urllib.parse, urllib.request

OUT = sys.argv[1]
SERVERS = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",

           "https://overpass.private.coffee/api/interpreter"]
CITIES = {
    "monterrey": "25.4,-100.6,26.0,-100.0",
    "juarez": "31.5,-106.6,31.8,-106.25",
    "campeche": "19.75,-90.65,19.92,-90.45",
}
# Redes de El Paso (EE. UU.) que caen en el recuadro de Juárez
EXCLUIR = ("sun metro", "el paso", "brio")


def overpass(q):
    data = urllib.parse.urlencode({"data": q}).encode()
    for i in range(6):
        srv = SERVERS[i % len(SERVERS)]
        try:
            req = urllib.request.Request(srv, data=data, headers={"User-Agent": "transit-map-research/1.0"})
            return json.loads(urllib.request.urlopen(req, timeout=200).read().decode("utf-8"))
        except Exception as e:
            print("  reintento", srv, e, flush=True)
            time.sleep(10 * (i + 1))
    raise SystemExit("Overpass no respondió")


def simplify(pts, tol=0.00004):
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    dmax, idx = 0, 0
    for i in range(1, len(pts) - 1):
        p = pts[i]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
        d = math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
        if d > dmax:
            dmax, idx = d, i
    if dmax <= tol:
        return [a, b]
    return simplify(pts[:idx + 1], tol)[:-1] + simplify(pts[idx:], tol)


def hav(a, b):
    R = 6371.0088
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    dp, dl = p2 - p1, math.radians(b[0] - a[0])
    return 2 * R * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def chain(ways):
    """Une los tramos en orden; empieza una línea nueva cuando no se tocan."""
    lines = []
    for w in ways:
        if len(w) < 2:
            continue
        if lines:
            cur = lines[-1]
            if cur[-1] == w[0]:
                cur.extend(w[1:]); continue
            if cur[-1] == w[-1]:
                cur.extend(w[-2::-1]); continue
        lines.append(list(w))
    return lines


for city, bbox in CITIES.items():
    print(city, flush=True)
    q = (f'[out:json][timeout:180];relation["type"="route"]["route"~"^(bus|trolleybus|subway|light_rail|tram)$"]({bbox});'
         "out geom;")
    d = overpass(q)
    feats = []
    for r in d["elements"]:
        t = r.get("tags", {})
        red = t.get("network") or t.get("operator") or ""
        if any(x in red.lower() for x in EXCLUIR):
            continue
        ways = [[(round(p["lon"], 6), round(p["lat"], 6)) for p in m["geometry"]]
                for m in r.get("members", []) if m.get("type") == "way" and m.get("geometry")
                and m.get("role", "") in ("", "forward", "backward", "main")]
        lines = [l for l in chain(ways) if len(l) > 1]
        if not lines:
            continue
        km = round(sum(hav(a, b) for l in lines for a, b in zip(l, l[1:])), 1)
        ref = t.get("ref", "").strip()
        name = t.get("name", "").strip() or ref or f"Ruta {r['id']}"
        modo = {"subway": "Metro", "light_rail": "Tren ligero", "tram": "Tranvía", "trolleybus": "Trolebús"}.get(t.get("route"), "")
        ruta = " ".join(x for x in [modo, ref] if x) or name
        if not ref and not modo:
            ruta = name
        sentido = " → ".join(x for x in [t.get("from"), t.get("to")] if x) or name
        feats.append({
            "ruta": ruta[:60], "ramal": red[:40], "sentido": sentido[:80], "nombre": name[:120], "km": km,
            "red": red, "osm": r["id"],
            "c": [[[round(x, 5), round(y, 5)] for x, y in simplify(l)] for l in lines],
        })
    json.dump(feats, open(f"{OUT}/{city}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(" ", len(feats), "trazos,", len({f["ruta"] for f in feats}), "rutas,", round(sum(f["km"] for f in feats)), "km", flush=True)
    time.sleep(5)
