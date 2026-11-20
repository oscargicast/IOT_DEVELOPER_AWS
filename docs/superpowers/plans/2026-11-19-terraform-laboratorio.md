# Terraform del laboratorio · Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que la infraestructura de las clases 3 a 6 viva en Terraform. Lo que ya existe en la cuenta se **importa** sin recrearlo, y solo se **crea** lo que falta de la clase 6.

**Architecture:** Un único directorio `infra/` con state local. Los recursos existentes entran con bloques `import {}` y `lifecycle { prevent_destroy = true }`. Los certificados y sus adjuntos quedan fuera de Terraform. Un script (`infra/pruebas/plan_seguro.sh`) compara cada plan contra una lista exacta de cambios esperados, y rechaza cualquier borrado o reemplazo antes de que exista un `apply`.

**Tech Stack:** Terraform ≥ 1.6 (local: v1.13.4), provider `hashicorp/aws ~> 6.0`, `hashicorp/archive ~> 2.7`, `jq`, AWS CLI v2.

**Spec:** no hay documento de diseño aparte. El plan implementa:
- `docs/con-ayuda-de-un-agente.md` (pasos 1–4: qué recursos y con qué reglas).
- `labs/05-rules-engine/README.md` (pasos 8–10: código de la Lambda, `TEMA_SNS`, política `puede-avisar`).
- Lo decidido en la conversación del 2026-11-19: importar sin duplicar, certificados fuera, state propio, nada de chapatuplaza.

## Inventario actual (leído el 2026-11-19, cuenta `<cuenta>`, `us-east-1`)

| Recurso | Nombre / ID exacto |
|---|---|
| Things | `esp32_1`, `test_1` (sin tipo, sin atributos) |
| Políticas IoT (documento idéntico) | `test_1-Policy` (v3), `esp32_1-Policy` (v3), `politicas_tipo1` (v2, sin adjuntar) |
| Regla | `alarmas_a_otro_topic`, SQL `SELECT nivel, temp FROM 'fablab/planta1/+/telemetria' WHERE alarma = true`, versión `2016-03-23`, descripción `""`. Acciones: republish (`fablab/alarmas`, qos 0, rol `rol-regla-iot`) + lambda (`alarma_tanque_v2`) |
| Rol del republish | `rol-regla-iot`, path `/service-role/`, política administrada `aws-iot-rule-alarmas_a_otro_topic-action-1-role-rol-regla-iot` (path `/service-role/`): `iot:Publish` sobre `topic/fablab/alarmas` |
| Lambda | `alarma_tanque_v2`, `python3.15`, `lambda_function.lambda_handler`, 128 MB, 3 s, x86_64, sin variables de entorno |
| Rol de la Lambda | `alarma_tanque_v2-role-45mrnbhh`, path `/service-role/`, política administrada `AWSLambdaBasicExecutionRole-7abdf30a-9195-45cf-9c5a-518b9d7febec` (path `/service-role/`) |
| Permiso de invocación | statement `alarmas_a_otro_topic`, principal `iot.amazonaws.com`, `SourceArn` = ARN de la regla |
| Log group | `/aws/lambda/alarma_tanque_v2`, sin retención |
| SNS | tema `alarmas-tanque` (display name vacío), suscripción email `…:alarmas-tanque:fb71cf6c-1996-4b7c-a130-8d10c4b70c88` |
| Certificados | `ba8408ff…37bf` (esp32_1) y `6a9bb319…b073` (test_1): **fuera de Terraform** |

## Global Constraints

- Cuenta `<cuenta>`, región `us-east-1`. El profile se pasa al ejecutar (`AWS_PROFILE=oscar`) y **nunca** se escribe en un `.tf`. La cuenta va en `terraform.tfvars`, que se ignora en git.
- El provider lleva `allowed_account_ids = [var.cuenta_aws]`.
- State **local** en `infra/`. Prohibido usar `chapatuplaza-tf-state` o `chapatuplaza-tf-locks`.
- Cada `apply` es `terraform apply plan.out` sobre un plan que **ya pasó** `plan_seguro.sh`. Cero acciones `delete` o de reemplazo, siempre.
- Todo `apply` que cambie AWS necesita el OK explícito de Oscar en ese momento.
- Recursos nuevos de la clase 6: tabla `lab-telemetria`, bucket `lab-telemetria-<cuenta>`, rol `lab-rol-guardar`, regla `lab_guardar`.
- En HCL, los `${…}` que AWS tiene que recibir literales se escriben `$${…}`. Aplica a las variables de política IoT y a las plantillas de las acciones de regla.
- Al `.gitignore` se agregan `.terraform/`, `*.tfstate*`, `infra/terraform.tfvars`, `infra/plan.out`, `infra/plan.json` y `infra/build/`. `.terraform.lock.hcl` **sí** se commitea.

