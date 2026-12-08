"""Reportes HTML autocontenidos (Leaflet incluido; el mapa base es de OpenStreetMap).

No se usa ningún contenido de Google: los términos de Google Maps Platform no permiten
mostrar sus datos sobre mapas que no sean de Google.
"""

from __future__ import annotations

import html
import json
from datetime import date
from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import shapely

from esquina import amai, rutas
from esquina.mercado import manzanas
from esquina.productos import Sondeo

VENDOR = Path(__file__).parent / "vendor" / "leaflet"
NOMBRES_NSE = {"E": "E", "D": "D", "D+": "D+", "C-": "C−", "C": "C", "C+": "C+", "A/B": "A/B"}


# ----------------------------------------------------------------------------- formato
def pesos(x: float) -> str:
    return "—" if x is None or not np.isfinite(x) else f"${x:,.0f}"


def pesos_corto(x: float) -> str:
    if x is None or not np.isfinite(x):
        return "—"
    if abs(x) >= 1e6:
        return f"${x / 1e6:,.1f} millones".replace(".0 ", " ")
    if abs(x) >= 1e4:
        return f"${x / 1e3:,.0f} mil"
    if abs(x) >= 1e3:
        return f"${x / 1e3:,.1f} mil".replace(".0 ", " ")
    return f"${x:,.0f}"


def rango_texto(bajo: float, alto: float) -> str:
    if not np.isfinite(alto) or abs(alto - bajo) < 0.5:
        return pesos_corto(bajo)
    return f"{pesos_corto(bajo)} – {pesos_corto(alto)}"


def metros(x: float) -> str:
    if x is None or not np.isfinite(x):
        return "—"
    return f"{x / 1000:.1f} km" if x >= 1000 else f"{x:,.0f} m"


def e(x) -> str:
    return html.escape(str(x))


# ----------------------------------------------------------------------------- piezas
CSS = """
:root{color-scheme:light;
 --page:#f9f9f9;--surface:#ffffff;--ink:#191919;--ink-2:#666666;--grid:#e7e7e7;--axis:#c2c2c2;
 --border:rgba(11,11,11,.10);--serie:#257de0;--denue:#f47230;--overture:#00b894;
 --s1:#b6d5f8;--s2:#84b9f3;--s3:#519ced;--s4:#257de0;--s5:#1757ac}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;
 --page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink-2:#9c9c9c;--grid:#303030;--axis:#474747;
 --border:rgba(255,255,255,.10);--serie:#338ced;--denue:#e76624;--overture:#00a888}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1120px;margin:0 auto;padding:28px 20px 48px}
.eyebrow{margin:0;color:var(--ink-2);font-size:13px;letter-spacing:.02em;text-transform:uppercase}
h1{margin:4px 0 4px;font-size:28px;font-weight:650}
h2{margin:0 0 12px;font-size:16px;font-weight:600}
.sub{margin:0 0 20px;color:var(--ink-2)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:16px}
.tile,.card{background:var(--surface);border:1px solid var(--border);border-radius:12px}
.tile{padding:14px 16px}
.tile .k{color:var(--ink-2);font-size:13px}
.tile .v{font-size:24px;font-weight:650;margin:4px 0 2px}
.tile .n{color:var(--ink-2);font-size:12.5px}
.card{padding:18px;margin-bottom:16px}
.dos{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px}
.dos .card{margin-bottom:0}
.mapa{height:520px;border-radius:8px;border:1px solid var(--border)}
.leyenda{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;margin-top:10px;color:var(--ink-2);font-size:12.5px}
.leyenda i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.leyenda i.punto{border-radius:50%}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th{text-align:left;color:var(--ink-2);font-weight:500;border-bottom:1px solid var(--axis);padding:6px 8px}
td{border-bottom:1px solid var(--grid);padding:6px 8px;font-variant-numeric:tabular-nums}
td.num,th.num{text-align:right;white-space:nowrap}
.notas{margin:0;padding-left:18px;color:var(--ink-2)}
.notas li{margin:4px 0}
details{margin-top:10px;color:var(--ink-2);font-size:13px}
footer{color:var(--ink-2);font-size:12.5px;margin-top:20px}
svg text{fill:var(--ink);font:12.5px system-ui,-apple-system,"Segoe UI",sans-serif}
svg text.sec{fill:var(--ink-2)}
.barra{fill:var(--serie)}
.barra:hover{opacity:.8}
.leaflet-tooltip{font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--serie)}
"""

