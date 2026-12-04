# =====================================================================
#  La plataforma  ·  servidor
# =====================================================================
#
#  Cuatro cosas:
#
#    1. Sirve la página (archivos estáticos de /srv/web).
#    2. Lee TU cuenta de AWS con el perfil que le montes.
#    3. Empuja por SSE cada fila nueva que aparece en la tabla, para que
#       el diagrama se encienda cuando tu dispositivo publica.
#    4. Opera la flota (flota.py): da de alta placas y sube firmware.
#       Es lo ÚNICO que escribe, y no lo hace con tus credenciales sino
#       con un rol que solo puede tocar la tabla de la flota y la
#       carpeta firmware/ del bucket.
#
#  Las credenciales NO bajan nunca al navegador: la página le pregunta a
#  este servidor, y este servidor habla con AWS. Es el mismo reparto que
#  la Lambda de la clase 7, pero en tu laptop.
#
#  Si no hay cuenta, o la pila no está desplegada, arranca en MODO
#  DEMOSTRACIÓN con datos inventados: el día que falle el wifi del aula
#  la clase sigue.
# =====================================================================

import json
import os
import queue
import re
import threading
import time
from decimal import Decimal
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import arquitectura
import flota

NOMBRE = os.environ.get("NOMBRE_OBJETO", "mi-dispositivo")
# El objeto de IoT, que también es la clave «dispositivo» de la tabla y el
# tercer nivel del topic. Casi siempre es NOMBRE. Solo cambia si el objeto se
# creó a mano con guion bajo (test_1): un bucket no acepta «_», así que los
# recursos llevan guion (test-1) y el objeto no.
DISPOSITIVO = os.environ.get("DISPOSITIVO") or NOMBRE
REGION = os.environ.get("AWS_REGION", "us-east-2")
# Quién firma la plataforma, arriba del todo. Vacío = sin franja.
AUTOR = os.environ.get("AUTOR", "").strip()
WEB = "/srv/web"
PUERTO = 80

TABLA = f"{NOMBRE}-telemetria"

# Estado compartido entre el hilo que vigila y las conexiones SSE.
_suscriptores = []
_candado = threading.Lock()
# La última fila vista, para poder contársela a quien abra la página
# ahora. Sin esto, una pestaña recién abierta con el dispositivo parado
# se queda en "esperando" para siempre y parece que la herramienta está
# rota, cuando lo que está parado es el equipo.
_ultimo = {"evento": None}
_modo = {"demo": False, "motivo": "", "cuenta": "", "bucket": ""}
_estado = {"datos": None, "cuando": 0}
_cuenta = {"datos": None, "cuando": 0}
_flota = {"datos": None, "cuando": 0, "turno": 0}


# ---------------------------------------------------------------------
#  AWS, solo lectura
# ---------------------------------------------------------------------

def sesion():
    import boto3
    perfil = os.environ.get("AWS_PROFILE")
    if perfil:
        return boto3.Session(profile_name=perfil, region_name=REGION)
    return boto3.Session(region_name=REGION)


def arrancar_aws():
    """Decide si hay cuenta utilizable. No lanza: degrada a demostración."""
    try:
        s = sesion()
        cuenta = s.client("sts").get_caller_identity()["Account"]
        _modo["cuenta"] = cuenta
        _modo["bucket"] = f"{NOMBRE}-telemetria-{cuenta}"
        s.client("dynamodb").describe_table(TableName=TABLA)
        _modo["demo"] = False
        return s
    except Exception as e:
        _modo["demo"] = True
        _modo["motivo"] = f"{type(e).__name__}: {e}"
        return None


def limpiar(x):
    if isinstance(x, list):
        return [limpiar(i) for i in x]
    if isinstance(x, dict):
        return {k: limpiar(v) for k, v in x.items()}
    if isinstance(x, Decimal):
        return float(x)
    return x


