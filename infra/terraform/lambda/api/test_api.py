"""Pruebas de la API de la clase 7, sin tocar AWS.

El código es el de la plantilla del profesor, copiado tal cual: estas pruebas
comprueban que la copia funciona con las variables que le pone Terraform, y
fijan la lección de la clase: el código NO pone Access-Control-Allow-Origin
(la pone la Function URL; dos veces, y el navegador rechaza la respuesta).

    python3 -m pytest -q infra/terraform/lambda
"""
import copy
import importlib.util
import json
import os
from pathlib import Path

import pytest
from botocore.stub import ANY, Stubber

os.environ.update(
    {
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "prueba",
        "AWS_SECRET_ACCESS_KEY": "prueba",
        "TABLA": "test-1-telemetria",
        "BUCKET": "test-1-telemetria-123456789012",
    }
)
os.environ.pop("AWS_PROFILE", None)

# Se carga por ruta y con nombre propio: la Lambda de alarma también se
# llama lambda_function, y pytest las confundiría.
_spec = importlib.util.spec_from_file_location("api_clase7", Path(__file__).parent / "lambda_function.py")
api = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(api)

FILAS = [
    {"dispositivo": {"S": "test_1"}, "momento": {"S": "2026-11-25T20:00:02.000Z"}, "nivel": {"N": "95.5"}},
    {"dispositivo": {"S": "test_1"}, "momento": {"S": "2026-11-25T20:00:00.000Z"}, "nivel": {"N": "80"}},
]
# Con boto3.resource el Stubber ve la condición antes de traducirla, como
# objeto Key(...).eq(...): por eso ANY y sin ExpressionAttribute*.
CONSULTA = {
    "TableName": "test-1-telemetria",
    "KeyConditionExpression": ANY,
    "ScanIndexForward": False,
    "Limit": 3,
}


@pytest.fixture
def dynamo():
    with Stubber(api.tabla.meta.client) as stub:
        yield stub
        stub.assert_no_pending_responses()


def filas():
    # boto3.resource convierte la respuesta EN SU SITIO: cada prueba necesita
    # su propia copia, o la siguiente recibe filas ya convertidas.
    return {"Items": copy.deepcopy(FILAS)}


def llamar(**parametros):
    respuesta = api.lambda_handler({"queryStringParameters": parametros}, None)
    return respuesta["statusCode"], respuesta["headers"], json.loads(respuesta["body"])


def test_ultimas_devuelve_las_filas_sin_cabecera_cors(dynamo):
    dynamo.add_response("query", filas(), CONSULTA)
    estado, cabeceras, cuerpo = llamar(dispositivo="test_1", n="3")
    assert estado == 200
    assert "Access-Control-Allow-Origin" not in cabeceras
    assert [f["nivel"] for f in cuerpo["filas"]] == [95.5, 80.0]


def test_resumen_cuenta_las_que_pasan_el_umbral(dynamo):
    dynamo.add_response("query", filas(), CONSULTA)
    _, _, cuerpo = llamar(accion="resumen", dispositivo="test_1", n="3", umbral="90")
    assert cuerpo["resumen"] == {
        "cuantas": 2, "maximo": 95.5, "minimo": 80.0, "media": 87.75, "sobre_umbral": 1, "umbral": 90.0
    }


def test_un_error_de_aws_vuelve_como_500_con_su_tipo(dynamo):
    dynamo.add_client_error("query", service_error_code="ProvisionedThroughputExceededException")
    estado, _, cuerpo = llamar(dispositivo="test_1", n="3")
    assert estado == 500
    assert cuerpo["error"].startswith("ProvisionedThroughputExceededException")
