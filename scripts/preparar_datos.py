"""Junta las rutas de cada ciudad en data/<ciudad>.json y data/ciudades.json para el mapa web.

Uso: python preparar_datos.py <torreon_rutas.json> <carpeta_osm> <carpeta_data>
- torreon_rutas.json: el rutas.json de Sistema_Web (Muévete por Torreón).
- carpeta_osm: monterrey.json, juarez.json, campeche.json de osm_rutas.py (OpenStreetMap).
Formato de salida por trazo: {ruta, ramal, sentido, km, nota, c: [[[lon,lat],...], ...]}
"""
import json, sys, os

torreon_src, osm_dir, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)


def bounds(feats):
    xs = [p[0] for f in feats for l in f["c"] for p in l]
    ys = [p[1] for f in feats for l in f["c"] for p in l]
    return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


ciudades = []

# Torreón: Muévete por Torreón
t = [f for f in json.load(open(torreon_src, encoding="utf-8")) if f.get("vigente", True)]
tor = [{"ruta": f["ruta"], "ramal": f["ramal"], "sentido": f["sentido"], "km": f["km"],
        "nota": f.get("nota", ""), "c": [f["c"]]} for f in t]
ciudades.append({"id": "torreon", "nombre": "Torreón", "estado": "Coahuila",
                 "fuente": "Muévete por Torreón (datos al 14 dic 2026)",
                 "completo": True, "bounds": bounds(tor), "n": len({f["ruta"] for f in tor})})
json.dump(tor, open(f"{out}/torreon.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

OSM = [("monterrey", "Monterrey", "Nuevo León"), ("juarez", "Cd. Juárez", "Chihuahua"), ("campeche", "Campeche", "Campeche")]
for cid, nombre, estado in OSM:
    src = json.load(open(f"{osm_dir}/{cid}.json", encoding="utf-8"))
    feats = []
    for f in src:
        # Tramos sueltos de pocos km (p. ej. el mapeo de la UDEM en Monterrey) no son rutas completas
        if "udem" in f["nombre"].lower() or f["km"] < 3:
            continue
        nota = f"Red: {f['red']}" if f.get("red") else ""
        feats.append({"ruta": f["ruta"], "ramal": "", "sentido": f["sentido"], "km": f["km"],
                      "nota": nota, "c": f["c"]})
    json.dump(feats, open(f"{out}/{cid}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ciudades.append({"id": cid, "nombre": nombre, "estado": estado,
                     "fuente": "OpenStreetMap (incompleto)", "completo": False,
                     "bounds": bounds(feats), "n": len({f["ruta"] for f in feats})})
    print(nombre, len(feats), "trazos,", len({f["ruta"] for f in feats}), "rutas")

json.dump(ciudades, open(f"{out}/ciudades.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("Torreón", len(tor), "trazos")
