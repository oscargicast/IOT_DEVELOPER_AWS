"""La API de la clase 7: copiada tal cual de infra/clase7.yaml (recurso Api).

Lee lo que guardó la clase 6: DynamoDB para las preguntas rápidas, S3 para
el histórico de un día. La llama el panel del laboratorio 07.
"""
import json, os
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key

tabla = boto3.resource("dynamodb").Table(os.environ["TABLA"])
s3 = boto3.client("s3")
BUCKET = os.environ["BUCKET"]

# Aqui NO va Access-Control-Allow-Origin, y cuesta un rato
# entender por que. La pone sola la Function URL, por el
# bloque Cors de mas abajo. Si ademas la devuelve el codigo,
# la respuesta sale con la cabecera DOS veces y el navegador
# rechaza la respuesta entera:
#     CORS (MultipleAllowOriginValues)
# Lo peor es que con curl no se nota: solo falla el navegador.
CABECERAS = {"Content-Type": "application/json"}

def limpiar(x):
    # DynamoDB devuelve Decimal para no perder precision; JSON
    # no sabe serializarlo.
    if isinstance(x, list):  return [limpiar(i) for i in x]
    if isinstance(x, dict):  return {k: limpiar(v) for k, v in x.items()}
    if isinstance(x, Decimal): return float(x)
    return x

def filas(disp, desde, hasta, tope):
    cond = Key("dispositivo").eq(disp)
    if desde and hasta:
        cond = cond & Key("momento").between(desde, hasta)
    r = tabla.query(KeyConditionExpression=cond,
                    ScanIndexForward=bool(desde),
                    Limit=tope)
    return limpiar(r["Items"])

def resumen(f, umbral):
    niveles = [x["nivel"] for x in f if "nivel" in x]
    if not niveles:
        return {"cuantas": 0}
    pasadas = len([n for n in niveles if n > umbral])
    return {"cuantas": len(f),
            "maximo": max(niveles),
            "minimo": min(niveles),
            "media": round(sum(niveles) / len(niveles), 2),
            "sobre_umbral": pasadas,
            "umbral": umbral}

def lambda_handler(event, context):
    p = event.get("queryStringParameters") or {}
    accion = p.get("accion", "ultimas")
    disp = p.get("dispositivo", "")
    try:
        if accion == "dia":
            # El histórico: S3 solo sabe listar y entregar.
            pref = f"{disp}/{p.get('fecha','')}/"
            r = s3.list_objects_v2(Bucket=BUCKET, Prefix=pref, MaxKeys=200)
            claves = [o["Key"] for o in r.get("Contents", [])]
            datos = []
            for k in claves[:50]:
                cuerpo = s3.get_object(Bucket=BUCKET, Key=k)["Body"].read()
                datos.append(json.loads(cuerpo))
            cuerpo = {"archivos": len(claves), "leidos": len(datos),
                      "datos": datos}
        else:
            f = filas(disp, p.get("desde"), p.get("hasta"),
                      int(p.get("n", 50)))
            cuerpo = {"filas": f}
            if accion == "resumen":
                cuerpo = {"resumen": resumen(f, float(p.get("umbral", 90))),
                          "filas": f}
        return {"statusCode": 200, "headers": CABECERAS,
                "body": json.dumps(cuerpo)}
    except Exception as e:
        return {"statusCode": 500, "headers": CABECERAS,
                "body": json.dumps({"error": f"{type(e).__name__}: {e}"})}
