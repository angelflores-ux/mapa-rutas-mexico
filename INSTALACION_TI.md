# Mapa de rutas de transporte — Guía de instalación para TI

Aplicación web (una sola página) con:

- **Mapa de México** con las rutas de Torreón (27 rutas, 82 trazos) y, de forma incompleta, Monterrey, Cd. Juárez y Campeche.
- **Selector de ciudad**, **ubicación del usuario en tiempo real** y **rutas cerca de mí** (a menos de 600 m).
- **Recargas**: 363 puntos en Torreón (OXXO, 7-Eleven, Six y Soriana) y 5,756 en Monterrey, con **"Cómo llegar"**, la ruta a pie paso a paso.
- **Camiones en tiempo real** desde **Kronh**, a través de un intermediario que protege las credenciales.

Versión de referencia publicada: https://angelflores-ux.github.io/mapa-rutas-mexico/ (con camiones simulados: agregar `?demo=1`).

---

## 1. Contenido

| Ruta | Qué es |
|---|---|
| `index.html` | La aplicación completa (HTML, CSS y JS en un archivo). |
| `data/` | Datos: `ciudades.json`, rutas por ciudad (`torreon.json`, …), `recargas.json`, `envivo.json` (configuración de camiones en vivo). |
| `servidor/server.mjs` | **Servidor propio** en Node.js: sirve el mapa y el intermediario de Kronh en `/api`. Sin dependencias. |
| `servidor/.env.ejemplo` | Plantilla de variables (credenciales de Kronh). |
| `kronh-proxy/worker.js` | Intermediario de Kronh. Lo usa `server.mjs` y también funciona como Cloudflare Worker. |
| `kronh-proxy/INSTALAR.txt` | Instalación alternativa en Cloudflare Workers. |
| `scripts/` | Scripts de Python para regenerar datos (rutas OSM, puntos de recarga del DENUE, Excel). |
| `Puntos_Recarga_Torreon.xlsx` | Lista de los 363 puntos de recarga de Torreón. |
| `LEEME.txt` | Notas detalladas de fuentes y funciones. |

## 2. Requisitos

- **Node.js 20 o superior** (probado con 26.15).
- **HTTPS obligatorio** en producción: sin él, el navegador no deja usar la ubicación del usuario. Se recomienda poner nginx, IIS o Caddy delante, con certificado.
- Salida a internet desde el servidor hacia la API de Kronh, y desde el navegador del usuario hacia:
  - `unpkg.com`: librería de mapas MapLibre GL 4.7.1.
  - `basemaps.cartocdn.com` y `tiles.basemaps.cartocdn.com`: mapa base CARTO.
  - `routing.openstreetmap.de`: rutas a pie de "Cómo llegar".

## 3. Instalación (servidor propio)

```bash
# 1. Copiar la carpeta completa al servidor, por ejemplo /opt/mapa-rutas
cd /opt/mapa-rutas/servidor

# 2. Crear el archivo de variables
cp .env.ejemplo .env
#    Editar .env y llenar KRONH_USER y KRONH_PASS (usuario de Kronh SOLO DE CONSULTA).
#    Proteger el archivo: chmod 600 .env   (no subirlo a git ni compartirlo)

# 3. Arrancar
node --env-file=.env server.mjs
#    -> "Mapa de rutas en http://localhost:8080"
#    -> "Kronh: credenciales cargadas"
```

**4. Encender los camiones en vivo**: en `data/envivo.json` cambiar `"url": ""` por `"url": "api"`. La página leerá `api/vehiculos` del mismo servidor.

### Revisar que funciona

| URL | Respuesta esperada |
|---|---|
| `/` | El mapa. |
| `/api/salud` | `{"ok":true,"login":"correcto"}` (si dice `Faltan los secretos`, revisar el `.env`). |
| `/api/vehiculos` | `{"actualizado":…,"vehiculos":[{"id","ruta","lat","lng","vel","rumbo","hace"}]}` |
| `/api/rutas` | Rutas como las nombra Kronh y cuántas unidades tiene cada una. |

### Dejarlo como servicio (Linux, systemd)

```ini
# /etc/systemd/system/mapa-rutas.service
[Unit]
Description=Mapa de rutas de transporte
After=network.target

[Service]
WorkingDirectory=/opt/mapa-rutas/servidor
ExecStart=/usr/bin/node --env-file=.env server.mjs
Restart=always
User=www-data

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now mapa-rutas
```

En Windows Server se puede usar NSSM o el Programador de tareas con el mismo comando.

### Proxy HTTPS (ejemplo nginx)

