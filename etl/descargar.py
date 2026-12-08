"""Descarga los datos crudos (≈ 300 MB comprimidos) y los descomprime en datos/crudos/x/.

Uso:  python -m etl.descargar [--overture]

Con ``--overture`` también baja los lugares de Overture Maps dentro del rectángulo de
Cajeme (lectura anónima de S3 con DuckDB; tarda unos minutos).
"""

from __future__ import annotations

import argparse
import shutil
import urllib.request
import zipfile

from esquina import rutas

INEGI = "https://www.inegi.org.mx/contenidos"
ARCHIVOS = {
    # carpeta en crudos/x : URL
    "censo_26": f"{INEGI}/programas/ccpv/2020/datosabiertos/ageb_manzana/ageb_mza_urbana_26_cpv2020_csv.zip",
    "mg_26": f"{INEGI}/productos/prod_serv/contenidos/espanol/bvinegi/productos/geografia/marcogeo/889463807469/26_sonora.zip",
    "enigh2024_datosabiertos": f"{INEGI}/programas/enigh/nc/2024/datosabiertos/conjunto_de_datos_enigh2024_ns_csv.zip",
    "denue_26": f"{INEGI}/masiva/denue/denue_26_csv.zip",
    "ce2024_son": f"{INEGI}/programas/ce/2024/datosabiertos/conjunto_de_datos_ce_son_2024_csv.zip",
    "inpc2018a": f"{INEGI}/programas/inpc/2018a/datosabiertos/conjunto_de_datos_inpc_indicador_mensual_csv.zip",
}
AMAI = "https://amai.org/descargas/NOTA_METODOLOGICA_NSE_AMAI_2024_v6.pdf"

OVERTURE_RELEASE = "2026-11-18.0"
# Rectángulo que contiene al municipio de Cajeme (lon/lat)
CAJEME_BBOX = (-110.16, 27.01, -109.53, 28.41)


def bajar(url: str, destino) -> None:
    if destino.exists():
        print(f"ya está: {destino.name}")
        return
    print(f"bajando {url}")
    tmp = destino.with_suffix(destino.suffix + ".parcial")
    with urllib.request.urlopen(url, timeout=600) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.rename(destino)


def overture() -> None:
    import duckdb
    destino = rutas.CRUDOS / "overture" / "places_cajeme_bbox.parquet"
    destino.parent.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = CAJEME_BBOX
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("CREATE SECRET anon (TYPE s3, PROVIDER config, KEY_ID '', SECRET '', REGION 'us-west-2')")
    src = f"s3://overturemaps-us-west-2/release/{OVERTURE_RELEASE}/theme=places/type=place/*"
    con.execute(f"""
    COPY (
      SELECT id, names.primary AS nombre, confidence, operating_status, basic_category,
             taxonomy.primary AS categoria, taxonomy.hierarchy AS jerarquia, taxonomy.alternates AS alternas,
             brand.names.primary AS marca, sources[1].dataset AS fuente, sources[1].license AS licencia,
             (bbox.xmin + bbox.xmax) / 2 AS lon, (bbox.ymin + bbox.ymax) / 2 AS lat
      FROM read_parquet('{src}', hive_partitioning = 1)
      WHERE bbox.xmin > {x0} AND bbox.xmax < {x1} AND bbox.ymin > {y0} AND bbox.ymax < {y1}
    ) TO '{destino}' (FORMAT parquet)""")
    print(f"Overture: {destino}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--overture", action="store_true")
    a = p.parse_args()
    rutas.EXTRAIDOS.mkdir(parents=True, exist_ok=True)
    for carpeta, url in ARCHIVOS.items():
        zip_ = rutas.CRUDOS / f"{carpeta}.zip"
        bajar(url, zip_)
        if not (rutas.EXTRAIDOS / carpeta).exists():
            with zipfile.ZipFile(zip_) as z:
                z.extractall(rutas.EXTRAIDOS / carpeta)
    bajar(AMAI, rutas.CRUDOS / "amai_nse_2024.pdf")
    if a.overture:
        overture()


if __name__ == "__main__":
    main()
