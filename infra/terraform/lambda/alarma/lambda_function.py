"""Avisa por correo cuando el tanque pasa el umbral, y solo una vez.

En la clase 5 el «ya avisé» vivía en una variable global, y llegaban dos
correos: cada contenedor de Lambda tiene la suya. Aquí vive en DynamoDB, y una
escritura condicional decide quién avisa. Es atómica: aunque varios
contenedores lo intenten a la vez, solo uno gana. Pasada la espera
(ESPERA_MINUTOS), el siguiente aviso vuelve a ganar.
"""
import json
import os
import time

import boto3

sns = boto3.client("sns")
dynamo = boto3.client("dynamodb")

TEMA = os.environ["TEMA_SNS"]
TABLA = os.environ["TABLA_AVISOS"]
LIMITE = float(os.environ.get("NIVEL_DE_ALARMA", 90))
ESPERA = int(os.environ.get("ESPERA_MINUTOS", 30)) * 60


def lambda_handler(event, context):
    print(json.dumps(event))

    if float(event.get("nivel", 0)) < LIMITE:
        return "bajo el umbral"

    dispositivo = event.get("dispositivo", "desconocido")
    ahora = int(time.time())

    try:
        dynamo.put_item(
            TableName=TABLA,
            Item={"dispositivo": {"S": dispositivo}, "avisado_en": {"N": str(ahora)}},
            ConditionExpression="attribute_not_exists(dispositivo) OR avisado_en < :limite",
            ExpressionAttributeValues={":limite": {"N": str(ahora - ESPERA)}},
        )
    except dynamo.exceptions.ConditionalCheckFailedException:
        print("ya avisé, no repito")
        return "ya avisado"

    try:
        sns.publish(
            TopicArn=TEMA,
            Subject="Alarma en el tanque",
            Message=f"{dispositivo}: nivel {event.get('nivel')} - temp {event.get('temp')}",
        )
    except Exception:
        # Si el correo no salió, el registro no puede quedarse: bloquearía el
        # siguiente aviso durante toda la espera.
        dynamo.delete_item(TableName=TABLA, Key={"dispositivo": {"S": dispositivo}})
        raise

    print("correo enviado")
    return "correo enviado"
