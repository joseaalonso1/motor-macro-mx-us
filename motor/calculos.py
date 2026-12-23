# Cálculos: diferenciales nominales, tasas reales ex ante, primas de inflación y carry ex ante no cubierto.
# Todas las tasas en por ciento anual; los diferenciales en puntos base.
import json, math, pathlib
import pandas as pd
from . import config

# Días de arrastre permitidos: las series de subasta se publican cada 4 semanas, las diarias no deben arrastrarse
ARRASTRE = {"bono_m_10": 60, "udibono_10": 60, "expect_infl_12m": 45, "expect_fx_cierre": 45, "expect_fx_cierre_sig": 45,
            "spf_cpi_1a": 100, "inflacion_anual": 45}


def ancho(largo, hasta):
    # Pasa de formato largo a una tabla diaria (días hábiles) con arrastre acotado por serie
    t = largo.pivot_table(index="fecha", columns="alias", values="valor", aggfunc="last").sort_index()
    dias = pd.bdate_range(t.index.min(), pd.Timestamp(hasta))
    t = t.reindex(t.index.union(dias))
    for c in t.columns: t[c] = t[c].ffill(limit=ARRASTRE.get(c, 5))
    return t.reindex(dias)


def ultimo(largo, alias):
    # Último dato observado (no arrastrado) de una serie: valor y fecha real
    s = largo[largo["alias"] == alias].sort_values("fecha")
    if s.empty: return None
    r = s.iloc[-1]
    return {"valor": round(float(r["valor"]), 4), "fecha": r["fecha"].strftime("%Y-%m-%d")}


def a_365(r):
    # Cetes: tasa de rendimiento con base 360 a base 365, comparable con los T-bills del Tesoro
    return None if r is None else r * 365 / 360


def real_fisher(nominal, inflacion):
    # Tasa real exacta por Fisher: (1+i)/(1+pi) - 1
    if nominal is None or inflacion is None: return None
    return ((1 + nominal / 100) / (1 + inflacion / 100) - 1) * 100


def par(nombre, mx_alias, us_alias, t, largo, dias, nota="", base360=False):
    # Diferencial MX - US: nivel actual, fechas de cada pata e historia
    mx, us = ultimo(largo, mx_alias), ultimo(largo, us_alias)
    if mx is None or us is None: return {"id": mx_alias + "_vs_" + us_alias, "nombre": nombre, "disponible": False}
    vmx = a_365(mx["valor"]) if base360 else mx["valor"]
    h = t[[mx_alias, us_alias]].dropna().tail(dias)
    hmx = h[mx_alias] * (365 / 360 if base360 else 1)
    hist = [{"f": f.strftime("%Y-%m-%d"), "pb": round(float(v), 1)} for f, v in ((hmx - h[us_alias]) * 100).items()]
    return {"id": mx_alias + "_vs_" + us_alias, "nombre": nombre, "disponible": True,
            "mx": {**mx, "valor_comparable": round(vmx, 4), "serie": mx_alias}, "us": {**us, "serie": us_alias},
            "diferencial_pb": round((vmx - us["valor"]) * 100, 1), "historia": hist, "nota": nota}


def depreciacion_esperada(fx_spot, fecha_spot, expect, expect_sig, avisos):
    # Depreciación esperada a 12 meses constantes. La encuesta da el cierre de este año y del siguiente (eventos fijos);
    # se interpola en logaritmos el punto que cae a 365 días. Así no se anualiza un horizonte corto, que infla el resultado.
    if fx_spot is None or expect_sig is None: return None
    fs = pd.Timestamp(fecha_spot)
    d1 = (pd.Timestamp(year=fs.year, month=12, day=31) - fs).days
    w = (365 - d1) / 365
    e1 = expect["valor"] if expect is not None else fx_spot["valor"]
    e = e1 ** (1 - w) * expect_sig["valor"] ** w
    if not 5 < e < 50: avisos.append(f"Expectativa de tipo de cambio fuera de rango ({e}); se omite el carry"); return None
    return {"esperado": round(e, 4), "horizonte_dias": 365, "anualizada": round((e / fx_spot["valor"] - 1) * 100, 3)}


def mensual(largo, alias, como="mean"):
    # Serie mensual (inicio de mes) a partir de datos diarios u otros
    s = largo[largo["alias"] == alias].set_index("fecha")["valor"].sort_index()
    return s.resample("MS").agg(como).dropna() if not s.empty else s


