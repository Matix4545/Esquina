"""ENIGH 2024 → un renglón por hogar con su NSE AMAI, sus variables comparables con el
Censo por manzana y su gasto mensual en el canal de cada giro.

Salidas (datos/procesados):
  enigh_hogares.parquet   hogares de todo el país (la alberca regional se elige después)
  enigh_canales.json      reparto del gasto de cada giro por lugar de compra (región)

Uso:  python -m etl.enigh
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from esquina import amai, rutas
from esquina.giros import GIROS, LUGARES

BASE = rutas.EXTRAIDOS / "enigh2024_datosabiertos"


def leer(tabla: str, columnas: list[str]) -> pd.DataFrame:
    ruta = BASE / f"conjunto_de_datos_{tabla}_enigh2024_ns/conjunto_de_datos/conjunto_de_datos_{tabla}_enigh2024_ns.csv"
    return pd.read_csv(ruta, dtype=str, usecols=columnas, keep_default_na=False, na_values=["", " "])


def num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def anios_escolaridad(nivel: pd.Series, grado: pd.Series, antecedente: pd.Series) -> pd.Series:
    """Grados aprobados con la convención de INEGI (los mismos que GRAPROES del Censo)."""
    g = num(grado).fillna(0)
    ant = num(antecedente)
    base_ant = ant.map({1: 6, 2: 9, 3: 12}).fillna(9)  # normal o técnico: depende del antecedente
    base = nivel.map({"00": 0, "01": 0, "02": 0, "03": 6, "04": 9, "07": 12, "08": 16, "09": 16, "10": 18})
    base = base.where(~nivel.isin(["05", "06"]), base_ant)
    anios = base + g.where(~nivel.isin(["00", "01"]), 0)
    return anios.clip(upper=24)


def es_posbasica(nivel: pd.Series, antecedente: pd.Series) -> pd.Series:
    ant = num(antecedente)
    return nivel.isin(["04", "07", "08", "09", "10"]) | (nivel.isin(["05", "06"]) & (ant >= 2))


def hogares() -> pd.DataFrame:
    conc = leer("concentradohogar", ["folioviv", "foliohog", "ubica_geo", "tam_loc", "est_dis", "upm",
                                      "factor", "educa_jefe", "tot_integ", "ocupados", "ing_cor", "gasto_mon"])
    hog = leer("hogares", ["folioviv", "foliohog", "conex_inte", "tv_paga", "peliculas", "num_auto", "num_van",
                           "num_pick", "num_compu", "num_lap", "num_table", "num_lavad", "num_micro"])
    viv = leer("viviendas", ["folioviv", "cuart_dorm", "num_cuarto", "bano_comp"])
    pob = leer("poblacion", ["folioviv", "foliohog", "numren", "edad", "nivelaprob", "gradoaprob",
                             "antec_esc", "inst_1"])

    d = conc.merge(hog, on=["folioviv", "foliohog"], how="left").merge(viv, on="folioviv", how="left")
    d["entidad"] = d.ubica_geo.str[:2]
    for c in ["factor", "tot_integ", "ocupados", "ing_cor", "gasto_mon", "num_auto", "num_van", "num_pick",
              "num_compu", "num_lap", "num_table", "num_lavad", "num_micro", "cuart_dorm", "num_cuarto",
              "bano_comp"]:
        d[c] = num(d[c])

    autos = d[["num_auto", "num_van", "num_pick"]].fillna(0).sum(axis=1)
    internet = (d.conex_inte == "1").astype(float).where(d.conex_inte.notna())
    d["puntos_amai"] = amai.puntos_amai(d.educa_jefe, d.bano_comp, autos, internet, d.ocupados, d.cuart_dorm)
    d["nse"] = amai.nivel_amai(d.puntos_amai)

    # Variables con equivalente en el Censo 2020 por manzana (proporción de viviendas o promedios)
    d["x_internet"] = (d.conex_inte == "1").astype(float)
    d["x_auto"] = (autos > 0).astype(float)
    d["x_pc"] = (d[["num_compu", "num_lap", "num_table"]].fillna(0).sum(axis=1) > 0).astype(float)
    d["x_tvpaga"] = (d.tv_paga == "1").astype(float)
    d["x_streaming"] = (d.peliculas == "1").astype(float)
    d["x_lavadora"] = (d.num_lavad.fillna(0) > 0).astype(float)
    d["x_micro"] = (d.num_micro.fillna(0) > 0).astype(float)
    d["x_dorm2"] = (d.cuart_dorm.fillna(0) >= 2).astype(float)
    d["x_cuartos3"] = (d.num_cuarto.fillna(0) >= 3).astype(float)

    pob["edad"] = num(pob.edad)
    pob["anios"] = anios_escolaridad(pob.nivelaprob, pob.gradoaprob, pob.antec_esc)
    m15 = pob.edad >= 15
    m18 = pob.edad >= 18
    pob["esc_num"] = pob.anios.where(m15 & pob.nivelaprob.notna(), 0)
    pob["esc_den"] = (m15 & pob.nivelaprob.notna()).astype(float)
    pob["pb_num"] = (m18 & es_posbasica(pob.nivelaprob, pob.antec_esc)).astype(float)
    pob["pb_den"] = (m18 & pob.nivelaprob.notna()).astype(float)
    pob["imss_num"] = (pob.inst_1 == "1").astype(float)
    agg = pob.groupby(["folioviv", "foliohog"])[["esc_num", "esc_den", "pb_num", "pb_den", "imss_num"]].sum()
    d = d.merge(agg.reset_index(), on=["folioviv", "foliohog"], how="left")
    for c in ["esc_num", "esc_den", "pb_num", "pb_den", "imss_num"]:
        d[c] = d[c].fillna(0)

    d["ing_cor_mes"] = d.ing_cor / 3
    d["gasto_mon_mes"] = d.gasto_mon / 3
    columnas = ["folioviv", "foliohog", "entidad", "tam_loc", "est_dis", "upm", "factor", "tot_integ",
                "ocupados", "puntos_amai", "nse", "ing_cor_mes", "gasto_mon_mes", "educa_jefe", "bano_comp",
                "cuart_dorm", "num_cuarto"] + [c for c in d.columns if c.startswith("x_")] + \
               ["esc_num", "esc_den", "pb_num", "pb_den", "imss_num"]
    return d[columnas]


def gasto_por_giro(hog: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Gasto mensual de cada hogar en el canal de cada giro y en la categoría completa."""
    gh = leer("gastoshogar", ["folioviv", "foliohog", "clave", "tipo_gasto", "lugar_comp", "gasto_tri"])
    gh = gh[gh.tipo_gasto.isin(["G1", "G2"])].copy()  # compras con dinero (para el hogar o para regalar)
    gh["lugar_comp"] = gh.lugar_comp.fillna("00")
    gp = leer("gastospersona", ["folioviv", "foliohog", "clave", "tipo_gasto", "gasto_tri"])
    gp = gp[gp.tipo_gasto == "G1"].copy()
    gp["lugar_comp"] = "--"  # sin lugar de compra en esta tabla
    g = pd.concat([gh, gp], ignore_index=True)
    g["gasto_tri"] = num(g.gasto_tri).fillna(0)
    g = g[g.gasto_tri > 0]
    g = g.merge(hog[["folioviv", "foliohog", "entidad", "tam_loc", "factor"]], on=["folioviv", "foliohog"])
    region = g.entidad.isin(rutas.ENTIDADES_REGION) & g.tam_loc.isin(rutas.TAM_LOC_URBANO)

    claves = pd.Series(g.clave.unique())
    salida = hog[["folioviv", "foliohog"]].copy()
    resumen = {}
    for gi in GIROS:
        en_giro = claves[claves.map(gi.es_gasto)]
        m = g.clave.isin(set(en_giro))
        sub = g[m]
        w = sub.gasto_tri * sub.factor
        conocido = ~sub.lugar_comp.isin(["00", "--"])
        reg = region[m]
        por_lugar = w[reg & conocido].groupby(sub.lugar_comp[reg & conocido]).sum()
        total_conocido = por_lugar.sum()
        if gi.lugares is None:
            s = pd.Series(1.0, index=sub.index)
            parte = 1.0
        else:
            dentro = sub.lugar_comp.isin(gi.lugares)
            parte = float(por_lugar[por_lugar.index.isin(gi.lugares)].sum() / total_conocido) if total_conocido else 1.0
            s = dentro.astype(float)
            s[~conocido & ~dentro] = parte  # sin lugar: se reparte como el gasto con lugar conocido
        canal = (sub.gasto_tri * s).groupby([sub.folioviv, sub.foliohog]).sum() / 3
        total = sub.gasto_tri.groupby([sub.folioviv, sub.foliohog]).sum() / 3
        salida = salida.merge(canal.rename(f"g_{gi.clave}").reset_index(), on=["folioviv", "foliohog"], how="left")
        salida = salida.merge(total.rename(f"t_{gi.clave}").reset_index(), on=["folioviv", "foliohog"], how="left")
        reparto = (por_lugar / total_conocido).sort_values(ascending=False) if total_conocido else pd.Series(dtype=float)
        resumen[gi.clave] = {
            "nombre": gi.nombre,
            "parte_del_canal": round(parte, 4),
            "reparto_por_lugar": {LUGARES.get(k, k): round(float(v), 4) for k, v in reparto.items() if v >= 0.005},
            "lugares_del_canal": [LUGARES[k] for k in gi.lugares] if gi.lugares else ["todos"],
        }
    salida = salida.fillna(0)
    return salida, resumen


