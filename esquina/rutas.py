"""Rutas de datos y constantes generales."""

from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = Path(os.environ.get("ESQUINA_DATOS", RAIZ / "datos"))
CRUDOS = DATOS / "crudos"
EXTRAIDOS = CRUDOS / "x"
PROCESADOS = DATOS / "procesados"

# Municipio piloto: Cajeme, Sonora
ENTIDAD = "26"
MUNICIPIO = "018"

# Proyección métrica para distancias: UTM zona 12 norte (cubre Sonora)
CRS_METROS = "EPSG:32612"
CRS_GRADOS = "EPSG:4326"

# Estados del noroeste cuyos hogares urbanos de la ENIGH sirven de "alberca" para
# reconstruir los hogares de cada manzana: Baja California, BCS, Chihuahua, Sinaloa, Sonora.
ENTIDADES_REGION = ("02", "03", "08", "25", "26")
# Tamaños de localidad urbanos en la ENIGH (2 500 habitantes o más)
TAM_LOC_URBANO = ("1", "2", "3")

# --- Precios (INPC general, base 2Q julio 2018 = 100; INEGI) ----------------------------
# La ENIGH 2024 publica el gasto a precios de agosto de 2024.
INPC_AGO_2024 = 136.013
# Promedio de 2023, año de referencia de los Censos Económicos 2024.
INPC_PROM_2023 = 129.783
# Último dato disponible al armar los datos (octubre de 2026).
INPC_ACTUAL = 147.026
INPC_ACTUAL_FECHA = "octubre de 2026"
FACTOR_PRECIOS_ENIGH = INPC_ACTUAL / INPC_AGO_2024

# --- Hogares -------------------------------------------------------------------------------
# El Censo es de 2020. Cajeme creció 0.64 % anual entre 2010 y 2020 (409 310 → 436 484
# habitantes). Se aplica ese ritmo a 6 años. Los fraccionamientos nuevos posteriores a 2020
# NO aparecen en el Censo: en zonas de crecimiento la demanda sale subestimada.
CRECIMIENTO_HOGARES = 1.0064 ** 6
