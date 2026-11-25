# Terraform del laboratorio

Lo mismo que describen `../laboratorio.yaml` y `../clase6.yaml` (las plantillas
del profesor), pero **sobre los recursos que ya existen** en la cuenta y solo
para los dispositivos `test*`. Lo que ya estaba se **importa**: Terraform lo
anota y no lo recrea. Solo se crea lo que faltaba.

| Plantilla | Aquí |
|---|---|
| `Objeto`, `PoliticaDispositivo` | `test_1`, `test_1-Policy` (importados) |
| `ReglaAlarmas`, `Funcion`, `TemaAlarmas`… | `alarmas_a_otro_topic`, `alarma_tanque_v2`, `alarmas-tanque` (importados) |
| `Tabla`, `Bucket`, `ReglaGuardar` | `test-1-telemetria`, `test-1-telemetria-<cuenta>`, `test_1_guardar` (nuevos) |
| — (la tarea) | `test-1-avisos`: el «ya avisé» de la Lambda (nuevo) |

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
python3 -m pytest -q lambda/alarma     # 4 pruebas, sin tocar AWS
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

## Lo que queda fuera, a propósito

- **`esp32_1`, su política y los certificados.** Si Terraform quisiera
  recrearlos, el dispositivo se quedaría sin conexión, y la llave privada no
  se recupera.
- **El estado del shadow.** Son datos, no infraestructura.
- **La clase 7.**

Todo lo importado lleva `prevent_destroy`: un `terraform destroy` no puede
borrar lo que hiciste a mano.

## Quitar solo lo de la clase 6

Vacía el bucket (`aws s3 rm s3://test-1-telemetria-<cuenta> --recursive`) y:

```bash
terraform destroy -target=aws_iot_topic_rule.guardar \
  -target=aws_s3_bucket_public_access_block.telemetria -target=aws_s3_bucket.telemetria \
  -target=aws_iam_role_policy.puede_guardar -target=aws_iam_role.regla_guardar \
  -target=aws_dynamodb_table.telemetria
```
