"""Exporta los puntos de recarga de una ciudad a Excel.

Uso: python recargas_excel.py <recargas.json> <ciudad> <salida.xlsx>
"""
import json, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

src, ciudad, out = sys.argv[1], sys.argv[2], sys.argv[3]
d = json.load(open(src, encoding="utf-8"))[ciudad]
NOM = {"oxxo": "OXXO", "seven": "7-Eleven", "six": "Six", "soriana": "Soriana"}
ORD = {"oxxo": 0, "seven": 1, "six": 2, "soriana": 3}

wb = Workbook()
ws = wb.active
ws.title = "Puntos de recarga"
head = ["Cadena", "Nombre en el DENUE", "Dirección", "Latitud", "Longitud", "Google Maps"]
ws.append(head)
for p in sorted(d["puntos"], key=lambda p: (ORD[p["c"]], p["d"])):
    url = f"https://www.google.com/maps?q={p['lat']},{p['lng']}"
    ws.append([NOM[p["c"]], p["n"], p["d"], p["lat"], p["lng"], "Ver en mapa"])
    c = ws.cell(row=ws.max_row, column=6)
    c.hyperlink = url
    c.font = Font(color="0563C1", underline="single")

hdr = PatternFill("solid", fgColor="6A35E6")
for i, _ in enumerate(head, 1):
    c = ws.cell(row=1, column=i)
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = hdr
    c.alignment = Alignment(vertical="center")
for i, w in enumerate([12, 42, 52, 11, 12, 14], 1):
    ws.column_dimensions[get_column_letter(i)].width = w
ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions

# Resumen
rs = wb.create_sheet("Resumen")
rs.append(["Cadena", "Puntos"])
cnt = {}
for p in d["puntos"]:
    cnt[p["c"]] = cnt.get(p["c"], 0) + 1
for k in sorted(cnt, key=ORD.get):
    rs.append([NOM[k], cnt[k]])
rs.append(["Total", "=SUM(B2:B%d)" % (rs.max_row)])
rs.append([])
rs.append(["Fuente", d["fuente"]])
for i in (1, 2):
    rs.cell(row=1, column=i).font = Font(bold=True, color="FFFFFF")
    rs.cell(row=1, column=i).fill = hdr
rs.cell(row=rs.max_row - 2, column=1).font = Font(bold=True)
rs.column_dimensions["A"].width = 14
rs.column_dimensions["B"].width = 40

wb.save(out)
print(out, len(d["puntos"]), cnt)