JS_COMUN = """
const V=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const $=x=>new Intl.NumberFormat('es-MX',{maximumFractionDigits:0}).format(x);
const P=x=>'$'+$(x);
function mapaBase(id,centro,zoom){
  const m=L.map(id,{scrollWheelZoom:false}).setView(centro,zoom);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,
    attribution:'&copy; colaboradores de <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(m);
  return m;}
const RAMPA=()=>[V('--s1'),V('--s2'),V('--s3'),V('--s4'),V('--s5')];
function competidores(m,lista){
  for(const c of lista){
    L.circleMarker([c.lat,c.lon],{radius:Math.min(4+Math.sqrt(c.emp)*1.6,14),color:V('--surface'),weight:2,
      fillColor:c.f==='denue'?V('--denue'):V('--overture'),fillOpacity:1})
     .bindTooltip(c.t).addTo(m);}}
"""


@lru_cache(maxsize=1)
def _leaflet() -> tuple[str, str]:
    return (VENDOR / "leaflet.css").read_text(), (VENDOR / "leaflet.js").read_text()


def _json(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def pagina(titulo: str, cuerpo: str, datos: dict, script: str) -> str:
    css_l, js_l = _leaflet()
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(titulo)}</title>
<style>{css_l}</style><style>{CSS}</style></head>
<body><main>{cuerpo}
<footer>Fuentes: INEGI (Censo de Población y Vivienda 2020 por manzana, ENIGH 2024, DENUE {e(_corte_denue())},
Censos Económicos 2024, INPC), AMAI (regla NSE 2024), Overture Maps Foundation (Places, CDLA-Permissive-2.0),
mapa base © OpenStreetMap. Pesos de {e(rutas.INPC_ACTUAL_FECHA)}. Generado el {date.today():%d/%m/%Y} con esquina.
Estimaciones de un modelo, no ventas observadas.</footer></main>
<script>{js_l}</script>
<script id="datos" type="application/json">{_json(datos)}</script>
<script>{JS_COMUN}
const D=JSON.parse(document.getElementById('datos').textContent);
{script}</script></body></html>"""


def _corte_denue() -> str:
    return "11/2026"


def tile(k: str, v: str, n: str = "") -> str:
    return f'<div class="tile"><div class="k">{e(k)}</div><div class="v">{e(v)}</div><div class="n">{e(n)}</div></div>'


def barras(etiquetas: list[str], valores: list[float], texto: list[str], ancho: int = 520,
           alto_barra: int = 18, maximo: float | None = None, margen: int = 150) -> str:
    """Barras horizontales de una sola serie, con la cifra al final de cada barra."""
    paso = alto_barra + 8
    alto = paso * len(valores) + 4
    maximo = maximo or (max(valores) if valores and max(valores) > 0 else 1)
    util = ancho - margen - 70
    filas = [f'<line x1="{margen}" x2="{margen}" y1="0" y2="{alto}" stroke="var(--axis)" stroke-width="1"/>']
    for i, (et, v, t) in enumerate(zip(etiquetas, valores, texto)):
        y = i * paso + 4
        w = max(util * v / maximo, 0)
        filas.append(
            f'<text class="sec" x="{margen - 8}" y="{y + alto_barra * 0.72:.1f}" text-anchor="end">{e(et)}</text>'
            f'<path class="barra" d="M{margen},{y} h{max(w - 4, 0):.1f} a4,4 0 0 1 4,4 v{alto_barra - 8} '
            f'a4,4 0 0 1 -4,4 h-{max(w - 4, 0):.1f} z"><title>{e(et)}: {e(t)}</title></path>'
            f'<text x="{margen + w + 6:.1f}" y="{y + alto_barra * 0.72:.1f}">{e(t)}</text>')
    return (f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" '
            f'style="max-width:{ancho}px">{"".join(filas)}</svg>')


def tabla(columnas: list[tuple[str, bool]], filas: list[list[str]]) -> str:
    cab = "".join(f'<th class="{"num" if n else ""}">{e(c)}</th>' for c, n in columnas)
    cuerpo = "".join("<tr>" + "".join(f'<td class="{"num" if n else ""}">{v}</td>'
                                      for v, (_, n) in zip(f, columnas)) + "</tr>" for f in filas)
    return f"<table><thead><tr>{cab}</tr></thead><tbody>{cuerpo}</tbody></table>"


def _clases(valores: np.ndarray, n: int = 5) -> tuple[np.ndarray, list[float]]:
    """Clases por cuantiles entre los valores positivos; -1 = cero."""
    pos = valores[valores > 0]
    if len(pos) == 0:
        return np.full(len(valores), -1), []
    cortes = list(np.unique(np.quantile(pos, np.linspace(0, 1, n + 1)[1:-1])))
    clase = np.where(valores > 0, np.searchsorted(cortes, valores, side="right"), -1)
    return clase, cortes


def _competidores_js(c: pd.DataFrame, extra=None) -> list[dict]:
    salida = []
    for _, r in c.iterrows():
        t = f"<b>{e(r.nombre)}</b><br>{'DENUE' if r.fuente == 'denue' else 'Overture (no está en el DENUE)'}"
        if extra:
            t += extra(r)
        salida.append({"lat": round(r.lat, 6), "lon": round(r.lon, 6), "f": r.fuente,
                       "emp": float(r.empleados), "t": t})
    return salida


@lru_cache(maxsize=1)
def _poligonos() -> gpd.GeoDataFrame:
    return gpd.read_parquet(rutas.PROCESADOS / "manzanas_cajeme_poligonos.parquet")


# ----------------------------------------------------------------------------- Sondeo
def html_sondeo(s: Sondeo) -> str:
    m = s.mercado
    g = s.giro
    z = s.zona
    mz = manzanas()
    p = m.puntos
    captado_mz = pd.Series(s.captado[p.origen.eq("hogar").to_numpy()],
                           index=p.manzana[p.origen.eq("hogar")].to_numpy()).groupby(level=0).sum()
    captado_trabajo = float(s.captado[p.origen.eq("trabajo").to_numpy()].sum())
    from esquina.productos import a_metros
    xy = a_metros(s.lon, s.lat)[0]
    cerca = mz[np.hypot(mz.x - xy[0], mz.y - xy[1]) <= 2 * s.radio_m].copy()
    cerca["captado"] = captado_mz.reindex(cerca.index).fillna(0).to_numpy()
    canal = mz[f"g_{g.clave}"] * rutas.FACTOR_PRECIOS_ENIGH
    cerca["gasto"] = (cerca.hogares_hoy * canal.loc[cerca.index]).to_numpy()
    clase, cortes = _clases(cerca.captado.to_numpy())
    pol = _poligonos().set_index("cvegeo")
    pol = pol.loc[pol.index.intersection(cerca.cvegeo)]
    info = cerca.set_index("cvegeo")
    info["clase"] = clase
    feats = []
    for cve, geom in zip(pol.index, shapely.set_precision(pol.geometry.values, 1e-6)):
        r = info.loc[cve]
        nse = max(amai.NIVELES, key=lambda n: r[f"nse_{n}"])
        t = (f"<b>Manzana {cve[-7:-3]}-{cve[-3:]}</b><br>{r.hogares_hoy:,.0f} hogares · NSE más común {NOMBRES_NSE[nse]}"
             f"<br>Gasto en el canal: {pesos(r.gasto)}/mes<br>Este punto captaría: {pesos(r.captado)}/mes"
             + (f" ({100 * r.captado / r.gasto:.0f} %)" if r.gasto > 0 else ""))
        feats.append({"type": "Feature", "geometry": shapely.geometry.mapping(geom),
                      "properties": {"c": int(r.clase), "t": t}})

    comp = s.competidores
    def extra(r):
        return (f"<br>A {metros(r.distancia_m)} · {r.empleados:.0f} empleados aprox."
                f"<br>Ventas estimadas: {pesos(r.ventas_antes)}/mes → {pesos(r.ventas_despues)}/mes")
    datos = {
        "punto": [s.lat, s.lon], "radio": s.radio_m,
        "manzanas": {"type": "FeatureCollection", "features": feats},
        "competidores": _competidores_js(comp, extra),
    }
    leyenda_bins = _leyenda_clases(cortes, "Lo que captaría de cada manzana, $/mes")

    n_exist = len(s.ventas_existentes)
    mas_cercano = metros(comp.distancia_m.min()) if len(comp) else "más de " + metros(2 * s.radio_m)
    sat = z["demanda_por_competidor_vs_ciudad"]
    tiles = "".join([
        tile("Ventas estimadas al mes", rango_texto(*s.rango),
             "Gasto de hogares (ENIGH) → ajustado con Censos Económicos" if s.rango[1] > s.rango[0] + 0.5
             else "Gasto de hogares (ENIGH)"),
        tile("Frente a los negocios del giro", f"Percentil {s.percentil:.0f}",
             f"Vendería más que {s.percentil:.0f} de cada 100 de los {n_exist:,} que hay en Cajeme"),
        tile(f"Hogares a {metros(s.radio_m)}", f"{z['hogares']:,.0f}",
             f"{z['poblacion']:,.0f} personas · ingreso medio {pesos_corto(z['ingreso_hogar_mes'])}/mes"),
        tile(f"Competidores a {metros(s.radio_m)}", f"{z['competidores_denue'] + z['competidores_overture']}",
             f"{z['competidores_denue']} del DENUE + {z['competidores_overture']} de Overture · el más cercano a {mas_cercano}"),
        tile("Demanda por competidor", "—" if sat is None else f"{sat:.2f}×",
             "frente al promedio de la ciudad (más de 1 = zona menos competida)"),
    ])

    nse_vals = [100 * z["nse"][n] for n in reversed(amai.NIVELES)]
    nse_svg = barras([NOMBRES_NSE[n] for n in reversed(amai.NIVELES)], nse_vals,
                     [f"{v:.0f} %" for v in nse_vals], ancho=460, margen=50, maximo=max(nse_vals + [1]))

    top = comp.assign(pct=np.where(comp.ventas_antes > 0, comp.perdida / comp.ventas_antes, 0))
    top = top.sort_values("perdida", ascending=False).head(10)
    tabla_comp = tabla(
        [("Negocio", False), ("Distancia", True), ("Ventas hoy", True), ("Perdería", True)],
        [[e(r.nombre) + ("" if r.fuente == "denue" else " <span title='Overture'>°</span>"),
          metros(r.distancia_m), pesos(r.ventas_antes) + "/mes",
          f"{pesos(r.perdida)} ({100 * r.pct:.0f} %)"] for _, r in top.iterrows()]
    ) if len(top) else "<p class='sub'>No hay negocios del giro a menos de " + metros(2 * s.radio_m) + ".</p>"

    notas = list(s.notas)
    if captado_trabajo > 0:
        notas.insert(0, f"{pesos(captado_trabajo)} de las ventas estimadas vienen de gente que trabaja cerca, no que vive cerca.")
    notas += [
        "Rango de ventas: el valor bajo es lo que los hogares dicen gastar en este tipo de negocio (ENIGH 2024); "
        "el alto lo escala por lo que los negocios del giro en Cajeme realmente facturan frente a ese gasto "
        "(Censos Económicos 2024). Lo que la ENIGH no capta: gente que no declara todo, compras de negocios, visitantes.",
        f"Modelo de Huff: el cliente reparte su gasto entre los negocios a su alcance según tamaño y distancia "
        f"(β = {m.beta:g}, α = {m.alfa:g}, alcance máximo {metros(m.dmax)}). Los parámetros son supuestos, no "
        "se calibraron con ventas reales. El percentil es la cifra más robusta.",
        "Hogares del Censo 2020 crecidos al ritmo de Cajeme. Los fraccionamientos posteriores a 2020 no aparecen.",
    ]
    cuerpo = f"""