## Fuera de alcance

- **Certificados y sus adjuntos** (cert↔thing, política↔cert). Un atributo distinto haría que Terraform los recree, el ESP32 se quedaría desconectado y la llave privada no se recupera.
- **Estado deseado del shadow.** Son datos, no infraestructura, y escribirlo en cada `apply` encendería la bomba.
- **Error actions en las reglas**, backend remoto y etiquetas por defecto (`default_tags` le metería cambios a todo lo importado).

## Review Focus

1. **Atributos que fuerzan reemplazo en lo importado.** Por ejemplo, el `path = "/service-role/"` de roles y políticas IAM, cualquier campo de `aws_lambda_permission` o el `endpoint` de la suscripción. Un valor distinto aparece como reemplazo, y lo esperado es que el plan se rechace antes del `apply`. → Lo cubren los fixtures de la Tarea 1 y el criterio `0 delete` de las Tareas 2 y 3.
2. **`${iot:Connection.Thing.ThingName}` y `${topic(3)}` sin escapar en HCL.** El resultado sería una política distinta (dispositivos desconectados) o una clave S3 mal formada. Lo esperado es que AWS reciba el texto literal. → Tarea 2 (plan `no-op` en las políticas) y Tarea 5 (comprobar la `key` de S3).
3. **Tipo de `momento`.** `timestamp()` devuelve un número y la clave de la tabla es texto: cada `PutItem` fallaría en silencio. Lo esperado es que cada mensaje sea una fila. → Tarea 5 usa `parse_time(...)` y comprueba filas y la métrica `Failure`.
4. **Profile o cuenta equivocados** (`default` sin credenciales, `turbo`). Lo esperado es que Terraform se niegue antes de planear. → Prueba con `AWS_PROFILE=turbo` en la Tarea 1.
5. **Throttling de DynamoDB.** Hay 2 dispositivos publicando cada 2 s (`INTERVALO_S: "2"` en el simulador), y 1 WCU se queda corto: las filas se perderían sin error visible. Se usan 5 RCU / 5 WCU, dentro del Free Tier (25). → Tarea 5 comprueba `WriteThrottleEvents = 0`.

---

### Tarea 1: Esqueleto, proveedor con candado de cuenta y prueba de plan seguro

**Files:**
- Create: `infra/versiones.tf`, `infra/proveedor.tf`, `infra/variables.tf`, `infra/salidas.tf`, `infra/terraform.tfvars.example`
- Create: `infra/pruebas/plan_seguro.sh`, `infra/pruebas/esperado.txt`
- Create: `infra/pruebas/fixtures/con-borrado.json`, `infra/pruebas/fixtures/solo-imports.json`
- Modify: `.gitignore` (bloque Terraform, ver Global Constraints)

**Interfaces:**
- Produces: `var.region` (string, default `"us-east-1"`), `var.cuenta_aws` (string, sin default), `var.correo_alarmas` (string, `sensitive = true`, sin default). Salida `endpoint_iot` (de `data "aws_iot_endpoint" "datos"` con `endpoint_type = "iot:Data-ATS"`).
- Produces: `infra/pruebas/plan_seguro.sh <plan.json> <esperado.txt>`. Sale con 0 si el conjunto de cambios coincide exactamente con el esperado, y con 1 si no.

- [ ] **Step 1: Escribir los fixtures**, recortados del formato real de `terraform show -json`:
  - `con-borrado.json`: un `resource_changes` con `"actions": ["delete","create"]` sobre `aws_lambda_permission.regla_invoca_alarma`.
  - `solo-imports.json`: dos recursos con `"actions": ["no-op"]` y `"importing": {"id": "esp32_1"}` / `{"id": "test_1"}` en `aws_iot_thing.dispositivo["esp32_1"]` y `["test_1"]`.
  - `solo-imports.esperado.txt`: las dos líneas `import+no-op aws_iot_thing.dispositivo["esp32_1"]` y `import+no-op aws_iot_thing.dispositivo["test_1"]`.

- [ ] **Step 2: Correr el script, que todavía no existe**

Run: `bash infra/pruebas/plan_seguro.sh infra/pruebas/fixtures/solo-imports.json /dev/null`
Expected: FAIL, `No such file or directory`

