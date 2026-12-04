# =====================================================================
#  La flota  ·  lo que la plataforma lee y ESCRIBE de ella
# =====================================================================
#
#  Es lo único de la plataforma que escribe en tu cuenta, y escribe
#  poco: una fila en la tabla de la flota (dar de alta una MAC, pedir
#  una versión) y un archivo en firmware/ del bucket. Nada más.
#
#  Para escribir NO usa tus credenciales. Asume el rol
#  <prefijo>-rol-plataforma, que solo puede hacer esas dos cosas. Si
#  esta página tuviera un fallo, eso es lo peor que podría pasar. Leer
#  sí lo hace con tus credenciales, como el resto de la plataforma.
#
#  Todo lo demás (crear el objeto, firmar el certificado, crear el
#  trabajo de OTA) lo hacen las Lambda en AWS, no esta página.
# =====================================================================

import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

NOMBRE = os.environ.get("NOMBRE_OBJETO", "mi-dispositivo")
REGION = os.environ.get("AWS_REGION", "us-east-2")

# La flota de clase (infra/flota.yaml) se despliega con Prefijo=flota; la
# de producción (laboratorio.yaml) con <tu-equipo>-flota. Por defecto,
# la segunda: es la que sale de la plantilla de producción.
PREFIJO = os.environ.get("FLOTA_PREFIJO") or f"{NOMBRE}-flota"
TABLA = f"{PREFIJO}-dispositivos"
ROL = f"{PREFIJO}-rol-plataforma"
GRUPO = f"{PREFIJO}-esp32"
PLANTILLA = f"{PREFIJO}-aprovisionamiento"
LAMBDA_PORTERO = f"{PREFIJO}-validar-mac"
LAMBDA_OTA = f"{PREFIJO}-lanzar-ota"
TELEMETRIA = f"{NOMBRE}-telemetria"

MAX_FIRMWARE = 8 * 1024 * 1024
# La versión acaba dentro del nombre del archivo en S3 y del Job, y los
# Job solo admiten letras, cifras, guiones y guiones bajos.
VERSION_VALIDA = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.-]{0,30}$")

_escritura = {"sesion": None, "caduca": 0}
_endpoint = {"valor": None}


def bucket(cuenta):
    return f"{PREFIJO}-firmware-{cuenta}"


def normalizar(mac):
    return "".join(c for c in str(mac).lower() if c in "0123456789abcdef")


def limpio(x):
    if isinstance(x, list):
        return [limpio(i) for i in x]
    if isinstance(x, dict):
        return {k: limpio(v) for k, v in x.items()}
    if isinstance(x, Decimal):
        return int(x) if x == int(x) else float(x)
    if isinstance(x, datetime):
        return x.isoformat()
    return x


class Rechazo(Exception):
    """Un error que hay que enseñarle a la persona tal cual."""


# ---------------------------------------------------------------------
#  Escribir: siempre con el rol estrecho
# ---------------------------------------------------------------------

def sesion_escritura(s, cuenta):
    if _escritura["sesion"] and time.time() < _escritura["caduca"]:
        return _escritura["sesion"]
    try:
        c = s.client("sts").assume_role(
            RoleArn=f"arn:aws:iam::{cuenta}:role/{ROL}",
            RoleSessionName="plataforma-clase8",
            DurationSeconds=900,
        )["Credentials"]
    except ClientError as e:
        raise Rechazo(
            f"No puedo asumir el rol {ROL}. ¿Está desplegada la flota? "
            f"({e.response['Error']['Code']})")
    _escritura["sesion"] = boto3.Session(
        aws_access_key_id=c["AccessKeyId"],
        aws_secret_access_key=c["SecretAccessKey"],
        aws_session_token=c["SessionToken"],
        region_name=REGION,
    )
    # Se renueva un minuto antes de que caduque, no después.
    _escritura["caduca"] = c["Expiration"].timestamp() - 60
    return _escritura["sesion"]


