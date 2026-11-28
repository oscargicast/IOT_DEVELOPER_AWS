# Terraform del laboratorio

Lo mismo que describen `../laboratorio.yaml`, `../clase6.yaml` y `../clase7.yaml`
(las plantillas del profesor), pero **sobre los recursos que ya existen** en la cuenta y solo
para los dispositivos `test*`. Lo que ya estaba se **importa**: Terraform lo
anota y no lo recrea. Solo se crea lo que faltaba.

| Plantilla | Aquí |
|---|---|
| `Objeto`, `PoliticaDispositivo` | `test_1`, `test_1-Policy` (importados) |
| `ReglaAlarmas`, `Funcion`, `TemaAlarmas`… | `test_1_alarmas`, `test-1-alarma`, `test-1-alarmas` (nuevos, 2026-11-28) |
| — (clase 5, a mano) | `alarmas_a_otro_topic`, `alarma_tanque_v2`, `alarmas-tanque`: siguen en la cuenta, fuera de Terraform, con la regla **desactivada** |
| `Tabla`, `Bucket`, `ReglaGuardar` | `test-1-telemetria`, `test-1-telemetria-<cuenta>`, `test_1_guardar` (nuevos) |
| — (la tarea) | `test-1-avisos`: el «ya avisé» de la Lambda (nuevo) |
| `Api`, `UrlApi`, `ReglaMetrica` (clase 7) | `test-1-api` con su URL, `test_1_metricas` (nuevos) |

## La clase 7: una API pública, pero acotada

El panel del laboratorio 07 es una página en tu navegador y no sabe firmar
peticiones, así que la API no lleva autenticación: **quien tenga la URL puede
leer la telemetría de `test_1`**. Frente a la plantilla, cuatro cierres:

| Plantilla | Aquí | Por qué |
|---|---|---|
| CORS `*` | Solo `localhost:8082` | El panel corre ahí; ninguna otra web la usa desde un navegador |
| `InvokeFunction` para `"*"` | Solo si entra por la URL (`invoked_via_function_url`) | Sin eso, cualquier cuenta podría invocarla directo |
| Sin tope | 2 ejecuciones a la vez | Una URL pública se puede martillar; la cuenta tiene 40 en total |
| Métrica de todos, `PutMetricData` libre | Solo `test*`, solo en `FabLab/Tanques` | Lo mínimo para lo que hace |

CORS no frena un `curl`: solo al navegador. Lo que de verdad protege la URL es
que es larga y aleatoria. Cuando termines el curso, bórrala (ver abajo).

**Costo:** con el simulador encendido 24/7 (un mensaje cada 2 s), los PUT de
S3 y la métrica de CloudWatch salen hasta unos US$10 al mes. Encendido solo
en clase, centavos. Apaga el simulador al terminar (paso 12 de la clase 5).

## La tarea: un solo correo

En la clase 5 el «ya avisé» vivía en una variable global y llegaban dos
correos: cada contenedor de Lambda tiene la suya. Aquí vive en la tabla
`test-1-avisos`, y una **escritura condicional** decide quién avisa:

```
put_item(..., ConditionExpression="attribute_not_exists(dispositivo) OR avisado_en < :limite")
```

DynamoDB la evalúa de forma atómica: aunque diez contenedores lo intenten a la
vez, solo uno gana y manda el correo. Pasados 30 minutos (`espera_minutos`), el
siguiente aviso vuelve a ganar.

```bash
python3 -m pytest -q lambda     # 7 pruebas (alarma y API), sin tocar AWS
```

## Cómo se usa

```bash
cp terraform.tfvars.example terraform.tfvars   # tu cuenta y el correo YA suscrito
export AWS_PROFILE=oscar
terraform init
terraform plan -out plan.out
terraform show -json plan.out > plan.json
pruebas/plan_seguro.sh plan.json pruebas/esperado.txt   # tiene que decir PLAN OK
terraform apply plan.out
```

`plan_seguro.sh` compara el plan con la lista exacta de `pruebas/esperado.txt`
y **rechaza cualquier borrado o reemplazo**. Si cambias algo a propósito,
actualiza esa lista primero: es la prueba que falla antes del cambio.

## Por qué hay dos cadenas de alarmas

La plataforma de la clase 8 busca los nombres que pone la plantilla
(`test-1-alarma`, `test-1-alarmas`, `test_1_alarmas`). Los de la clase 5 se
crearon a mano con otros nombres, y en AWS ni una Lambda, ni un tema, ni una
regla se pueden renombrar: hay que crear el nuevo y retirar el viejo.

Terraform creó la cadena nueva, desactivó la regla vieja y luego la soltó
(`removed` con `destroy = false`, en `clase5_a_mano.tf`): sigue en la cuenta,
pero ya no la gestiona. Con las dos reglas encendidas llegarían dos correos por
alarma, uno por cada tema. Para volver atrás:

```bash
aws iot enable-topic-rule --rule-name alarmas_a_otro_topic --profile oscar
```

y `enabled = false` en `aws_iot_topic_rule.regla_alarmas`.

## Lo que queda fuera, a propósito

- **`esp32_1`, su política y los certificados.** Si Terraform quisiera
  recrearlos, el dispositivo se quedaría sin conexión, y la llave privada no
  se recupera.
- **El estado del shadow.** Son datos, no infraestructura.

Todo lo importado lleva `prevent_destroy`: un `terraform destroy` no puede
borrar lo que hiciste a mano.

## Quitar solo la API de la clase 7

```bash
terraform destroy -target=aws_lambda_permission.api_invocar -target=aws_lambda_permission.api_url \
  -target=aws_lambda_function_url.api -target=aws_lambda_function.api
```

## Quitar la clase 6 (y con ella la 7, que lee sus datos)

Vacía el bucket (`aws s3 rm s3://test-1-telemetria-<cuenta> --recursive`) y:

```bash
terraform destroy -target=aws_iot_topic_rule.guardar \
  -target=aws_s3_bucket_public_access_block.telemetria -target=aws_s3_bucket.telemetria \
  -target=aws_iam_role_policy.puede_guardar -target=aws_iam_role.regla_guardar \
  -target=aws_dynamodb_table.telemetria
```
