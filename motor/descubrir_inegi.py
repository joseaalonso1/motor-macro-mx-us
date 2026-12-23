# Lista indicadores del INEGI por rango de claves: frecuencia, último periodo y último valor. Uso: python -m motor.descubrir_inegi 910380 910460
import os, sys, json, pathlib
from . import config, fuentes


def main():
    lo, hi, tok, res = int(sys.argv[1]), int(sys.argv[2]), os.environ["INEGI_TOKEN"], []
    for i in range(lo, hi + 1):
        # Una clave inexistente responde con error: se omite sin escribir la URL, porque lleva el token
        try:
            s = fuentes._get(config.INEGI_URLS[0].format(id=i, token=tok)).json()["Series"][0]
            o = sorted(s["OBSERVATIONS"], key=lambda x: x["TIME_PERIOD"])[-3:]
            res.append({"clave": i, "freq": s.get("FREQ"), "ultimos": [(x["TIME_PERIOD"], x["OBS_VALUE"]) for x in o]})
        except Exception: continue
    pathlib.Path("docs/data/descubrimiento_inegi.json").write_text(json.dumps(res, indent=0, ensure_ascii=False))
    print(len(res), "indicadores")


if __name__ == "__main__":
    main()
