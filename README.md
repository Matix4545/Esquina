# esquina

Herramienta interna de inteligencia de ubicación para **Cajeme, Sonora**: estima cuánto
vendería un negocio en un punto, frente a quién compite y qué zonas de la ciudad están
menos atendidas. Usa sólo datos abiertos (INEGI, AMAI, Overture Maps) y un modelo de Huff.

Tres productos:

| Producto | Pregunta | Comando |
|---|---|---|
| **Sondeo** | ¿Cuánto vendería una tortillería *aquí*? | `python -m esquina sondeo --giro tortilleria --lat 27.4863 --lon -109.9406` |
| **Radar** | ¿Qué giro conviene en *este* local? | `python -m esquina radar --lat 27.4863 --lon -109.9406` |
| **Atlas** | ¿*Dónde* abro una farmacia? | `python -m esquina atlas --giro farmacia` |

Cada uno escribe un reporte HTML autocontenido en `reportes/` (mapa incluido). Hay ejemplos
en [`ejemplos/`](ejemplos/). `python -m esquina giros` lista los 26 giros.

## App web

[`web/`](web/) es una app de una sola página que hace el Sondeo y el Radar en el navegador,
sin servidor: se toca un punto en el plano (o se pegan coordenadas de Google Maps), se elige
el giro y sale la venta estimada, el percentil, la zona y a quién le quitaría clientes. Con
«Todos los giros» ordena los 26 giros para ese punto, y con «Mejores lugares» prueba el
giro en cada manzana de una localidad (el Atlas, por manzana en vez de hexágono), pinta el
plano con el percentil que tendría un negocio nuevo y propone los 5 mejores lugares
separados entre sí, con su colonia y un enlace a Google Maps.

```bash
python -m esquina web                     # regenera web/datos.json y web/manzanas.json
cd web && python -m http.server 8000      # abrir http://localhost:8000
```

El cálculo es el mismo modelo de Huff de `esquina/huff.py` reescrito en JavaScript; da las
mismas ventas que Python (error relativo < 0.03 %). Si los mosaicos de OpenStreetMap no
cargan, el plano de manzanas del INEGI sirve de mapa base.

## Instalación

```bash
cd esquina
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q          # 28 pruebas
```

