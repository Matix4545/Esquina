"""Tabla de equivalencias: el corazón del modelo.

Cada giro une tres catálogos:

* ENIGH 2024 (nueva serie): las claves de gasto que compra el cliente del giro y los
  *lugares de compra* (variable ``lugar_comp``) que corresponden a este tipo de negocio.
  Así no se cuenta como mercado de la tortillería el pan o las tortillas que se compran
  en el súper o en el OXXO.
* SCIAN (DENUE y Censos Económicos): las clases de actividad de los competidores.
* Overture Places: categorías y palabras en el nombre para reconocer competidores
  que no están en el DENUE.

Parámetros del modelo de Huff por giro:

* ``beta``: fricción de la distancia. Alto = la gente no se mueve lejos (tortillería);
  bajo = maneja si el lugar vale la pena (restaurante).
* ``alfa``: peso del tamaño (personal ocupado) en el atractivo de cada negocio.
* ``radio_m``: radio del área de influencia que se reporta.
* ``trabajo``: fracción del gasto que ocurre cerca del trabajo y no de la casa (comida
  fuera). Esa parte se reparte según el empleo del DENUE (población flotante).

Los valores de ``beta`` y ``alfa`` son supuestos razonables, NO calibrados con ventas
reales: ver README, sección "Qué tan confiable es".

Códigos de lugar de compra (ENIGH): 01 mercado, 02 tianguis, 03 ambulantes,
04 abarrotes, 05 tiendas específicas del ramo, 06 supermercados, 07 departamentales,
08 extranjero, 09 membresía, 10 conveniencia, 11 restaurantes, 12 fondas/loncherías,
13 cafeterías, 14 bar, 15 Diconsa, 16 Liconsa, 17 persona particular, 18 internet,
00 no aplica (sobre todo servicios).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

LUGARES = {
    "00": "No aplica / sin dato",
    "01": "Mercado",
    "02": "Tianguis",
    "03": "Vendedores ambulantes",
    "04": "Tiendas de abarrotes",
    "05": "Tiendas del ramo",
    "06": "Supermercados",
    "07": "Tiendas departamentales",
    "08": "Compras fuera del país",
    "09": "Tiendas con membresía",
    "10": "Tiendas de conveniencia",
    "11": "Restaurantes",
    "12": "Fondas, loncherías, torterías",
    "13": "Cafeterías",
    "14": "Bar o cantina",
    "15": "Diconsa",
    "16": "Liconsa",
    "17": "Persona particular",
    "18": "Internet",
}

# Rango de personal ocupado del DENUE → valor representativo
PERSONAL_DENUE = {
    "0 a 5 personas": 3,
    "6 a 10 personas": 8,
    "11 a 30 personas": 20,
    "31 a 50 personas": 40,
    "51 a 100 personas": 75,
    "101 a 250 personas": 175,
    "251 y más personas": 300,
}

CONVENIENCIA = dict(beta=2.0, radio_m=800)
INTERMEDIO = dict(beta=1.6, radio_m=1500)
DESTINO = dict(beta=1.3, radio_m=3000)


@dataclass(frozen=True)
class Giro:
    clave: str
    nombre: str
    claves_gasto: tuple[str, ...]          # prefijos de clave de gasto ENIGH
    lugares: tuple[str, ...] | None        # None = cualquier lugar (servicios)
    scian: tuple[str, ...]
    beta: float
    radio_m: int
    alfa: float = 0.5
    trabajo: float = 0.0
    excluir_gasto: tuple[str, ...] = ()
    overture_categorias: tuple[str, ...] = ()
    overture_nombre: str | None = None     # expresión regular sobre el nombre
    nota: str = ""
    regex: re.Pattern | None = field(default=None, init=False, compare=False, repr=False)

    def __post_init__(self):
        if self.overture_nombre:
            object.__setattr__(self, "regex", re.compile(self.overture_nombre, re.IGNORECASE))

    def es_gasto(self, clave: str) -> bool:
        return clave.startswith(self.claves_gasto) and not clave.startswith(self.excluir_gasto or ("~",))


_CARNES = ("0112", "181114", "181115", "181116", "181117", "181118", "181119", "181120",
           "181121", "181122", "181123", "181124", "181125", "181153", "181158")
_FRUTAS_VERDURAS = ("0116", "0117", "181134", "181135", "181136", "181137", "181138",
                    "181139", "181141", "181142", "181163", "181165")
_ALIMENTOS_PREPARADOS = ("111111", "111112", "111113", "111114")

GIROS: tuple[Giro, ...] = (
    Giro("abarrotes", "Tienda de abarrotes o minisúper",
         claves_gasto=("01", "02", "0561", "1312", "1811"), lugares=("04", "10"),
         scian=("461110", "462112"), alfa=0.5, **CONVENIENCIA,
         overture_categorias=("grocery_store", "convenience_store", "food_and_beverage_store"),
         overture_nombre=r"abarrote|miscel[aá]nea|tiendita|\boxxo\b|\bextra\b|\bkiosko\b|mini ?s[uú]per",
         nota="Incluye tiendas de conveniencia (OXXO y similares) como competencia y su gasto como mercado."),
    Giro("tortilleria", "Tortillería (maíz o harina)",
         claves_gasto=("011131", "011132", "011193", "181169"), lugares=("01", "03", "05", "17"),
         scian=("311830", "311813"), alfa=0.5, **CONVENIENCIA,
         overture_nombre=r"tortill|nixtamal",
         nota="El 44 % del gasto en tortillas en el noroeste se paga en tiendas de abarrotes "
              "(reventa); ese gasto no se cuenta aquí."),
    Giro("panaderia", "Panadería",
         claves_gasto=("011133", "011137", "011139", "011195"), lugares=("01", "03", "05", "17"),
         scian=("311812",), alfa=0.5, **CONVENIENCIA,
         overture_categorias=("bakery",),
         overture_nombre=r"panader|panif|\bpan\b|pasteler|bakery|reposter"),
    Giro("carniceria", "Carnicería o pollería",
         claves_gasto=_CARNES, lugares=("01", "05"),
         scian=("461121", "461122"), alfa=0.5, **INTERMEDIO,
         overture_categorias=("butcher_shop", "meat_shop"),
         overture_nombre=r"carnicer|poller[ií]a|\bcarnes\b",
         nota="El 62 % de la carne se compra en supermercados: no se cuenta como mercado."),
    Giro("fruteria", "Frutería y verdulería",
         claves_gasto=_FRUTAS_VERDURAS, lugares=("01", "05"),
         scian=("461130",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("produce_store", "fruits_and_vegetables", "farmers_market"),
         overture_nombre=r"fruter|verdul|frutas y verduras"),
    Giro("farmacia", "Farmacia",
         claves_gasto=("0611", "0612"), lugares=("01", "05"),
         scian=("464111", "464112"), alfa=0.5, **CONVENIENCIA,
         overture_categorias=("pharmacy", "drugstore", "pharmacy_and_drug_store"),
         overture_nombre=r"farmac|botica"),
    Giro("ferreteria", "Ferretería y tlapalería",
         claves_gasto=("043111", "043112", "0551", "0552", "056194", "056199",
                      "173133", "173135"), lugares=("05",),
         scian=("467111",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("hardware_store",),
         overture_nombre=r"ferret|tlapaler",
         nota="Incluye materiales para ampliar o remodelar la vivienda. Las ventas a "
              "constructores y negocios no salen en la ENIGH."),
    Giro("papeleria", "Papelería",
         claves_gasto=("0974", "097301", "139094"), lugares=("05",),
         scian=("465311",), alfa=0.5, **CONVENIENCIA,
         overture_categorias=("office_supply_store", "stationery_store"),
         overture_nombre=r"papeler"),
    Giro("estetica", "Estética, salón de belleza o barbería",
         claves_gasto=("1313",), lugares=("05", "17"),
         scian=("812110",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("beauty_salon", "barber", "hair_salon", "nail_salon"),
         overture_nombre=r"est[eé]tica|barber|sal[oó]n de belleza|peluquer|u[ñn]as"),
    Giro("purificadora", "Purificadora de agua",
         claves_gasto=("012501",), lugares=("03", "05", "17"),
         scian=("312112", "461213"), alfa=0.5, **CONVENIENCIA,
         overture_categorias=("bottled_water_company", "water_store"),
         overture_nombre=r"purificad|agua purif|garraf",
         nota="Incluye el reparto en camioneta (vendedores ambulantes)."),
    Giro("lavanderia", "Lavandería o tintorería",
         claves_gasto=("031411", "031412", "056293"), lugares=("05", "17"),
         scian=("812210",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("laundromat", "dry_cleaning", "laundry_service"),
         overture_nombre=r"lavander|tintorer"),
    Giro("veterinaria", "Veterinaria o tienda de mascotas",
         claves_gasto=("093221", "093222", "094501", "094502", "181152"), lugares=("05", "17"),
         scian=("541941", "465911"), alfa=0.5, **INTERMEDIO,
         overture_categorias=("veterinarian", "pet_store", "pet_services", "pet_groomer"),
         overture_nombre=r"veterin|mascota|pet ?shop"),
    Giro("gimnasio", "Gimnasio",
         claves_gasto=("094622", "094623", "094625"), lugares=None,
         scian=("713943",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("gym", "fitness_center", "boxing_gym", "crossfit"),
         overture_nombre=r"\bgym\b|gimnas|fitness|crossfit"),
    Giro("taller", "Taller mecánico o de hojalatería",
         claves_gasto=("072301", "072304", "072307", "072308", "072309"), lugares=("00", "05", "17"),
         scian=("811111", "811112", "811113", "811114", "811115", "811119", "811121", "811199"),
         alfa=0.5, **DESTINO,
         overture_categorias=("automotive_repair", "auto_body_shop", "transmission_repair",
                              "brake_service_and_repair", "auto_electrical_repair"),
         overture_nombre=r"taller|mec[aá]nic|hojalater|transmisi|frenos|suspensi"),
    Giro("lavado_autos", "Lavado de autos",
         claves_gasto=("072302", "072303"), lugares=None,
         scian=("811192",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("car_wash", "auto_detailing"),
         overture_nombre=r"car ?wash|autolavado|lavado de (autos|carros)|detallado"),
    Giro("llantera", "Llantera",
         claves_gasto=("072110", "072305", "072306"), lugares=("00", "05", "17"),
         scian=("811191", "468213", "811116"), alfa=0.5, **INTERMEDIO,
         overture_categorias=("tire_dealer_and_repair", "tire_shop"),
         overture_nombre=r"llant"),
    Giro("consultorio", "Consultorio médico",
         claves_gasto=("062191", "062192", "062193", "062194"), lugares=None,
         scian=("621111", "621113"), alfa=0.5, **INTERMEDIO,
         overture_categorias=("doctors_office", "family_practice", "general_practitioner",
                              "internal_medicine", "pediatric_clinic", "obstetrics_and_gynecology"),
         overture_nombre=r"consultorio|\bdra?\.|m[eé]dic[oa] general"),
    Giro("dentista", "Consultorio dental",
         claves_gasto=("062210", "062291", "062292"), lugares=None,
         scian=("621211",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("dental_clinic", "general_dentistry", "orthodontics", "dentist"),
         overture_nombre=r"dental|dentist|odontol|ortodon"),
    Giro("ropa", "Tienda de ropa",
         claves_gasto=("0312",), excluir_gasto=("03124",), lugares=("05",),
         scian=("463211", "463212", "463216"), alfa=0.5, **DESTINO,
         overture_categorias=("clothing_store", "womens_clothing_store", "mens_clothing_store",
                              "childrens_clothing_store", "fashion_boutique"),
         overture_nombre=r"\bropa\b|boutique",
         nota="Las tiendas departamentales, el tianguis y las compras por internet no cuentan."),
    Giro("deposito", "Depósito de cerveza",
         claves_gasto=("021301", "021302", "021303", "021901"), lugares=("05",),
         scian=("461212",), alfa=0.5, **CONVENIENCIA,
         overture_categorias=("beer_wine_spirits_store", "liquor_store"),
         overture_nombre=r"dep[oó]sito|modelorama|cervecer[ií]a|expendio",
         nota="El 58 % de la cerveza se compra en tiendas de conveniencia: no se cuenta."),
    Giro("cafeteria", "Cafetería o nevería",
         claves_gasto=_ALIMENTOS_PREPARADOS + ("011861",), lugares=("13",),
         scian=("722515",), alfa=0.5, trabajo=0.35, **INTERMEDIO,
         overture_categorias=("cafe", "coffee_shop", "ice_cream_shop", "smoothie_juice_bar",
                              "dessert_shop"),
         overture_nombre=r"\bcaf[eé]\b|coffee|nev[eé]ria|helad|paleter|raspad|smoothie|jugos"),
    Giro("restaurante", "Restaurante (servicio a la mesa)",
         claves_gasto=_ALIMENTOS_PREPARADOS, lugares=("11",),
         scian=("722511", "722512", "722516"), alfa=0.5, trabajo=0.2, **DESTINO,
         overture_categorias=("restaurant", "seafood_restaurant", "sushi_restaurant",
                              "mexican_restaurant", "chinese_restaurant", "steakhouse",
                              "breakfast_and_brunch_restaurant", "latin_american_restaurant",
                              "barbecue_restaurant", "italian_restaurant", "japanese_restaurant"),
         overture_nombre=r"restaurant|mariscos|marisquer|sushi"),
    Giro("fonda", "Fonda, taquería o antojitos",
         claves_gasto=_ALIMENTOS_PREPARADOS + ("111121", "111122", "111124"),
         lugares=("01", "02", "03", "05", "12"),
         scian=("722513", "722514", "722519"), alfa=0.5, trabajo=0.35, **CONVENIENCIA,
         overture_categorias=("taco_restaurant", "food_truck_stand", "food_stand"),
         overture_nombre=r"\btacos?\b|taquer|fonda|cocina econ|antojit|gordita|lonch|\btortas?\b|"
                         r"burrit|birria|menudo|carne asada|cahuama"),
    Giro("comida_llevar", "Pizzas, hamburguesas o pollos para llevar",
         claves_gasto=("111123", "111125", "111126"),
         lugares=("01", "02", "03", "05"),
         scian=("722517", "722518"), alfa=0.5, trabajo=0.1, **INTERMEDIO,
         overture_categorias=("pizza_restaurant", "burger_restaurant", "chicken_restaurant",
                              "fast_food_restaurant", "hot_dog_restaurant", "chicken_wings_restaurant"),
         overture_nombre=r"pizz|hamburgues|burger|pollo|rostizad|hot ?dog|dogos|wings|alitas"),
    Giro("optica", "Óptica",
         claves_gasto=("061311",), lugares=("05",),
         scian=("464121",), alfa=0.5, **DESTINO,
         overture_categorias=("eyewear_store", "optometrist", "optician"),
         overture_nombre=r"[oó]ptic"),
    Giro("floreria", "Florería",
         claves_gasto=("093121",), lugares=("03", "05"),
         scian=("466312",), alfa=0.5, **INTERMEDIO,
         overture_categorias=("florist",),
         overture_nombre=r"flor(er[ií]a|ist)"),
)

POR_CLAVE = {g.clave: g for g in GIROS}

# Orden para reconocer giros por nombre en Overture: los más específicos primero.
ORDEN_NOMBRE = ("tortilleria", "purificadora", "panaderia", "carniceria", "fruteria", "farmacia",
                "ferreteria", "papeleria", "lavanderia", "veterinaria", "gimnasio", "llantera",
                "lavado_autos", "taller", "dentista", "consultorio", "optica", "floreria",
                "deposito", "comida_llevar", "fonda", "cafeteria", "restaurante", "estetica",
                "ropa", "abarrotes")


def giro(clave: str) -> Giro:
    try:
        return POR_CLAVE[clave]
    except KeyError:
        raise KeyError(f"Giro desconocido: {clave!r}. Opciones: {', '.join(POR_CLAVE)}") from None


def giro_por_scian(codigo: str) -> str | None:
    for g in GIROS:
        if codigo in g.scian:
            return g.clave
    return None


def giro_overture(nombre: str | None, categoria: str | None) -> str | None:
    """Giro de un lugar de Overture: primero por palabras del nombre, luego por categoría."""
    if nombre:
        for clave in ORDEN_NOMBRE:
            g = POR_CLAVE[clave]
            if g.regex is not None and g.regex.search(nombre):
                return clave
    if categoria:
        for clave in ORDEN_NOMBRE:
            if categoria in POR_CLAVE[clave].overture_categorias:
                return clave
    return None
