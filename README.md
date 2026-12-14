# Weather-Aware Truck Routing

> **English summary.** Full-stack assessment app (React + TypeScript + Leaflet front end, Django + DRF back end).
> Given an origin, destination, departure time and cargo weight it fetches up to three road routes from OSRM,
> samples hourly weather (Open-Meteo) every 10/25/50 miles at the truck's *estimated arrival time* at each checkpoint,
> scores every checkpoint as Low / Moderate / High / Severe / No Travel using the required wind, rain, snow and
> cargo-weight rules, and recommends the best route (fewest Severe miles, then High miles, then lowest average risk,
> then shortest time; routes with No Travel segments are ruled out and the reason is shown). The map shows all routes
> coloured by risk, clickable checkpoints (ETA, wind, rain, snow, risk) and a weather heat map along the corridor with a
> 0-48 h forecast slider. Risk and recommendation logic is a pure Python module with exhaustive tests.
> Everything below is written in Spanish. Quick start: see [Cómo correrlo](#cómo-correrlo).

Aplicación web que ayuda a un camionero a elegir la ruta más segura según el clima, el peso de la carga y el tiempo de viaje.

![Chicago → Denver con una tormenta sintética](evidence/ui-synthetic-storm.png)

*(La captura usa el servidor de clima sintético de `backend/tools/` para poder mostrar todos los niveles de riesgo; con el clima real de ese día todo era Low. Ver [Verificación](#verificación-realizada).)*

## Qué hace

1. **Entradas:** origen y destino (autocompletar con Open-Meteo Geocoding, con Photon y Nominatim de respaldo), fecha y hora de salida, peso de la carga (lb) e intervalo de muestreo (10, 25 o 50 millas).
2. **Rutas:** pide a OSRM hasta 3 rutas distintas. Si OSRM devuelve menos, completa con variantes que pasan por un punto intermedio desplazado y las marca como tales.
3. **Checkpoints:** cada 10/25/50 millas de distancia acumulada, más el origen y el destino. La **ETA** de cada checkpoint se calcula con la duración de OSRM.
4. **Clima:** Open-Meteo, por lotes y en paralelo, tomando la hora más cercana a la ETA de cada checkpoint.
5. **Riesgo:** viento, lluvia y nieve con los umbrales del enunciado y las tres reglas de carga; el riesgo del checkpoint es el máximo.
6. **Recomendación:** menos millas Severe, luego menos High, luego menor riesgo promedio, luego menor tiempo. Una ruta con tramos No Travel se marca «Not travelable», queda al final y la explicación lo dice. Si todas son no viables no se recomienda ninguna.
7. **Mapa:** todas las rutas coloreadas por riesgo (la seleccionada más gruesa), checkpoints clicables, tabla de checkpoints, resumen por ruta (millas por nivel, riesgo medio, ETA) y **mapa de calor** del corredor con deslizador de 0 a 48 h (con botón de reproducir).

## Arquitectura

```mermaid
flowchart LR
  subgraph Browser["Navegador (React + TS + Leaflet)"]
    UI[PlanForm / ResultsPanel / CheckpointTable]
    MAP[MapView + HeatCanvas + slider 0-48 h]
  end
  subgraph Django["Django + DRF (stateless)"]
    API["/api/geocode · /api/plan · /api/heatmap · /api/health"]
    PLAN[services.planner]
    CORE["core/ (puro, sin Django)<br/>risk · recommend · sampling · geo"]
    SVC[services: routing · alternatives · weather · geocoding · heatmap]
    CACHE[(LocMemCache)]
  end
  UI -->|POST plan| API
  MAP -->|GET heatmap: 49 frames de una vez| API
  API --> PLAN --> CORE
  PLAN --> SVC --> CACHE
  SVC -->|rutas| OSRM[(OSRM público)]
  SVC -->|clima horario| METEO[(Open-Meteo / MET Norway)]
  SVC -->|búsqueda| NOM[(Open-Meteo geocoding / Photon / Nominatim)]
```

```
backend/
  core/        lógica pura (sin Django): risk.py, recommend.py, sampling.py, geo.py, models.py
  services/    adaptadores a APIs externas, planner.py (orquestación), heatmap.py, alternatives.py
  api/         vistas DRF, serializers (validación), presenters (JSON), errors (sobre de error)
  config/      settings por variables de entorno
  tests/       pytest: reglas, recomendación, muestreo, endpoints con APIs simuladas
  tools/       fake_open_meteo.py: clima sintético para demos
frontend/
  src/lib/        utilidades puras y probadas (riesgo/colores, formato, fechas, interpolación del heat map)
  src/api/        cliente fetch con errores uniformes
  src/hooks/      autocompletar con debounce y cancelación, carga/caché del heat map
  src/components/ formulario, resultados, mapa, heat canvas, control del slider, leyenda
```

### API

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/plan` | `{origin, destination, departure, load_lb, interval_mi}` → 3 rutas con checkpoints, ETAs, riesgo, resumen y recomendación. `origin`/`destination` pueden ser `{lat, lon, label?}` o un texto que se geocodifica en el servidor. |
| `GET` | `/api/heatmap` | `path=lat,lon;lat,lon;…` (2-120 puntos), `start` ISO (por defecto ahora), `width_mi` (semiancho del corredor, 40), `hour` opcional (0-48). Sin `hour` devuelve los 49 frames de golpe. |
| `GET` | `/api/geocode?q=` | Hasta 5 lugares (`label`, `lat`, `lon`). |
| `GET` | `/api/health` | Comprobación de vida. |

Errores: siempre `{"error": {"code", "message", "service?", "fields?"}}`. 400 = entrada inválida (con errores por campo), 422 = petición válida pero sin solución (sin ruta, lugar inexistente, pronóstico fuera de rango), 502 = falla de una API externa (indica cuál: OSRM, Open-Meteo, Photon, Nominatim; incluye límite de peticiones y *timeouts*).

Ejemplo:

```bash
curl -X POST http://localhost:8000/api/plan -H 'Content-Type: application/json' -d '{
  "origin": "Chicago, IL", "destination": "Denver, CO",
  "departure": "2026-12-15T14:00:00Z", "load_lb": 42000, "interval_mi": 50 }'
```

## Cómo correrlo

Requisitos: Python 3.13 con [uv](https://docs.astral.sh/uv/), Node 24+. No hace falta ninguna clave de API.

**Desarrollo (dos terminales):**

```bash
# 1) Backend  → http://localhost:8000
cd backend
uv sync
DJANGO_DEBUG=1 uv run python manage.py runserver 8000

# 2) Frontend → http://localhost:5173 (proxy /api → :8000)
cd frontend
npm install
npm run dev
```

(En PowerShell: `$env:DJANGO_DEBUG=1; uv run python manage.py runserver 8000`.)

**Producción local, un solo contenedor** (Django sirve el build de React con WhiteNoise):

```bash
cp .env.example .env     # y pon una DJANGO_SECRET_KEY propia
docker compose --env-file .env up --build
# → http://localhost:8000
```

Variables de entorno (ninguna es secreta salvo `DJANGO_SECRET_KEY`):

| Variable | Por defecto | Uso |
|---|---|---|
| `DJANGO_SECRET_KEY` | — | **Obligatoria** si `DJANGO_DEBUG` no está activo (el arranque falla sin ella). |
| `DJANGO_DEBUG` | `0` | Solo desarrollo. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` (solo en debug) | Lista separada por comas; en Render, `.onrender.com`. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Solo para el front en otro origen; vacío = sin CORS. |
| `API_THROTTLE_RATE` / `API_NUM_PROXIES` | `60/min` / sin definir | Límite por IP; con proxy delante define `API_NUM_PROXIES=1`. |
| `OSRM_URL`, `METNO_URL`, `OPEN_METEO_GEOCODING_URL`, `PHOTON_URL`, `NOMINATIM_URL`, `OPEN_METEO_URL` | servicios públicos | Para apuntar a instancias propias. |
| `GEOCODERS` | `open_meteo,photon,nominatim` | Orden de los geocodificadores (el siguiente se usa si falla o no encuentra nada). |
| `GEOCODE_COUNTRIES` | `us` | Filtro de país del autocompletar. |
| `VITE_API_BASE` (build del front) | vacío = mismo origen | URL del API si se aloja aparte. |

**Despliegue (Render/Fly):** el `Dockerfile` es autocontenido (`PORT` configurable, usuario no root, *healthcheck* en `/api/health`) y hay un `render.yaml` de ejemplo. No está desplegado.

### Pruebas y linters

```bash
cd backend  && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy .
cd frontend && npm test && npm run typecheck && npm run lint && npm run build
```

Para ver todos los niveles de riesgo aunque el clima real esté tranquilo:

```bash
cd backend
uv run python tools/fake_open_meteo.py --port 9999 &
OPEN_METEO_URL=http://localhost:9999 DJANGO_DEBUG=1 uv run python manage.py runserver 8000
```

## Decisiones y supuestos

**Riesgo (`core/risk.py`).**
- Las bandas son semiabiertas `[bajo, alto)`: un valor justo en el límite compartido (25 mph, 0.25 in/h…) toma el nivel **más alto** (lectura conservadora). El corte de No Travel sigue el enunciado al pie de la letra: viento **≥ 55** mph; lluvia **> 1.00** in/h y nieve **> 3.0** in/h (1.00 y 3.0 siguen siendo Severe). Valores intermedios como 34.5 mph caen en Moderate (la banda «25–34» se interpreta como continua).
- Reglas de carga: ≥ 55 mph → No Travel con cualquier carga; 45 ≤ viento < 55 con carga **> 30,000** lb → No Travel; 35 ≤ viento < 45 con carga **> 40,000** lb → Severe. Solo suben el nivel del viento, nunca lo bajan; el riesgo del checkpoint es el máximo de viento, lluvia y nieve. Se informa qué regla de carga se aplicó.

**Clima (`services/weather.py`).**
- Variables horarias en UTC: `wind_speed_10m` (mph), `rain` + `showers` (mm → in/h dividiendo entre 25.4) y `snowfall` (cm → in/h dividiendo entre 2.54), redondeadas a 3 decimales para que valores como 0.10 in/h caigan exactamente en su umbral.
- **Cambio respecto al plan:** se usa `rain + showers` en lugar de `precipitation`, porque `precipitation` incluye el equivalente en agua de la nieve y contaría la nevada también como lluvia.
- En vez de `forecast_days=3` se piden `start_date`/`end_date` según las ETAs (así cualquier viaje dentro de los próximos 14 días queda cubierto y no hay huecos al cruzar la medianoche UTC). Se toma la hora más cercana a la ETA; si la ETA queda fuera del pronóstico se devuelve un 422 claro.
- Las ubicaciones se redondean a 2 decimales (~1 km, más fino que la malla del modelo), se deduplican entre rutas, se piden en lotes de 100 en paralelo (3 hilos) y se cachean 30 min.

**Muestreo y ETA (`core/sampling.py`).** Muestreo por **distancia acumulada** a lo largo de la geometría (interpolación lineal entre vértices), reescalada a la distancia que reporta OSRM. Checkpoints: origen, cada N millas y destino. ETA = salida + duración OSRM × (distancia del checkpoint / distancia total), es decir, velocidad constante. Cada checkpoint «representa» el tramo entre los puntos medios con sus vecinos (el primero empieza en 0 y el último termina en el destino); esos tramos suman exactamente la longitud de la ruta y de ahí salen las **millas por nivel** que usa la recomendación.

**Recomendación (`core/recommend.py`).** Clave lexicográfica `(no viable, millas No Travel, millas Severe, millas High, riesgo medio ponderado por millas, minutos)`. Las comparaciones se redondean (0.1 mi, 0.001 de riesgo, 0.1 min) para que el ruido de coma flotante no decida. El orden de entrada rompe empates exactos y se informa como «tie». La explicación nombra el criterio que decidió y por qué se descartaron rutas.

**Rutas alternativas (`services/alternatives.py`).** `alternatives=3` en OSRM; si devuelve menos, se prueban hasta 4 puntos intermedios (a la mitad de la ruta, desplazados a ambos lados 12 % y 25 % de la longitud, entre 2 y 90 millas). Una variante se acepta si no es más de 1.6× la ruta principal y no repite (≥ 85 % de solape a 2 mi) una ruta existente. Cada ruta lleva `source` (`osrm` o `via_variant`) y la API incluye un aviso cuando hubo que completar o no se pudieron conseguir 3.

**Mapa de calor.** El corredor se muestrea con una malla alrededor de la ruta seleccionada (hasta 40 puntos a lo largo × 5 a lo ancho, semiancho 40 mi). El backend devuelve **los 49 frames (0-48 h) en una sola respuesta** (~60 KB para Chicago→Denver) con la intensidad continua 0-1 de la peor de las tres variables (posición lineal dentro de la banda de riesgo, independiente de la carga). El front los guarda en memoria y el deslizador solo repinta: un canvas propio interpola con un núcleo gaussiano a baja resolución (celdas de 10 px) y colorea con la misma paleta que las rutas, así que mover el slider no hace ninguna petición. Medido en el navegador: 49 cambios de hora consecutivos en ~0.5 s (render de React incluido). Cambiar de ruta recarga solo si ese corredor no se había cargado. El frame 0 es la hora de salida (redondeada hacia abajo).

**Frontend.** Paleta apta para daltonismo (teal, amarillo, naranja, rojo, violeta) y nunca solo color: cada nivel tiene etiqueta y No Travel va con línea discontinua. Mapa con `preferCanvas`. Autocompletar con *debounce* de 450 ms, cancelación de peticiones y navegación por teclado. Estados de carga y error explícitos; el error de una API externa dice cuál falló. Responsive (en móvil el panel pasa encima del mapa). Los mosaicos son los de OpenStreetMap oscurecidos con un filtro CSS (los mosaicos oscuros de CARTO ahora exigen clave).

**Backend.** Sin base de datos (sin estado), caché `LocMemCache`, `requests` con reintentos (5xx y fallos de conexión; el 429 no se reintenta: se pasa al proveedor de respaldo; Open-Meteo falla rápido, con 6 s de espera y sin reintentos, y MET Norway reintenta cada punto hasta 3 veces) y *timeouts*, throttle por IP, validación con serializers (rangos, peso 0-200,000 lb, salida entre −24 h y +14 días), CORS acotado a `/api/`, Nominatim con `User-Agent` genérico, 1 petición/s y caché de 24 h. Gunicorn con 1 worker y 8 hilos para compartir caché y el límite de Nominatim.

## Limitaciones (honestas)

- **OSRM público** es un servidor de demostración: puede limitar peticiones o tardar, y la red de la demo usa el perfil de **coche** (duraciones más optimistas que las de un camión, sin restricciones de peso/altura ni de carga peligrosa). Suele devolver 1-3 alternativas; las que falten se **fabrican** con puntos intermedios, así que pueden ser rodeos poco naturales. Para producción: OSRM/Valhalla/GraphHopper propio con perfil de camión.
- La **ETA asume velocidad constante** (la duración OSRM repartida por distancia): sin paradas, descansos obligatorios, tráfico ni horas de servicio. En viajes de más de un día esto desplaza las horas de llegada reales.
- Las horas se muestran en la **zona horaria del navegador**, no en la local de cada checkpoint.
- **Open-Meteo:** el pronóstico gratuito llega a unos 16 días; aquí se limita la salida a +14 días y el mapa de calor a 48 h. Viento a 10 m (no rachas) y precipitación horaria del modelo (malla de pocos km): sirve para tendencia, no es una observación puntual. Límites de uso gratuito para uso no comercial.
- **Clima de respaldo (MET Norway):** desde la IP compartida de Render, Open-Meteo respondió 429 (límite de uso) y el viaje no se podía planificar. Ahora, si Open-Meteo falla, se usa MET Norway (`api.met.no`, sin clave, una petición por punto) y no se vuelve a intentar con Open-Meteo durante 5 minutos. **Aproximaciones del respaldo:** MET Norway no trae nieve, así que la precipitación con temperatura ≤ 0,5 °C se toma como nieve con proporción 10:1 y por encima como lluvia; y su serie horaria llega a unas 60 h, más corta que la de 48 h + margen de Open-Meteo para salidas lejanas.
- **Geocoding:** al desplegar en Render, Nominatim rechazó las peticiones (HTTP 629) y Photon no fue alcanzable desde esa IP. El geocodificador de Open-Meteo (sin clave, solo busca por nombre, así que «Chicago, IL» se separa en nombre y estado) va primero; Photon y Nominatim (1 req/s) quedan de respaldo. Todos son servicios públicos: el autocompletar puede ir lento si se abusa. El geocoding está restringido a EE. UU. por defecto (`GEOCODE_COUNTRIES`).
- La caché es en memoria de un proceso: se pierde al reiniciar y no se comparte entre instancias.
- No hay pruebas E2E automatizadas del navegador; la UI se verificó a mano (ver abajo). Docker no se pudo construir en la máquina donde se desarrolló (el motor no estaba iniciado); el `Dockerfile` y `docker-compose.yml` siguen la misma ruta que sí se probó sin contenedor (ver abajo).

## Verificación realizada

- `pytest`: **129 pruebas** (todos los umbrales y límites exactos de viento/lluvia/nieve, las tres reglas de carga, empates y desempates de la recomendación, rutas No Travel, muestreo/ETA/geometría, y los endpoints con OSRM, Open-Meteo, MET Norway, los geocoders, Photon y Nominatim simulados al nivel HTTP: éxito, rutas completadas con variantes, validación 400, 422, 502, límite de tasa y caché).
- `vitest`: **19 pruebas** de utilidades del front (colores de riesgo, formatos, fechas, interpolación del heat map).
- `ruff`, `mypy --strict` (backend), `tsc --noEmit` estricto y `eslint` (strict type-checked, sin `console`) en limpio; `npm run build` genera 394 kB (120 kB gzip).
- **Con las APIs reales** (14-dic-2026): Chicago, IL → Denver, CO, 42,000 lb, cada 50 mi → 3 rutas (2 de OSRM + 1 variante) de 1004.4, 1046.3 y 1113.3 mi, 17 h 47 min la mejor; el clima real de ese día era Low en todo el recorrido y se recomendó la ruta A por tiempo. Joliet → Chicago (ruta corta, cada 10 mi) → 3 rutas de 5-7 checkpoints. Heat map real: 195 puntos × 49 horas en ~1 s. Las respuestas están en `evidence/*.json`.
- Con el **clima sintético** (`tools/fake_open_meteo.py`) la misma ruta mezcla Moderate y Severe, la ruta A (la más corta) acumula 100 mi Severe y se recomienda la C (más larga pero 0 mi Severe); con un frente más fuerte las tres rutas salen No Travel y la API no recomienda ninguna (`evidence/plan-chicago-denver-synthetic-storm.json`).
- UI probada en un navegador real (autocompletar, formulario, resultados, popups, slider, vista móvil): capturas en `evidence/`.
- Modo producción sin Docker: `DJANGO_DEBUG` apagado + `DJANGO_SECRET_KEY` + `FRONTEND_DIST` → `/` sirve el build, `/api/health` responde, un `Host` ajeno da 400 y el CORS solo permite los orígenes configurados; sin `DJANGO_SECRET_KEY` el arranque falla.

## Guion para el Loom (5-10 min)

1. **(0:00-0:45) Qué es y qué pide el reto.** Mostrar la app con la captura de Chicago → Denver; resumir las entradas, las tres rutas, el riesgo por checkpoint y el mapa de calor.
2. **(0:45-2:30) Demo en vivo.** Escribir «Chicago» y «Denver» (autocompletar), 42,000 lb, cada 25 mi, *Find safest route*. Señalar el estado de carga, los avisos (variante fabricada) y la tarjeta recomendada con su explicación.
3. **(2:30-4:00) Rutas y checkpoints.** Cambiar de ruta, comparar millas por nivel y riesgo medio; hacer clic en un checkpoint (ETA, viento, lluvia, nieve, regla de carga); cambiar el intervalo a 10 mi y ver más checkpoints.
4. **(4:00-5:30) Mapa de calor.** Mover el deslizador 0-48 h y darle a reproducir; explicar que llegan los 49 frames en una sola petición y que el slider solo repinta un canvas (sin peticiones). Mostrar la ejecución con el clima sintético para enseñar Severe/No Travel y una ruta descartada.
5. **(5:30-7:30) Lógica (la parte más pesada de la evaluación).** Abrir `core/risk.py` (bandas, reglas de carga, máximo), `core/sampling.py` (distancia acumulada, ETA, tramos que suman la ruta) y `core/recommend.py` (clave lexicográfica, explicación). Enseñar `tests/test_risk.py` con los límites exactos y correr `pytest`.
6. **(7:30-8:45) Arquitectura y calidad.** Diagrama: `core` puro, `services` con caché/reintentos/errores claros, `api` fina; el sobre de error; lint/mypy/tsc estrictos.
7. **(8:45-9:30) Decisiones, limitaciones y siguiente paso.** `rain+showers` en vez de `precipitation`, bordes de banda, OSRM público y perfil de coche, ETA a velocidad constante; siguiente: OSRM con perfil de camión, paradas/HOS, caché compartida (Redis), pruebas E2E.

## Licencia y datos

Código de la prueba técnica. Datos: © OpenStreetMap contributors (mapa, Nominatim, OSRM), Open-Meteo.com (CC BY 4.0, uso no comercial en el plan gratuito).
