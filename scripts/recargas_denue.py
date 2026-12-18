"""Arma data/recargas.json con los puntos de recarga a partir del DENUE del INEGI.

Uso: python recargas_denue.py <denue_05.zip> <denue_19.zip> <salida.json>
Descarga los zip de https://www.inegi.org.mx/contenidos/masiva/denue/denue_<EE>_csv.zip
(05 = Coahuila, 19 = Nuevo León).

Cadenas por ciudad, las mismas que muestra gps-web.urbani.io/recarga:
- Torreón: OXXO, 7-Eleven, Six y Soriana (Urbani solo muestra Soriana; el usuario pidió agregar las demás).
- Monterrey (zona metropolitana): OXXO, 7-Eleven, Six y Soriana.
"""
import csv, io, json, re, sys, zipfile

z05, z19, out = sys.argv[1], sys.argv[2], sys.argv[3]


def rows(path):
    z = zipfile.ZipFile(path)
    name = next(i.filename for i in z.infolist() if "conjunto_de_datos" in i.filename and i.filename.endswith(".csv"))
    return list(csv.DictReader(io.StringIO(z.read(name).decode("latin-1"))))


def tit(s):
    s = re.sub(r"\s+", " ", (s or "").strip()).title()
    return re.sub(r"\b(De|Del|La|Las|Los|Y|El)\b", lambda m: m.group(1).lower(), s)


def addr(x):
    num = x["NUMERO_EXT"].strip()
    num = "" if num in ("0", "") else " " + num
    vial = "" if x["NOM_VIAL"].strip().upper() in ("NINGUNO", "SIN NOMBRE", "") else tit(x["NOM_VIAL"])
    asent = "" if x["NOMB_ASENT"].strip().upper() in ("NINGUNO", "SIN NOMBRE", "") else tit(x["NOMB_ASENT"])
    parts = [(vial + num).strip(), asent]
    return ", ".join(p for p in parts if p.strip())


def cadena(x):
    nom = (x["NOM_ESTAB"] + " | " + x["RAZ_SOCIAL"]).upper()
    act = x["NOMBRE_ACT"].lower()
    if "SORIANA" in x["NOM_ESTAB"].upper() and "supermercados" in act:
        return "soriana"
    if "OXXO" in nom and "minisupers" in act:
        return "oxxo"
    if re.search(r"7[\s-]?ELEVEN|SEVEN ELEVEN", nom) and "minisupers" in act:
        return "seven"
    if re.search(r"(^|\W)(TIENDAS? )?SIX(\W|$)", x["NOM_ESTAB"].upper()) and ("cerveza" in act or "abarrotes" in act):
        return "six"
    return None


def punto(x, c, i, pref):
    return {"id": f"{pref}-{i}", "c": c, "n": tit(x["NOM_ESTAB"]), "d": addr(x),
            "lat": round(float(x["LATITUD"]), 5), "lng": round(float(x["LONGITUD"]), 5)}


res = {}

tor = [(x, cadena(x)) for x in rows(z05) if x["MUNICIPIO"].upper() == "TORREÓN" and cadena(x)]
res["torreon"] = {"fuente": "DENUE INEGI, Torreón", "cadenas": ["oxxo", "seven", "six", "soriana"],
                  "puntos": [punto(x, c, i, "tor") for i, (x, c) in enumerate(tor, 1)]}

mty = []
for x in rows(z19):
    c = cadena(x)
    if not c:
        continue
    try:
        la, lo = float(x["LATITUD"]), float(x["LONGITUD"])
    except ValueError:
        continue
    if 25.45 <= la <= 26.0 and -100.6 <= lo <= -99.95:  # zona metropolitana de Monterrey
        mty.append((x, c))
res["monterrey"] = {"fuente": "DENUE INEGI, zona metropolitana de Monterrey", "cadenas": ["oxxo", "seven", "six", "soriana"],
                    "puntos": [punto(x, c, i, "mty") for i, (x, c) in enumerate(mty, 1)]}

json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
for k, v in res.items():
    cnt = {}
    for p in v["puntos"]:
        cnt[p["c"]] = cnt.get(p["c"], 0) + 1
    print(k, len(v["puntos"]), cnt)
