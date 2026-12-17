# Descubre claves del SIE de Banxico por título: recorre un rango de claves y guarda las que contienen todas las palabras.
# Uso: python -m motor.descubrir SR 14000 15000 "tipo de cambio" "cierre"
import os, sys, json, pathlib, requests

pre, ini, fin, palabras = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), [w.lower() for w in sys.argv[4:]]
tok = os.environ["BANXICO_TOKEN"]
claves = [f"{pre}{n}" for n in range(ini, fin)]
hallazgos = []
# El SIE acepta hasta 20 series por consulta de metadatos
for i in range(0, len(claves), 20):
    url = "https://www.banxico.org.mx/SieAPIRest/service/v1/series/" + ",".join(claves[i:i + 20])
    try: js = requests.get(url, headers={"Bmx-Token": tok}, timeout=60).json()
    except Exception: continue
    for s in js.get("bmx", {}).get("series", []):
        t = s.get("titulo", "")
        if all(w in t.lower() for w in palabras): hallazgos.append({"clave": s["idSerie"], "titulo": " ".join(t.split()), "fin": s.get("fechaFin")})
dest = pathlib.Path("docs/data/descubrimiento.json")
dest.write_text(json.dumps(hallazgos, ensure_ascii=False, indent=1))
print(len(hallazgos), "series encontradas")
for h in hallazgos: print(h["clave"], h["fin"], h["titulo"][:200])