<p class="eyebrow">Sondeo · Cajeme, Sonora</p>
<h1>{e(g.nombre)}</h1>
<p class="sub">Punto {s.lat:.5f}, {s.lon:.5f} · radio de {metros(s.radio_m)} · negocio de {s.empleados:g} empleados · pesos de {e(rutas.INPC_ACTUAL_FECHA)}</p>
<section class="tiles">{tiles}</section>
<section class="card"><h2>Área de influencia</h2><div id="mapa" class="mapa"></div>
<div class="leyenda">{leyenda_bins}<span><i class="punto" style="background:var(--denue)"></i>Competidor (DENUE)</span>
<span><i class="punto" style="background:var(--overture)"></i>Competidor (solo Overture, medio peso)</span>
<span><i class="punto" style="background:var(--ink)"></i>Tu punto</span></div></section>
<section class="dos">
<div class="card"><h2>Nivel socioeconómico de los hogares a {metros(s.radio_m)} (AMAI 2024)</h2>{nse_svg}
<details><summary>Ver como tabla</summary>{tabla([("Nivel", False), ("% de hogares", True)], [[NOMBRES_NSE[n], f"{100 * z['nse'][n]:.1f}"] for n in reversed(amai.NIVELES)])}</details></div>
<div class="card"><h2>Competidores que más venderían de menos</h2>{tabla_comp}</div>
</section>
<section class="card" style="margin-top:16px"><h2>Cómo leer este reporte</h2><ul class="notas">{"".join(f"<li>{e(n)}</li>" for n in notas)}</ul></section>
"""
    script = """
