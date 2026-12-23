# Configuración del motor: series, palabras clave para validar títulos y URLs públicas.
# Cada serie de Banxico lleva una palabra que debe aparecer en su título; si no aparece,
# el motor la descarta y lo reporta en series_check.json, en lugar de publicar un dato equivocado.

# Series del SIE de Banxico: clave -> (alias, palabra esperada en el título)
BANXICO = {
    "SF61745": ("tasa_objetivo", "objetivo"),
    "SF331451": ("tiie_fondeo", "fondeo"),
    "SF43718": ("fix", "fix"),
    "SF43936": ("cetes_28", "28"),
    "SF43945": ("cetes_364", "364"),
    "SF44071": ("bono_m_10", "10 a"),
    "SF43924": ("udibono_10", "udibono"),
    "SR14195": ("expect_infl_12m", "12 meses"),
    "SP30578": ("inflacion_anual", "anual"),
    "SP74662": ("subyacente_anual", "subyacente"),
    "SP74665": ("no_subyacente_anual", "no subyacente"),
    "SR17692": ("igae_indice", "actividad"),
}

# Expectativa de tipo de cambio de la encuesta de Banxico (cierre del año en curso y del siguiente).
# Claves halladas con motor/descubrir.py: medianas del cierre del año en curso y del siguiente.
BANXICO_FX_EXPECT = {
    "SR14770": ("expect_fx_cierre", "cambio al cierre"),
    "SR14777": ("expect_fx_cierre_sig", "cambio al cierre"),
}

# Encuesta de Banxico: porcentaje de analistas que ve la tasa de fondeo por encima, igual o por debajo de la objetivo vigente
# al cierre del trimestre actual (t), del siguiente (t+1) y del que sigue (t+2). Mide opiniones por trimestre, no por decisión.
BANXICO_TASA_EXPECT = {f"SR{14721 + 3 * h + i}": (f"tasa_{a}_t{h}", f"(trimestre t{'+' + str(h) if h else ''}) {txt}")
                       for h in range(3) for i, (a, txt) in enumerate([("sube", "por encima"), ("igual", "igual a"), ("baja", "por debajo")])}
# Resultados de subasta: Banxico los publica antes de su fecha de liquidación
SUBASTAS = {"cetes_28", "cetes_364", "bono_m_10", "udibono_10"}
# Días de anuncio de Banxico, de su calendario oficial 2027 (se actualiza una vez al año)
DECISIONES_BANXICO = ["2026-12-17", "2027-02-11", "2027-03-18", "2027-05-06", "2027-06-24", "2027-08-12", "2027-09-23", "2027-11-04", "2027-12-16"]
# Contratos de Kalshi sobre cada decisión de la Fed: datos públicos, sin llave
KALSHI_URL = "https://external-api.kalshi.com/trade-api/v2/markets?series_ticker=KXFEDDECISION&status=open&limit=200"

# INEGI, API de indicadores (BIE): clave -> alias
# Claves tomadas del constructor de consultas del BIE (inegi.org.mx/servicios/api-indicadores), con su rango plausible
INEGI = {
    "444884": ("desempleo_mx", (0, 15)),               # Tasa de desocupación nacional, ENOE mensual, desestacionalizada
    "910406": ("inflacion_anual_inegi", (-5, 30)),     # INPC general, inflación anual (base 2Q jul 2018, canasta 2024)
    "910407": ("subyacente_anual_inegi", (-5, 30)),    # INPC subyacente, inflación anual
    "736183": ("pib_mx_anual", (-30, 30)),             # PIB trimestral, desestacionalizado, variación anual (cifra completa)
    "798955": ("pib_mx_oportuno_anual", (-30, 30)),    # Estimación oportuna del PIB, desestacionalizada, variación anual
}
# INPC quincenal y mensual: variación del periodo, variación anual e índice. La quincena sale el mismo día en que el INEGI la publica
INEGI.update({
    "910427": ("inpc_q", (-5, 10)), "910428": ("inpc_sub_q", (-5, 10)),                                             # variación quincenal
    "910438": ("inpc_q_anual", (-5, 30)), "910439": ("inpc_sub_q_anual", (-5, 30)), "910442": ("inpc_nos_q_anual", (-20, 60)),  # variación anual de la quincena
    "910420": ("inpc_q_indice", (100, 400)), "910392": ("inpc_m_indice", (100, 400)),
    "910399": ("inpc_m", (-5, 10)), "910400": ("inpc_sub_m", (-5, 10)),                                             # variación mensual
})
# Encuesta de Banxico: inflación mensual que esperan los analistas para el mes en curso (t) y el siguiente (t+1)
BANXICO_INFL_EXPECT = {"SR14222": ("esp_m_t0", "(mes t) media"), "SR14223": ("esp_m_t0_mediana", "(mes t) mediana"), "SR14229": ("esp_m_t1", "(mes t+1) media"),
                       "SR14313": ("esp_sub_m_t0", "subyacente para el mes en curso (mes t) media")}
