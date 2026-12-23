# Descarga de cada fuente. Cada función regresa un DataFrame largo: fecha, alias, valor.
# Los errores de una fuente no tumban al resto: se registran en la lista `avisos`.
import io
import datetime as dt
import pandas as pd
import requests
from . import config

UA = {"User-Agent": "motor-macro-mx-us/1.0 (github.com/joseaalonso1/motor-macro-mx-us)"}


def _get(url, **kw):
    # GET con tiempo límite y error explícito si el estatus no es 200
    r = requests.get(url, timeout=60, headers={**UA, **kw.pop("headers", {})}, **kw)
    r.raise_for_status()
    return r


def banxico(token, desde, hasta, series, avisos, revision):
    # Descarga del SIE en una sola llamada; valida que el título contenga la palabra esperada
    ids = ",".join(series)
    # El SIE fecha la subasta con su liquidación, días después de conocerse: se pide una semana más para no perderla
    url = f"https://www.banxico.org.mx/SieAPIRest/service/v1/series/{ids}/datos/{desde:%Y-%m-%d}/{hasta + dt.timedelta(days=7):%Y-%m-%d}"
    js = _get(url, headers={"Bmx-Token": token}).json()
    filas = []
    for s in js["bmx"]["series"]:
        alias, palabra = series[s["idSerie"]]
        titulo = " ".join(s.get("titulo", "").split())
        ok = palabra.lower() in titulo.lower()
        revision.append({"fuente": "Banxico", "clave": s["idSerie"], "alias": alias, "titulo": titulo, "valida": ok})
        if not ok:
            avisos.append(f"Banxico {s['idSerie']} descartada: el título '{titulo}' no contiene '{palabra}'")
            continue
        for d in s.get("datos", []):
            v = pd.to_numeric(d["dato"].replace(",", ""), errors="coerce")
            if pd.isna(v): continue
            f, tope = pd.to_datetime(d["fecha"], dayfirst=True), pd.Timestamp(hasta)
            # Solo las subastas pueden venir con fecha futura; se registran con la de hoy para no adelantar el calendario
            if f > tope and alias not in config.SUBASTAS: continue
            filas.append((min(f, tope), alias, float(v)))
    return pd.DataFrame(filas, columns=["fecha", "alias", "valor"])


def inegi(token, avisos):
    # Serie completa de cada indicador del BIE; el periodo viene como AAAA/MM (mensual) o AAAA/T (trimestral)
    filas = []
    for clave, (alias, (lo, hi)) in config.INEGI.items():
        try:
            js = None
            # Prueba el formato actual y, si falla, los anteriores
            for url in config.INEGI_URLS:
                try: js = _get(url.format(id=clave, token=token)).json(); break
                except Exception as e1: err = e1
            if js is None: raise err
            serie = js["Series"][0]
            # FREQ 4 es trimestral: el número del periodo es el trimestre, se fecha en su primer mes
            trimestral = str(serie.get("FREQ")) == "4"
            propias = []
            for o in serie["OBSERVATIONS"]:
                v = pd.to_numeric(o["OBS_VALUE"], errors="coerce")
                if pd.isna(v): continue
                y, m, *q = o["TIME_PERIOD"].split("/")
                mes = (int(m) - 1) * 3 + 1 if trimestral else int(m)
                # Quincenal (AAAA/MM/01 o 02): la primera se fecha el día 1 y la segunda el 16
                f = pd.Timestamp(int(y), mes, 16 if q and int(q[0]) == 2 else 1)
                # Solo la historia que usa el motor: la de los noventa trae inflación de dos dígitos
                if f >= pd.Timestamp(config.INICIO_HISTORIA): propias.append((f, alias, float(v)))
            if not propias: raise ValueError("serie vacía")
            # Validación de rango sobre el dato más reciente: fuera de lo plausible indica que la clave cambió de significado
            ultimo_v = max(propias)[2]
            if not lo <= ultimo_v <= hi: raise ValueError(f"valor {ultimo_v} fuera de rango para {alias}")
            filas += propias
        except Exception as e:
            # El token del INEGI va en la URL: se borra del mensaje antes de publicarlo
            avisos.append(f"INEGI {clave}: " + str(e).replace(token, "***"))
    return pd.DataFrame(filas, columns=["fecha", "alias", "valor"])


def tesoro(url_tpl, columnas, prefijo, avisos):
    # CSV del Tesoro del año en curso y el anterior; columnas = {"10 Yr": "ust_10", ...}
    hoy = dt.date.today()
    partes = []
    for y in (hoy.year - 1, hoy.year):
        try: partes.append(pd.read_csv(io.StringIO(_get(url_tpl.format(y=y)).text)))
        except Exception as e: avisos.append(f"Tesoro {prefijo} {y}: {e}")
    if not partes: return pd.DataFrame(columns=["fecha", "alias", "valor"])
    df = pd.concat(partes)
    df["fecha"] = pd.to_datetime(df["Date"], format="%m/%d/%Y")
    presentes = {k: v for k, v in columnas.items() if k in df.columns}
    faltan = set(columnas) - set(presentes)
    if faltan: avisos.append(f"Tesoro {prefijo}: faltan columnas {sorted(faltan)}")
    largo = df.melt(id_vars="fecha", value_vars=list(presentes), var_name="col", value_name="valor").dropna()
    largo["alias"] = largo["col"].map(presentes)
    return largo[["fecha", "alias", "valor"]]


