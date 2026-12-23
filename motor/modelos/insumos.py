# Insumos mensuales de los modelos de precios: historia larga de Banxico y FRED en docs/data/modelo/insumos.csv
# Uso: python -m motor.modelos.insumos   (BANXICO_TOKEN y FRED_API_KEY en el entorno)
import os, json, pathlib, datetime as dt
import pandas as pd
from .. import config, fuentes

SALIDA = pathlib.Path("docs/data/modelo")
# Candidatas del SIE: el título queda en titulos.json para verificar cada clave antes de usarla
BANXICO = ["SP1", "SF43718", "SR17692", "SF43936", "SF61745", "SR14194", "SR14201", "SR14145", "SR14208", "SR14215"] + [f"SP{n}" for n in range(74625, 74641)]
FRED = {"DTWEXAFEGS": "dolar_avanzadas", "DTWEXM": "dolar_mayores", "MCOILWTICO": "petroleo", "PALLFNFINDEXM": "materias_primas",
        "CPIAUCSL": "cpi_us", "INDPRO": "ip_us", "VIXCLS": "vix", "FEDFUNDS": "fed", "PFOODINDEXM": "alimentos_mundo",
        "CUSR0000SACL1E": "mercancias_us", "CPIUFDSL": "alimentos_us"}
# Desocupación nacional desestacionalizada (INEGI)
INEGI = {"444884": ("desempleo", (0, 15))}


def main():
    tb, tf, col, titulos, avisos = os.environ["BANXICO_TOKEN"], os.environ["FRED_API_KEY"], {}, {}, []
    hoy = dt.date.today()
    for i in range(0, len(BANXICO), 5):
        try: js = fuentes._get(f"https://www.banxico.org.mx/SieAPIRest/service/v1/series/{','.join(BANXICO[i:i + 5])}/datos/1995-01-01/{hoy}", headers={"Bmx-Token": tb}).json()
        except Exception as e: avisos.append(f"Banxico {BANXICO[i:i + 5]}: {type(e).__name__}"); continue
        for s in js["bmx"]["series"]:
            x = pd.Series({pd.to_datetime(d["fecha"], dayfirst=True): pd.to_numeric(d["dato"].replace(",", ""), errors="coerce") for d in s.get("datos", [])}, dtype=float).dropna()
            titulos[s["idSerie"]] = " ".join(s.get("titulo", "").split())
            # Promedio del mes: las series diarias se vuelven mensuales y las mensuales quedan igual
            if len(x): col[s["idSerie"]] = x.groupby(x.index.to_period("M")).mean()
    for clave, nombre in FRED.items():
        # La llave va en la URL: el error se publica sin ella
        try:
            o = fuentes._get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": clave, "api_key": tf, "file_type": "json", "observation_start": "1995-01-01"}).json()["observations"]
            x = pd.Series({pd.Timestamp(q["date"]): pd.to_numeric(q["value"], errors="coerce") for q in o}, dtype=float).dropna()
            col[nombre] = x.groupby(x.index.to_period("M")).mean()
        except Exception as e: avisos.append(f"FRED {clave}: {type(e).__name__}")
    ti = os.environ.get("INEGI_TOKEN")
    if ti:
        for clave, (nombre, _) in INEGI.items():
            try:
                o = fuentes._get(config.INEGI_URLS[0].format(id=clave, token=ti)).json()["Series"][0]["OBSERVATIONS"]
                x = pd.Series({pd.Period(q["TIME_PERIOD"].replace("/", "-"), "M"): pd.to_numeric(q["OBS_VALUE"], errors="coerce") for q in o}, dtype=float).dropna()
                col[nombre] = x[x.index >= pd.Period("1995-01", "M")]
            except Exception as e: avisos.append(f"INEGI {clave}: {type(e).__name__}")
    SALIDA.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(col).sort_index().to_csv(SALIDA / "insumos.csv", index_label="mes", float_format="%.6g")
    (SALIDA / "titulos.json").write_text(json.dumps({"titulos": titulos, "avisos": avisos}, ensure_ascii=False, indent=1))
    print(len(col), "series;", avisos)


if __name__ == "__main__":
    main()