Los datos procesados de Cajeme vienen en `datos/procesados/`, así que los tres productos
funcionan sin bajar nada. Para regenerarlos o cambiar de municipio, ver
[Regenerar los datos](#regenerar-los-datos).

## Cómo funciona

```
Censo 2020 por manzana ─┐
                        ├─► hogares sintéticos por manzana ─► NSE, ingreso y gasto por giro ─┐
ENIGH 2024 (noroeste) ──┘        (calibración)                    (canal de compra)          │
                                                                                             ├─► Huff ─► ventas, percentil,
DENUE 11/2026 + Overture ──────────────► competidores (tamaño, ubicación) ──────────────────┘          canibalización
Censos Económicos 2024 ────────────────► ajuste del nivel (rango alto)
```

1. **Hogares por manzana.** Las 11,067 viviendas urbanas de la ENIGH 2024 en Baja
   California, BCS, Chihuahua, Sinaloa y Sonora forman una "alberca". Para cada una de las
   5,936 manzanas habitadas de Cajeme se repondera la alberca (calibración por entropía con
   penalización) hasta reproducir lo que el Censo dice de esa manzana: internet, auto,
   computadora, TV de paga, streaming, lavadora, microondas, dormitorios, cuartos,
   ocupantes, ocupados, escolaridad, educación posbásica e IMSS. Así cada manzana hereda
   la mezcla de **NSE AMAI 2024** (regla de 6 variables), el ingreso y el gasto de los
   hogares que se le parecen.
   * Los "\*" del Censo (conteos de 1 o 2 protegidos) se toman como 1.5 cuando el
     denominador se publicó; si no, se usa el AGEB.
   * El Censo es de 2020 y la ENIGH de 2024: las proporciones del Censo se desplazan
     (en logit) por la diferencia entre el Sonora urbano del Censo y el de la ENIGH
     (por ejemplo, internet 65 % → 80 %).
2. **Gasto por giro y canal.** Cada giro junta las claves de gasto de la ENIGH de lo
   que vende y los *lugares de compra* que le corresponden (`esquina/giros.py`). Las
   tortillas compradas en el OXXO o en el súper no son mercado de la tortillería; el gasto
   sin lugar se reparte en la proporción conocida. Pesos de hoy con el INPC.
3. **Competidores.** Todos los establecimientos del DENUE del giro (clase SCIAN), con su
   rango de personal ocupado. Se agregan los lugares de Overture Maps (sobre todo páginas
   de Facebook) que no tienen pareja del mismo giro en el DENUE a menos de 100 m, con
   confianza ≥ 0.5 y **medio peso** (muchos son negocios caseros o cerrados).
4. **Modelo de Huff.** Cada manzana reparte su gasto entre los negocios a su alcance según
   tamaño^α y distancia^−β, con un alcance máximo de 3 radios. En los giros de comida una
   parte del gasto (20–35 %) se reparte según el empleo del DENUE: la gente come cerca de
   donde trabaja.
5. **Rango.** El valor bajo es el gasto que los hogares declaran (ENIGH). El alto lo
   multiplica por lo que los negocios del giro en Cajeme facturan frente a ese gasto según
   los Censos Económicos 2024 (`datos/procesados/ajuste_ce2024.json`).

La cifra más robusta del reporte es el **percentil**: cómo quedaría el punto frente a los
negocios del mismo giro que ya existen, medidos con el mismo modelo. No depende de que el
nivel absoluto sea correcto.

## Qué tan confiable es

### Prueba ciega con la ENIGH (`python -m etl.validar`)

Se dejan fuera las viviendas de una UPM (≈ 6 viviendas vecinas) y se predicen con el resto
de la alberca, usando sólo los promedios de esa UPM en las variables del Censo, igual que
con una manzana. 1,500 UPMs del noroeste urbano:

| Indicador | R² del modelo | R² usando el promedio regional |
|---|---|---|
| Gasto total del hogar | 0.39 | 0.00 |
| Ingreso | 0.42 | 0.00 |
| Gasto en restaurantes | 0.15 | 0.00 |
| Gasto en abarrotes | 0.10 | 0.00 |
| Gasto en estéticas | 0.10 | 0.00 |
| Gasto en tortillerías | 0.06 | 0.00 |
| Gasto en farmacias | 0.01 | 0.00 |
| Hogares en el NSE equivocado (diferencia entre repartos) | 35 % | 44 % |

El gasto en un giro dado es muy ruidoso hogar por hogar (una semana de registro), por eso
su R² por UPM es bajo aun si el promedio por zona es correcto. El modelo ordena bien
zonas ricas y pobres; no adivina el gasto de una manzana en particular.

### Ventas reales de Cajeme (Censos Económicos 2024)

Cociente entre lo que facturan los negocios de cada giro en Cajeme (2023) y el gasto de
hogares que el modelo les asigna:

| Cerca de 1 | 1.5 – 3 | 4 – 10 | Más de 10 |
|---|---|---|---|
| restaurante 0.98, fonda 0.71, estética 1.14, lavado de autos 1.27 | lavandería 1.49, comida para llevar 1.75, papelería 1.76, consultorio 2.24, dentista 2.43, abarrotes 2.48, tortillería 2.70 | frutería 4.43, purificadora 5.43, llantera 5.71, taller 6.26, carnicería 6.71, farmacia 8.03, panadería 9.03 | ferretería 10.1, cafetería 10.6, depósito 17.6, florería 26.6 |

Un cociente alto quiere decir que el giro vende mucho a quien no es un hogar de Cajeme
(constructores, otros negocios, gente de fuera) o que la ENIGH capta poco ese gasto
(alcohol, medicinas, antojos). En esos giros el monto absoluto es poco confiable y sólo
sirve el percentil. Gimnasio, óptica, veterinaria y ropa tienen cifras confidenciales o
incompletas en los Censos: no se ajustan.

### Prueba de equilibrio (`python -m esquina equilibrio`)

Si los negocios crecen donde hay clientes, los que el modelo ve con más demanda cercana
(sin usar su tamaño) deberían ser los más grandes en el DENUE. **No pasa:** la
correlación de rangos entre ventas modeladas y personal ocupado va de −0.3 a +0.27 según
el giro y el β. Los negocios grandes se juntan en corredores y en el centro, donde la
demanda residencial por negocio es baja. Conclusión:

* El modelo sirve para comparar puntos **dentro de zonas habitacionales** y para ver
  huecos de cobertura.
* **Subestima** el centro y los corredores comerciales: no ve tráfico, centros
  comerciales, visibilidad ni viajes con varios destinos.
* Los β y α son supuestos razonables (2.0 conveniencia, 1.6 intermedio, 1.3 destino;
  α = 0.5). Calibrarlos requiere ventas reales de algunos negocios. Con 10–20 datos de
  venta mensual de negocios conocidos se pueden ajustar.

### Otros límites

* Hogares del Censo 2020 crecidos 0.64 % anual. Los fraccionamientos construidos después
  de 2020 no tienen hogares en el modelo: en zonas de crecimiento la demanda sale baja.
* Sólo localidades urbanas (408 mil de los 436 mil habitantes de Cajeme).
* El tamaño de los negocios es el rango del DENUE (0–5 personas = 3). No hay superficie
  ni horario.
* Overture trae páginas de negocios cerrados o repetidos. Se usan con medio peso;
  `--sin-overture` usa sólo el DENUE.

## Regenerar los datos

```bash
python -m etl.descargar --overture   # ≈ 300 MB comprimidos (INEGI, AMAI, Overture)
python -m etl.censo                  # manzanas de Cajeme
python -m etl.enigh                  # hogares ENIGH con NSE y gasto por giro
python -m etl.demanda                # calibración manzana por manzana (≈ 1 min)
python -m etl.negocios               # DENUE + Overture
python -m etl.colonias               # colonia de cada manzana (del DENUE, para ubicarse)
python -m etl.validar                # prueba ciega + Censos Económicos (unos minutos)
python -m esquina equilibrio
```

Otro municipio: cambiar `ENTIDAD`, `MUNICIPIO`, la proyección y el crecimiento en
`esquina/rutas.py`, el rectángulo de Overture en `etl/descargar.py` y las URLs del
estado. Los precios se actualizan con `INPC_ACTUAL` en `esquina/rutas.py`.

## Estructura

```
esquina/          paquete: amai, giros (tabla de equivalencias), calibracion, huff,
                  mercado, productos (sondeo, radar, atlas, equilibrio), reporte, web, CLI
web/              app web (index.html + datos exportados)
etl/              descarga y procesamiento de datos
datos/procesados  datos listos para los productos (versionados)
ejemplos/         reportes de muestra
tests/            pytest
```

## Fuentes y licencias

* **INEGI**: Censo de Población y Vivienda 2020 (manzana urbana), Marco Geoestadístico
  2020, ENIGH 2024 (nueva serie), DENUE 11/2026, Censos Económicos 2024, INPC. Términos de
  Libre Uso de la Información del INEGI: se puede usar y redistribuir citando la fuente.
* **AMAI**: regla NSE 2024 (nota metodológica, octubre 2023).
* **Overture Maps Foundation**: Places, release 2026-11-18.0. CDLA-Permissive-2.0
  (algunas fuentes, Apache-2.0). Atribución: © Overture Maps Foundation.
* **OpenStreetMap**: mapa base de los reportes, © colaboradores de OpenStreetMap (ODbL).
  Para uso intensivo conviene un proveedor de mosaicos propio.
* **Leaflet** 1.9.4 (BSD-2-Clause), incluido en `esquina/vendor/leaflet`.
* No se usa Google Places: sus términos no permiten guardar sus datos ni mostrarlos sobre
  mapas que no sean de Google.
