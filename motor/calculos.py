# Cálculos: diferenciales nominales, tasas reales ex ante, primas de inflación y carry ex ante no cubierto.
# Todas las tasas en por ciento anual; los diferenciales en puntos base.
import pandas as pd

# Días de arrastre permitidos: las series de subasta se publican cada 4 semanas, las diarias no deben arrastrarse
ARRASTRE = {"bono_m_10": 60, "udibono_10": 60, "expect_infl_12m": 45, "expect_fx_cierre": 45, "expect_fx_cierre_sig": 45,
            "spf_cpi_1a": 100, "inflacion_anual": 45, "inpc_indice": 45}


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
    # Depreciación anualizada implícita en la encuesta: (E/S)^(365/d) - 1, eligiendo el cierre con al menos 90 días de horizonte
    if fx_spot is None: return None
    fs = pd.Timestamp(fecha_spot)
    cierre = pd.Timestamp(year=fs.year, month=12, day=31)
    if expect is not None and (cierre - fs).days >= 90: e, d = expect["valor"], (cierre - fs).days
    elif expect_sig is not None: e, d = expect_sig["valor"], (pd.Timestamp(year=fs.year + 1, month=12, day=31) - fs).days
    else: return None
    if not 5 < e < 50: avisos.append(f"Expectativa de tipo de cambio fuera de rango ({e}); se omite el carry"); return None
    return {"esperado": e, "horizonte_dias": d, "anualizada": round(((e / fx_spot["valor"]) ** (365 / d) - 1) * 100, 3)}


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
    # Inflación observada: Banxico y contraste con el índice del INEGI
    inpc = largo[largo["alias"] == "inpc_indice"].sort_values("fecha").set_index("fecha")["valor"]
    # Contraste con el INEGI solo si el índice está al día (menos de 100 días de rezago) y tiene 12 meses previos
    fresco = not inpc.empty and (pd.Timestamp(hasta) - inpc.index[-1]).days < 100
    if not inpc.empty and not fresco: avisos.append(f"INEGI: el INPC termina en {inpc.index[-1]:%Y-%m}; la clave del indicador quedó obsoleta")
    previo = inpc.get(inpc.index[-1] - pd.DateOffset(years=1)) if fresco else None
    inegi_anual = round((inpc.iloc[-1] / previo - 1) * 100, 2) if previo else None
    indicadores = {"inflacion_anual_mx": u("inflacion_anual"), "inflacion_anual_mx_inegi": inegi_anual,
                   "inpc_periodo": inpc.index[-1].strftime("%Y-%m") if fresco else None, "fix": u("fix"),
                   "fed_rango": [v("fed_min"), v("fed_max")], "sofr": u("sofr"),
                   "expect_infl_us": {"spf_1a": u("spf_cpi_1a"), "michigan_1a": u("mich_infl_1a"), "cleveland_1a": u("cleveland_infl_1a"), "breakeven_10": u("breakeven_10_fred")}}
    return {"pares": pares, "reales_mercado": reales_mercado, "reales_encuesta": reales_encuesta, "carry": carry, "indicadores": indicadores}
