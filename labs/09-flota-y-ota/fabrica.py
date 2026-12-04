"""La fábrica: lo que haces TÚ, con tus claves de AWS.

    python fabrica.py generico                  crea el certificado genérico
    python fabrica.py alta <mac> [nota]         autoriza una placa
    python fabrica.py lista                     cómo está cada placa
    python fabrica.py subir <archivo> <ver>     sube una versión de firmware
                                                (firmware_simulado.py para la
                                                placa simulada, el .bin para un ESP32)
    python fabrica.py subir-prueba <ver>        sube bytes al azar: ninguna placa
                                                lo instala, y así se ve que comprueban
    python fabrica.py limpiar                   borra certificados de intentos fallidos
    python fabrica.py ota <mac> <ver>           pide la OTA de una placa
    python fabrica.py trabajos <mac>            cómo van sus OTA
    python fabrica.py rehabilitar <mac>         permite aprovisionarla otra vez

Se ejecuta dentro de Docker:

    docker compose run --rm fabrica python fabrica.py lista

Nada de esto lo hace la placa. La placa no tiene claves de AWS: si las
tuviera, cualquiera que la abriera tendría tu cuenta.
"""

from __future__ import annotations

import hashlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Un AWS_PROFILE vacío no es "sin perfil": boto3 lo toma como un perfil
# que se llama "" y falla. Si viene vacío, se quita.
if os.environ.get("AWS_PROFILE", "x") == "":
    del os.environ["AWS_PROFILE"]

import boto3
from botocore.exceptions import ClientError

PREFIJO = os.getenv("PREFIJO", "flota")
REGION = os.getenv("AWS_REGION", "us-east-2")
CARPETA = Path(os.getenv("CARPETA_CERTIFICADOS", "/certificados"))

TABLA = f"{PREFIJO}-dispositivos"
POLITICA_GENERICA = f"{PREFIJO}-politica-generica"

sesion = boto3.Session(region_name=REGION)


def normalizar(mac: str) -> str:
    """La misma regla que la Lambda: minúsculas, sin separadores."""
    limpia = "".join(c for c in mac.lower() if c in "0123456789abcdef")
    if len(limpia) != 12:
        sys.exit(f"«{mac}» no parece una MAC: tienen 12 cifras hexadecimales.")
    return limpia


def cuenta() -> str:
    return sesion.client("sts").get_caller_identity()["Account"]


def tabla():
    return sesion.resource("dynamodb").Table(TABLA)


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------
#  El certificado genérico
# ---------------------------------------------------------------------

def generico() -> None:
    """Crea el certificado que llevarán TODAS las placas de fábrica.

    Es como el de la clase 3, con una diferencia que lo cambia todo: su
    política (flota-politica-generica) no deja hacer nada salvo pedir
    identidad. Si alguien lo saca de una placa, lo único que puede hacer
    con él es llamar a la puerta, y la puerta mira la MAC.
    """
    cert = CARPETA / "generico.cert.pem"
    if cert.exists():
        sys.exit(
            f"Ya hay un certificado genérico en {cert}.\n"
            "No se crea otro: todas las placas tienen que llevar el MISMO.\n"
            "Si de verdad quieres cambiarlo (porque se filtró, por ejemplo), "
            "desactiva el viejo en la consola y borra estos archivos antes."
        )

    iot = sesion.client("iot")
    r = iot.create_keys_and_certificate(setAsActive=True)
    iot.attach_policy(policyName=POLITICA_GENERICA, target=r["certificateArn"])

    CARPETA.mkdir(parents=True, exist_ok=True)
    cert.write_text(r["certificatePem"])
    (CARPETA / "generico.private.key").write_text(r["keyPair"]["PrivateKey"])
    (CARPETA / "generico.id").write_text(r["certificateId"])

    print(f"Certificado genérico creado: {r['certificateId'][:12]}…")
    print(f"Política adjunta: {POLITICA_GENERICA}")
    print(f"Guardado en {CARPETA}/generico.*")
    print()
    print("Este es el que va grabado en todas las placas. La llave privada")
    print("solo existe en ese archivo: AWS no la guarda.")


# ---------------------------------------------------------------------
#  Las placas
# ---------------------------------------------------------------------

