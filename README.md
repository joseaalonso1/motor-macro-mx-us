# motor-macro-mx-us

Motor diario de datos de tasas de México y Estados Unidos. Corre en GitHub Actions dos veces por día hábil, consulta fuentes oficiales y publica `docs/data/tasas.json`, que leen los widgets de iPhone.

## Qué calcula

**Diferenciales nominales (México menos Estados Unidos, en puntos base).** Política monetaria (tasa objetivo de Banxico contra el punto medio del rango de la Fed), fondeo a un día (TIIE de fondeo contra EFFR), Cetes 28 contra T-bill a un mes, Cetes 364 contra Treasury a un año y Bono M a 10 años contra Treasury a 10 años. Los Cetes se llevan de base 360 a base 365 para que sean comparables con los rendimientos del Tesoro. Cada par incluye 90 días hábiles de historia.

**Tasas reales ex ante.** De mercado, con el Udibono a 10 años contra el TIPS a 10 años, más las primas de inflación implícitas (breakeven) de cada país. De encuesta, con la ecuación de Fisher exacta sobre la tasa a un año y la inflación esperada a 12 meses: la Encuesta de Banxico para México y la Survey of Professional Forecasters de la Fed de Filadelfia para Estados Unidos.

**Carry ex ante no cubierto a un año.** El diferencial a un año menos la depreciación del peso esperada a 12 meses, interpolada entre los cierres de este año y del siguiente de la Encuesta de Banxico. El carry cubierto no se calcula: por paridad cubierta de tasas es casi cero por construcción.

**Próxima decisión de tasa.** Para la Fed, el precio medio de los contratos de Kalshi de esa reunión, normalizado a 100. Para Banxico, el porcentaje de analistas de su encuesta que ve la tasa por encima, igual o por debajo de la vigente al cierre del trimestre de la decisión. No son comparables: lo segundo mide opiniones, puede abarcar dos decisiones y se marca `vigente: false` si la tasa cambió después de la encuesta.

**Inflación por componente.** General, subyacente y no subyacente. En México la no subyacente es de Banxico (SP74665). En EUA es una estimación propia: alimentos y energía ponderados por su importancia relativa en el CPI. Las definiciones difieren: la subyacente de EUA excluye todos los alimentos y la de México solo los agropecuarios.

**Quincena y sorpresa.** `quincena` trae la inflación de la última quincena (INEGI) y su diferencia contra lo esperado. La encuesta de Banxico pregunta por el mes, no por la quincena: su media se usa para el mes completo. El consenso quincenal es la mediana de la Encuesta Citi, que no tiene API, y se captura a mano en `CONSENSO_QUINCENA`; sin captura, la sorpresa queda vacía.

**Modelo de traspaso cambiario (en validación).** `motor/modelos/traspaso.py` estima cuánto pasa a los precios una depreciación del peso de origen externo: proyecciones locales con el dólar contra economías avanzadas como instrumento, desde julio de 2001. Salida en `docs/data/modelo/traspaso.json`. El instrumento es débil a 12 meses, por lo que se reportan intervalos de Anderson y Rubin; no alimenta los widgets.

**Curva de Phillips de la subyacente (en validación).** `motor/modelos/phillips.py` descompone la inflación subyacente anual en expectativas, actividad, tipo de cambio, costos externos e impuestos, desde 2005. Es una descomposición contable, no causal. Salida en `docs/data/modelo/phillips.json`; el motor la resume en `tasas.json` y el widget de tasas la muestra como barras.

## Fuentes

| Fuente | Datos | Llave |
|---|---|---|
| Banxico SIE | Tasa objetivo, TIIE de fondeo, FIX, Cetes, Bono M 10, Udibono 10, inflación, encuesta de expectativas | `BANXICO_TOKEN` |
| INEGI, API de indicadores | Desocupación (444884), inflación general y subyacente (910406, 910407), PIB (736183) y PIB oportuno (798955) | `INEGI_TOKEN` |
| Tesoro de EUA | Curvas nominal y real (CSV público) | No |
| Fed de Nueva York | EFFR y rango objetivo | No |
| Fed de Filadelfia | SPF, inflación CPI esperada a un año | No |
| FRED (Fed de San Luis) | Respaldo de las series de EUA; Michigan, Cleveland Fed, breakeven 10 años y SOFR | `FRED_API_KEY` |

## Validación de series

Cada serie de Banxico lleva en `motor/config.py` una palabra que debe aparecer en su título. Si no aparece, el motor la descarta, lo anota en `avisos` y lo registra en `docs/data/series_check.json`. Así una clave equivocada nunca publica un dato falso. Para encontrar claves nuevas por su título existe el flujo manual **descubrir**, que recorre un rango del SIE y guarda las coincidencias en `docs/data/descubrimiento.json`.

## Puesta en marcha

1. En github.com, entra a **Settings**, luego **Secrets and variables** y luego **Actions**, y crea `BANXICO_TOKEN` e `INEGI_TOKEN`.
2. En **Actions**, abre el flujo **motor** y pulsa **Run workflow** para la primera corrida.
3. Revisa `docs/data/series_check.json` y la lista `avisos` de `docs/data/tasas.json`.

Para probar los cálculos sin red ni llaves: `python -m motor.main --demo`, que escribe en `docs/data/demo/`.

## Lectura desde el widget

`https://raw.githubusercontent.com/joseaalonso1/motor-macro-mx-us/main/docs/data/tasas.json`