- [ ] **Step 3: Implementar `plan_seguro.sh`**

Lee `.resource_changes // []`: un plan sin recursos no trae la clave. Regla de etiquetado, una línea por recurso `mode == "managed"`: `(importing ? "import+" : "") + actions.join(",") + " " + address`. Descarta las líneas exactamente `no-op <address>` (sin import). Si alguna etiqueta contiene `delete`, imprime `RECHAZADO: <línea>` y sale con 1. Si no, ordena las etiquetas y compáralas con `sort esperado.txt` usando `diff`: si coinciden imprime `PLAN OK` y sale con 0; si no, imprime el diff y sale con 1. `set -euo pipefail`.

- [ ] **Step 4: Verificar los dos fixtures**

Run: `bash infra/pruebas/plan_seguro.sh infra/pruebas/fixtures/con-borrado.json /dev/null; echo $?`
Expected: `RECHAZADO: delete,create aws_lambda_permission.regla_invoca_alarma` y `1`

Run: `bash infra/pruebas/plan_seguro.sh infra/pruebas/fixtures/solo-imports.json infra/pruebas/fixtures/solo-imports.esperado.txt; echo $?`
Expected: `PLAN OK` y `0`

- [ ] **Step 5: Escribir `versiones.tf`, `proveedor.tf`, `variables.tf`, `salidas.tf`, `terraform.tfvars.example`** (con `cuenta_aws = "123456789012"` y `correo_alarmas = "tu@correo"`), y crear el `infra/terraform.tfvars` real con la cuenta `<cuenta>` y el correo de la suscripción actual. `esperado.txt` queda vacío.

- [ ] **Step 6: Plan vacío contra la cuenta real**

Run: `cd infra && export AWS_PROFILE=oscar && terraform init && terraform validate && terraform plan -out plan.out && terraform show -json plan.out > plan.json && bash pruebas/plan_seguro.sh plan.json pruebas/esperado.txt`
Expected: `PLAN OK`, y en el plan la salida `endpoint_iot = "…-ats.iot.us-east-1.amazonaws.com"` (el mismo valor que `AWS_IOT_ENDPOINT` en `labs/03-iot-core/.env`)

- [ ] **Step 7: Candado de cuenta**

Run: `cd infra && AWS_PROFILE=turbo terraform plan`
Expected: error que contiene `AWS account ID not allowed`

- [ ] **Step 8: Commit**

```bash
git add .gitignore infra/versiones.tf infra/proveedor.tf infra/variables.tf infra/salidas.tf infra/terraform.tfvars.example infra/pruebas infra/.terraform.lock.hcl
git commit -m "Esqueleto de Terraform del laboratorio, con candado de cuenta y prueba de plan seguro"
```

### Tarea 2: Importar dispositivos y políticas IoT

**Files:**
- Create: `infra/dispositivos.tf`, `infra/importar.tf`
- Modify: `infra/pruebas/esperado.txt`

**Interfaces:**
- Consumes: `var.cuenta_aws`, `var.region` (Tarea 1)
- Produces: `aws_iot_thing.dispositivo` (`for_each = toset(["esp32_1","test_1"])`), `aws_iot_policy.dispositivo` (`for_each = toset(["test_1-Policy","esp32_1-Policy","politicas_tipo1"])`), todos con el mismo `local.politica_dispositivo`

- [ ] **Step 1: Escribir lo esperado**

`infra/pruebas/esperado.txt`:
```
import+no-op aws_iot_policy.dispositivo["esp32_1-Policy"]
import+no-op aws_iot_policy.dispositivo["politicas_tipo1"]
import+no-op aws_iot_policy.dispositivo["test_1-Policy"]
import+no-op aws_iot_thing.dispositivo["esp32_1"]
import+no-op aws_iot_thing.dispositivo["test_1"]
```

- [ ] **Step 2: Correr plan + prueba**

Run: `cd infra && terraform plan -out plan.out && terraform show -json plan.out > plan.json && bash pruebas/plan_seguro.sh plan.json pruebas/esperado.txt`
Expected: FAIL, el diff lista las 5 líneas como faltantes

- [ ] **Step 3: Escribir `dispositivos.tf` e `importar.tf`**

