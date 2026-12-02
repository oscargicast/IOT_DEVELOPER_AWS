"""Genera labs/08-plataforma/firmware/flota_esp32/secretos.h para la placa de verdad.

    docker compose run --rm fabrica python generar_secretos.py

Mete dentro lo que una placa recién salida de fábrica necesita para
pedir su identidad: el endpoint, el prefijo de la flota, el certificado
raíz de Amazon y el certificado GENÉRICO con su llave.

Fíjate en lo que NO mete: ningún certificado propio y ninguna MAC. Por
eso este mismo secretos.h sirve para TODAS las placas: cada una pondrá
su MAC y conseguirá su certificado al arrancar. Eso es lo que hace
posible fabricar en serie.

El WiFi lo escribes tú dentro del archivo. Si ya existe, se conserva.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CARPETA = Path(os.getenv("CARPETA_CERTIFICADOS", "/certificados"))
RAIZ = Path(os.getenv("CERT_RAIZ", "/raiz/AmazonRootCA1.pem"))
# El firmware vive en la clase 8 (labs/08-plataforma/firmware), porque es
# lo que la plataforma gestiona: registras la placa y subes sus .bin desde
# allí. El compose monta esa carpeta aquí como /firmware.
DESTINO = Path(os.getenv("CARPETA_FIRMWARE", "/firmware")) / "flota_esp32" / "secretos.h"

ENDPOINT = os.getenv("AWS_IOT_ENDPOINT", "").strip()
PREFIJO = os.getenv("PREFIJO", "flota")


def leer(ruta: Path, para_que: str) -> str:
    if not ruta.exists():
        sys.exit(f"Falta {ruta} ({para_que}).")
    return ruta.read_text().strip()


def wifi_actual() -> tuple[str, str]:
    """Si ya había un secretos.h, no le borramos el WiFi a nadie."""
    if not DESTINO.exists():
        return "TU_RED_WIFI", "TU_CLAVE_WIFI"
    texto = DESTINO.read_text()
    ssid = re.search(r'SECRETO_WIFI_SSID\s+"([^"]*)"', texto)
    clave = re.search(r'SECRETO_WIFI_PASSWORD\s+"([^"]*)"', texto)
    return (ssid.group(1) if ssid else "TU_RED_WIFI",
            clave.group(1) if clave else "TU_CLAVE_WIFI")


def main() -> None:
    if not ENDPOINT:
        sys.exit("Falta AWS_IOT_ENDPOINT en el .env.")
    raiz = leer(RAIZ, "el certificado raíz de Amazon")
    cert = leer(CARPETA / "generico.cert.pem", "créalo con: fabrica.py generico")
    llave = leer(CARPETA / "generico.private.key", "créalo con: fabrica.py generico")
    ssid, clave = wifi_actual()

    if not DESTINO.parent.parent.exists():
        sys.exit(f"No encuentro la carpeta del firmware ({DESTINO.parent.parent}). "
                 "¿Está montada en el compose? Debe ser ../08-plataforma/firmware.")
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(f'''// GENERADO por generar_secretos.py. No se sube al repositorio.
//
// El mismo archivo vale para TODAS las placas de la flota: aquí no hay
// ningún certificado propio ni ninguna MAC.
#ifndef SECRETOS_H
#define SECRETOS_H

// Tu WiFi. Escríbelo tú: el script lo conserva si vuelves a generarlo.
#define SECRETO_WIFI_SSID      "{ssid}"
#define SECRETO_WIFI_PASSWORD  "{clave}"

#define SECRETO_AWS_ENDPOINT   "{ENDPOINT}"
#define SECRETO_PREFIJO        "{PREFIJO}"

// Para IoT Core Y para S3: los dos encadenan a esta misma raíz.
static const char AWS_ROOT_CA[] = R"EOF(
{raiz}
)EOF";

// El certificado de fábrica. Su política solo deja pedir identidad.
static const char CERT_GENERICO[] = R"EOF(
{cert}
)EOF";

static const char LLAVE_GENERICA[] = R"EOF(
{llave}
)EOF";

#endif
''')
    print("Generado labs/08-plataforma/firmware/flota_esp32/secretos.h")
    if ssid == "TU_RED_WIFI":
        print("Ahora abre ese archivo y escribe tu red WiFi y su clave.")


if __name__ == "__main__":
    main()
