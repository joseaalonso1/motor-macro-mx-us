# Curva de Phillips híbrida de la inflación subyacente mensual de México y su descomposición por factores.
# Es una descomposición contable de un modelo estimado, no un efecto causal. Uso: python -m motor.modelos.phillips
import json, pathlib
import numpy as np
import pandas as pd
from .traspaso import hac, limpio

DIR, INICIO = pathlib.Path("docs/data/modelo"), "2005-01"
FACT = {"expectativas": ["exp"], "actividad": ["act"], "tipo de cambio": ["fx1", "fx2"], "costos externos": ["ext", "ali"], "impuestos": ["iva10", "iva14"]}


def sin_estacion(s):
    # Quita el patrón de cada mes del año con ventanas de 9 años centradas, y conserva la media
    m = s.groupby(s.index.month).transform(lambda x: x.rolling(9, center=True, min_periods=5).median())
    # El patrón se centra con años completos; en los extremos se usa el último año completo para no sesgar la suma de 12 meses
    return s - m + m.rolling(12).mean().bfill()


def brecha(y):
    # Brecha de actividad con el filtro de Hamilton: lo que no se anticipaba dos años antes
    X = pd.concat([y.shift(k) for k in range(24, 36)], axis=1); X.insert(0, "c", 1.0); d = pd.concat([y.rename("y"), X], axis=1).dropna()
    # La pandemia se excluye al estimar el filtro para que no deforme la tendencia
    e = d[~((d.index >= "2020-03") & (d.index <= "2021-06"))]; b = np.linalg.lstsq(e.iloc[:, 1:], e["y"], rcond=None)[0]
    return d["y"] - d.iloc[:, 1:] @ b


def datos(largo="SR14208", act="igae"):
    d = pd.read_csv(DIR / "insumos.csv", index_col=0); d.index = pd.PeriodIndex(d.index, freq="M"); dl = lambda c: (100 * np.log(d[c]).interpolate(limit=2, limit_area="inside")).diff()  # el CPI de EUA no se levantó en octubre de 2025
    x = pd.DataFrame({"p": sin_estacion(dl("SP74625").dropna()), "bruta": dl("SP74625")}); m = lambda s, a, b: s.shift(a).rolling(b - a + 1).mean()
    # Todo en variación mensual. Inercia: tres meses previos y los nueve anteriores
    x["l1"], x["l2"], x["pi"] = m(x["p"], 1, 3), m(x["p"], 4, 12), d[largo].ffill(limit=2) / 12
    x["exp"] = x["pi"] - 3 / 12
    ac = brecha(100 * np.log(d["SR17692"])) if act == "igae" else -(d["desempleo"] - d["desempleo"].rolling(60, min_periods=36).mean())
    x["act"] = m(ac.reindex(x.index).ffill(limit=2), 1, 6)
    x["fx1"], x["fx2"] = m(dl("SF43718"), 0, 5), m(dl("SF43718"), 6, 11)
    x["ext"], x["ali"] = m(dl("mercancias_us"), 1, 12), m(dl("alimentos_mundo"), 1, 12)
    # Alzas de IVA de enero de 2010 y enero de 2014
    x["iva10"], x["iva14"] = ((x.index == k).astype(float) for k in ("2010-01", "2014-01"))
    return x


def estimar(x, cols, ini=INICIO, fin=None):
    # Homogeneidad: inercia y expectativas suman uno, así que a largo plazo la inflación converge a lo esperado más una constante
    s = x[(x.index >= ini) & ((x.index <= fin) if fin else True)].dropna(subset=["p", "l1", "l2", "pi"] + cols)
    med = s[[c for c in cols if not c.startswith("iva")]].mean()
    Z = s[cols].copy(); Z[med.index] -= med; Z.insert(0, "c", 1.0); Z.insert(0, "l2", s["l2"] - s["pi"]); Z.insert(0, "l1", s["l1"] - s["pi"])
    y = (s["p"] - s["pi"]).to_numpy(); A = Z.to_numpy(); b = np.linalg.lstsq(A, y, rcond=None)[0]; u = y - A @ b; q = np.linalg.inv(A.T @ A)
    V = q @ hac(u, A, 12) @ q * len(y) / (len(y) - A.shape[1])
    return {"b": pd.Series(b, Z.columns), "V": V, "u": pd.Series(u, s.index), "med": med, "s": s, "r2": 1 - u.var() / s["p"].var()}


def descomponer(r, b, cols):
    # Simula el modelo factor por factor: como es lineal, las partes suman exactamente la inflación observada
    s, n = r["s"], len(r["s"]); r1, r2 = b["l1"], b["l2"]; w = np.r_[np.repeat(r1 / 3, 3), np.repeat(r2 / 9, 9)]
    Z = s[cols].copy(); Z[r["med"].index] -= r["med"]
    ent = {"base": np.full(n, b["c"]), "expectativas": (1 - r1 - r2) * (s["pi"].to_numpy() - 0.25)}
    for f, cs in FACT.items():
        if f != "expectativas": ent[f] = sum((b[c] * Z[c].to_numpy() for c in cs if c in cols), np.zeros(n))
    tot = {}
    for f, e in ent.items():
        v = np.zeros(n + 12)
        for t in range(n): v[t + 12] = w @ v[t:t + 12][::-1] + e[t]
        tot[f] = pd.Series(v[12:], s.index).rolling(12).sum()
    t = pd.DataFrame(tot); an = s["bruta"].rolling(12).sum()  # dato oficial, en logaritmos; lo que deja el ajuste estacional cae en lo no explicado
    t["no explicado"] = an - 3 - t.sum(axis=1); t["subyacente"] = an
    return t