`local.politica_dispositivo = jsonencode(...)` reproduce **exactamente** los 5 statements del inventario (Sids `ConectarseSoloConSuPropioNombre`, `PublicarEnLosTopicsDelCurso`, `SuscribirseALosTopicsDelCurso`, `UsarSuPropioShadow`, `EscucharLasRespuestasDeSuPropioShadow`), con los ARN armados desde `var.region` y `var.cuenta_aws`, y `$${iot:Connection.Thing.ThingName}` escapado. Para leer el documento real: `aws iot get-policy --policy-name test_1-Policy --query policyDocument --output text`. Imports por nombre. Todos los recursos llevan `lifecycle { prevent_destroy = true }`.

- [ ] **Step 4: Correr plan + prueba**

Mismo comando del Step 2.
Expected: `PLAN OK`. Si una política sale `import+update`, el documento no coincide: corrígelo, no lo aceptes.

- [ ] **Step 5: Apply (solo escribe el state, no cambia AWS)**

Run: `cd infra && terraform apply plan.out`, y después `terraform plan -detailed-exitcode`
Expected: `5 imported, 0 added, 0 changed, 0 destroyed`, y luego exit code `0` (sin cambios)

- [ ] **Step 6: prevent_destroy funciona**

Run: `cd infra && terraform plan -destroy -target='aws_iot_thing.dispositivo["test_1"]'`
Expected: error `Instance cannot be destroyed`

- [ ] **Step 7: Commit**

```bash
git add infra/dispositivos.tf infra/importar.tf infra/pruebas/esperado.txt
git commit -m "Terraform importa los dispositivos y sus políticas sin tocarlos"
```

### Tarea 3: Importar la cadena de alarmas (regla, Lambda, roles, SNS)

**Files:**
- Create: `infra/alarmas.tf`, `infra/lambda/alarma_tanque/lambda_function.py`
- Modify: `infra/importar.tf`, `infra/pruebas/esperado.txt`

**Interfaces:**
- Consumes: `var.correo_alarmas`, `var.cuenta_aws` (Tarea 1)
- Produces (direcciones exactas): `aws_iam_role.regla_republicar`, `aws_iam_policy.regla_republicar`, `aws_iam_role_policy_attachment.regla_republicar`, `aws_iam_role.alarma`, `aws_iam_policy.alarma_logs`, `aws_iam_role_policy_attachment.alarma_logs`, `aws_cloudwatch_log_group.alarma`, `data.archive_file.alarma` (salida a `infra/build/alarma_tanque.zip`), `aws_lambda_function.alarma`, `aws_lambda_permission.regla_invoca_alarma`, `aws_sns_topic.alarmas`, `aws_sns_topic_subscription.correo`, `aws_iot_topic_rule.alarmas`

- [ ] **Step 1: Escribir lo esperado.** Reemplaza el contenido de `esperado.txt`: lo de la Tarea 2 ya sale `no-op` y el script lo filtra. Va una línea `import+no-op <dirección>` por cada uno de los 12 recursos administrados de arriba (`data.archive_file` no cuenta), **salvo** `import+update aws_lambda_function.alarma`, porque el hash del zip local difiere del desplegado.

- [ ] **Step 2: Correr plan + prueba.** Mismo comando de la Tarea 2. Expected: FAIL, faltan 12 líneas.

- [ ] **Step 3: Escribir `alarmas.tf` y los imports**

Toma como punto de partida `terraform plan -generate-config-out=generado.tf`, pasa los atributos a `alarmas.tf` con las direcciones de arriba y borra `generado.tf`. IDs de import:

| Dirección | ID |
|---|---|
| roles IAM | nombre (`rol-regla-iot`, `alarma_tanque_v2-role-45mrnbhh`) |
| políticas IAM | ARN `arn:aws:iam::${var.cuenta_aws}:policy/service-role/<nombre>` |
| attachments | `<rol>/<arn-política>` |
| log group | `/aws/lambda/alarma_tanque_v2` |
| Lambda | `alarma_tanque_v2` |
| permiso | `alarma_tanque_v2/alarmas_a_otro_topic` |
| tema SNS | `arn:aws:sns:${var.region}:${var.cuenta_aws}:alarmas-tanque` |
| suscripción | `arn:aws:sns:${var.region}:${var.cuenta_aws}:alarmas-tanque:fb71cf6c-1996-4b7c-a130-8d10c4b70c88` |
| regla | `alarmas_a_otro_topic` |

`lambda_function.py` es el código desplegado hoy, tal cual:
```python
import json

def lambda_handler(event, context):
    print(json.dumps(event))
    return {
        'ok': True,
    }
```
Todos los roles y políticas IAM llevan `path = "/service-role/"`. Todo lo importado lleva `prevent_destroy`. La suscripción usa `endpoint = var.correo_alarmas`.