```nginx
server {
  listen 443 ssl;
  server_name mapa.ejemplo.com;
  # ssl_certificate ... ; ssl_certificate_key ... ;
  location / { proxy_pass http://127.0.0.1:8080; proxy_set_header Host $host; }
}
```

## 4. Seguridad

- **El servidor solo publica `index.html` y `data/`.** Cualquier otro archivo de la carpeta (código, `.env`, scripts) responde 404. Se probaron rutas con `../`.
- **Las credenciales de Kronh nunca llegan al navegador.** El intermediario inicia sesión en Kronh (`api/Login`), guarda el Token en memoria y vuelve a iniciar sesión cada 30 min o cuando el Token vence.
- **Al público solo sale lo mínimo**: unidad (número económico, o una clave corta si no tiene), ruta, posición (5 decimales), velocidad, rumbo y segundos desde el último reporte. Se usa `Transit/GetVehicles`, que según Kronh no publica batería, combustible, series, pólizas ni sensores. Además, el intermediario descarta cualquier otro campo.
- **Kronh recibe una sola consulta cada `CADA` segundos** (10 por omisión), sin importar cuántas personas tengan el mapa abierto.
- **Unidades ocultas**: las que no reportan en `MAX_MIN` minutos (15) y las que tienen posición 0,0.
- **Usar un usuario de Kronh exclusivo y de solo consulta.** La contraseña que se compartió por chat durante el desarrollo debe cambiarse.

## 5. Ajustes

- **`data/envivo.json`**
  - `url`: `""` = camiones apagados; `"api"` = servidor propio; o la URL de un Cloudflare Worker.
  - `cada`: segundos entre actualizaciones en la página (mínimo 5).
  - `rutas`: emparejado manual entre el nombre de la ruta en Kronh y el del mapa, por ejemplo `{"RUTA 1 ALIANZA": "01 Alianza"}`. Sin esto, se empareja por número: "R-01" pasa a "01 Alianza". Las rutas sin pareja salen en gris.
- **`?demo=1`** en la URL: camiones simulados (letrero "SIMULACIÓN") para revisar el diseño sin Kronh.

## 6. Pendientes antes de producción

1. **Aprobación** de Urbani y de los concesionarios para mostrar la ubicación de las unidades en un sitio público.
2. **Confirmar con Kronh la URL de la API de producción**: la documentación está en `developer2.kronh.com`. Se cambia en `KRONH_BASE`.
3. **Probar con datos reales de Kronh**: el formato exacto de `Transit/GetVehicles` no está documentado. El intermediario acepta varios nombres de campo (`Latitude/Lat`, `LastReport/GPSDate`, …), pero hay que confirmarlo con `/api/vehiculos`.
4. **Emparejar las rutas** de Kronh con las 27 del mapa (ver `/api/rutas`).
5. **Licencias y servicios de terceros**:
   - **Mapa base CARTO**: gratis solo para uso no comercial; para uso comercial, contratar CARTO o cambiar a otro proveedor (MapTiler, Stadia, o teselas propias).
   - **Rutas a pie** (`routing.openstreetmap.de`): servicio gratuito sin garantía; para tráfico alto, conviene un OSRM propio.
   - **Rutas de Torreón**: tomadas de mueveteportorreon.com; confirmar el permiso de uso y dar crédito.
   - **Rutas de otras ciudades**: de OpenStreetMap (ODbL, requiere atribución, ya incluida).
   - **Recargas**: del DENUE del INEGI. Confirmar qué cadenas sí reciben recargas en Torreón (Urbani hoy solo muestra Soriana ahí).
6. **Instalación ya hecha en Cloudflare (opcional)**: existe un Worker en `https://kronh-camiones.mapa-rutas-torreon.workers.dev`, todavía **sin credenciales**. Si se usa el servidor propio, se puede borrar desde el panel de Cloudflare.

## 7. Actualizar datos

Requiere Python 3.10 o superior.

- **Rutas** (OpenStreetMap para Monterrey, Juárez y Campeche; Torreón desde `scripts/fuentes/torreon_rutas.json`):
  `python scripts/osm_rutas.py data/osm` y luego `python scripts/preparar_datos.py scripts/fuentes/torreon_rutas.json data/osm data`.
- **Puntos de recarga** (DENUE del INEGI). Descargar `denue_05_csv.zip` (Coahuila) y `denue_19_csv.zip` (Nuevo León) de inegi.org.mx, y luego:
  `python scripts/recargas_denue.py denue_05.zip denue_19.zip data/recargas.json`
- **Excel de recargas**:
  `python scripts/recargas_excel.py data/recargas.json torreon Puntos_Recarga_Torreon.xlsx` (requiere `openpyxl`).