def filas(s, n=50, desde=None, hasta=None, ascendente=False):
    from boto3.dynamodb.conditions import Key
    tabla = s.resource("dynamodb").Table(TABLA)
    cond = Key("dispositivo").eq(DISPOSITIVO)
    if desde and hasta:
        cond = cond & Key("momento").between(desde, hasta)
    r = tabla.query(KeyConditionExpression=cond,
                    ScanIndexForward=ascendente, Limit=n)
    return limpiar(r["Items"])


def filtro_alarma(s):
    """El WHERE que de verdad tiene la regla de alarmas, leído de la cuenta.

    Se lee de la regla y no se escribe aquí: si alguien cambia la SQL, el
    gráfico lo refleja sin tocar la plataforma. Solo se entienden las
    condiciones «campo > número» (o >=) sobre nivel y temp; con otra forma,
    como «alarma = true», no hay franjas que dibujar.
    """
    nombre = f"{NOMBRE.replace('-', '_')}_alarmas"
    try:
        sql = s.client("iot").get_topic_rule(ruleName=nombre)["rule"]["sql"]
    except Exception:
        return None
    m = re.search(r"\bWHERE\b(.*)", sql, re.IGNORECASE | re.DOTALL)
    donde = m.group(1).strip() if m else ""
    condiciones = []
    for campo in ("nivel", "temp"):
        c = re.search(rf"\b{campo}\s*(>=|>)\s*(-?\d+(?:\.\d+)?)", donde, re.IGNORECASE)
        if c:
            condiciones.append({"campo": campo, "op": c.group(1), "valor": float(c.group(2))})
    return {"regla": nombre, "donde": donde, "condiciones": condiciones}


# ---------------------------------------------------------------------
#  El vigía
# ---------------------------------------------------------------------
#  Pregunta por la fila más reciente cada dos segundos. Cuando aparece
#  una nueva, la reparte a todas las pestañas abiertas.
#
#  No espía el broker: mira lo que LLEGÓ a la tabla. Es una diferencia
#  importante y la página la dice. Cada fila es la prueba de que la
#  cadena entera funcionó — dispositivo, broker, regla y escritura.
# ---------------------------------------------------------------------

def ramas_de(fila):
    ramas = ["entrada", "guardar"]
    if fila.get("alarma") is True:
        ramas.append("alarma")
    ramas.append("metrica")
    return ramas


def repartir(evento):
    if evento.get("tipo") == "fila":
        _ultimo["evento"] = evento
    with _candado:
        muertos = []
        for q in _suscriptores:
            try:
                q.put_nowait(evento)
            except Exception:
                muertos.append(q)
        for q in muertos:
            _suscriptores.remove(q)


def vigia():
    s = arrancar_aws()
    ultimo = None

    if _modo["demo"]:
        import random
        while True:
            nivel = round(random.uniform(5, 100), 1)
            fila = {"dispositivo": DISPOSITIVO, "momento": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                    "nivel": nivel, "temp": round(random.uniform(18, 35), 1),
                    "alarma": nivel > 90}
            repartir({"tipo": "fila", "fila": fila, "ramas": ramas_de(fila), "demo": True})
            time.sleep(4)

    # La primera lectura no es tráfico nuevo: es el estado de partida.
    # Se guarda sin encender ramas, para no fingir un mensaje que no
    # acaba de pasar.
    try:
        f = filas(s, n=1)
        if f:
            ultimo = f[0].get("momento")
            _ultimo["evento"] = {"tipo": "fila", "fila": f[0], "ramas": [],
                                 "historico": True}
    except Exception:
        pass

    while True:
        try:
            f = filas(s, n=1)
            if f and f[0].get("momento") != ultimo:
                ultimo = f[0].get("momento")
                repartir({"tipo": "fila", "fila": f[0], "ramas": ramas_de(f[0]), "demo": False})
        except Exception as e:
            repartir({"tipo": "fallo", "error": f"{type(e).__name__}: {e}"})
        time.sleep(2)