- [ ] **Step 4: Correr plan + prueba.** Expected: `PLAN OK`. Revisa a mano el detalle de `aws_lambda_function.alarma` en `terraform plan`: solo pueden cambiar `source_code_hash`/`filename`. Si cambia `runtime`, `timeout`, `role` o `handler`, corrige el `.tf`.

- [ ] **Step 5: Apply (pedir OK a Oscar: redespliega la Lambda con el mismo código)**

Run: `cd infra && terraform apply plan.out && terraform plan -detailed-exitcode`
Expected: `12 imported, 0 added, 1 changed, 0 destroyed`, y luego exit code `0`

- [ ] **Step 6: La cadena sigue viva.** Con el simulador publicando alarmas (`labs/05-rules-engine/simulador`):

Run: `aws logs filter-log-events --log-group-name /aws/lambda/alarma_tanque_v2 --start-time $(( ($(date +%s) - 120) * 1000 )) --query 'events[].message' --output text | grep nivel`
Expected: al menos una línea `{"nivel": …, "temp": …}`

- [ ] **Step 7: Commit**

```bash
git add infra/alarmas.tf infra/importar.tf infra/lambda infra/pruebas/esperado.txt
git commit -m "Terraform importa la regla de alarmas, la Lambda y el tema de SNS"
```

### Tarea 4: Completar la clase 5 «en casa» (modifica recursos existentes; opcional)

**Files:**
- Modify: `infra/alarmas.tf`, `infra/lambda/alarma_tanque/lambda_function.py`, `infra/pruebas/esperado.txt`

**Interfaces:**
- Consumes: `aws_lambda_function.alarma`, `aws_iam_role.alarma`, `aws_sns_topic.alarmas` (Tarea 3)
- Produces: `aws_iam_role_policy.puede_avisar` (nombre `puede-avisar`)

- [ ] **Step 1: Escribir lo esperado:**
```
create aws_iam_role_policy.puede_avisar
update aws_lambda_function.alarma
```

- [ ] **Step 2: Correr plan + prueba.** Expected: FAIL.

- [ ] **Step 3: Cambios.**
  - `lambda_function.py` = el código del paso 8.3 de `labs/05-rules-engine/README.md`, literal.
  - En la Lambda: `timeout = 10` y `environment { variables = { TEMA_SNS = aws_sns_topic.alarmas.arn } }`.
  - `puede_avisar`: un solo statement, `sns:Publish` sobre `aws_sns_topic.alarmas.arn`.

- [ ] **Step 4: Correr plan + prueba.** Expected: `PLAN OK`.

- [ ] **Step 5: Apply (pedir OK a Oscar) y probar.** Con el simulador en alarma:

Run: `aws logs filter-log-events --log-group-name /aws/lambda/alarma_tanque_v2 --start-time $(( ($(date +%s) - 300) * 1000 )) --query 'events[].message' --output text | grep -cE "correo enviado|ya avisé"`
Expected: un número ≥ 1, ningún `AccessDeniedException` y un correo «Alarma en el tanque» en la bandeja.

- [ ] **Step 6: Commit**

```bash
git add infra/alarmas.tf infra/lambda infra/pruebas/esperado.txt
git commit -m "La Lambda avisa por correo una vez, con permiso solo sobre su tema"
```

### Tarea 5: Crear el almacenamiento de la clase 6

**Files:**
- Create: `infra/almacenamiento.tf`
- Modify: `infra/salidas.tf`, `infra/pruebas/esperado.txt`

**Interfaces:**
- Consumes: `var.cuenta_aws`, `var.region` (Tarea 1)
- Produces: `aws_dynamodb_table.telemetria`, `aws_s3_bucket.telemetria`, `aws_s3_bucket_public_access_block.telemetria`, `aws_iam_role.regla_guardar`, `aws_iam_role_policy.regla_guardar`, `aws_iot_topic_rule.guardar`. Salidas `tabla_telemetria`, `bucket_telemetria`.

- [ ] **Step 1: Escribir lo esperado:**
```
create aws_dynamodb_table.telemetria
create aws_iam_role.regla_guardar
create aws_iam_role_policy.regla_guardar
create aws_iot_topic_rule.guardar
create aws_s3_bucket.telemetria
create aws_s3_bucket_public_access_block.telemetria
```

- [ ] **Step 2: Correr plan + prueba.** Expected: FAIL.