def inercia_cambiaria(r, x, meses=12):
    # Aporte del tipo de cambio si el peso se queda en su último nivel promedio: ejercicio condicional, no pronóstico
    b, s = r["b"], r["s"]; d = pd.read_csv(DIR / "insumos.csv", index_col=0)["SF43718"].dropna(); d.index = pd.PeriodIndex(d.index, freq="M")
    fin = s.index[-1] + meses; tc = d.reindex(pd.period_range(d.index[0], fin, freq="M")).ffill(); g = (100 * np.log(tc)).diff()
    f = (b["fx1"] * (g.rolling(6).mean() - r["med"]["fx1"]) + b["fx2"] * (g.shift(6).rolling(6).mean() - r["med"]["fx2"])).loc[s.index[0]:]
    v = np.zeros(len(f) + 12); w = np.r_[np.repeat(b["l1"] / 3, 3), np.repeat(b["l2"] / 9, 9)]
    for t in range(len(f)): v[t + 12] = w @ v[t:t + 12][::-1] + f.iloc[t]
    return pd.Series(v[12:], f.index).rolling(12).sum().iloc[-meses - 1:]


def fuera(x, cols, desde="2014-01"):
    # Pronóstico del mes siguiente reestimando cada mes solo con el pasado; se compara contra inercia y expectativas solas
    e = {"completo": [], "simple": []}; idx = x.loc[desde:].dropna(subset=["p"] + cols).index
    for t in idx:
        for n, cs in (("completo", cols), ("simple", [])):
            r = estimar(x, [c for c in cs if not (c == "iva14" and t <= pd.Period("2014-01", "M"))], fin=str(t - 1)); f = x.loc[t]; z = {"l1": f["l1"] - f["pi"], "l2": f["l2"] - f["pi"], "c": 1.0, **{c: f[c] - r["med"].get(c, 0) for c in cs}}
            e[n].append(f["p"] - f["pi"] - sum(r["b"][k] * z[k] for k in r["b"].index))
    e = pd.DataFrame(e, index=idx); g = e["simple"] ** 2 - e["completo"] ** 2; L = 12; v = hac((g - g.mean()).to_numpy(), np.ones((len(g), 1)), L)[0, 0] / len(g) ** 2
    rm = lambda q: np.sqrt((q ** 2).mean())
    sub = {n: float(1 - rm(e.loc[a:b, "completo"]) / rm(e.loc[a:b, "simple"])) for n, (a, b) in {"2014-2019": ("2014-01", "2019-12"), "2020-2022": ("2020-01", "2022-12"), "2023-": ("2023-01", None)}.items()}
    return {"rmse_completo": float(rm(e["completo"])), "rmse_simple": float(rm(e["simple"])), "mejora": float(1 - rm(e["completo"]) / rm(e["simple"])), "dm": float(g.mean() / np.sqrt(v)), "mejora_por_periodo": sub}


def main():
    cols = ["act", "fx1", "fx2", "ext", "ali", "iva10", "iva14"]; x = datos(); r = estimar(x, cols); ee = np.sqrt(np.diag(r["V"]))
    print(f"n={len(r['s'])} {r['s'].index[0]} a {r['s'].index[-1]} R2={r['r2']:.2f}"); [print(f"  {k:6s} {v:+.4f} t={v / s:+.1f}") for (k, v), s in zip(r["b"].items(), ee)]
    t = descomponer(r, r["b"], cols); print(t.iloc[[-61, -49, -37, -25, -13, -4, -1]].round(2).to_string())
    # Incertidumbre: 1000 sorteos de los coeficientes según su matriz de varianza
    rng = np.random.default_rng(7); L = np.linalg.cholesky((r["V"] + r["V"].T) / 2 + 1e-14 * np.eye(len(ee))); S = []
    for _ in range(1000):
        b = pd.Series(r["b"].to_numpy() + L @ rng.standard_normal(len(ee)), r["b"].index)
        if 0 <= b["l1"] + b["l2"] < 0.98: S.append(descomponer(r, b, cols).iloc[-1])
    q = pd.DataFrame(S).quantile([0.05, 0.95]); print("Intervalo de 90% del último mes\n", q.round(2).to_string(), len(S))
    o = fuera(x, cols); print("Fuera de muestra:", {k: v if isinstance(v, dict) else round(v, 4) for k, v in o.items()})
    fx = inercia_cambiaria(r, x); print("Aporte cambiario con el peso sin cambio:", {str(i): round(v, 2) for i, v in fx.iloc[::3].items()})
    alt = {}
    for n, (la, ac, ini) in {"desempleo": ("SR14208", "des", INICIO), "expectativa a 12 meses": ("SR14201", "igae", INICIO), "desde 2012": ("SR14208", "igae", "2012-01")}.items():
        xa = datos(la, ac); ca = [c for c in cols if not (c == "iva10" and ini > "2010")]; ra = estimar(xa, ca, ini); alt[n] = descomponer(ra, ra["b"], ca).iloc[-1].to_dict(); print(f"{n:24s}", {k: round(v, 2) for k, v in alt[n].items()}, f"inercia={ra['b']['l1'] + ra['b']['l2']:.2f}")
    sal = {"hasta": str(t.index[-1]), "coef": {k: {"b": v, "ee": s} for (k, v), s in zip(r["b"].items(), ee)}, "r2": r["r2"], "ultimo": t.iloc[-1].to_dict(), "ic90": {k: list(q[k]) for k in q}, "fuera_de_muestra": o, "aporte_cambiario_peso_constante": {str(i): v for i, v in fx.items()}, "alternativas": alt,
           "historia": [{"f": str(i), **f} for i, f in t.iloc[-72:].round(3).to_dict("index").items()]}
    (DIR / "phillips.json").write_text(json.dumps(limpio(sal), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