def alta(s, cuenta, mac, nota=""):
    m = normalizar(mac)
    if len(m) != 12:
        raise Rechazo(f"«{mac}» no parece una MAC: son 12 cifras hexadecimales, "
                      "por ejemplo A4:CF:12:B3:C4:D5.")
    tabla = sesion_escritura(s, cuenta).resource("dynamodb").Table(TABLA)
    try:
        tabla.put_item(
            Item={"mac": m, "estado": "autorizado", "nota": str(nota)[:80],
                  "dado_de_alta": datetime.now(timezone.utc).isoformat(timespec="seconds")},
            # No pisar una placa que ya existe: darla de alta otra vez le
            # reabriría la puerta sin querer.
            ConditionExpression="attribute_not_exists(mac)",
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise Rechazo(f"{m} ya está registrada.")
        raise
    return {"mac": m}


def ota(s, cuenta, mac, version, datos):
    m = normalizar(mac)
    if not VERSION_VALIDA.match(version or ""):
        raise Rechazo("La versión solo puede llevar letras, cifras, puntos y "
                      "guiones, por ejemplo 1.2.0.")
    if not datos:
        raise Rechazo("No llegó ningún archivo.")
    if len(datos) > MAX_FIRMWARE:
        raise Rechazo("El archivo pasa de 8 MB: no es un firmware de ESP32.")
    # Toda imagen de aplicación de ESP32 empieza por este byte. Mirarlo
    # aquí evita mandar por el aire algo que la placa iba a rechazar de
    # todos modos, y avisa ya si te equivocaste de archivo.
    if datos[0] != 0xE9:
        raise Rechazo("Eso no es un firmware de ESP32: una imagen válida empieza "
                      f"por el byte 0xE9 y esta empieza por 0x{datos[0]:02X}. "
                      "Usa el .bin de .pio/build/<placa>/firmware.bin.")

    fila = s.resource("dynamodb").Table(TABLA).get_item(Key={"mac": m}).get("Item")
    if not fila or fila.get("estado") != "aprovisionado":
        raise Rechazo(f"{m} todavía no está aprovisionada: no hay a quién mandárselo.")

    huella = hashlib.sha256(datos).hexdigest()
    escribe = sesion_escritura(s, cuenta)
    # La huella viaja como metadato. La Lambda de OTA la copia al Job y la
    # placa la comprueba: si llegó un solo byte cambiado, no flashea.
    escribe.client("s3").put_object(
        Bucket=bucket(cuenta), Key=f"firmware/{version}.bin", Body=datos,
        Metadata={"sha256": huella})

    tabla = escribe.resource("dynamodb").Table(TABLA)
    # Pedir la misma versión otra vez no cambia el campo, y sin cambio el
    # Stream no despierta a la Lambda. Se quita y se vuelve a poner.
    if fila.get("firmware_deseado") == version:
        tabla.update_item(Key={"mac": m}, UpdateExpression="REMOVE firmware_deseado")
    tabla.update_item(
        Key={"mac": m},
        UpdateExpression="SET firmware_deseado = :v, ota_pedida_en = :t",
        ConditionExpression="estado = :aprov",
        ExpressionAttributeValues={
            ":v": version, ":aprov": "aprovisionado",
            ":t": datetime.now(timezone.utc).isoformat(timespec="seconds")},
    )
    return {"mac": m, "version": version, "bytes": len(datos), "sha256": huella}


# ---------------------------------------------------------------------
#  Leer: con tus credenciales, como el resto de la plataforma
# ---------------------------------------------------------------------

def endpoint(s):
    if not _endpoint["valor"]:
        _endpoint["valor"] = s.client("iot").describe_endpoint(
            endpointType="iot:Data-ATS")["endpointAddress"]
    return _endpoint["valor"]


def firmware_reportado(datos, objeto):
    """Lo que la placa DICE que lleva, de su shadow. Lo que se le pidió
    está en la tabla; si no coinciden, la OTA no ha terminado."""
    try:
        r = datos.get_thing_shadow(thingName=objeto)
    except ClientError:
        return None
    return json.loads(r["payload"].read()).get("state", {}).get("reported", {}).get("firmware")


def ultima_lectura(ddb, objeto):
    """La última fila que esta placa dejó en la tabla de telemetría. La
    regla de guardar de la clase 6 escucha fablab/planta1/+/telemetria,
    así que las placas de la flota entran ahí solas.

    Va con el cliente de bajo nivel y no con resource(): este se llama
    desde varios hilos a la vez, y los clientes de boto3 se pueden
    compartir entre hilos; los resource, no."""
    try:
        r = ddb.query(TableName=TELEMETRIA,
                      KeyConditionExpression="dispositivo = :d",
                      ExpressionAttributeValues={":d": {"S": objeto}},
                      ProjectionExpression="momento",
                      ScanIndexForward=False, Limit=1)
    except ClientError:
        return None
    return r["Items"][0]["momento"]["S"] if r["Items"] else None


def ultimo_trabajo(iot, objeto):
    r = iot.list_job_executions_for_thing(thingName=objeto, maxResults=20)
    ejecuciones = r.get("executionSummaries", [])
    if not ejecuciones:
        return None
    ult = max(ejecuciones, key=lambda e: e["jobExecutionSummary"]["queuedAt"])
    job = ult["jobId"]
    e = iot.describe_job_execution(jobId=job, thingName=objeto)["execution"]
    try:
        version = json.loads(iot.get_job_document(jobId=job)["document"]).get("version")
    except (ClientError, ValueError):
        version = None
    return limpio({
        "job": job,
        "version": version,
        "estado": e["status"],
        # El motivo que dio la placa: "sha256 no coincide", "HTTP 403"...
        "detalles": e.get("statusDetails", {}).get("detailsMap", {}),
        "en_cola": e.get("queuedAt"),
        "actualizado": e.get("lastUpdatedAt"),
    })


def desconocidas(logs, registradas):
    """Placas que intentaron entrar y NO están en la tabla.

    El portero no las apunta en la tabla (cualquiera podría llenarla
    inventando MAC), así que se leen de su registro. Es justo lo que
    hace falta cuando registras una MAC con un dígito mal: aquí sale la
    de verdad, con un botón para registrarla.
    """
    desde = int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp() * 1000)
    # Con el paginador, no una sola llamada: CloudWatch reparte la búsqueda
    # por flujos de registro y la primera página puede traer solo los
    # rechazos viejos, dejando el de la placa que acabas de enchufar en la
    # segunda.
    eventos = []
    try:
        for pagina in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{LAMBDA_PORTERO}", startTime=desde,
                filterPattern='"RECHAZO-DESCONOCIDA"',
                PaginationConfig={"MaxItems": 200}):
            eventos += pagina.get("events", [])
    except ClientError:
        return []
    vistas = {}
    for ev in eventos:
        partes = ev["message"].split()
        if len(partes) >= 2:
            mac = normalizar(partes[1])
            if mac not in registradas:
                vistas[mac] = max(vistas.get(mac, 0), ev["timestamp"])
    return [{"mac": m, "cuando": datetime.fromtimestamp(t / 1000, timezone.utc).isoformat()}
            for m, t in sorted(vistas.items(), key=lambda x: -x[1])][:10]