- [ ] **Step 3: Escribir `almacenamiento.tf`** con estos valores fijos:
  - Tabla `lab-telemetria`: `billing_mode = "PROVISIONED"`, `read_capacity = 5`, `write_capacity = 5`, `hash_key = "dispositivo"` (S), `range_key = "momento"` (S).
  - Bucket `lab-telemetria-${var.cuenta_aws}`, con los cuatro flags del public access block en `true`.
  - Rol `lab-rol-guardar`: trust de `iot.amazonaws.com`; política inline `guardar-telemetria` con `dynamodb:PutItem` sobre el ARN de la tabla y `s3:PutObject` sobre `${bucket_arn}/*`. Nada más.
  - Regla `lab_guardar`, `sql_version = "2016-03-23"`, sin WHERE:
    ```sql
    SELECT *, topic(3) AS dispositivo, parse_time("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", timestamp()) AS momento FROM 'fablab/planta1/+/telemetria'
    ```
    Acciones: `dynamodbv2 { put_item { table_name }, role_arn }` y `s3 { bucket_name, key = "$${topic(3)}/$${timestamp()}.json", role_arn }`.

- [ ] **Step 4: Correr plan + prueba.** Expected: `PLAN OK`.

- [ ] **Step 5: Apply (pedir OK a Oscar).** Expected: `6 added, 0 changed, 0 destroyed`.

- [ ] **Step 6: Llegan datos** (simulador corriendo, esperar 2 min):

Run: `aws dynamodb query --table-name lab-telemetria --key-condition-expression "dispositivo = :d" --expression-attribute-values '{":d":{"S":"test_1"}}' --no-scan-index-forward --limit 1 --query 'Items[0].momento.S' --output text`
Expected: un texto como `2026-11-20T01:23:45.678Z`

Run: `aws s3 ls s3://lab-telemetria-<cuenta>/test_1/ | head -3`
Expected: objetos `….json`

Run: `aws iot get-topic-rule --rule-name lab_guardar --query 'rule.actions[?s3].s3.key' --output text`
Expected: `${topic(3)}/${timestamp()}.json`, literal

- [ ] **Step 7: Sin fallos silenciosos** (ventana de 10 min):

Run: `aws cloudwatch get-metric-statistics --namespace AWS/IoT --metric-name Failure --dimensions Name=RuleName,Value=lab_guardar Name=ActionType,Value=DynamoDBv2 --start-time $(date -u -v-10M +%FT%TZ) --end-time $(date -u +%FT%TZ) --period 600 --statistics Sum --query 'Datapoints[].Sum' --output text`
Expected: vacío o `0.0`. Repite con `ActionType,Value=S3`, y con `--namespace AWS/DynamoDB --metric-name WriteThrottleEvents --dimensions Name=TableName,Value=lab-telemetria`: el resultado debe ser el mismo.

- [ ] **Step 8: Commit**

```bash
git add infra/almacenamiento.tf infra/salidas.tf infra/pruebas/esperado.txt
git commit -m "Clase 6 en Terraform: tabla, bucket y regla que guarda todo"
```

### Tarea 6: Documentar y corregir la guía

**Files:**
- Create: `infra/README.md`
- Modify: `docs/con-ayuda-de-un-agente.md`

- [ ] **Step 1: Escribir `infra/README.md`** (≤ 60 líneas, en español, con el tono de los README de `labs/`):
  - Requisitos.
  - `cp terraform.tfvars.example terraform.tfvars`.
  - El ciclo `plan → plan_seguro.sh → apply plan.out`.
  - Qué queda fuera y por qué (la sección «Fuera de alcance» de este plan).
  - Cómo borrar solo la clase 6: `terraform destroy -target=…`, vaciando antes el bucket.

- [ ] **Step 2: Corregir la guía**
  - Paso 0: la región deja de estar fija en `us-east-2` y pasa a «tu región (la de tu endpoint)».
  - Paso 4: el SQL usa `parse_time(...)` en lugar de `timestamp() AS momento`, con una línea que explique el choque número/texto.
  - Al final se agrega la sección «Alternativa: Terraform», que enlaza a `infra/README.md`.

- [ ] **Step 3: Verificar.** Run: `grep -n "us-east-2\|timestamp() AS momento" docs/con-ayuda-de-un-agente.md`. Expected: sin coincidencias en el paso 0 ni en el SQL del paso 4.

- [ ] **Step 4: Commit**

```bash
git add infra/README.md docs/con-ayuda-de-un-agente.md
git commit -m "Guía de Terraform y dos correcciones a la guía del agente"
```