const m=mapaBase('mapa',D.punto,15);
const R=RAMPA();
L.geoJSON(D.manzanas,{style:f=>({color:V('--surface'),weight:1,fillOpacity:f.properties.c<0?0.08:0.72,
  fillColor:f.properties.c<0?V('--ink-2'):R[f.properties.c]}),
  onEachFeature:(f,l)=>l.bindTooltip(f.properties.t,{sticky:true})}).addTo(m);
L.circle(D.punto,{radius:D.radio,color:V('--ink'),weight:1.5,fill:false,opacity:.8}).addTo(m);
competidores(m,D.competidores);
L.circleMarker(D.punto,{radius:9,color:V('--surface'),weight:3,fillColor:V('--ink'),fillOpacity:1})
 .bindTooltip('<b>Tu punto</b>',{permanent:true,direction:'top',offset:[0,-8]}).addTo(m);
"""
    return pagina(f"Sondeo · {g.nombre}", cuerpo, datos, script)


def _leyenda_clases(cortes: list[float], titulo: str, formato=pesos_corto) -> str:
    if not cortes:
        return f"<span>{e(titulo)}: sin datos</span>"
    limites = [None] + cortes + [None]
    partes = [f"<span>{e(titulo)}:</span>"]
    for k in range(len(cortes) + 1):
        a, b = limites[k], limites[k + 1]
        txt = f"menos de {formato(b)}" if a is None else (f"{formato(a)} o más" if b is None else f"{formato(a)}–{formato(b)}")
        partes.append(f'<span><i style="background:var(--s{k + 1})"></i>{e(txt)}</span>')
    return "".join(partes)


# ----------------------------------------------------------------------------- Radar
def html_radar(r: pd.DataFrame, lon: float, lat: float) -> str:
    mejor = r.iloc[0]
    tiles = "".join([
        tile("Giro mejor ubicado aquí", mejor.nombre, f"Percentil {mejor.percentil:.0f} frente a los negocios del giro"),
        tile("Giros por encima de la mediana", f"{(r.percentil >= 50).sum()} de {len(r)}",
             "Venderían más que el negocio típico de su giro"),
    ])
    svg = barras(r.nombre.tolist(), r.percentil.tolist(), [f"{v:.0f}" for v in r.percentil],
                 ancho=1060, margen=290, maximo=100)
    filas = [[e(x.nombre), f"{x.percentil:.0f}", rango_texto(x.ventas_bajo, x.ventas_alto), metros(x.radio_m),
              f"{x.competidores_radio:.0f}", metros(x.mas_cercano_m),
              "—" if x.demanda_por_competidor_vs_ciudad is None or not np.isfinite(x.demanda_por_competidor_vs_ciudad)
              else f"{x.demanda_por_competidor_vs_ciudad:.2f}×"] for _, x in r.iterrows()]
    cuerpo = f"""