def leer(s):
    try:
        filas = s.resource("dynamodb").Table(TABLA).scan()["Items"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceNotFoundException":
            return {"desplegada": False, "tabla": TABLA, "prefijo": PREFIJO}
        raise

    # Los clientes se crean UNA vez y se comparten. Crear un cliente de
    # boto3 cuesta más que muchas de las llamadas que hace.
    iot = s.client("iot")
    datos = s.client("iot-data", endpoint_url=f"https://{endpoint(s)}")
    ddb = s.client("dynamodb")
    logs = s.client("logs")

    def detalle(f):
        p = limpio(dict(f))
        if f.get("estado") == "aprovisionado":
            objeto = f"esp32-{f['mac']}"
            p["objeto"] = objeto
            p["lleva"] = firmware_reportado(datos, objeto)
            p["ultima_lectura"] = ultima_lectura(ddb, objeto)
            try:
                p["ota"] = ultimo_trabajo(iot, objeto)
            except ClientError:
                p["ota"] = None
        return p

    def genericos():
        """Los certificados genéricos que hay en la cuenta: los que llevan
        adjunta la política genérica. La plataforma no los crea (su llave
        privada se entrega una sola vez, y quien la ve es la fábrica), pero
        sí puede decirte si existen."""
        try:
            blancos = iot.list_targets_for_policy(
                policyName=f"{PREFIJO}-politica-generica").get("targets", [])
        except ClientError:
            return None
        res = []
        for arn in blancos:
            cid = arn.rsplit("/", 1)[-1]
            try:
                estado = iot.describe_certificate(certificateId=cid)[
                    "certificateDescription"]["status"]
            except ClientError:
                estado = "?"
            res.append({"id": cid[:12], "estado": estado})
        return res

    # Cada placa necesita cinco preguntas a AWS, y una tras otra se iban
    # a más de cinco segundos con solo dos placas: más que lo que tarda
    # la pestaña en volver a preguntar. En paralelo, lo que tarda la más
    # lenta.
    from concurrent.futures import ThreadPoolExecutor
    ordenadas = sorted(filas, key=lambda x: x.get("dado_de_alta", ""))
    with ThreadPoolExecutor(max_workers=8) as hilos:
        intrusos = hilos.submit(desconocidas, logs, {f["mac"] for f in filas})
        gen = hilos.submit(genericos)
        placas = list(hilos.map(detalle, ordenadas))
        intrusos = intrusos.result()
        gen = gen.result()

    return {
        "desplegada": True, "tabla": TABLA, "prefijo": PREFIJO, "placas": placas,
        "desconocidas": intrusos, "genericos": gen,
        "ahora": datetime.now(timezone.utc).isoformat(),
    }