def anual(largo, alias):
    # Variación a 12 meses de un índice mensual o trimestral, con su periodo
    s = largo[largo["alias"] == alias].set_index("fecha")["valor"].sort_index()
    if len(s) < 5: return None
    previo = s.get(s.index[-1] - pd.DateOffset(years=1))
    if previo is None or not previo: return None
    return {"valor": round((s.iloc[-1] / previo - 1) * 100, 2), "fecha": s.index[-1].strftime("%Y-%m-%d")}


def no_subyacente_us(largo):
    # Variación a 12 meses de alimentos y energía, promediada con su peso relativo; solo meses en que existen ambas
    partes = []
    for alias, peso in config.PESO_CPI.items():
        x = largo[largo["alias"] == alias].drop_duplicates("fecha", keep="last").set_index("fecha")["valor"].sort_index()
        if x.empty: return pd.DataFrame(columns=["fecha", "alias", "valor"])
        partes.append(((x / x.shift(freq=pd.DateOffset(years=1)).reindex(x.index) - 1) * 100) * peso)
    r = (partes[0] + partes[1]).dropna() / sum(config.PESO_CPI.values())
    return pd.DataFrame({"fecha": r.index, "alias": "cpi_no_sub_anual", "valor": r.to_numpy()})


def con_previo(largo, alias, variacion=False):
    # Último dato y el inmediato anterior de la misma serie (nivel, o variación a 12 meses si es un índice)
    s = largo[largo["alias"] == alias].set_index("fecha")["valor"].sort_index()
    s = s[~s.index.duplicated(keep="last")]
    if variacion:
        s = ((s / s.shift(freq=pd.DateOffset(years=1)).reindex(s.index) - 1) * 100).dropna()
    if len(s) < 2: return None
    # Historia de 3 años con media móvil de los últimos datos: 6 meses si la serie es mensual, 4 trimestres si es trimestral
    tri = (s.index[-1] - s.index[-2]).days > 80
    n = 4 if tri else 6
    mm = s.rolling(n).mean()
    corte = s.index[-1] - pd.DateOffset(years=3)
    hist = [{"f": f.strftime("%Y-%m"), "v": round(float(v), 2), "mm": None if pd.isna(mm[f]) else round(float(mm[f]), 2)} for f, v in s[s.index >= corte].items()]
    return {"valor": round(float(s.iloc[-1]), 2), "fecha": s.index[-1].strftime("%Y-%m-%d"),
            "previo": round(float(s.iloc[-2]), 2), "fecha_previo": s.index[-2].strftime("%Y-%m-%d"), "ventana_mm": n, "historia": hist}


def ex_ante_politica(largo, tasa, expectativa, desfase):
    # Tasa real ex ante de política: promedio mensual de la tasa a un día contra la expectativa a 12 meses vigente.
    # desfase: meses que se recorre la encuesta para usarla solo cuando ya era pública. Fisher exacto y la resta simple
    i, e = mensual(largo, tasa), mensual(largo, expectativa, "last")
    if i.empty or e.empty: return None
    e.index = e.index + pd.DateOffset(months=desfase)
    df = pd.DataFrame({"i": i}).join(e.rename("pi"), how="left")
    df["pi"] = df["pi"].ffill(limit=4)
    df = df.dropna()
    if df.empty: return None
    df["real"] = ((1 + df["i"] / 100) / (1 + df["pi"] / 100) - 1) * 100
    u = df.iloc[-1]
    return {"valor": round(u["real"], 2), "resta": round(u["i"] - u["pi"], 2), "tasa": round(u["i"], 2), "expectativa": round(u["pi"], 2),
            "mes": df.index[-1].strftime("%Y-%m"), "historia": [{"m": m.strftime("%Y-%m"), "v": round(v, 2)} for m, v in df["real"].items()]}


def volatilidad(largo):
    # Volatilidad realizada del FIX: desviación de rendimientos logarítmicos diarios, anualizada con 252 días
    import numpy as np
    s = largo[largo["alias"] == "fix"].set_index("fecha")["valor"].sort_index()
    r = np.log(s).diff().dropna()
    if len(r) < 63: return None
    return {"vol_1m": round(r.tail(21).std() * np.sqrt(252) * 100, 2), "vol_3m": round(r.tail(63).std() * np.sqrt(252) * 100, 2), "fecha": s.index[-1].strftime("%Y-%m-%d")}