# ---------------------------------------------------------------------
#  Qué hay de verdad en la cuenta
# ---------------------------------------------------------------------
#  La tercera pestaña de cada servicio, y la herramienta de soporte: al
#  alumno que dice "a mí no me funciona" se le abre esto y se ve en qué
#  eslabón se rompió.
# ---------------------------------------------------------------------

#  Un "✕ IndexError" no le enseña nada a nadie. Lo que el alumno
#  necesita saber es QUÉ nombre se esperaba y por qué no apareció —
#  casi siempre porque ese recurso lo creó a mano, en la consola, con
#  otro nombre. Eso es deriva, y verla es media clase de la 8.
NO_ESTA = ("ResourceNotFoundException", "UnauthorizedException",
           "NoSuchEntity", "IndexError", "StopIteration", "NotFoundException")
SIN_PERMISO = ("AccessDeniedException", "AccessDenied", "ClientError")


def mirar(fn, esperaba=None):
    try:
        return {"ok": True, "detalle": fn()}
    except Exception as e:
        nombre = type(e).__name__
        if nombre in NO_ESTA:
            d = f"no existe «{esperaba}»" if esperaba else "no existe"
            return {"ok": False, "detalle": d, "porque": "ausente"}
        if nombre in SIN_PERMISO:
            return {"ok": False, "detalle": "tu usuario no tiene permiso para consultarlo",
                    "porque": "permiso"}
        return {"ok": False, "detalle": f"{nombre}: {e}"[:160], "porque": "otro"}


def estado_real():
    if _modo["demo"]:
        return {"demo": True, "motivo": _modo["motivo"], "nodos": {}}

    s = sesion()
    iot = s.client("iot")
    r = {"demo": False, "cuenta": _modo["cuenta"], "nodos": {}}

    def regla(nombre):
        def _():
            d = iot.get_topic_rule(ruleName=nombre)["rule"]
            return ("activa" if not d.get("ruleDisabled") else "DESACTIVADA") + \
                   f" · {len(d.get('actions', []))} acción(es)"
        return _

    sub = NOMBRE.replace("-", "_")

    r["nodos"]["iotcore"] = mirar(
        lambda: iot.describe_thing(thingName=DISPOSITIVO)["thingName"], DISPOSITIVO)
    r["nodos"]["regla_guardar"] = mirar(regla(f"{sub}_guardar"), f"{sub}_guardar")
    r["nodos"]["regla_alarmas"] = mirar(regla(f"{sub}_alarmas"), f"{sub}_alarmas")
    r["nodos"]["regla_metrica"] = mirar(regla(f"{sub}_metricas"), f"{sub}_metricas")

    def tabla():
        d = s.client("dynamodb").describe_table(TableName=TABLA)["Table"]
        return f"{d['ItemCount']} fila(s) · {d['TableStatus']}"
    r["nodos"]["dynamodb"] = mirar(tabla, TABLA)

    def bucket():
        o = s.client("s3").list_objects_v2(Bucket=_modo["bucket"], MaxKeys=1000)
        return f"{o.get('KeyCount', 0)} archivo(s)"
    r["nodos"]["s3"] = mirar(bucket, _modo["bucket"])

    def fn(nombre):
        def _():
            d = s.client("lambda").get_function_configuration(FunctionName=nombre)
            return f"{d['Runtime']} · {d['State']}"
        return _
    r["nodos"]["lambda_alarma"] = mirar(fn(f"{NOMBRE}-alarma"), f"{NOMBRE}-alarma")
    r["nodos"]["api"] = mirar(fn(f"{NOMBRE}-api"), f"{NOMBRE}-api")

    def tema():
        sns = s.client("sns")
        arn = [t["TopicArn"] for t in sns.list_topics()["Topics"]
               if t["TopicArn"].endswith(f":{NOMBRE}-alarmas")][0]
        subs = sns.list_subscriptions_by_topic(TopicArn=arn)["Subscriptions"]
        conf = [x for x in subs if x["SubscriptionArn"] != "PendingConfirmation"]
        return f"{len(conf)} de {len(subs)} suscripción(es) confirmada(s)"
    r["nodos"]["sns"] = mirar(tema, f"{NOMBRE}-alarmas")

    def metricas():
        cw = s.client("cloudwatch")
        m = cw.list_metrics(Namespace="FabLab/Tanques")["Metrics"]
        return f"{len(m)} métrica(s) en FabLab/Tanques"
    r["nodos"]["cloudwatch"] = mirar(metricas)

    # --- La flota ----------------------------------------------------
    def plantilla():
        d = iot.describe_provisioning_template(templateName=flota.PLANTILLA)
        portero = "con portero" if d.get("preProvisioningHook") else "SIN portero"
        return ("activa" if d.get("enabled") else "DESACTIVADA") + f" · {portero}"
    r["nodos"]["fleet_prov"] = mirar(plantilla, flota.PLANTILLA)
    r["nodos"]["portero"] = mirar(fn(flota.LAMBDA_PORTERO), flota.LAMBDA_PORTERO)
    r["nodos"]["lambda_ota"] = mirar(fn(flota.LAMBDA_OTA), flota.LAMBDA_OTA)

    def tabla_flota():
        d = s.client("dynamodb").describe_table(TableName=flota.TABLA)["Table"]
        stream = "con Stream" if d.get("StreamSpecification", {}).get("StreamEnabled") else "SIN Stream"
        return f"{d['ItemCount']} placa(s) · {stream}"
    r["nodos"]["tabla_flota"] = mirar(tabla_flota, flota.TABLA)

    def firmware():
        o = s.client("s3").list_objects_v2(Bucket=flota.bucket(_modo["cuenta"]), Prefix="firmware/")
        return f"{o.get('KeyCount', 0)} versión(es) subida(s)"
    r["nodos"]["s3_firmware"] = mirar(firmware, flota.bucket(_modo["cuenta"]))

    def trabajos():
        js = iot.list_jobs(maxResults=100).get("jobs", [])
        ota = [j for j in js if j["jobId"].startswith("ota-")]
        return f"{len(ota)} trabajo(s) de OTA"
    r["nodos"]["jobs"] = mirar(trabajos)

    def grupo():
        cosas = iot.list_things_in_thing_group(thingGroupName=flota.GRUPO)["things"]
        return f"{len(cosas)} placa(s) en {flota.GRUPO}"
    r["nodos"]["placa_flota"] = mirar(grupo, flota.GRUPO)

    def generica():
        iot.get_policy(policyName=f"{flota.PREFIJO}-politica-generica")
        return "su política existe; el certificado lo crea la fábrica"
    r["nodos"]["placa_fabrica"] = mirar(generica, f"{flota.PREFIJO}-politica-generica")

    return r


