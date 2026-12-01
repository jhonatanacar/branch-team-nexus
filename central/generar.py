"""Central de TEAM NEXUS: preprocesa el pronóstico una vez y lo publica para la app del usuario final.

    GFS actual (Open-Meteo, ~8 días) -> nuestro modelo (ensamble v4, mismos pesos que Kaggle) -> mapas de 3 km
    -> por pueblo y por noche: mínima en las chacras, decisión, curva de la noche, viento -> web/data/pronostico.json

La app del usuario (web/) solo baja ese JSON (~80 KB) una vez y funciona sin internet hasta la próxima conexión.
Corre en GitHub Actions cada 6 h (.github/workflows/pronostico.yml), o a mano:  python central/generar.py
Si algo falla, termina con error y NO escribe el JSON: así nunca se publica un pronóstico roto.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
import ejemplo_producto as ep  # noqa: E402  (GFS de Open-Meteo + nuestro modelo, igual que la app Streamlit)
from logica import (PUEBLOS, RADIO_KM, ALT_MIN, ALT_MAX, HELADA, MODERADO, HUMO,  # noqa: E402
                    celdas_chacra, noches, nivel)

N_NOCHES = 7
HORAS = 24 * (N_NOCHES + 1) + 12   # alcanza para 7 noches completas aunque se corra de madrugada
SALIDA = RAIZ / "web" / "data" / "pronostico.json"


def confianza(k):
    """El error del GFS crece con el plazo: las primeras noches son las más confiables."""
    return "alta" if k <= 1 else "media" if k <= 3 else "baja"


def main():
    S = dict(np.load(RAIZ / "models" / "stats.npz"))
    X, t = ep.get_gfs_forecast(forecast_hours=HORAS)          # sin caché: la central siempre baja lo último
    Xw, t = ep.make_windows(X, t)
    t = np.asarray(t)
    Y = ep.predecir(Xw, S, t)                                   # (N,70,35,4) nuestro modelo, fila 0 = sur
    Yi = ep._interpolar_a_wrf(Xw[:, -1], S["wrf_lats"], S["wrf_lons"])  # GFS sin modelo, para comparar

    ahora = pd.Timestamp.now(tz="UTC").tz_localize(None) - pd.Timedelta(hours=5)   # hora de Lima
    desde = max(ahora, ahora.normalize() + pd.Timedelta(hours=12))  # la decisión es de la tarde: la noche que viene
    lista = noches(t, desde, N_NOCHES)
    if not lista:
        raise SystemExit("El GFS descargado no trae ninguna noche completa")
    lima = pd.to_datetime(t, format="%Y%m%d%H") - pd.Timedelta(hours=5)
    mascaras = {p: celdas_chacra(S, p) for p in PUEBLOS}

    out_noches = []
    for k, idx in enumerate(lista):
        T = Y[idx, ..., 1] - 273.15                             # (horas,70,35) °C
        Ti = Yi[idx, ..., 1] - 273.15
        viento = np.hypot(Y[idx, ..., 2], Y[idx, ..., 3]) * 3.6  # km/h
        pueblos = {}
        for p, m in mascaras.items():
            th, tih = T[:, m].min(1), Ti[:, m].min(1)           # la chacra más fría a cada hora
            tmin = float(th.min())
            pueblos[p] = dict(
                tmin=round(tmin, 1), hora_min=f"{lima[idx[int(th.argmin())]]:%H:00}", nivel=nivel(tmin),
                tmin_gfs=round(float(tih.min()), 1), nivel_gfs=nivel(float(tih.min())),
                viento_kmh=round(float(viento[:, m].mean()), 1),
                curva=[round(float(v), 1) for v in th], curva_gfs=[round(float(v), 1) for v in tih])
        out_noches.append(dict(
            fecha=f"{lima[idx[0]]:%Y-%m-%d}", inicio=f"{lima[idx[0]]:%Y-%m-%dT%H:00}",
            fin=f"{lima[idx[-1]]:%Y-%m-%dT%H:00}", horas=[f"{lima[i]:%H}" for i in idx],
            confianza=confianza(k), pueblos=pueblos,
            mapa=np.round(T.min(0) * 10).astype(int).ravel().tolist()))   # décimas de °C, (70,35) fila 0 = sur

    datos = dict(
        version=1,
        generado_utc=pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%MZ"),
        generado_lima=f"{ahora:%Y-%m-%dT%H:%M}",
        gfs=dict(desde_utc=str(t[0]), hasta_utc=str(t[-1]), horas=len(t)),
        modelo="Ensamble v4 de TEAM NEXUS (5 configuraciones × 5 semillas), mismos pesos que la submission de Kaggle",
        umbrales=dict(helada=HELADA, moderado=MODERADO, humo=HUMO),
        chacras=dict(radio_km=RADIO_KM, alt_min=ALT_MIN, alt_max=ALT_MAX),
        grilla=dict(filas=70, columnas=35, lat_min=float(S["wrf_lats"].min()), lat_max=float(S["wrf_lats"].max()),
                    lon_min=float(S["wrf_lons"].min()), lon_max=float(S["wrf_lons"].max())),
        pueblos={p: dict(lat=la, lon=lo, celdas=np.flatnonzero(mascaras[p]).tolist())
                 for p, (la, lo) in PUEBLOS.items()},
        noches=out_noches)

    # validación antes de publicar: números finitos y rangos físicos
    for n in out_noches:
        for p in n["pueblos"].values():
            assert -40 < p["tmin"] < 40 and -40 < p["tmin_gfs"] < 40, "temperatura fuera de rango"
            assert len(p["curva"]) == len(n["horas"])
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    tmp = SALIDA.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(SALIDA)
    print(f"OK {SALIDA.relative_to(RAIZ)} · {SALIDA.stat().st_size / 1024:.0f} KB · {len(out_noches)} noches · "
          f"GFS {t[0]}→{t[-1]} UTC")
    for n in out_noches:
        print(" ", n["fecha"], n["confianza"].ljust(5),
              " · ".join(f"{p} {v['tmin']:+.1f} °C ({v['nivel']}, GFS {v['tmin_gfs']:+.1f})" for p, v in n["pueblos"].items()))


if __name__ == "__main__":
    main()