def percentiles(largo, t, actuales):
    # Percentil de cada indicador frente a su propia historia diaria desde INICIO_HISTORIA (proporción de días con valor menor o igual)
    import numpy as np
    from . import config
    ini = pd.Timestamp(config.INICIO_HISTORIA)
    col = lambda c: t[c] if c in t.columns else pd.Series(dtype=float, index=t.index)
    series = {}
    # Volatilidad realizada a 3 meses del FIX, en ventana móvil de 63 días hábiles
    fx = largo[largo["alias"] == "fix"].set_index("fecha")["valor"].sort_index()
    fx = fx[~fx.index.duplicated(keep="last")]
    series["vol_3m"] = np.log(fx).diff().rolling(63).std() * np.sqrt(252) * 100
    series["breakeven_mx_10"] = col("bono_m_10") - col("udibono_10")
    series["breakeven_us_10"] = col("ust_10") - col("tips_10")
    if "fed_medio" in t.columns: series["politica_pb"] = (col("tasa_objetivo") - col("fed_medio")) * 100
    # Carry ex ante a 1 año: diferencial Cetes 364 (base 365) menos depreciación esperada a 12 meses
    f = t.index.to_series()
    cierre = pd.to_datetime(f.dt.year.astype(str) + "-12-31")
    d1 = (cierre - f).dt.days
    # Expectativa a 12 meses constantes, misma interpolación que el dato actual
    w = (365 - d1).clip(0, 365) / 365
    e = np.exp((1 - w) * np.log(col("expect_fx_cierre")) + w * np.log(col("expect_fx_cierre_sig")))
    dep = (e / col("fix") - 1) * 100
    carry = col("cetes_364") * 365 / 360 - col("ust_1a") - dep
    series["carry_1a"] = carry
    vol = series["vol_3m"].reindex(t.index)
    series["carry_vol"] = carry / vol
    out = {}
    for k, v in actuales.items():
        h = series.get(k)
        if v is None or h is None: continue
        h = h[h.index >= ini].replace([np.inf, -np.inf], np.nan).dropna()
        if len(h) < 250: continue
        # Historia de 12 meses, un dato por semana (último disponible), para graficar en el widget
        sem = h[h.index >= h.index[-1] - pd.DateOffset(months=12)]
        sem = sem.groupby(sem.index.to_period("W")).agg(["last"])["last"]
        hist = [{"f": w.end_time.strftime("%Y-%m-%d"), "v": round(float(x), 3)} for w, x in sem.items()]
        out[k] = {"historia": hist if k in ("vol_3m", "carry_1a", "carry_vol") else [], "valor": round(v, 3), "percentil": int(round((h <= v).mean() * 100)), "desde": h.index[0].strftime("%Y-%m"),
                  "n": int(len(h)), "mediana": round(float(h.median()), 3), "p10": round(float(h.quantile(.1)), 3), "p90": round(float(h.quantile(.9)), 3)}
    return out


