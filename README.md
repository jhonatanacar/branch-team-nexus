# 🥔 ¿Riego esta tarde? · TEAM NEXUS

**Alerta de heladas para agricultores de papa del Callejón de Huaylas (Recuay–Huaraz–Carhuaz), con pronóstico a 3 km.**
Hackathon IA PUCP 2026 · DSC PUCP × IA-PUCP.

El pronóstico global (GFS) tiene celdas de 27 km: mezcla valles de 3,000 m con nevados de más de 5,000 m y no ve el frío
de las chacras. Nuestro modelo lo baja a **3 km** y la app responde una sola pregunta, a tiempo para el turno de agua:
**¿riego esta tarde para proteger la papa de la helada de esta noche?**

- **App en línea (GitHub Pages):** <https://jhonatanacar.github.io/branch-team-nexus/>: ábrela en el celular,
  instálala en la pantalla de inicio y sigue funcionando sin señal
- **App en local:** Streamlit (ver abajo) · **Video pitch:** <https://www.youtube.com/watch?v=xhBVzMl66EE>
- **Reporte:** [`REPORTE_PRODUCTO.md`](REPORTE_PRODUCTO.md) · **Cómo funciona la app:** [`docs/APP.md`](docs/APP.md)
- **Kaggle:** score público **0.49916** (ensamble de CNN con ancla en el GFS, mismos pesos que usa la app)

| | Error de la mínima de cada noche en las chacras (validación 16–30 jun 2024) |
|---|---|
| GFS solo (27 km) | 3.45 °C |
| **Nuestro modelo (3 km)** | **0.84 °C** |

## Correr la app en local (opcional, 5 minutos)

**Solo si quieres correr la app Streamlit en tu computadora.** Para usar la app no hace falta: ábrela en
<https://jhonatanacar.github.io/branch-team-nexus/>.

Necesitas Python 3.10 o más reciente e internet (para el GFS de Open-Meteo). **No hace falta bajar la data de Kaggle**:
los pesos, la normalización y el relieve están en `models/`.

```bash
git clone https://github.com/jhonatanacar/branch-team-nexus.git && cd branch-team-nexus
python -m venv .venv
# Windows: .venv\Scripts\activate      ·      Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/app_heladas.py
```

La app local se abre en <http://localhost:8501>. En la barra lateral:

1. Elige el pueblo cercano a tu chacra (Huaraz, Carhuaz o Recuay).
2. **Pronóstico de hoy** usa el GFS actual. **Fecha pasada (demo)** corre el mismo modelo sobre una noche histórica
   (por defecto, el 3 de agosto de 2024: el modelo dice −0.2 °C y "riega"; el GFS solo dice 4.9 °C y "no hace falta").
3. Lee la decisión, compárala con el GFS solo, mira la curva de la noche y el mapa, y compártela por WhatsApp.

Si Open-Meteo no responde, la app usa la última descarga guardada (`app/gfs_cache.npz`) y lo avisa.

Versión sin interfaz (mapa PNG en `app/salidas/`): `python app/ejemplo_producto.py`.

## App del usuario final: se conecta una vez y funciona sin señal (`central/` + `web/`)

**Abrirla:** <https://jhonatanacar.github.io/branch-team-nexus/>

En las chacras altas la señal va y viene. Por eso el cálculo pesado no se hace en el celular:

```
GitHub Actions, cada 6 h (central/generar.py)            Celular del agricultor o técnico (web/, PWA)
GFS de Open-Meteo (8 días) → nuestro modelo (v4)    →    baja data/pronostico.json (~60 KB) UNA vez
→ 7 noches × 3 pueblos: mínima, decisión, curva,         → se instala en la pantalla de inicio
  viento y mapa → web/data/pronostico.json                → sin señal muestra lo guardado y avanza de noche sola
```

- **Central** (`central/generar.py`): usa el mismo modelo, los mismos pesos y las mismas reglas que la app Streamlit
  (`app/logica.py`). Si algo falla, no publica y queda en línea el pronóstico anterior. Tarda ~25 s en CPU.
