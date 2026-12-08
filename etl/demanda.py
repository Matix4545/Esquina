"""Demanda por manzana: NSE, ingreso y gasto mensual por hogar en el canal de cada giro.

Calibra la alberca de hogares urbanos del noroeste (ENIGH 2024) a los totales del Censo
2020 de cada manzana de Cajeme (ver esquina.calibracion).

Salida: datos/procesados/demanda_manzanas.parquet  (pesos de agosto de 2024, por hogar)
Uso:    python -m etl.demanda [--tau0 4]
"""

from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from esquina import alberca, rutas
from esquina.calibracion import Calibrador
from etl import censo

TAU0 = 4.0  # precisión por hogar de la manzana; se eligió con etl.validar (ver README)


def tau_manzana(hogares: np.ndarray, tau0: float = TAU0) -> np.ndarray:
    return tau0 * np.maximum(hogares, 3)


def _logit(p):
    p = np.clip(p, 0.005, 0.995)
    return np.log(p / (1 - p))


def alinear_2020_2024(T: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Lleva los totales del Censo 2020 a 2024 con el cambio observado en Sonora urbano.

    Proporciones: se suma la diferencia en escala logit (ENIGH 2024 Sonora urbano menos
    Censo 2020 Sonora urbano). Promedios: se multiplica por el cociente. Corrige a la vez
    el paso del tiempo (internet, streaming) y las diferencias de medición entre fuentes.
    """
    sonora = alberca.cargar(entidades=(rutas.ENTIDAD,))
    num, den = alberca.matrices(sonora)
    w = sonora.factor.to_numpy()
    enigh = dict(zip(alberca.VARIABLES, (w @ num) / (w @ den)))
    cen = censo.promedios_estatales_urbanos()
    T = T.copy()
    cambios = {}
    for v in alberca.VARIABLES:
        if v in ("ocupantes", "ocupados", "escolaridad"):
            f = enigh[v] / cen[v]
            T[v] = T[v] * f
            cambios[v] = {"censo_2020": round(cen[v], 3), "enigh_2024": round(enigh[v], 3), "factor": round(f, 4)}
        else:
            dl = _logit(enigh[v]) - _logit(cen[v])
            T[v] = 1 / (1 + np.exp(-(_logit(T[v].to_numpy()) + dl)))
            cambios[v] = {"censo_2020": round(cen[v], 3), "enigh_2024": round(enigh[v], 3), "logit": round(float(dl), 4)}
    return T, cambios


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tau0", type=float, default=TAU0)
    args = ap.parse_args()

    pool = alberca.cargar()
    num, den = alberca.matrices(pool)
    cal = Calibrador(num, den, pool.factor.to_numpy())
    salidas = pool[alberca.SALIDAS].to_numpy(float)

    mz = pd.read_parquet(rutas.PROCESADOS / "manzanas_cajeme.parquet")
    hab = mz[mz.hogares > 0].copy()
    T = hab[alberca.VARIABLES].copy()
    T = T.fillna(T.mean())
    T, cambios = alinear_2020_2024(T)
    (rutas.PROCESADOS / "ajuste_2020_2024.json").write_text(json.dumps(cambios, ensure_ascii=False, indent=1))
    t0 = time.time()
    est = cal.estimar(T.to_numpy(), tau_manzana(hab.hogares.to_numpy(), args.tau0), salidas)
    print(f"Calibradas {len(hab):,} manzanas en {time.time() - t0:.0f} s con una alberca de {len(pool):,} hogares")

    res = pd.DataFrame(est, columns=alberca.SALIDAS, index=hab.index)
    res.insert(0, "cvegeo", hab.cvegeo)
    # Ajuste logrado vs. Censo (para revisar)
    p = cal.resolver(T.to_numpy()[:400], tau_manzana(hab.hogares.to_numpy()[:400], args.tau0))
    logrado = cal.ajuste(T.to_numpy()[:400], p)
    err = np.abs(logrado - T.to_numpy()[:400]).mean(0)
    print("Error medio absoluto del ajuste (primeras 400 manzanas):",
          {v: round(float(e), 3) for v, e in zip(alberca.VARIABLES, err)})
    res.to_parquet(rutas.PROCESADOS / "demanda_manzanas.parquet", index=False)

    w = hab.hogares.to_numpy()
    nse = (res[alberca.SALIDAS_NSE].to_numpy() * w[:, None]).sum(0) / w.sum() * 100
    print("NSE de los hogares de Cajeme (%):", {n[4:]: round(float(v), 1) for n, v in zip(alberca.SALIDAS_NSE, nse)})
    print(f"Ingreso corriente promedio: ${np.average(res.ingreso_mes, weights=w):,.0f} al mes (ago 2024)")


if __name__ == "__main__":
    main()