def calcular(largo, hasta, avisos):
    # Arma el diccionario completo que se publica como tasas.json
    t, dias = ancho(largo, hasta), 90
    u = lambda a: ultimo(largo, a)
    v = lambda a: (u(a) or {}).get("valor")
    if "fed_min" in t and "fed_max" in t:
        # Punto medio del rango de la Fed con las fechas observadas, no las arrastradas
        crudo = largo[largo["alias"].isin(["fed_min", "fed_max"])].pivot_table(index="fecha", columns="alias", values="valor").dropna()
        medio = ((crudo["fed_min"] + crudo["fed_max"]) / 2).rename("valor").rename_axis("fecha").reset_index().assign(alias="fed_medio")
        largo = pd.concat([largo, medio])
        t["fed_medio"] = ((t["fed_min"] + t["fed_max"]) / 2)
    pares = [
        par("Política monetaria", "tasa_objetivo", "fed_medio", t, largo, dias, "Tasa objetivo de Banxico contra el punto medio del rango de la Fed"),
        par("Fondeo a un día", "tiie_fondeo", "effr", t, largo, dias, "TIIE de fondeo contra EFFR"),
        par("Cetes 28 vs T-bill 1 mes", "cetes_28", "ust_1m", t, largo, dias, "Cetes llevado de base 360 a base 365", base360=True),
        par("Cetes 364 vs Treasury 1 año", "cetes_364", "ust_1a", t, largo, dias, "Cetes llevado de base 360 a base 365", base360=True),
        par("Bono M 10 vs Treasury 10", "bono_m_10", "ust_10", t, largo, dias, "Bono M: tasa de la última subasta, se publica cada 4 semanas"),
    ]
    # Tasas reales de mercado (bonos indizados) y primas de inflación implícitas
    reales_mercado = {
        "mx_udibono_10": u("udibono_10"), "us_tips_10": u("tips_10"),
        "diferencial_pb": None if v("udibono_10") is None or v("tips_10") is None else round((v("udibono_10") - v("tips_10")) * 100, 1),
        "breakeven_mx_10": None if v("bono_m_10") is None or v("udibono_10") is None else round(v("bono_m_10") - v("udibono_10"), 3),
        "breakeven_us_10": None if v("ust_10") is None or v("tips_10") is None else round(v("ust_10") - v("tips_10"), 3),
        "nota": "Breakeven incluye prima por riesgo inflacionario y por liquidez; no es expectativa pura",
    }
    # Tasas reales de encuesta a un año, por Fisher exacto
    rmx = real_fisher(a_365(v("cetes_364")), v("expect_infl_12m"))
    rus = real_fisher(v("ust_1a"), v("spf_cpi_1a"))
    reales_encuesta = {
        "mx": None if rmx is None else round(rmx, 3), "us": None if rus is None else round(rus, 3),
        "diferencial_pb": None if rmx is None or rus is None else round((rmx - rus) * 100, 1),
        "insumos": {"cetes_364": u("cetes_364"), "expect_infl_12m_mx": u("expect_infl_12m"), "ust_1a": u("ust_1a"), "spf_cpi_1a_us": u("spf_cpi_1a")},
        "nota": "Encuesta de Banxico (mensual) y SPF de Filadelfia (trimestral); horizontes no idénticos",
    }
    # Carry ex ante no cubierto a un año: diferencial a 1 año menos la depreciación esperada del peso
    dep = depreciacion_esperada(u("fix"), (u("fix") or {}).get("fecha"), u("expect_fx_cierre"), u("expect_fx_cierre_sig"), avisos)
    dif1 = None if v("cetes_364") is None or v("ust_1a") is None else a_365(v("cetes_364")) - v("ust_1a")
    carry = {"diferencial_1a": None if dif1 is None else round(dif1, 3), "depreciacion": dep,
             "carry_ex_ante": None if dif1 is None or dep is None else round(dif1 - dep["anualizada"], 3),
             "nota": "Sin cobertura. Por paridad cubierta, el carry cubierto es casi cero y no se calcula"}
    # Diferencial ajustado por tipo de cambio por plazo (paridad descubierta ex ante):
    # corto y 1 año restan la depreciación anualizada de la encuesta; 10 años resta la diferencia de breakevens (PPP relativa)
    dif28 = None if v("cetes_28") is None or v("ust_1m") is None else a_365(v("cetes_28")) - v("ust_1m")
    dif10 = None if v("bono_m_10") is None or v("ust_10") is None else v("bono_m_10") - v("ust_10")
    be = None if None in (v("bono_m_10"), v("udibono_10"), v("ust_10"), v("tips_10")) else (v("bono_m_10") - v("udibono_10")) - (v("ust_10") - v("tips_10"))
    da = None if dep is None else dep["anualizada"]
    r3 = lambda x: None if x is None else round(x, 3)
    carry["ajustado_fx"] = [
        {"plazo": "28 días", "diferencial": r3(dif28), "depreciacion": r3(da), "ajustado": r3(None if dif28 is None or da is None else dif28 - da), "fuente_fx": "encuesta Banxico"},
        {"plazo": "1 año", "diferencial": r3(dif1), "depreciacion": r3(da), "ajustado": r3(None if dif1 is None or da is None else dif1 - da), "fuente_fx": "encuesta Banxico"},
        {"plazo": "10 años", "diferencial": r3(dif10), "depreciacion": r3(be), "ajustado": r3(None if dif10 is None or be is None else dif10 - be), "fuente_fx": "breakevens, PPP relativa"},
    ]
    # Inflación observada: el INEGI es la fuente oficial; Banxico (SIE) queda como respaldo
    infl = u("inflacion_anual_inegi") or u("inflacion_anual")
    sub = u("subyacente_anual_inegi") or u("subyacente_anual")
    indicadores = {"inflacion_anual_mx": infl, "inflacion_anual_mx_banxico": u("inflacion_anual"), "fix": u("fix"),
                   "fed_rango": [v("fed_min"), v("fed_max")], "sofr": u("sofr"),
                   "expect_infl_us": {"spf_1a": u("spf_cpi_1a"), "michigan_1a": u("mich_infl_1a"), "cleveland_1a": u("cleveland_infl_1a"), "breakeven_10": u("breakeven_10_fred")}}
    # Tasa real ex ante de política de ambos países: México con la encuesta de Banxico (mensual, desfase de 1 mes);
    # EUA con la SPF (trimestral, ya fechada a mitad de trimestre, sin desfase adicional)
    from . import config
    ex_ante = {"mx": ex_ante_politica(largo, "tiie_fondeo", "expect_infl_12m", 1), "us": ex_ante_politica(largo, "effr", "spf_cpi_1a", 0),
               "neutral_mx": config.NEUTRAL_MX, "neutral_us": config.NEUTRAL_US, "nota": "Tasa a un día (promedio del mes) contra la inflación esperada a 12 meses; Fisher exacto, con la resta simple como referencia"}
    # Volatilidad realizada del peso y razón carry/volatilidad (con la realizada, la razón sale optimista frente a la implícita)
    vol = volatilidad(largo)
    if vol and carry["carry_ex_ante"] is not None: vol["carry_vol"] = round(carry["carry_ex_ante"] / vol["vol_3m"], 2)
    # Macro lado a lado: México contra EUA en la misma definición, con el periodo de cada dato
    # PIB de México: la estimación oportuna sustituye a la cifra completa solo cuando cubre un trimestre más reciente
    pib, pib_op = u("pib_mx_anual"), u("pib_mx_oportuno_anual")
    if pib_op and (not pib or pib_op["fecha"] > pib["fecha"]): pib = dict(pib_op, oportuno=True)
    # Macro de cada país contra su dato anterior (la diferencia MX menos EUA en estos datos dice poco)
    pib_mx = con_previo(largo, "pib_mx_anual")
    op = u("pib_mx_oportuno_anual")
    if op and (not pib_mx or op["fecha"] > pib_mx["fecha"]):
        pib_mx = {**op, "oportuno": True, "previo": pib_mx["valor"] if pib_mx else None, "fecha_previo": pib_mx["fecha"] if pib_mx else None}
    infl_mx = con_previo(largo, "inflacion_anual_inegi") or con_previo(largo, "inflacion_anual")
    sub_mx = con_previo(largo, "subyacente_anual_inegi") or con_previo(largo, "subyacente_anual")
    # No subyacente: la de México es de Banxico; la de EUA se estima con alimentos y energía ponderados por su peso en el CPI
    nos_us = con_previo(pd.concat([largo, no_subyacente_us(largo)], ignore_index=True), "cpi_no_sub_anual")
    if nos_us: nos_us["estimada"] = True
    macro = [
        {"nombre": "Inflación general anual", "mx": infl_mx, "us": con_previo(largo, "cpi_indice", True)},
        {"nombre": "Inflación subyacente anual", "mx": sub_mx, "us": con_previo(largo, "cpi_sub_indice", True)},
        {"nombre": "Inflación no subyacente anual", "mx": con_previo(largo, "no_subyacente_anual"), "us": nos_us},
        {"nombre": "Desempleo", "mx": con_previo(largo, "desempleo_mx"), "us": con_previo(largo, "desempleo_us")},
        {"nombre": "PIB anual", "mx": pib_mx, "us": con_previo(largo, "pib_us_indice", True)},
    ]
    extra_us = {"pce_subyacente_anual": anual(largo, "pce_sub_indice"), "nomina_cambio_miles": None}
    nom = largo[largo["alias"] == "nomina_us"].sort_values("fecha")
    if len(nom) > 1: extra_us["nomina_cambio_miles"] = {"valor": round(nom["valor"].iloc[-1] - nom["valor"].iloc[-2], 0), "fecha": nom["fecha"].iloc[-1].strftime("%Y-%m-%d")}
    rmk = reales_mercado
    pct = percentiles(largo, t, {"vol_3m": (vol or {}).get("vol_3m"), "carry_1a": carry["carry_ex_ante"], "carry_vol": (vol or {}).get("carry_vol"),
                                 "breakeven_mx_10": rmk["breakeven_mx_10"], "breakeven_us_10": rmk["breakeven_us_10"],
                                 "politica_pb": None if v("tasa_objetivo") is None or v("fed_medio") is None else (v("tasa_objetivo") - v("fed_medio")) * 100})
    return {"percentiles": pct, "pares": pares, "reales_mercado": reales_mercado, "reales_encuesta": reales_encuesta, "carry": carry, "indicadores": indicadores,
            "ex_ante_politica": ex_ante, "volatilidad_fx": vol, "macro": macro, "macro_us_extra": extra_us}