# Consenso de la quincena, variación quincenal general y subyacente. Banxico no pregunta por quincenas; Citi sí, pero no tiene API:
# se captura a mano (mediana) con la fecha de su encuesta. Sin captura, el motor no inventa la sorpresa.
CONSENSO_QUINCENA = {"2026-12-01": (0.34, 0.36, "Encuesta Citi, 16 dic 2026")}
# Formatos del INEGI: el del constructor actual (área 0) y dos anteriores como respaldo
INEGI_URLS = [
    "https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml/INDICATOR/{id}/es/0/false/BIE-BISE/2.0/{token}?type=json",
    "https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml/INDICATOR/{id}/es/00/false/BIE-BISE/2.0/{token}?type=json",
    "https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml/INDICATOR/{id}/es/0700/false/BIE/2.0/{token}?type=json",
]

# Estados Unidos: fuentes públicas sin llave
TESORO_NOMINAL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv"
TESORO_REAL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_real_yield_curve&field_tdr_date_value={y}&page&_format=csv"
NYFED_EFFR = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/120.json"
SPF_INFLACION = "https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/survey-of-professional-forecasters/historical-data/Inflation.xlsx"

# Días de historia que se publican para cada diferencial
DIAS_HISTORIA = 90

# FRED (Fed de San Luis), con FRED_API_KEY. Respaldo de EUA: si el Tesoro o la NY Fed fallan o se atrasan, se usa FRED.
FRED_URL = "https://api.stlouisfed.org/fred/series/observations?series_id={id}&api_key={key}&file_type=json&observation_start={desde}"
FRED_RESPALDO = {"DGS1MO": "ust_1m", "DGS1": "ust_1a", "DGS2": "ust_2", "DGS10": "ust_10", "DFII10": "tips_10", "DFII5": "tips_5",
                 "EFFR": "effr", "DFEDTARL": "fed_min", "DFEDTARU": "fed_max"}
# Series adicionales que solo existen en FRED
FRED_EXTRA = {"MICH": "mich_infl_1a", "EXPINF1YR": "cleveland_infl_1a", "T10YIE": "breakeven_10_fred", "SOFR": "sofr",
              "CPIAUCSL": "cpi_indice", "CPILFESL": "cpi_sub_indice", "CPIUFDSL": "cpi_alim_indice", "CPIENGSL": "cpi_ener_indice", "PCEPILFE": "pce_sub_indice", "UNRATE": "desempleo_us",
              "PAYEMS": "nomina_us", "GDPC1": "pib_us_indice", "LRUNTTTTMXM156S": "desempleo_mx_ocde"}

# Peso de alimentos y energía en el CPI (importancia relativa del BLS, redondeada, 2026). El BLS no publica una inflación
# no subyacente: el motor la estima con estos pesos, que cambian poco de un año a otro.
PESO_CPI = {"cpi_alim_indice": 13.6, "cpi_ener_indice": 6.4}

# Historia de la tasa real ex ante de política: desde esta fecha
INICIO_HISTORIA = "2019-01-01"
# Rango de tasa neutral real de México que usa el análisis de referencia (por confirmar su fuente)
NEUTRAL_MX = [1.8, 3.4]
# Neutral real de EUA: mediana de largo plazo de la tasa de fondos federales del SEP (dic 2026: 3.4) menos la meta de inflación (2.0)
NEUTRAL_US = 1.4