# ---------------------------------------------------------------------
#  La cuenta y las direcciones que hay que guardar
# ---------------------------------------------------------------------
#  Hay un puñado de datos que AWS te da UNA vez, normalmente al final
#  de un comando o enterrados en una pantalla de la consola, y que
#  luego necesitas en la clase siguiente: el endpoint del broker, el
#  ARN del tema de SNS, la dirección de la API. El alumno los apunta en
#  un papel, pierde el papel, y la clase se va en volver a buscarlos.
#
#  Esto los junta en un sitio. Todo se vuelve a LEER de la cuenta cada
#  vez: no hay nada guardado, así que lo que sale es lo que hay, no lo
#  que había cuando alguien lo apuntó.
#
#  Cada ficha dice además CON QUÉ COMANDO se saca. Eso es a propósito:
#  esta herramienta no va a estar el día que trabajen de verdad, y lo
#  que tiene que quedarse es el comando, no la pantalla.
# ---------------------------------------------------------------------

def _consola(ruta, region=REGION, global_=False):
    sub = "" if global_ else f"{region}."
    return f"https://{sub}console.aws.amazon.com/{ruta}"


def direccion(titulo, para, comando, fn, consola=None, esperaba=None,
              parecidos=None):
    """Una ficha. Si el recurso no está, lo dice y no revienta: media
    clase 8 consiste justamente en ver qué falta.

    «esperaba» es el nombre que se buscó. Importa decirlo: «no existe»
    a secas hace pensar que no creaste el recurso, cuando lo normal es
    que lo crearas a mano con otro nombre. Eso es deriva, y solo se ve
    si enseñas el nombre que la plantilla esperaba encontrar.

    «parecidos» va un paso más allá y es lo que de verdad resuelve la
    duda. Una cruz roja tapa DOS situaciones que no se parecen en nada:

      · no hay nada de ese tipo en la cuenta → te falta crearlo;
      · hay uno, pero con otro nombre → lo creaste a mano y la
        plantilla no lo encuentra.

    La segunda es la normal, y la que hay que saber distinguir, porque
    el arreglo es el contrario: en una creas, en la otra renombras o
    corriges la plantilla. Así que cuando falta, se lista lo que SÍ hay
    del mismo tipo y se deja que el alumno lo vea él mismo.

    OJO: esto enseña la evidencia, NO saca la conclusión, y la página
    está redactada en consecuencia. Que haya una Lambda no quiere decir
    que sea tu API con otro nombre: en esta misma cuenta la única que
    hay es la de alarmas, que no tiene nada que ver. Una pista que
    afirma de más es peor que ninguna, porque manda al alumno a
    renombrar algo que no era."""
    f = {"titulo": titulo, "para": para, "comando": comando, "consola": consola}
    try:
        f["valor"] = fn()
        f["ok"] = True
    except Exception as e:
        f["ok"] = False
        f["valor"] = None
        nombre = type(e).__name__
        if nombre in NO_ESTA:
            f["motivo"] = (f"no encuentro «{esperaba}» en tu cuenta" if esperaba
                           else "todavía no existe en tu cuenta")
            if parecidos:
                try:
                    # Diez y no más: si hay sesenta tablas, la lista deja
                    # de ser una pista y pasa a ser ruido.
                    hay = [x for x in parecidos() if x != esperaba][:10]
                    if hay:
                        f["hay"] = hay
                except Exception:
                    pass
        elif nombre in SIN_PERMISO:
            f["motivo"] = "tu usuario no tiene permiso para consultarlo"
        else:
            f["motivo"] = f"{nombre}: {e}"[:140]
    return f