<p class="eyebrow">Radar · Cajeme, Sonora</p>
<h1>¿Qué giro conviene en este punto?</h1>
<p class="sub">Punto {lat:.5f}, {lon:.5f} · un negocio de tamaño típico de cada giro · pesos de {e(rutas.INPC_ACTUAL_FECHA)} al mes</p>
<section class="tiles">{tiles}</section>
<section class="card"><h2>Percentil frente a los negocios del mismo giro</h2>
<p class="sub" style="margin-bottom:10px">100 = vendería más que todos los negocios del giro que ya existen en Cajeme.</p>{svg}</section>
<section class="card"><h2>Ubicación</h2><div id="mapa" class="mapa" style="height:380px"></div>
<div class="leyenda"><span>Círculos: 800 m, 1.5 km y 3 km (radios de conveniencia, intermedio y destino)</span></div></section>
<section class="card"><h2>Detalle por giro</h2>
{tabla([("Giro", False), ("Percentil", True), ("Ventas al mes", True), ("Radio", True), ("Competidores en el radio", True),
        ("Más cercano", True), ("Demanda por competidor", True)], filas)}
<ul class="notas" style="margin-top:12px"><li>El percentil compara el punto con los negocios del mismo giro medidos con el mismo modelo; es la cifra más robusta.</li>
<li>Ventas: gasto de hogares (ENIGH 2024) → ajustado con lo que el giro factura en Cajeme (Censos Económicos 2024). Un solo valor = no hay dato confiable para ajustar.</li>
<li>Demanda por competidor: gasto del canal en el radio entre el número de competidores, frente al promedio de la ciudad.</li></ul></section>
"""
    script = """