- **App** (`web/`): HTML + JS sin librerías (~30 KB). El *service worker* guarda la app y el último pronóstico.
  Muestra la decisión de esta noche, la comparación con el GFS solo, la curva de la noche, las 7 noches con su
  confianza (alta / media / baja), el mapa y el botón de WhatsApp.
- **Publicación:** en <https://jhonatanacar.github.io/branch-team-nexus/>. `.github/workflows/pronostico.yml` corre
  el modelo y publica en GitHub Pages; lo dispara [cron-job.org](https://cron-job.org/) cada 6 h (00:17, 06:17, 12:17
  y 18:17 hora de Lima) o el botón *Run workflow*. `.github/workflows/publicar-web.yml` republica solo `web/` (sin
  correr el modelo) cuando cambia la app, reutilizando el último pronóstico. Requisito: repo público + Settings →
  Pages → Source: GitHub Actions.

Probarla en local: `python central/generar.py` y luego `python -m http.server 8080 -d web` → <http://localhost:8080>.

## Reproducir el modelo (`train/`)

Necesita la data oficial en `data/` (pestaña *Data* de la competencia: `train.npz`, `test.npz`, `static.npz`,
`sample_submission.csv`) y una GPU (Kaggle T4).

**Para reproducir nuestra submission final:** ejecutar de principio a fin
[`train/submission_notebook.ipynb`](train/submission_notebook.ipynb) (en Kaggle con la competencia como input, o en
local con la data en `data/`). Reentrena el ensamble v4 (Gg, Igr, Hg, I, Ggr × 5 semillas, épocas fijas de
`models/config.json`) con todo train y escribe `submission.csv` y `models/`. Con `VALIDAR = True` también muestra el
score en validación temporal. Desde la terminal: `sh train/kaggle/run_notebook.sh validar`.

**Para buscar configuraciones nuevas** (así se eligió v4): `train/pipeline.py`. La lista `CONFIGS` es la de la
última búsqueda (tanda 8, 19 configs, ~8 h), así que su ensamble **no** es la submission final.

```bash
cd train && python pipeline.py          # prueba rápida: QUICK=1 python pipeline.py
```

`pipeline.py` corre solo, sin decisiones manuales:

1. **Selección:** entrena cada configuración con 5 semillas y valida con corte temporal (val = 16–30 jun 2024).
2. **Ensamble:** elige de forma greedy qué configuraciones promediar según el score de validación.
3. **Final:** reentrena las elegidas con todo train hasta su mejor época.
4. **Salidas:** escribe `submission.csv`, `models/*.pt`, `models/stats.npz` y `models/config.json`.

El código del modelo está en `train/modelo.py`, y la app usa ese mismo archivo. Para correrlo en Docker con GPU:
`docker build -t nexus-train train/`.

| Carpeta | Contenido |
|---|---|
| `app/` | `app_heladas.py` (app Streamlit), `ejemplo_producto.py` (descarga del GFS + modelo), `gfs_forecast.py` |
| `train/` | `modelo.py` (red, ancla, predicción), `pipeline.py` (entrenamiento completo), `exp.py` (pruebas), `kaggle/` (automatización) |
| `models/` | Ensamble final: 5 configuraciones × 5 semillas (99 MB) + `stats.npz` + `config.json` |
| `docs/` | `APP.md` (cómo funciona la app), `BITACORA.md` (decisiones y registro del trabajo) |
| `central/` | `generar.py`: corre el modelo cada 6 h y escribe el pronóstico para la app web |
| `web/` | App web instalable (PWA) que funciona sin señal |

## Equipo

**TEAM NEXUS** · Keila Rocio Delgado (producto y relato) · Jhonatan Adbbell Carhuamaca Tolentino (modelo)

Data: proyecto AIRE-ANDINO (PUCP), reprocesada para la hackathon. GFS en vivo: [Open-Meteo](https://open-meteo.com/).