def cuenta():
    if _modo["demo"]:
        return {"demo": True, "motivo": _modo["motivo"], "region": REGION,
                "equipo": NOMBRE, "direcciones": []}

    s = sesion()
    yo = s.client("sts").get_caller_identity()
    iot = s.client("iot")
    sub = NOMBRE.replace("-", "_")

    def endpoint(tipo):
        return lambda: iot.describe_endpoint(endpointType=tipo)["endpointAddress"]

    def tema_sns():
        sns = s.client("sns")
        return [t["TopicArn"] for t in sns.list_topics()["Topics"]
                if t["TopicArn"].endswith(f":{NOMBRE}-alarmas")][0]

    def url_api():
        return s.client("lambda").get_function_url_config(
            FunctionName=f"{NOMBRE}-api")["FunctionUrl"]

    def arn_tabla():
        return s.client("dynamodb").describe_table(
            TableName=TABLA)["Table"]["TableArn"]

    def bucket():
        s.client("s3").head_bucket(Bucket=_modo["bucket"])
        return _modo["bucket"]

    # Lo que SÍ hay de cada tipo, para cuando el nombre esperado falta.
    def temas_que_hay():
        return [t["TopicArn"].rsplit(":", 1)[-1]
                for t in s.client("sns").list_topics()["Topics"]]

    def lambdas_que_hay():
        return [f["FunctionName"]
                for f in s.client("lambda").list_functions()["Functions"]]

    def tablas_que_hay():
        return s.client("dynamodb").list_tables()["TableNames"]

    def buckets_que_hay():
        return [b["Name"] for b in s.client("s3").list_buckets()["Buckets"]]

    # Los roles no se adivinan por el nombre: se leen de las propias
    # reglas, que es donde está escrito cuál asumen de verdad.
    def roles():
        vistos = []
        for regla in (f"{sub}_guardar", f"{sub}_alarmas", f"{sub}_metricas"):
            try:
                for a in iot.get_topic_rule(ruleName=regla)["rule"]["actions"]:
                    for cuerpo in a.values():
                        arn = cuerpo.get("roleArn")
                        if arn and arn not in vistos:
                            vistos.append(arn)
            except Exception:
                pass
        if not vistos:
            raise LookupError("ninguna regla tuya está creada")
        return "\n".join(vistos)

    return {
        "demo": False,
        "region": REGION,
        "cuenta": yo["Account"],
        "identidad": yo["Arn"],
        "usuario": yo["Arn"].rsplit("/", 1)[-1],
        "perfil": os.environ.get("AWS_PROFILE") or "(las credenciales por defecto)",
        "equipo": NOMBRE,
        "topic": f"fablab/planta1/{DISPOSITIVO}/telemetria",
        "direcciones": [
            direccion(
                "Endpoint de datos de IoT Core",
                "La dirección del broker MQTT. Es la que va en el .env de tu "
                "dispositivo, y la única sin la que no se conecta nada. Es la "
                "misma para toda la cuenta, no una por equipo.",
                "aws iot describe-endpoint --endpoint-type iot:Data-ATS",
                endpoint("iot:Data-ATS"),
                _consola("iot/home?region=%s#/settings" % REGION)),
            direccion(
                "Tema de SNS (ARN)",
                "El tema al que publica la Lambda de alarmas. El ARN es lo que "
                "se pega en una política o en otro servicio que quiera publicar "
                "aquí.",
                "aws sns list-topics",
                tema_sns,
                _consola("sns/v3/home?region=%s#/topics" % REGION),
                f"{NOMBRE}-alarmas", temas_que_hay),
            direccion(
                "Dirección HTTPS de la API",
                "La Function URL de la clase 7, la que se pega en el panel. "
                "Es pública: cualquiera que la tenga puede preguntar.",
                f"aws lambda get-function-url-config --function-name {NOMBRE}-api",
                url_api,
                _consola("lambda/home?region=%s#/functions/%s-api" % (REGION, NOMBRE)),
                f"{NOMBRE}-api", lambdas_que_hay),
            direccion(
                "Tabla de DynamoDB (ARN)",
                "Donde está el «cómo está ahora». El ARN es lo que pide un rol "
                "de IAM cuando le das permiso de escribir aquí.",
                f"aws dynamodb describe-table --table-name {TABLA}",
                arn_tabla,
                _consola("dynamodbv2/home?region=%s#table?name=%s" % (REGION, TABLA)),
                TABLA, tablas_que_hay),
            direccion(
                "Bucket de S3",
                "El histórico. Lleva el número de cuenta dentro del nombre "
                "porque los nombres de bucket son únicos en TODO AWS, no solo "
                "en la tuya.",
                "aws s3 ls",
                bucket,
                _consola("s3/buckets/%s?region=%s" % (_modo["bucket"], REGION)),
                _modo["bucket"], buckets_que_hay),
            direccion(
                "Roles de IAM que usan tus reglas",
                "Una regla no tiene permisos propios: asume un rol. Estos son "
                "los que están escritos en tus reglas ahora mismo.",
                f"aws iot get-topic-rule --rule-name {sub}_guardar",
                roles,
                _consola("iam/home#/roles", global_=True)),
            direccion(
                "Plantilla de aprovisionamiento de la flota",
                "El nombre que la placa pone en el topic al pedir identidad: "
                "$aws/provisioning-templates/<este>/provision/json. Si no "
                "coincide con el del firmware, la placa no encuentra la puerta.",
                f"aws iot describe-provisioning-template --template-name {flota.PLANTILLA}",
                lambda: iot.describe_provisioning_template(
                    templateName=flota.PLANTILLA)["templateName"],
                _consola("iot/home?region=%s#/provisioningtemplatehub" % REGION),
                flota.PLANTILLA),
            direccion(
                "Bucket de firmware",
                "Donde se guarda cada versión como firmware/<versión>.bin. Es "
                "privado: la placa descarga por una URL firmada que caduca en "
                "una hora.",
                f"aws s3 ls s3://{flota.bucket(yo['Account'])}/firmware/",
                lambda: (s.client("s3").head_bucket(Bucket=flota.bucket(yo["Account"]))
                         and flota.bucket(yo["Account"])),
                _consola("s3/buckets/%s?region=%s" % (flota.bucket(yo["Account"]), REGION)),
                flota.bucket(yo["Account"])),
            direccion(
                "Endpoint de credenciales de IoT",
                "Sirve para que un dispositivo cambie su certificado por "
                "credenciales de IAM temporales. En este curso NO hace falta: "
                "está aquí porque es el otro endpoint que da ese mismo comando "
                "y conviene saber que no son el mismo.",
                "aws iot describe-endpoint --endpoint-type iot:CredentialProvider",
                endpoint("iot:CredentialProvider"),
                None),
        ],
    }