const m=mapaBase('mapa',D.punto,13);
for(const r of [800,1500,3000]) L.circle(D.punto,{radius:r,color:V('--ink'),weight:1,fill:false,opacity:.6}).addTo(m);
L.circleMarker(D.punto,{radius:9,color:V('--surface'),weight:3,fillColor:V('--ink'),fillOpacity:1}).addTo(m);
"""
    return pagina("Radar · Cajeme", cuerpo, {"punto": [lat, lon]}, script)


# ----------------------------------------------------------------------------- Atlas
def html_atlas(a: pd.DataFrame, clave: str, resolucion: int, competidores: pd.DataFrame) -> str:
    from esquina.giros import giro as _giro
    g = _giro(clave)
    cortes = [20, 40, 60, 80]
    clase = np.searchsorted(cortes, a.percentil.to_numpy(), side="right")
    feats = []
    for r, c in zip(a.itertuples(), clase):
        anillo = [[round(lng, 6), round(lat, 6)] for lat, lng in h3.cell_to_boundary(r.h3)]
        anillo.append(anillo[0])
        t = (f"<b>Percentil {r.percentil:.0f}</b><br>Ventas: {rango_texto(r.ventas_bajo, r.ventas_alto)}/mes"
             f"<br>{r.hogares_radio:,.0f} hogares a {metros(g.radio_m)} · {r.competidores_radio} competidores"
             f"<br>El más cercano a {metros(r.mas_cercano_m)}<br>{r.lat:.5f}, {r.lon:.5f}")
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [anillo]},
                      "properties": {"c": int(c), "t": t}})
    datos = {"hex": {"type": "FeatureCollection", "features": feats},
             "competidores": _competidores_js(competidores),
             "centro": [float(a.lat.median()), float(a.lon.median())]}
    from esquina.productos import mejores
    top = mejores(a, 15, g.radio_m)
    # Encuadre: los hexágonos a menos de 10 km del centro de población (la ciudad, no todo el municipio).
    from esquina.productos import a_metros
    xy = a_metros(a.lon.to_numpy(), a.lat.to_numpy())
    w = a.hogares_radio.to_numpy() + 1e-9
    centro = [np.average(xy[:, 0], weights=w), np.average(xy[:, 1], weights=w)]
    cerca = a[np.hypot(xy[:, 0] - centro[0], xy[:, 1] - centro[1]) <= 10_000]
    cerca = cerca if len(cerca) else a
    datos["limites"] = [[float(cerca.lat.min()), float(cerca.lon.min())], [float(cerca.lat.max()), float(cerca.lon.max())]]
    filas = [[str(i + 1), f'<a href="https://www.openstreetmap.org/?mlat={r.lat:.5f}&mlon={r.lon:.5f}#map=17/{r.lat:.5f}/{r.lon:.5f}">{r.lat:.5f}, {r.lon:.5f}</a>',
              f"{r.percentil:.0f}", rango_texto(r.ventas_bajo, r.ventas_alto), f"{r.hogares_radio:,.0f}",
              f"{r.competidores_radio}", metros(r.mas_cercano_m)] for i, r in enumerate(top.itertuples())]
    tiles = "".join([
        tile("Hexágonos evaluados", f"{len(a):,}", f"H3 resolución {resolucion}, localidades urbanas"),
        tile("Mejor hexágono", f"Percentil {a.percentil.iloc[0]:.0f}", rango_texto(a.ventas_bajo.iloc[0], a.ventas_alto.iloc[0]) + " al mes"),
        tile("Hexágonos sobre el percentil 80", f"{(a.percentil >= 80).sum():,}", "Venderían más que 4 de cada 5 negocios actuales"),
        tile("Competidores en el municipio", f"{len(competidores):,}",
             f"{(competidores.fuente == 'denue').sum():,} DENUE + {(competidores.fuente == 'overture').sum():,} Overture"),
    ])
    rangos = ["menos de 20", "20–40", "40–60", "60–80", "80 o más"]
    leyenda = "<span>Percentil de un negocio nuevo:</span>" + "".join(
        f'<span><i style="background:var(--s{k + 1})"></i>{t}</span>' for k, t in enumerate(rangos))
    cuerpo = f"""
