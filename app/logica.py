"""Reglas del producto de TEAM NEXUS, compartidas por la app Streamlit (app/app_heladas.py) y la central
(central/generar.py). Si cambia un umbral o un pueblo, cambia aquí y las dos salidas siguen dando lo mismo."""
import numpy as np
import pandas as pd

# Pueblos de la zona elegida (Recuay-Huaraz-Carhuaz). Chacras de papa = celdas a 3,500-4,000 m a <= 10 km.
PUEBLOS = {"Huaraz": (-9.527, -77.528), "Carhuaz": (-9.282, -77.645), "Recuay": (-9.722, -77.456)}
RADIO_KM, ALT_MIN, ALT_MAX = 10, 3500, 4000

# Umbrales para papa (mínima a 2 m en la chacra más fría). La hoja se daña desde ~ -1 °C y en noche despejada queda
# 2-3 °C más fría que el aire. El moderado llega a 3 °C porque el modelo suaviza los extremos: con 2 °C detecta el 51 %
# del riesgo real, con 3 °C el 91 % (modelo v4, val 16-30 jun, pregunta 40). Regar de más cuesta poco.
HELADA, MODERADO, HUMO = 0.0, 3.0, -2.0


def celdas_chacra(S, pueblo):
    """Máscara (70,35) de las celdas de 3 km a <= RADIO_KM del pueblo y entre ALT_MIN y ALT_MAX según el DEM."""
    la, lo = PUEBLOS[pueblo]
    LAT, LON = np.meshgrid(S["wrf_lats"], S["wrf_lons"], indexing="ij")
    km = np.hypot((LAT - la) * 111, (LON - lo) * 111 * np.cos(np.deg2rad(la)))
    return (km <= RADIO_KM) & (S["dem"] >= ALT_MIN) & (S["dem"] <= ALT_MAX)


def noche(t, desde_lima):
    """Índices de la primera noche (18:00-08:00 Lima) a partir de `desde_lima`."""
    lima = pd.to_datetime(np.asarray(t).astype(str), format="%Y%m%d%H") - pd.Timedelta(hours=5)
    es = ((lima.hour >= 18) | (lima.hour <= 8)) & (lima >= desde_lima)
    if not es.any():
        return np.array([], int), lima
    i0 = int(np.argmax(es))
    i1 = i0 + (int(np.argmin(es[i0:])) if not es[i0:].all() else len(t) - i0)
    return np.arange(i0, i1), lima


def noches(t, desde_lima, n=7):
    """Hasta n noches completas seguidas desde `desde_lima`. -> lista de arrays de índices."""
    out = []
    while len(out) < n:
        idx, lima = noche(t, desde_lima)
        if len(idx) == 0:
            break
        if lima[idx[-1]].hour == 8:  # solo noches completas (la última puede quedar cortada por el fin del pronóstico)
            out.append(idx)
        desde_lima = lima[idx[-1]] + pd.Timedelta(hours=1)
    return out


def nivel(tmin):
    """-> 'riega' | 'moderado' | 'no'."""
    return "riega" if tmin <= HELADA else "moderado" if tmin <= MODERADO else "no"
