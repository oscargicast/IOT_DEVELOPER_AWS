"""Pruebas de la Lambda de alarma, sin tocar AWS.

Stubber intercepta cada llamada de boto3 antes de que salga: si la función
llama a algo que la prueba no previó, la prueba falla. Así se comprueba
también lo que NO debe pasar (mandar un correo de más, por ejemplo).

    python3 -m pytest -q infra/terraform/lambda/alarma
"""
import os
import sys
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

os.environ.update(
    {
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "prueba",
        "AWS_SECRET_ACCESS_KEY": "prueba",
        "TEMA_SNS": "arn:aws:sns:us-east-1:123456789012:alarmas",
        "TABLA_AVISOS": "avisos",
        "NIVEL_DE_ALARMA": "90",
        "ESPERA_MINUTOS": "30",
    }
)
os.environ.pop("AWS_PROFILE", None)
sys.path.insert(0, str(Path(__file__).parent))

import lambda_function as fn  # noqa: E402

AHORA = 1_800_000_000
ALARMA = {"nivel": 100, "temp": 30.6, "dispositivo": "test_1"}

ESCRIBIR_AVISO = {
    "TableName": "avisos",
    "Item": {"dispositivo": {"S": "test_1"}, "avisado_en": {"N": str(AHORA)}},
    "ConditionExpression": "attribute_not_exists(dispositivo) OR avisado_en < :limite",
    "ExpressionAttributeValues": {":limite": {"N": str(AHORA - 30 * 60)}},
}
CORREO = {
    "TopicArn": "arn:aws:sns:us-east-1:123456789012:alarmas",
    "Subject": "Alarma en el tanque",
    "Message": "test_1: nivel 100 - temp 30.6",
}


@pytest.fixture
def stubs(monkeypatch):
    monkeypatch.setattr(fn.time, "time", lambda: AHORA)
    with Stubber(fn.dynamo) as dynamo, Stubber(fn.sns) as sns:
        yield dynamo, sns
        dynamo.assert_no_pending_responses()
        sns.assert_no_pending_responses()


def test_bajo_el_umbral_no_hace_nada(stubs):
    evento = {"nivel": 89.9, "temp": 20.0, "dispositivo": "test_1"}
    assert fn.lambda_handler(evento, None) == "bajo el umbral"


def test_primera_alarma_manda_correo(stubs):
    dynamo, sns = stubs
    dynamo.add_response("put_item", {}, ESCRIBIR_AVISO)
    sns.add_response("publish", {"MessageId": "1"}, CORREO)
    assert fn.lambda_handler(ALARMA, None) == "correo enviado"


def test_ya_avisado_no_manda_correo(stubs):
    dynamo, _ = stubs
    dynamo.add_client_error(
        "put_item",
        service_error_code="ConditionalCheckFailedException",
        expected_params=ESCRIBIR_AVISO,
    )
    assert fn.lambda_handler(ALARMA, None) == "ya avisado"


def test_si_sns_falla_borra_el_registro(stubs):
    dynamo, sns = stubs
    dynamo.add_response("put_item", {}, ESCRIBIR_AVISO)
    sns.add_client_error("publish", service_error_code="InternalError", http_status_code=500)
    dynamo.add_response(
        "delete_item", {}, {"TableName": "avisos", "Key": {"dispositivo": {"S": "test_1"}}}
    )
    with pytest.raises(ClientError):
        fn.lambda_handler(ALARMA, None)