def _a_cien(p):
    # Redondea a enteros que suman 100 (mayor residuo)
    k = list(p); e = {x: int(p[x]) for x in k}
    for x in sorted(k, key=lambda x: p[x] - e[x], reverse=True)[:100 - sum(e.values())]: e[x] += 1
    return e


def probabilidades(largo, kalshi, hoy):
    # Próxima decisión de cada banco central. EUA: precios de mercado por reunión. México: porcentaje de analistas de la
    # encuesta para el cierre del trimestre en que cae la decisión; puede abarcar más de una, así que no es probabilidad pura.
    hoy = pd.Timestamp(hoy); trim = lambda f: f.year * 4 + f.quarter
    us = next(({"f": r["f"], **_a_cien({k: r[k] for k in ("sube", "igual", "baja")})} for r in kalshi if pd.Timestamp(r["f"]) >= hoy), None)
    if us: us["fuente"] = "Kalshi, punto medio de compra y venta"
    mx, prox = None, next((d for d in map(pd.Timestamp, config.DECISIONES_BANXICO) if d >= hoy), None)
    enc = largo[largo["alias"] == "tasa_igual_t0"]
    if prox is not None and not enc.empty:
        mes = enc["fecha"].max(); h = trim(prox) - trim(mes)
        val = {k: largo[(largo["alias"] == f"tasa_{k}_t{h}") & (largo["fecha"] == mes)]["valor"] for k in ("sube", "igual", "baja")}
        if all(len(x) for x in val.values()) and 98 <= sum(x.iloc[-1] for x in val.values()) <= 102:
            total = sum(x.iloc[-1] for x in val.values()); fin = prox + pd.offsets.QuarterEnd(0)
            # La encuesta se levanta en la primera mitad del mes: si la tasa cambió después, sus respuestas parten de otra tasa
            obj = largo[largo["alias"] == "tasa_objetivo"].sort_values("fecha"); base = obj[obj["fecha"] <= mes + pd.Timedelta(days=3)]["valor"]
            mx = {"f": prox.strftime("%Y-%m-%d"), **_a_cien({k: x.iloc[-1] / total * 100 for k, x in val.items()}), "cierre": fin.strftime("%Y-%m-%d"), "encuesta": mes.strftime("%Y-%m"),
                  "decisiones": sum(hoy <= pd.Timestamp(d) <= fin for d in config.DECISIONES_BANXICO), "vigente": bool(len(base) and abs(base.iloc[-1] - obj["valor"].iloc[-1]) < 0.001),
                  "fuente": "Encuesta de Banxico, porcentaje de analistas"}
    return {"mx": mx, "us": us}


