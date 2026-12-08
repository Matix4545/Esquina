"""Dos pruebas de qué tan bien funciona la demanda por manzana.

A. Prueba ciega con la ENIGH. Cada UPM (unidad primaria de muestreo: un grupo de manzanas
   vecinas) se trata como una "manzana" de la que sólo se conocen sus totales, igual que en
   el Censo. Se reconstruyen sus hogares con el resto de la alberca (sin usar los suyos) y se
   compara el gasto estimado contra el que reportaron. Sirve también para elegir τ0.

B. Censos Económicos 2024. La demanda total de Cajeme en cada giro (suma de todas sus
   manzanas) contra los ingresos que reportaron los negocios de ese giro en Cajeme (2023).

Salidas: datos/procesados/validacion_enigh.csv, validacion_ce2024.csv, ajuste_ce2024.json
Uso:     python -m etl.validar
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from esquina import alberca, rutas
from esquina.calibracion import Calibrador
from esquina.giros import GIROS
from etl.demanda import tau_manzana

CE = rutas.EXTRAIDOS / "ce2024_son/conjunto_de_datos/tr_ce_son_2024.csv"
POBLACION_MUNICIPIO_2020 = 436_484  # Censo 2020, Cajeme (incluye localidades rurales)
INDICADORES = ["gasto_mes", "ingreso_mes", "g_abarrotes", "g_tortilleria", "g_farmacia", "g_estetica",
               "g_fonda", "g_restaurante", "g_taller", "g_ropa"]


def _r2(y, yhat):
    return 1 - ((y - yhat) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def prueba_ciega(taus=(0.25, 1, 4, 16, 64), max_upm=1500, semilla=7) -> pd.DataFrame:
    pool = alberca.cargar()
    num, den = alberca.matrices(pool)
    cal = Calibrador(num, den, pool.factor.to_numpy())
    salidas = pool[alberca.SALIDAS].to_numpy(float)
    grupos = pool.groupby("upm").indices
    upms = [u for u, idx in grupos.items() if len(idx) >= 3]
    rng = np.random.default_rng(semilla)
    upms = list(rng.choice(upms, size=min(max_upm, len(upms)), replace=False))
    T = np.array([num[grupos[u]].sum(0) / den[grupos[u]].sum(0) for u in upms])
    Y = np.array([salidas[grupos[u]].mean(0) for u in upms])
    n = np.array([len(grupos[u]) for u in upms])
    col = {s: i for i, s in enumerate(alberca.SALIDAS)}
    filas = []
    base = np.average(salidas, axis=0, weights=pool.factor)
    for nombre in INDICADORES:
        filas.append({"metodo": "promedio regional (sin datos de la manzana)", "indicador": nombre,
                      "r2": round(float(_r2(Y[:, col[nombre]], np.full(len(Y), base[col[nombre]]))), 3)})
    nse_cols = [col[c] for c in alberca.SALIDAS_NSE]
    for tau0 in taus:
        pred = np.empty_like(Y)
        for i in range(0, len(upms), 300):
            sl = slice(i, i + 300)
            excl = np.zeros((len(pool), len(upms[sl])), dtype=bool)
            for j, u in enumerate(upms[sl]):
                excl[grupos[u], j] = True
            p = cal.resolver(T[sl], tau_manzana(n[sl], tau0), excluir=excl)
            pred[sl] = p.T @ salidas
        for nombre in INDICADORES:
            filas.append({"metodo": f"calibración τ0={tau0}", "indicador": nombre,
                          "r2": round(float(_r2(Y[:, col[nombre]], pred[:, col[nombre]])), 3)})
        err_nse = np.abs(pred[:, nse_cols] - Y[:, nse_cols]).sum(1).mean() / 2
        filas.append({"metodo": f"calibración τ0={tau0}", "indicador": "nse_error_reparto",
                      "r2": round(float(err_nse), 3)})
    err_base = np.abs(base[nse_cols][None] - Y[:, nse_cols]).sum(1).mean() / 2
    filas.append({"metodo": "promedio regional (sin datos de la manzana)", "indicador": "nse_error_reparto",
                  "r2": round(float(err_base), 3)})
    res = pd.DataFrame(filas)
    print(f"Prueba ciega con {len(upms)} UPM urbanas del noroeste (≈{n.mean():.1f} hogares cada una)")
    print("R² (1 = perfecto, 0 = igual que no saber nada). nse_error_reparto: % de hogares mal asignados")
    print(res.pivot(index="indicador", columns="metodo", values="r2").to_string())
    return res


def censos_economicos() -> tuple[pd.DataFrame, dict]:
    mz = pd.read_parquet(rutas.PROCESADOS / "manzanas_cajeme.parquet")[["cvegeo", "hogares", "poblacion"]]
    dem = pd.read_parquet(rutas.PROCESADOS / "demanda_manzanas.parquet").merge(mz, on="cvegeo")
    escala_rural = POBLACION_MUNICIPIO_2020 / mz.poblacion.sum()
    a_2023 = (rutas.INPC_PROM_2023 / rutas.INPC_AGO_2024) * 1.0064 ** 3 * escala_rural
    ce = pd.read_csv(CE, dtype=str)
    ce = ce[(ce.E04 == rutas.MUNICIPIO) & ce.CLASE.notna() & ce.ID_ESTRATO.isna()]
    filas, ajuste = [], {}
    for g in GIROS:
        modelo = float((dem.hogares * dem[f"g_{g.clave}"]).sum() * 12 * a_2023 / 1e6)
        cat = float((dem.hogares * dem[f"t_{g.clave}"]).sum() * 12 * a_2023 / 1e6)
        sub = ce[ce.CODIGO.isin(g.scian)]
        ingresos = pd.to_numeric(sub.M000A, errors="coerce")
        ue = pd.to_numeric(sub.UE, errors="coerce").sum()
        confidencial = ingresos.isna().any() or len(sub) < len(g.scian)
        ing = float(ingresos.sum()) if not ingresos.isna().all() else np.nan
        cociente = ing / modelo if modelo and not np.isnan(ing) else np.nan
        filas.append({"giro": g.clave, "nombre": g.nombre, "demanda_canal_mdp": round(modelo, 1),
                      "gasto_categoria_mdp": round(cat, 1), "ingresos_ce_mdp": None if np.isnan(ing) else round(ing, 1),
                      "negocios_ce": int(ue), "ce_incompleto": bool(confidencial),
                      "cociente_ce_entre_modelo": None if np.isnan(cociente) else round(cociente, 2)})
        if not np.isnan(cociente) and not confidencial:
            ajuste[g.clave] = round(cociente, 3)
    res = pd.DataFrame(filas)
    print("\nDemanda anual del modelo vs. ingresos de los negocios en Cajeme (Censos Económicos 2024,")
    print("año 2023, millones de pesos de 2023):")
    print(res.drop(columns=["giro"]).to_string(index=False))
    return res, ajuste


def main() -> None:
    ciega = prueba_ciega()
    ciega.to_csv(rutas.PROCESADOS / "validacion_enigh.csv", index=False)
    ce, ajuste = censos_economicos()
    ce.to_csv(rutas.PROCESADOS / "validacion_ce2024.csv", index=False)
    (rutas.PROCESADOS / "ajuste_ce2024.json").write_text(json.dumps(ajuste, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
