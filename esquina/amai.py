"""Regla de Nivel Socioeconómico AMAI 2024.

Fuente: AMAI, "Nivel Socioeconómico AMAI 2024. Nota metodológica" (octubre de 2023),
anexo con el código en R. La regla 2024 es la regla 2022 ratificada sin cambios.

Seis variables del hogar, cada una da puntos; la suma (0 a 300) se corta en 7 niveles.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NIVELES = ["E", "D", "D+", "C-", "C", "C+", "A/B"]
# Límites superiores (incluidos) de E, D, D+, C-, C, C+. Lo que pasa de 201 es A/B.
CORTES = [47, 94, 115, 140, 167, 201]

# Educación formal del jefe del hogar (catálogo educa_jefe de la ENIGH)
PUNTOS_EDUCACION = {
    "01": 0,   # Sin instrucción
    "02": 0,   # Preescolar
    "03": 6,   # Primaria incompleta
    "04": 11,  # Primaria completa
    "05": 12,  # Secundaria incompleta
    "06": 18,  # Secundaria completa
    "07": 23,  # Preparatoria incompleta
    "08": 27,  # Preparatoria completa
    "09": 36,  # Profesional incompleta
    "10": 59,  # Profesional completa
    "11": 85,  # Posgrado
}


def _escalon(valores, puntos: list[int]) -> np.ndarray:
    """Asigna puntos por conteo: puntos[i] si valor == i, el último para valor >= len-1."""
    v = np.asarray(valores, dtype=float)
    salida = np.full(v.shape, np.nan)
    ok = ~np.isnan(v)
    idx = np.clip(v[ok], 0, len(puntos) - 1).astype(int)
    salida[ok] = np.asarray(puntos)[idx]
    return salida


def puntos_amai(educa_jefe, banos_completos, autos, internet, ocupados, dormitorios) -> np.ndarray:
    """Puntaje AMAI 2024 de cada hogar (NaN si falta alguna variable)."""
    educ = pd.Series(educa_jefe).astype("string").str.zfill(2).map(PUNTOS_EDUCACION)
    educ = educ.astype(float).to_numpy()
    banos = _escalon(banos_completos, [0, 24, 47])
    aut = _escalon(autos, [0, 22, 43])
    inet = np.where(np.isnan(np.asarray(internet, dtype=float)), np.nan,
                    np.where(np.asarray(internet, dtype=float) == 1, 32, 0))
    ocup = _escalon(ocupados, [0, 15, 31, 46, 61])
    dorm = _escalon(dormitorios, [0, 8, 16, 24, 32])
    return educ + banos + aut + inet + ocup + dorm


def nivel_amai(puntos) -> np.ndarray:
    """Nivel (E … A/B) de cada puntaje. Un puntaje de 0 queda en E."""
    p = np.asarray(puntos, dtype=float)
    idx = np.searchsorted(CORTES, p, side="left")
    salida = np.array(NIVELES, dtype=object)[np.clip(idx, 0, len(NIVELES) - 1)]
    salida[np.isnan(p)] = None
    return salida