def nyfed(avisos):
    # EFFR y rango objetivo de los fondos federales, sin llave
    try:
        js = _get(config.NYFED_EFFR).json()
    except Exception as e:
        avisos.append(f"NY Fed: {e}"); return pd.DataFrame(columns=["fecha", "alias", "valor"])
    filas = []
    for r in js.get("refRates", []):
        f = pd.to_datetime(r["effectiveDate"])
        filas += [(f, "effr", float(r["percentRate"])), (f, "fed_min", float(r["targetRateFrom"])), (f, "fed_max", float(r["targetRateTo"]))]
    return pd.DataFrame(filas, columns=["fecha", "alias", "valor"])


def spf(avisos):
    # Mediana de la SPF para la inflación CPI a un año; trimestral
    try:
        x = pd.read_excel(io.BytesIO(_get(config.SPF_INFLACION).content))
    except Exception as e:
        avisos.append(f"SPF Filadelfia: {e}"); return pd.DataFrame(columns=["fecha", "alias", "valor"])
    col = next((c for c in x.columns if "CPI1" in str(c).upper()), None)
    if col is None:
        avisos.append(f"SPF: no hay columna CPI a 1 año en {list(x.columns)}"); return pd.DataFrame(columns=["fecha", "alias", "valor"])
    x = x.dropna(subset=[col])
    # Fecha de la encuesta: primer día del trimestre de levantamiento
    x["fecha"] = pd.to_datetime(dict(year=x["YEAR"].astype(int), month=(x["QUARTER"].astype(int) - 1) * 3 + 2, day=15))
    return pd.DataFrame({"fecha": x["fecha"], "alias": "spf_cpi_1a", "valor": x[col].astype(float)})


def fred(key, desde, series, avisos):
    # Observaciones de FRED; el valor "." es dato faltante. La llave va en la URL: se borra de cualquier error
    filas = []
    for sid, alias in series.items():
        try:
            js = _get(config.FRED_URL.format(id=sid, key=key, desde=f"{desde:%Y-%m-%d}")).json()
            for o in js.get("observations", []):
                v = pd.to_numeric(o["value"], errors="coerce")
                if pd.notna(v): filas.append((pd.to_datetime(o["date"]), alias, float(v)))
        except Exception as e:
            avisos.append(f"FRED {sid}: " + str(e).replace(key, "***"))
    return pd.DataFrame(filas, columns=["fecha", "alias", "valor"])


def respaldar(largo, respaldo, avisos, rezago=3, origen="FRED"):
    # Sustituye una serie principal por la de respaldo si falta o si el respaldo tiene un dato más de `rezago` días más reciente
    salida = [largo]
    for alias in respaldo["alias"].unique():
        prim, alt = largo[largo["alias"] == alias], respaldo[respaldo["alias"] == alias]
        if prim.empty or (alt["fecha"].max() - prim["fecha"].max()).days > rezago:
            avisos.append(f"{alias}: se usa {origen} como respaldo")
            salida = [d[d["alias"] != alias] for d in salida] + [alt]
        else:
            # La fuente principal manda; el respaldo solo completa las fechas anteriores a su primer dato (historia larga)
            salida.append(alt[alt["fecha"] < prim["fecha"].min()])
    return pd.concat(salida, ignore_index=True)


def kalshi(avisos):
    # Probabilidad de cada decisión de la Fed: punto medio entre compra y venta, normalizado a 100 dentro de cada reunión
    try: mercados = _get(config.KALSHI_URL).json()["markets"]
    except Exception as e:
        avisos.append(f"Kalshi: {e}"); return []
    grupo = {}
    for m in mercados:
        # Terminación del contrato: H0 mantiene, H25 y H26 suben, C25 y C26 bajan
        fin = m["ticker"].rsplit("-", 1)[-1]
        clave = "igual" if fin == "H0" else {"H": "sube", "C": "baja"}.get(fin[0])
        compra, venta = pd.to_numeric(m.get("yes_bid_dollars"), errors="coerce"), pd.to_numeric(m.get("yes_ask_dollars"), errors="coerce")
        if clave is None or pd.isna(compra) or pd.isna(venta): continue
        # El contrato cierra un minuto antes del anuncio: su fecha es la de la decisión
        g = grupo.setdefault(m["close_time"][:10], {"sube": 0.0, "igual": 0.0, "baja": 0.0, "n": 0})
        g[clave] += (compra + venta) / 2; g["n"] += 1
    salida = []
    for f, g in sorted(grupo.items()):
        total = g["sube"] + g["igual"] + g["baja"]
        # Se descarta una reunión incompleta o con precios incoherentes: la suma debe quedar cerca de 1
        if g["n"] < 5 or not 0.85 <= total <= 1.2: avisos.append(f"Kalshi {f}: {g['n']} contratos, suma {total:.2f}, descartada"); continue
        salida.append({"f": f, **{k: g[k] / total * 100 for k in ("sube", "igual", "baja")}})
    return salida