def alta(mac: str, nota: str = "") -> None:
    """Autoriza una MAC. Una placa que no esté aquí no entra."""
    m = normalizar(mac)
    try:
        tabla().put_item(
            # Sin firmware_actual: eso no lo sabe la tabla, lo sabe la
            # placa. Lo reporta en su shadow y `lista` lo lee de ahí.
            Item={"mac": m, "estado": "autorizado", "dado_de_alta": ahora(),
                  "nota": nota},
            # No pisar una placa que ya existe: si ya está aprovisionada,
            # darla de alta otra vez le reabriría la puerta sin querer.
            ConditionExpression="attribute_not_exists(mac)",
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            sys.exit(f"{m} ya está en la tabla. Mírala con: fabrica.py lista")
        raise
    print(f"{m} autorizada. Ya puede aprovisionarse, una sola vez.")


def firmware_reportado(objeto: str) -> str:
    """La versión que la placa DICE que lleva, leída de su shadow.

    Es la separación de la clase 4 otra vez: la tabla guarda lo que
    quieres (firmware_deseado) y el shadow lo que la placa tiene de
    verdad (reported.firmware). Si no coinciden, la OTA no ha terminado.
    """
    import json
    endpoint = os.getenv("AWS_IOT_ENDPOINT", "")
    if not endpoint:
        return "?"
    datos = sesion.client("iot-data", endpoint_url=f"https://{endpoint}")
    try:
        r = datos.get_thing_shadow(thingName=objeto)
    except ClientError:
        return "—"
    return json.loads(r["payload"].read()).get("state", {}).get("reported", {}).get("firmware", "—")


def lista() -> None:
    filas = sorted(tabla().scan()["Items"], key=lambda x: x["mac"])
    if not filas:
        print("No hay ninguna placa dada de alta. Usa: fabrica.py alta <mac>")
        return
    print(f"{'MAC':<14}{'estado':<15}{'lleva':<10}{'deseado':<10}objeto")
    for f in filas:
        aprov = f["estado"] == "aprovisionado"
        objeto = f"esp32-{f['mac']}" if aprov else "—"
        lleva = firmware_reportado(objeto) if aprov else "—"
        print(f"{f['mac']:<14}{f['estado']:<15}{lleva:<10}"
              f"{f.get('firmware_deseado', '—'):<10}{objeto}")


def rehabilitar(mac: str) -> None:
    """Deja volver a aprovisionarse a una placa.

    Hace falta si se le borró la memoria, o si el aprovisionamiento se
    cortó a medias: el portero marca la MAC como usada ANTES de que IoT
    Core termine de crear el objeto, así que un fallo después de ese
    punto la deja marcada sin que la placa tenga su certificado.
    """
    m = normalizar(mac)
    tabla().update_item(
        Key={"mac": m},
        UpdateExpression="SET estado = :a",
        ConditionExpression="attribute_exists(mac)",
        ExpressionAttributeValues={":a": "autorizado"},
    )
    print(f"{m} vuelve a estar autorizada para aprovisionarse una vez.")


# ---------------------------------------------------------------------
#  El firmware y la OTA
# ---------------------------------------------------------------------

def subir(archivo: str, version: str) -> None:
    datos = Path(archivo).read_bytes()
    huella = hashlib.sha256(datos).hexdigest()
    bucket = f"{PREFIJO}-firmware-{cuenta()}"
    clave = f"firmware/{version}.bin"
    # La huella va como metadato del objeto. La Lambda de OTA la copia al
    # documento del Job, y la placa la comprueba tras descargar: si un
    # solo byte llegó cambiado, no flashea.
    sesion.client("s3").put_object(
        Bucket=bucket, Key=clave, Body=datos, Metadata={"sha256": huella})
    print(f"Subido s3://{bucket}/{clave}")
    print(f"  {len(datos)} bytes · sha256 {huella[:16]}…")


def subir_prueba(version: str) -> None:
    """Sube un firmware de mentira: unos cientos de KB al azar.

    Ninguna placa lo instala. Tanto la simulada como un ESP32 lo
    descargan, comprueban la huella (bien) y luego que sea un firmware
    suyo (mal): dejan el trabajo en FAILED y siguen con el que tenían.
    Sirve para ver esa comprobación. Para una OTA que salga bien en la
    simulada, sube firmware_simulado.py con `subir`.
    """
    import tempfile
    datos = f"FIRMWARE DE PRUEBA {version} ".encode() + os.urandom(200_000)
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(datos)
    subir(f.name, version)
    os.unlink(f.name)


def ota(mac: str, version: str) -> None:
    """Pide la actualización. Solo escribe UN campo en la tabla.

    No llama a IoT Jobs ni a nada: el cambio en la tabla despierta a la
    Lambda de OTA por su cuenta. Es el mismo patrón que el shadow: tú
    dices lo que quieres, y el sistema se encarga de que pase.
    """
    m = normalizar(mac)

    # Mirar que el .bin existe ANTES de escribir en la tabla. Si no, la
    # Lambda se despierta, no lo encuentra y se rinde; y cuando lo subas
    # y vuelvas a pedir la misma versión, ya no se despierta, porque el
    # campo no ha cambiado.
    bucket = f"{PREFIJO}-firmware-{cuenta()}"
    try:
        sesion.client("s3").head_object(Bucket=bucket, Key=f"firmware/{version}.bin")
    except ClientError:
        sys.exit(f"No existe firmware/{version}.bin en {bucket}. Súbelo antes:\n"
                 f"  fabrica.py subir <archivo.bin> {version}")

    # Pedir otra vez la misma versión (porque la anterior falló, o porque
    # se pidió antes de subir el .bin) no cambia el campo, y sin cambio
    # no hay Stream. Así que primero se quita y luego se pone: dos
    # cambios, y la Lambda ignora el primero porque no trae versión.
    fila = tabla().get_item(Key={"mac": m}).get("Item", {})
    if fila.get("firmware_deseado") == version:
        tabla().update_item(Key={"mac": m}, UpdateExpression="REMOVE firmware_deseado")
        print(f"(ya se había pedido {version}: se vuelve a pedir)")

    try:
        tabla().update_item(
            Key={"mac": m},
            UpdateExpression="SET firmware_deseado = :v, ota_pedida_en = :t",
            ConditionExpression="estado = :aprov",
            ExpressionAttributeValues={":v": version, ":t": ahora(), ":aprov": "aprovisionado"},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            sys.exit(f"{m} no existe o no está aprovisionada todavía.")
        raise
    print(f"{m}: firmware_deseado = {version}.")
    print("La Lambda de OTA lo verá en unos segundos y creará el trabajo.")


def trabajos(mac: str) -> None:
    m = normalizar(mac)
    iot = sesion.client("iot")
    r = iot.list_job_executions_for_thing(thingName=f"esp32-{m}", maxResults=10)
    ejecuciones = r.get("executionSummaries", [])
    if not ejecuciones:
        print("Esta placa no tiene ningún trabajo todavía.")
        return
    for e in ejecuciones:
        s = e["jobExecutionSummary"]
        print(f"{e['jobId']:<48}{s['status']}")


def limpiar() -> None:
    """Borra los certificados que dejaron los intentos rechazados.

    El primer paso del aprovisionamiento (firmar la llave) ocurre ANTES
    de que el portero mire la MAC. Así que una placa rechazada se lleva
    un "no" pero deja un certificado firmado en PENDING_ACTIVATION. No
    sirve para conectarse, pero se acumula.

    Solo toca los que llevan más de 10 minutos así: el aprovisionamiento
    da 5 para terminar, y no queremos cortar uno que esté en curso.
    """
    iot = sesion.client("iot")
    limite = datetime.now(timezone.utc).timestamp() - 600
    borrados = 0
    for pagina in iot.get_paginator("list_certificates").paginate():
        for c in pagina["certificates"]:
            if c["status"] != "PENDING_ACTIVATION":
                continue
            if c["creationDate"].timestamp() > limite:
                continue
            # Por si acaso: uno con algo adjunto no es basura.
            if iot.list_principal_things(principal=c["certificateArn"])["things"]:
                continue
            iot.delete_certificate(certificateId=c["certificateId"])
            borrados += 1
            print(f"  borrado {c['certificateId'][:12]}…  ({c['creationDate']:%Y-%m-%d %H:%M})")
    print(f"{borrados} certificado(s) de intentos fallidos borrados.")


# ---------------------------------------------------------------------

ORDENES = {
    "generico": (generico, 0),
    "alta": (alta, 1),
    "lista": (lista, 0),
    "rehabilitar": (rehabilitar, 1),
    "subir": (subir, 2),
    "subir-prueba": (subir_prueba, 1),
    "limpiar": (limpiar, 0),
    "ota": (ota, 2),
    "trabajos": (trabajos, 1),
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ORDENES:
        print(__doc__)
        sys.exit(1)
    funcion, minimo = ORDENES[sys.argv[1]]
    argumentos = sys.argv[2:]
    if len(argumentos) < minimo:
        print(__doc__)
        sys.exit(1)
    funcion(*argumentos)
