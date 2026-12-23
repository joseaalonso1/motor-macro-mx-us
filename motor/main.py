# Punto de entrada: descarga todo, calcula y escribe docs/data/tasas.json y docs/data/series_check.json.
# Uso: python -m motor.main            (con BANXICO_TOKEN e INEGI_TOKEN en el entorno)
#      python -m motor.main --demo     (datos simulados, sin red, para probar los cálculos)
import os, sys, json, datetime as dt, pathlib
import pandas as pd
from . import config, fuentes, calculos

SALIDA = pathlib.Path(__file__).resolve().parent.parent / "docs" / "data"


def demo():
    # Datos simulados con niveles plausibles para validar la lógica sin red
    import numpy as np
    dias = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=150)
    base = {"tasa_objetivo": 6.25, "tiie_fondeo": 6.27, "fix": 18.40, "cetes_28": 6.10, "cetes_364": 6.55, "inflacion_anual": 3.8,
            "effr": 3.88, "fed_min": 3.75, "fed_max": 4.0, "ust_1m": 3.95, "ust_1a": 3.90, "ust_10": 4.87, "tips_10": 2.77}
    rng = np.random.default_rng(7)
    meses = pd.date_range("2024-01-01", periods=35, freq="MS")
    filas = [(f, a, b + rng.normal(0, 0.02)) for a, b in base.items() for f in dias]
    filas += [(f, "bono_m_10", 9.3 + rng.normal(0, .05)) for f in dias[::20]] + [(f, "udibono_10", 4.6) for f in dias[::20]]
    filas += [(dias[-30], "expect_infl_12m", 3.75), (dias[-30], "expect_fx_cierre", 18.9), (dias[-30], "expect_fx_cierre_sig", 19.3), (dias[-60], "spf_cpi_1a", 2.6)]
    # INEGI: desocupación e inflación mensuales, PIB trimestral (cifra completa) y su estimación oportuna un trimestre después
    filas += [(f, "desempleo_mx", 2.8) for f in meses[:-1]] + [(f, "inflacion_anual_inegi", 3.8) for f in meses[:-1]] + [(f, "subyacente_anual_inegi", 3.6) for f in meses[:-1]]
    trim = pd.date_range("2024-01-01", periods=11, freq="QS")
    filas += [(f, "pib_mx_anual", 1.2) for f in trim[:-1]] + [(f, "pib_mx_oportuno_anual", 1.4) for f in trim]
    filas += [(f, a, 100 * g ** i) for a, g in (("cpi_indice", 1.0025), ("cpi_sub_indice", 1.0026), ("igae_indice", 1.001), ("pce_sub_indice", 1.0022)) for i, f in enumerate(meses)]
    filas += [(f, "expect_infl_12m", 3.8) for f in meses] + [(f, "desempleo_us", 4.4) for f in meses] + [(f, "nomina_us", 159000 + 120 * i) for i, f in enumerate(meses)]
    filas += [(f, "pib_us_indice", 23000 * 1.005 ** i) for i, f in enumerate(pd.date_range("2024-01-01", periods=12, freq="QS"))]
    return pd.DataFrame(filas, columns=["fecha", "alias", "valor"]), [{"fuente": "demo", "valida": True}]


def real():
    # Descarga de todas las fuentes; los tokens solo se leen del entorno
    hoy = dt.date.today()
    avisos, revision, partes = [], [], []
    tb, ti = os.environ.get("BANXICO_TOKEN"), os.environ.get("INEGI_TOKEN")
    if tb:
        for grupo in (config.BANXICO, config.BANXICO_FX_EXPECT, config.BANXICO_TASA_EXPECT, config.BANXICO_INFL_EXPECT):
            try: partes.append(fuentes.banxico(tb, dt.date.fromisoformat(config.INICIO_HISTORIA), hoy, grupo, avisos, revision))
            except Exception as e: avisos.append(f"Banxico: {e}")
    else: avisos.append("Falta BANXICO_TOKEN: no hay datos de México")
    if ti: partes.append(fuentes.inegi(ti, avisos))
    else: avisos.append("Falta INEGI_TOKEN: se omiten desempleo, inflación y PIB del INEGI (la inflación cae a Banxico)")
    partes.append(fuentes.tesoro(config.TESORO_NOMINAL, {"1 Mo": "ust_1m", "1 Yr": "ust_1a", "2 Yr": "ust_2", "10 Yr": "ust_10"}, "nominal", avisos))
    partes.append(fuentes.tesoro(config.TESORO_REAL, {"10 YR": "tips_10", "5 YR": "tips_5"}, "real", avisos))
    partes.append(fuentes.nyfed(avisos))
    partes.append(fuentes.spf(avisos))
    # EUA: Tesoro y NY Fed como fuente principal (un día más frescos); FRED de respaldo y para series que solo él tiene
    tf = os.environ.get("FRED_API_KEY")
    if tf:
        desde = dt.date.fromisoformat(config.INICIO_HISTORIA)
        primario = pd.concat([p for p in partes if not p.empty], ignore_index=True) if any(not p.empty for p in partes) else pd.DataFrame(columns=["fecha", "alias", "valor"])
        alt = fuentes.fred(tf, desde, config.FRED_RESPALDO, avisos)
        partes = [fuentes.respaldar(primario, alt, avisos), fuentes.fred(tf, desde, config.FRED_EXTRA, avisos)]
    else: avisos.append("Sin FRED_API_KEY: no hay respaldo de FRED")
    validas = [p for p in partes if not p.empty]
    largo = pd.concat(validas, ignore_index=True) if validas else pd.DataFrame(columns=["fecha", "alias", "valor"])
    return largo, revision, avisos


def main():
    es_demo = "--demo" in sys.argv
    if es_demo: largo, revision = demo(); avisos = ["Datos simulados: no usar"]
    else: largo, revision, avisos = real()
    if largo.empty: sys.exit("Sin datos de ninguna fuente: " + "; ".join(avisos))
    res = calculos.calcular(largo, dt.date.today(), avisos)
    # Próxima decisión de tasa: encuesta de Banxico para México y mercado de predicción para EUA
    res["probabilidad"] = calculos.probabilidades(largo, [] if es_demo else fuentes.kalshi(avisos), dt.date.today())
    # Quincena de inflación y sorpresa contra lo esperado
    res["quincena"] = calculos.quincena(largo)
    # Qué suma y qué resta en la subyacente, según la última estimación mensual
    res["descomposicion"] = calculos.descomposicion(SALIDA / "modelo" / "phillips.json", avisos)
    salida = {"actualizado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "demo": es_demo, **res, "avisos": avisos}
    destino = SALIDA / ("demo" if es_demo else "")
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "tasas.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1, default=str))
    (destino / "series_check.json").write_text(json.dumps(revision, ensure_ascii=False, indent=1))
    print(f"Escrito {destino/'tasas.json'}; avisos: {len(avisos)}")
    for a in avisos: print(" -", a)


if __name__ == "__main__":
    main()
