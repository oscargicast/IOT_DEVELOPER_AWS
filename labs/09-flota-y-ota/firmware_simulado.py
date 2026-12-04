"""El firmware de la placa simulada: lo que cambia una OTA.

En un ESP32, el .bin que baja la OTA ES el programa. Aquí hace ese papel
este archivo: la placa lo descarga, comprueba su sha256, comprueba que
sea un firmware suyo (que tenga medir()) y, al reiniciar, lo ejecuta.

Para sacar una versión nueva:

    1. Cambia medir().
    2. docker compose run --rm fabrica python fabrica.py subir firmware_simulado.py 1.1.0
    3. docker compose run --rm fabrica python fabrica.py ota <mac> 1.1.0

La placa añade "firmware" y "ts" a lo que devuelva medir().

OJO al renombrar claves: las reglas de las clases 5 a 7 leen "nivel" y
"temp". Con "nivel1" y "temp2" la telemetría sigue llegando a AWS, pero
las alarmas y las métricas ya no la ven.
"""

import random


def medir() -> dict:
    return {"nivel1": round(random.uniform(30, 70), 1),
            "temp2": round(random.uniform(18, 28), 1)}