def quincena(largo):
    # Inflación quincenal de México, su sorpresa contra el consenso y lo que implica para el mes contra la media de la encuesta de Banxico
    def s(alias):
        x = largo[largo["alias"] == alias].drop_duplicates("fecha", keep="last").set_index("fecha")["valor"].sort_index()
        return x
    r2 = lambda v: None if v is None or pd.isna(v) else round(float(v), 2)
    ga, sa, na, gq, sq = (s(a) for a in ("inpc_q_anual", "inpc_sub_q_anual", "inpc_nos_q_anual", "inpc_q", "inpc_sub_q"))
    if any(len(x) < 3 for x in (ga, sa, na, gq, sq)): return None
    u = ga.index[-1]; clave = u.strftime("%Y-%m-%d"); cons = config.CONSENSO_QUINCENA.get(clave)
    def dato(anual_, q, i):
        esp = cons[i] if cons and i is not None else None
        return {"anual": r2(anual_.get(u)), "anual_previa": r2(anual_.iloc[-2]), "quincenal": r2(q.get(u)) if q is not None else None,
                "esperado": esp, "sorpresa": r2(q.get(u) - esp) if esp is not None and u in q.index else None}
    corte = u - pd.DateOffset(years=3)
    sal = {"fecha": clave, "q": 1 if u.day == 1 else 2, "general": dato(ga, gq, 0), "subyacente": dato(sa, sq, 1), "no_subyacente": dato(na, None, None),
           "fuente_esperado": cons[2] if cons else None,
           "historia": [{"f": f.strftime("%Y-%m-%d"), "g": r2(ga[f]), "s": r2(sa.get(f)), "n": r2(na.get(f))} for f in ga.index[ga.index >= corte]]}
    # Último mes completo contra la media de la encuesta de ese mismo mes, y el tamaño típico del error en dos años
    m, e0, em, e1, im, iq = (s(a) for a in ("inpc_m", "esp_m_t0", "esp_m_t0_mediana", "esp_m_t1", "inpc_m_indice", "inpc_q_indice"))
    par = pd.concat([m.rename("d"), e0.rename("e")], axis=1).dropna()
    if not par.empty:
        f, d = par.index[-1], par.iloc[-1]; err = (par["d"] - par["e"]).iloc[-25:-1].abs()
        sal["mes"] = {"fecha": f.strftime("%Y-%m-%d"), "mensual": r2(d["d"]), "esperado": r2(d["e"]), "mediana": r2(em.get(f)), "sorpresa": r2(d["d"] - d["e"]),
                      "error_tipico": r2(err.mean()) if len(err) >= 12 else None, "fuente_esperado": "Encuesta de Banxico, media"}
        sm, se = s("inpc_sub_m").get(f), s("esp_sub_m_t0").get(f)
        if sm is not None and se is not None: sal["mes"]["subyacente"] = {"mensual": r2(sm), "esperado": r2(se), "sorpresa": r2(sm - se)}
    # Mes en curso, solo con su primera quincena: inflación mensual si la segunda no cambia, y la que haría falta para cumplir la encuesta
    ini = pd.Timestamp(u.year, u.month, 1); base = im.get(ini - pd.DateOffset(months=1))
    esp = e0.get(ini) if ini in e0.index else e1.get(ini - pd.DateOffset(months=1))
    if u.day == 1 and base and u in iq.index and esp is not None and not pd.isna(esp):
        # El índice del mes es el promedio de sus dos quincenas
        nivel = iq[u]; req = 2 * base * (1 + esp / 100) - nivel
        sal["en_curso"] = {"mes": ini.strftime("%Y-%m"), "esperado": r2(esp), "sin_cambio_2q": r2((nivel / base - 1) * 100), "requerido_2q": r2((req / nivel - 1) * 100),
                           "encuesta": (ini if ini in e0.index else ini - pd.DateOffset(months=1)).strftime("%Y-%m")}
    return sal


