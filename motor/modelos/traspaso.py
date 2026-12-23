# Traspaso del tipo de cambio a los precios en México: proyecciones locales con variable instrumental (LP-IV).
# Pregunta: si el peso se deprecia 10% por una causa externa a México, cuánto suben los precios h meses después.
# Instrumento: variación del dólar contra economías avanzadas (no incluye al peso). Uso: python -m motor.modelos.traspaso
import json, pathlib
import numpy as np
import pandas as pd

DIR = pathlib.Path("docs/data/modelo")
PRECIOS = {"general": "SP1", "subyacente": "SP74625", "mercancias": "SP74626", "merc_no_alim": "SP74627", "servicios": "SP74628", "no_subyacente": "SP74630"}
H, REZ, INICIO = 18, 4, "2001-07"


def datos():
    # Logaritmos por 100: las diferencias son variaciones en por ciento
    d = pd.read_csv(DIR / "insumos.csv", index_col=0); d.index = pd.PeriodIndex(d.index, freq="M")
    l = pd.DataFrame({k: 100 * np.log(d[c]) for k, c in PRECIOS.items()})
    l["fx"] = 100 * np.log(d["SF43718"])
    # Dólar: índice actual desde 2006 y, antes, las variaciones del índice de monedas mayores
    z = (100 * np.log(d["dolar_avanzadas"])).diff(); l["dz"] = z.fillna((100 * np.log(d["dolar_mayores"])).diff())
    l["oil"], l["mat"], l["cpi"] = (100 * np.log(d[c]) for c in ("petroleo", "materias_primas", "cpi_us"))
    # Actividad: variación anual del IGAE; el dato más reciente que falte se repite del último publicado
    l["igae"] = (100 * np.log(d["SR17692"])).diff(12); l["vix"] = d["vix"]; l["tasa"] = d["SF43936"]
    return l


def matriz(l, y, corr=0, contemp=("oil", "mat", "cpi", "vix")):
    # Controles: constante, meses del año, choques externos del mismo mes y rezagos de todo. `corr` retrasa los rezagos en el placebo
    D = {"c": pd.Series(1.0, l.index)}
    for m in range(2, 13): D[f"m{m}"] = pd.Series((l.index.month == m).astype(float), l.index)
    dif = {k: l[k].diff() for k in ("oil", "mat", "cpi", "vix", "tasa", "fx")}; dif["dz"], dif["igae"], dif["y"] = l["dz"], l["igae"], l[y].diff()
    for k in contemp: D[k] = dif[k]
    for k, s in dif.items():
        for r in range(1, REZ + 1): D[f"{k}_{r}"] = s.shift(r + corr)
    return pd.DataFrame(D)


def hac(u, X, L):
    # Matriz de Newey y West para errores correlacionados en el tiempo
    g = X * u[:, None]; S = g.T @ g
    for j in range(1, L + 1): G = g[j:].T @ g[:-j]; S += (1 - j / (L + 1)) * (G + G.T)
    return S


def iv(y, x, z, W, L):
    # Mínimos cuadrados en dos etapas; con z = x equivale a la regresión simple
    df = pd.concat([y.rename("y"), x.rename("x"), z.rename("z"), W], axis=1).dropna(); n = len(df); w = df[W.columns].to_numpy()
    res = lambda v: v - w @ np.linalg.lstsq(w, v, rcond=None)[0]
    Y, X, Z = (res(df[k].to_numpy()) for k in ("y", "x", "z"))
    b = (Z @ Y) / (Z @ X); u = Y - b * X; k = w.shape[1] + 1
    se = np.sqrt(hac(u, Z[:, None], L)[0, 0] * n / (n - k)) / abs(Z @ X)
    p = (Z @ X) / (Z @ Z); F = p ** 2 * (Z @ Z) ** 2 / (hac(X - p * Z, Z[:, None], L)[0, 0] * n / (n - k))
    # Anderson y Rubin: prueba del efecto que no depende de la fuerza del instrumento
    r = (Z @ Y) / (Z @ Z); ar = r ** 2 * (Z @ Z) ** 2 / (hac(Y - r * Z, Z[:, None], L)[0, 0] * n / (n - k))
    return {"b": b, "se": se, "F": F, "AR": ar, "n": n}


