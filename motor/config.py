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
}

# Expectativa de tipo de cambio de la encuesta de Banxico (cierre del año en curso y del siguiente).
# Claves halladas con motor/descubrir.py: medianas del cierre del año en curso y del siguiente.
BANXICO_FX_EXPECT = {
    "SR14770": ("expect_fx_cierre", "cambio al cierre"),
    "SR14777": ("expect_fx_cierre_sig", "cambio al cierre"),
}

# INEGI, API de indicadores (BIE): clave -> alias
INEGI = {
    "628194": "inpc_indice",
}
# Formatos del INEGI: el actual (fuente BIE-BISE, área 00) y el anterior (BIE, área 0700) como respaldo
INEGI_URLS = [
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