def descomposicion(ruta, avisos):
    # Barras de la subyacente contra la meta de 3%, tomadas de la última curva de Phillips. Es una descomposición, no causalidad
    try: d = json.loads(pathlib.Path(ruta).read_text()); u, ic = d["ultimo"], d["ic90"]
    except Exception as e: avisos.append(f"Descomposición de la subyacente: {type(e).__name__}"); return None
    # El modelo suma en logaritmos; el total se publica como variación porcentual, igual que el INEGI
    total = round(100 * (math.exp(u["subyacente"] / 100) - 1), 2); partes = []
    for k, n in (("expectativas", "Expectativas"), ("actividad", "Actividad"), ("tipo de cambio", "Tipo de cambio"), ("costos externos", "Costos externos")):
        # El peso de las expectativas es un supuesto del modelo, por eso no lleva intervalo
        partes.append({"n": n, "v": round(u[k], 2), "ic": None if k == "expectativas" else [round(x, 2) for x in ic[k]]})
    # Constante, impuestos, ajuste estacional y paso de logaritmos a porcentaje quedan en lo no explicado, para que todo sume
    partes.append({"n": "No explicado", "v": round(total - 3 - sum(p["v"] for p in partes), 2), "ic": None})
    return {"fecha": d["hasta"], "total": total, "meta": 3.0, "partes": partes}
