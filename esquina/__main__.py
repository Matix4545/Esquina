"""Línea de comandos.

  python -m esquina giros
  python -m esquina sondeo  --giro tortilleria --lat 27.4863 --lon -109.9406 [--empleados 3] [--radio 800]
  python -m esquina radar   --lat 27.4863 --lon -109.9406 [--giros farmacia,papeleria]
  python -m esquina atlas   --giro farmacia [--resolucion 9]
  python -m esquina equilibrio
  python -m esquina web          (datos de la app web en web/)

Cada producto escribe un reporte HTML en ``reportes/`` (o donde diga ``--salida``) y un
resumen en la terminal. ``--sin-overture`` usa sólo competidores del DENUE.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from esquina import rutas
from esquina.giros import GIROS
from esquina.reporte import html_atlas, html_radar, html_sondeo, metros, pesos, rango_texto

REPORTES = rutas.RAIZ / "reportes"


def _escribir(texto: str, salida: str | None, nombre: str) -> Path:
    destino = Path(salida) if salida else REPORTES / nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")
    return destino


def _punto(a) -> tuple[float, float]:
    if not (26.5 < a.lat < 28.5 and -111.0 < a.lon < -109.0):
        sys.exit("El punto está fuera de Cajeme. Recuerda: --lat ~27.5 y --lon ~-109.9 (negativa).")
    return a.lon, a.lat


def cmd_giros(a) -> None:
    for g in GIROS:
        print(f"{g.clave:15s} {g.nombre:45s} β={g.beta:<4g} radio={metros(g.radio_m)}")


def cmd_sondeo(a) -> None:
    from esquina.productos import sondeo
    lon, lat = _punto(a)
    s = sondeo(a.giro, lon, lat, empleados=a.empleados, radio_m=a.radio, overture=not a.sin_overture)
    z = s.zona
    print(f"{s.giro.nombre} en {lat:.5f}, {lon:.5f}")
    print(f"  Ventas estimadas: {rango_texto(*s.rango)} al mes")
    print(f"  Percentil frente a {len(s.ventas_existentes):,} negocios del giro: {s.percentil:.0f}")
    print(f"  A {metros(s.radio_m)}: {z['hogares']:,.0f} hogares, {z['competidores_denue']} competidores DENUE "
          f"+ {z['competidores_overture']} Overture")
    for n in s.notas:
        print(f"  · {n}")
    archivo = _escribir(html_sondeo(s), a.salida, f"sondeo_{a.giro}_{lat:.4f}_{lon:.4f}.html")
    print(f"Reporte: {archivo}")


def cmd_radar(a) -> None:
    from esquina.productos import radar
    lon, lat = _punto(a)
    claves = a.giros.split(",") if a.giros else None
    r = radar(lon, lat, claves, overture=not a.sin_overture)
    vista = pd.DataFrame({
        "giro": r.nombre, "percentil": r.percentil.round(0).astype(int),
        "ventas_mes": [rango_texto(b, c) for b, c in zip(r.ventas_bajo, r.ventas_alto)],
        "competidores": r.competidores_radio, "radio": r.radio_m.map(metros),
    })
    print(vista.to_string(index=False))
    archivo = _escribir(html_radar(r, lon, lat), a.salida, f"radar_{lat:.4f}_{lon:.4f}.html")
    print(f"Reporte: {archivo}")


def cmd_atlas(a) -> None:
    from esquina.mercado import mercado
    from esquina.productos import atlas
    t = atlas(a.giro, resolucion=a.resolucion, empleados=a.empleados, overture=not a.sin_overture)
    print(t.head(10)[["lat", "lon", "percentil", "ventas_bajo", "ventas_alto", "competidores_radio"]]
          .round({"lat": 5, "lon": 5, "percentil": 0, "ventas_bajo": 0, "ventas_alto": 0}).to_string(index=False))
    comp = mercado(a.giro, overture=not a.sin_overture).competidores
    archivo = _escribir(html_atlas(t, a.giro, a.resolucion, comp), a.salida, f"atlas_{a.giro}_r{a.resolucion}.html")
    if a.csv:
        t.to_csv(a.csv, index=False)
    print(f"Reporte: {archivo}")


def cmd_equilibrio(a) -> None:
    from esquina.productos import equilibrio
    t = equilibrio()
    destino = rutas.PROCESADOS / "equilibrio.csv"
    t.to_csv(destino, index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(t.round(3).to_string(index=False))
    print(f"Guardado en {destino}")


def cmd_web(a) -> None:
    from esquina import web
    web.main()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="esquina", description="Inteligencia de ubicación para Cajeme")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("giros", help="lista los giros disponibles").set_defaults(f=cmd_giros)

    def comun(sp, punto=True, giro=True):
        if punto:
            sp.add_argument("--lat", type=float, required=True)
            sp.add_argument("--lon", type=float, required=True)
        if giro:
            sp.add_argument("--giro", required=True, choices=[g.clave for g in GIROS])
        sp.add_argument("--sin-overture", action="store_true", help="sólo competidores del DENUE")
        sp.add_argument("--salida", help="archivo HTML de salida")

    s = sub.add_parser("sondeo", help="un punto, un giro")
    comun(s)
    s.add_argument("--empleados", type=float, help="tamaño del negocio (por omisión, el mediano del giro)")
    s.add_argument("--radio", type=float, help="radio de reporte en metros")
    s.set_defaults(f=cmd_sondeo)

    r = sub.add_parser("radar", help="un punto, varios giros")
    comun(r, giro=False)
    r.add_argument("--giros", help="claves separadas por coma (por omisión, todos)")
    r.set_defaults(f=cmd_radar)

    t = sub.add_parser("atlas", help="mapa de hexágonos para un giro")
    comun(t, punto=False)
    t.add_argument("--resolucion", type=int, default=9, help="resolución H3 (8 = 0.7 km², 9 = 0.1 km²)")
    t.add_argument("--empleados", type=float)
    t.add_argument("--csv", help="guardar también la tabla de hexágonos")
    t.set_defaults(f=cmd_atlas)

    sub.add_parser("equilibrio", help="prueba de equilibrio sobre los negocios existentes").set_defaults(f=cmd_equilibrio)
    sub.add_parser("web", help="exporta los datos de la app web (web/)").set_defaults(f=cmd_web)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