def main() -> None:
    rutas.PROCESADOS.mkdir(parents=True, exist_ok=True)
    hog = hogares()
    gastos, resumen = gasto_por_giro(hog)
    d = hog.merge(gastos, on=["folioviv", "foliohog"], how="left")
    d.to_parquet(rutas.PROCESADOS / "enigh_hogares.parquet", index=False)
    (rutas.PROCESADOS / "enigh_canales.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1))

    reg = d[d.entidad.isin(rutas.ENTIDADES_REGION) & d.tam_loc.isin(rutas.TAM_LOC_URBANO)]
    print(f"Hogares ENIGH: {len(d):,}  ·  alberca noroeste urbana: {len(reg):,}")
    dist = reg.groupby("nse").factor.sum() / reg.factor.sum() * 100
    print("NSE noroeste urbano (%):", {k: round(dist.get(k, 0), 1) for k in amai.NIVELES})
    nac = d.groupby("nse").factor.sum() / d.factor.sum() * 100
    print("NSE nacional (%):        ", {k: round(nac.get(k, 0), 1) for k in amai.NIVELES})
    print("Gasto mensual promedio por hogar en el canal (noroeste urbano, pesos de agosto 2024):")
    for gi in GIROS:
        canal = np.average(reg[f"g_{gi.clave}"], weights=reg.factor)
        total = np.average(reg[f"t_{gi.clave}"], weights=reg.factor)
        print(f"  {gi.nombre:45s} canal ${canal:8.0f}   categoría ${total:8.0f}   ({resumen[gi.clave]['parte_del_canal']:.0%} del gasto con lugar)")


if __name__ == "__main__":
    main()