# ---------------------------------------------------------------------
#  HTTP
# ---------------------------------------------------------------------

class Manejador(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, *a):
        pass

    # SimpleHTTPRequestHandler manda Last-Modified y nada más. Sin un
    # Cache-Control, el navegador aplica su heurística: se guarda el
    # archivo durante un rato sin volver a preguntar. Y como cada
    # archivo tiene su fecha, puede quedarse con el index.html nuevo y
    # el app.js viejo a la vez. Eso da una página en blanco y un error
    # que no dice nada útil («X is not a function»), y cuesta un buen
    # rato dar con ello porque el servidor sí está sirviendo lo
    # correcto: lo viejo está dentro del navegador.
    #
    # Aquí los archivos cambian entre una clase y la siguiente, así que
    # no se guarda ninguno.
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()

    def _json(self, datos, codigo=200):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        ruta = self.path.split("?")[0]
        param = {}
        if "?" in self.path:
            from urllib.parse import parse_qs
            param = {k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1]).items()}

        if ruta == "/api/arquitectura":
            d = arquitectura.para_la_pagina()
            d["equipo"] = NOMBRE
            d["autor"] = AUTOR
            d["demo"] = _modo["demo"]
            d["motivo"] = _modo["motivo"]
            return self._json(d)

        if ruta == "/api/yaml":
            return self._json({"bloques": arquitectura.yaml_de(param.get("nodo", ""))})

        if ruta == "/api/estado":
            ahora = time.time()
            if _estado["datos"] is None or ahora - _estado["cuando"] > 30:
                try:
                    _estado["datos"] = estado_real()
                except Exception as e:
                    _estado["datos"] = {"error": f"{type(e).__name__}: {e}", "nodos": {}}
                _estado["cuando"] = ahora
            return self._json(_estado["datos"])

        if ruta == "/api/cuenta":
            # Se cachea como el estado y por lo mismo: son ocho llamadas
            # a AWS y la pestaña se abre y se cierra muchas veces en una
            # clase. Treinta segundos es más que suficiente para algo
            # que cambia una vez al día.
            ahora = time.time()
            if _cuenta["datos"] is None or ahora - _cuenta["cuando"] > 30:
                try:
                    _cuenta["datos"] = cuenta()
                except Exception as e:
                    _cuenta["datos"] = {"error": f"{type(e).__name__}: {e}",
                                        "direcciones": []}
                _cuenta["cuando"] = ahora
            return self._json(_cuenta["datos"])

        if ruta == "/api/datos":
            return self._datos(param)

        if ruta == "/api/eventos":
            return self._eventos()

        if ruta == "/api/flota":
            if _modo["demo"]:
                return self._json({"demo": True, "placas": []})
            # Tres segundos: la pestaña pregunta cada cinco mientras algo
            # está en marcha, y son cinco llamadas a AWS por placa.
            ahora = time.time()
            if _flota["datos"] is None or ahora - _flota["cuando"] > 3:
                # Si mientras se leía alguien escribió (un alta, una OTA),
                # esta lectura ya es vieja: se devuelve, pero NO se guarda,
                # para que la siguiente vuelva a leer.
                turno = _flota["turno"]
                try:
                    datos = flota.leer(sesion())
                except Exception as e:
                    datos = {"error": f"{type(e).__name__}: {e}"[:200]}
                if turno == _flota["turno"]:
                    _flota["datos"], _flota["cuando"] = datos, ahora
                return self._json(datos)
            return self._json(_flota["datos"])

        return super().do_GET()

    # -----------------------------------------------------------------
    #  Lo único que escribe. Ver flota.py.
    # -----------------------------------------------------------------
    def do_POST(self):
        ruta = self.path.split("?")[0]
        from urllib.parse import parse_qs
        param = ({k: v[0] for k, v in parse_qs(self.path.split("?", 1)[1]).items()}
                 if "?" in self.path else {})

        if _modo["demo"]:
            return self._json({"error": "En modo demostración no hay cuenta donde escribir."}, 409)

        largo = int(self.headers.get("Content-Length") or 0)
        if largo > flota.MAX_FIRMWARE:
            return self._json({"error": "El archivo pasa de 8 MB."}, 413)
        cuerpo = self.rfile.read(largo) if largo else b""

        try:
            if ruta == "/api/flota/alta":
                d = json.loads(cuerpo or b"{}")
                r = flota.alta(sesion(), _modo["cuenta"], d.get("mac", ""), d.get("nota", ""))
            elif ruta == "/api/flota/ota":
                # El .bin viene tal cual en el cuerpo, sin formulario
                # multiparte: así no hace falta ninguna biblioteca para
                # leerlo, y la mac y la versión van en la dirección.
                r = flota.ota(sesion(), _modo["cuenta"], param.get("mac", ""),
                              param.get("version", ""), cuerpo)
            else:
                return self._json({"error": "no existe"}, 404)
        except flota.Rechazo as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"[:200]}, 500)

        # Que la próxima lectura ya lo vea, y que ninguna que estuviera
        # en marcha guarde lo de antes.
        _flota["datos"] = None
        _flota["turno"] += 1
        return self._json({"ok": True, **r})

    def _datos(self, p):
        if _modo["demo"]:
            return self._json({"demo": True, "filas": []})
        try:
            s = sesion()
            accion = p.get("accion", "ultimas")
            n = int(p.get("n", 50))
            if accion == "rango":
                f = filas(s, n=n, desde=p.get("desde"), hasta=p.get("hasta"),
                          ascendente=True)
            else:
                f = filas(s, n=n)
            cuerpo = {"filas": f, "filtro": filtro_alarma(s)}
            if accion == "resumen":
                umbral = float(p.get("umbral", 90))
                niveles = [x["nivel"] for x in f if "nivel" in x]
                cuerpo["resumen"] = ({
                    "cuantas": len(f), "maximo": max(niveles), "minimo": min(niveles),
                    "media": round(sum(niveles) / len(niveles), 2),
                    "sobre_umbral": len([x for x in niveles if x > umbral]),
                    "umbral": umbral,
                } if niveles else {"cuantas": 0})
            return self._json(cuerpo)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def _eventos(self):
        q = queue.Queue(maxsize=50)
        with _candado:
            _suscriptores.append(q)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        try:
            if _ultimo["evento"]:
                self.wfile.write(
                    f"data: {json.dumps(_ultimo['evento'])}\n\n".encode())
                self.wfile.flush()
            while True:
                try:
                    ev = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": latido\n\n")   # mantiene viva la conexión
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with _candado:
                if q in _suscriptores:
                    _suscriptores.remove(q)


if __name__ == "__main__":
    threading.Thread(target=vigia, daemon=True).start()
    print(f"Plataforma en marcha · equipo {NOMBRE} · región {REGION}", flush=True)
    ThreadingHTTPServer(("", PUERTO), Manejador).serve_forever()