def ar_conjunto(y, x, z, W, L, crit=2.706):
    # Intervalo de 90% de Anderson y Rubin: valores del traspaso que los datos no rechazan, válido aunque el instrumento sea débil
    df = pd.concat([y.rename("y"), x.rename("x"), z.rename("z"), W], axis=1).dropna(); w = df[W.columns].to_numpy(); n, k = len(df), W.shape[1] + 1
    Y, X, Z = (v - w @ np.linalg.lstsq(w, v, rcond=None)[0] for v in (df[c].to_numpy() for c in ("y", "x", "z"))); ok = []
    for b in np.arange(-1.5, 1.5001, 0.005):
        e = Y - b * X; r = (Z @ e) / (Z @ Z)
        if r ** 2 * (Z @ Z) ** 2 / (hac(e - r * Z, Z[:, None], L)[0, 0] * n / (n - k)) <= crit: ok.append(b)
    # Si toca el borde de la malla el intervalo no está acotado: el dato no alcanza para decir nada
    return [round(float(min(ok)), 3), round(float(max(ok)), 3)] if ok and min(ok) > -1.49 and max(ok) < 1.49 else None


def traspaso(l, y, metodo="iv", ini=INICIO, fin=None, contemp=("oil", "mat", "cpi", "vix"), quitar=None, hs=range(H + 1), intervalo=False):
    # Traspaso acumulado: variación de precios entre depreciación acumulada, ambas de t-1 a t+h
    W, out = matriz(l, y, contemp=contemp), []
    m = (l.index >= ini) & ((l.index <= fin) if fin else True)
    if quitar: m &= ~((l.index >= quitar[0]) & (l.index <= quitar[1]))
    for h in hs:
        a, x, z = (l[y].shift(-h) - l[y].shift(1))[m], (l["fx"].shift(-h) - l["fx"].shift(1))[m], None
        z = l["dz"][m] if metodo == "iv" else x
        r = iv(a, x, z, W[m], h + 1)
        out.append({"h": h, "b": r["b"], "se": r["se"], "F": r["F"] if metodo == "iv" else None, "AR": r["AR"], "n": int(r["n"]), "ic90": ar_conjunto(a, x, z, W[m], h + 1) if intervalo else None})
    return out


def placebo(l, y):
    # El choque de hoy no debería mover los precios de los tres meses anteriores: si lo hace, la identificación falla
    m = l.index >= INICIO; W = matriz(l, y, corr=4)
    r = iv((l[y].shift(1) - l[y].shift(4))[m], l["fx"].diff()[m], l["dz"][m], W[m], 4)
    return {"b": r["b"], "se": r["se"]}


VARIANTES = {"sin controles del mismo mes": {"contemp": ()}, "solo petróleo": {"contemp": ("oil",)}, "desde 2014": {"ini": "2014-01"}, "hasta 2013": {"fin": "2013-12"}, "sin 2020 a 2022": {"quitar": ("2020-03", "2022-12")}}


def limpio(o):
    if isinstance(o, dict): return {k: limpio(v) for k, v in o.items()}
    if isinstance(o, list): return [limpio(v) for v in o]
    return round(float(o), 4) if isinstance(o, (float, np.floating)) else o


def main():
    np.seterr(divide="ignore", invalid="ignore")
    l = datos(); ult = l["general"].last_valid_index(); sal = {"hasta": str(ult), "desde": INICIO, "series": {}, "variantes_12m": {}}
    print("Traspaso acumulado por cada 10% de depreciación, en % (error estándar)")
    for y in PRECIOS:
        r, o, p = traspaso(l, y), traspaso(l, y, "mco"), placebo(l, y); c = traspaso(l, y, hs=(6, 12), intervalo=True)
        sal["series"][y] = {"iv": r, "mco_12m": o[12], "placebo": p, "ic90": {x["h"]: x["ic90"] for x in c}}
        print(f"{y:13s}", " ".join(f"h{h} {10 * r[h]['b']:+.2f}({10 * r[h]['se']:.2f}) F{r[h]['F']:.0f} AR{r[h]['AR']:.1f}" for h in (3, 6, 9, 12, 18)), "| ic90 6m, 12m", [x["ic90"] for x in c], f"| MCO12 {10 * o[12]['b']:+.2f}({10 * o[12]['se']:.2f}) | n={r[12]['n']}")
    for n, kw in VARIANTES.items():
        sal["variantes_12m"][n] = {y: traspaso(l, y, hs=(12,), intervalo=True, **kw)[0] for y in PRECIOS}
        print(f"{n:28s}", " ".join(f"{y} {10 * v['b']:+.2f} {v['ic90']} F{v['F']:.0f};" for y, v in sal["variantes_12m"][n].items() if y in ("general", "subyacente", "merc_no_alim", "servicios")))
    # Contexto: cuánto se ha movido el peso y qué aportaría hoy a cada índice, solo con el valor puntual a 12 meses
    dx = float(l["fx"].dropna().iloc[-1] - l["fx"].dropna().iloc[-13]); sal["peso_12m"] = dx
    print("Peso, 12 meses:", round(dx, 1), "%;", {y: round(float(l[y][ult] - l[y][ult - 12]), 2) for y in PRECIOS})
    (DIR / "traspaso.json").write_text(json.dumps(limpio(sal), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