<p class="eyebrow">Atlas · Cajeme, Sonora</p>
<h1>¿Dónde abrir: {e(g.nombre.lower())}?</h1>
<p class="sub">Cada hexágono = un negocio nuevo de tamaño típico en su centro, compitiendo con los que ya existen · pesos de {e(rutas.INPC_ACTUAL_FECHA)}</p>
<section class="tiles">{tiles}</section>
<section class="card"><h2>Mapa</h2><div id="mapa" class="mapa" style="height:620px"></div>
<div class="leyenda">{leyenda}<span><i class="punto" style="background:var(--denue)"></i>Competidor (DENUE)</span>
<span><i class="punto" style="background:var(--overture)"></i>Competidor (solo Overture)</span></div></section>
<section class="card"><h2>Los 15 mejores puntos</h2>
<p class="sub" style="margin-bottom:8px">Separados al menos {metros(g.radio_m)} entre sí, para no listar hexágonos pegados que se reparten los mismos clientes.</p>
{tabla([("#", True), ("Centro", False), ("Percentil", True), ("Ventas al mes", True), (f"Hogares a {metros(g.radio_m)}", True),
        ("Competidores", True), ("Más cercano", True)], filas)}
<ul class="notas" style="margin-top:12px"><li>Cada hexágono se evalúa por separado: abrir en uno cambia el resultado de sus vecinos.</li>
<li>El modelo sólo ve hogares y empleo; no ve tráfico vehicular, centros comerciales ni la visibilidad del local. Visita el punto antes de decidir.</li></ul></section>
"""
    script = """
const m=mapaBase('mapa',D.centro,12);
const R=RAMPA();
const capa=L.geoJSON(D.hex,{style:f=>({color:V('--surface'),weight:1,fillColor:R[f.properties.c],fillOpacity:.68}),
  onEachFeature:(f,l)=>l.bindTooltip(f.properties.t,{sticky:true})}).addTo(m);
m.fitBounds(D.limites);
competidores(m,D.competidores.map(c=>({...c,emp:0})));
"""
    return pagina(f"Atlas · {g.nombre}", cuerpo, datos, script)
