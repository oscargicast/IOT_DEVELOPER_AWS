# Terraform del laboratorio · Plan de implementación (v2, 2026-11-25)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Llevar a Terraform lo que describen `infra/laboratorio.yaml` e `infra/clase6.yaml` (las plantillas del profesor), pero **sobre los recursos que ya existen** en la cuenta y solo para los dispositivos `test*`. Además, resolver la tarea: guardar en DynamoDB y avisar por correo **una sola vez**.

**Architecture:** Un directorio `infra/terraform/` con state local. Lo que ya existe entra con bloques `import {}`, y se crea solo lo que falta. Antes de cada `apply`, `pruebas/plan_seguro.sh` compara el plan contra una lista exacta de cambios esperados y rechaza cualquier borrado o reemplazo. La Lambda deja de recordar el aviso en una variable global y pasa a hacerlo con una **escritura condicional en DynamoDB**, que es atómica: da un solo correo aunque haya varios contenedores.

**Tech Stack:** Terraform v1.13.4, `hashicorp/aws ~> 6.0`, `hashicorp/archive ~> 2.7`, Python 3 + pytest + `botocore.stub.Stubber` (sin dependencias nuevas), `jq`.

**Spec:** `infra/laboratorio.yaml` e `infra/clase6.yaml` (en `origin/main`), `labs/05-rules-engine/README.md` (pasos 8–11). Decisiones de Oscar (2026-11-25): Terraform y no CloudFormation, reusar sus recursos, solo los `test*`, volver a avisar tras **30 min** de espera.

## Equivalencias: plantilla del profesor → tu cuenta

| Plantilla | En tu cuenta | Terraform |
|---|---|---|
| `Objeto`, `PoliticaDispositivo` | `test_1`, `test_1-Policy` | importa, sin cambios |
| `TemaAlarmas`, `SuscripcionCorreo` | `alarmas-tanque` + tu suscripción | importa; `display_name = "Tanque FabLab"` |
| `RolFuncion` (+ `puede-avisar`) | `alarma_tanque_v2-role-45mrnbhh` | importa; agrega `puede-avisar` y `recuerda-avisos` |
| `Funcion` (`avisado` global) | `alarma_tanque_v2` | importa; código nuevo con DynamoDB, `timeout = 10`, variables de entorno |
| `PermisoDeInvocacion` | statement `alarmas_a_otro_topic` | importa, sin cambios (agregar `SourceAccount` forzaría reemplazo) |
| `RolReglaAlarmas` | `rol-regla-iot` + su política | importa, sin cambios |
| `ReglaAlarmas` | `alarmas_a_otro_topic` | importa; SQL con `topic(3) AS dispositivo` y filtro `test*` |
| `Tabla`, `Bucket`, `RolReglaGuardar`, `ReglaGuardar` | — | **crea** `test-1-telemetria`, `test-1-telemetria-<cuenta>`, `test-1-rol-regla-guardar`, `test_1_guardar` |
| (tarea) | — | **crea** la tabla `test-1-avisos` |

Fuera: `esp32_1`, `esp32_1-Policy`, `politicas_tipo1`, los certificados y sus adjuntos, y la clase 7.

## Global Constraints

- Cuenta y región: `allowed_account_ids = [var.cuenta_aws]`, `region = "us-east-1"`. El profile solo se pasa por `AWS_PROFILE=oscar`. La cuenta y el correo van en `terraform.tfvars`, que está ignorado.
- Cero acciones `delete` o de reemplazo. Cada `apply` es `terraform apply plan.out` sobre un plan que **ya pasó** `plan_seguro.sh`.
- Los `${…}` que AWS tiene que recibir literales se escriben `$${…}` en HCL.
- Las tablas en modo `PROVISIONED`, con 1 RCU y 1 WCU, igual que la plantilla. Con el filtro `test*` solo escribe `test_1`, que publica cada 2 s.
- Commits en español, sin atribución a Claude/Anthropic. Los hooks locales lo verifican.

## Review Focus

1. **Un atributo que fuerza reemplazo en lo importado** (`path` de IAM, permiso de Lambda, `endpoint` de la suscripción). Lo detecta `plan_seguro.sh`, que rechaza el plan.
2. **El correo se envía, pero el registro del aviso queda bloqueado si SNS falla.** Si el envío falla, la Lambda borra el registro y relanza el error. Lo cubre `test_si_sns_falla_borra_el_registro`.
3. **Varios contenedores a la vez.** La escritura condicional decide quién avisa. Lo cubren `test_ya_avisado_no_manda_correo` y la prueba real de la Tarea 3: muchas alarmas y un solo `correo enviado`.
4. **El filtro `startswith` deja fuera a `esp32_1`.** Se comprueba consultando `test-1-telemetria` por `esp32_1`: debe dar 0 filas.
5. **`momento` como texto.** Se usa `parse_time(...)`, igual que la plantilla. Se comprueba la métrica `Failure` = 0 en `test_1_guardar`.

---

### Tarea 1: Lambda con aviso único (TDD local)

**Files:** Create `infra/terraform/lambda/alarma/lambda_function.py`, `infra/terraform/lambda/alarma/test_lambda_function.py`

**Interfaces:** `lambda_handler(event: dict, context) -> str`. Devuelve `"bajo el umbral"`, `"ya avisado"` o `"correo enviado"`. Variables de entorno: `TEMA_SNS`, `TABLA_AVISOS`, `NIVEL_DE_ALARMA` (por defecto 90) y `ESPERA_MINUTOS` (por defecto 30). Clientes a nivel de módulo: `sns`, `dynamo` (`boto3.client`).

- [ ] Tests con `Stubber`:
  - `test_bajo_el_umbral_no_hace_nada`
  - `test_primera_alarma_manda_correo` (`put_item` con `ConditionExpression = "attribute_not_exists(dispositivo) OR avisado_en < :limite"`, luego `publish`)
  - `test_ya_avisado_no_manda_correo` (`ConditionalCheckFailedException`)
  - `test_si_sns_falla_borra_el_registro` (`publish` da error, `delete_item` y relanza)
- [ ] `pytest -q infra/terraform/lambda/alarma`: falla primero y después pasa.

### Tarea 2: Terraform: esqueleto, imports y verificación de fidelidad (solo plan)

**Files:** Create `infra/terraform/{versiones,proveedor,variables,salidas,importar,dispositivo,alarmas}.tf`, `terraform.tfvars.example`, `pruebas/plan_seguro.sh`, `pruebas/esperado.txt`. Modify `.gitignore`.

- [ ] `plan_seguro.sh <plan.json> <esperado.txt>`: etiqueta por recurso `(import+)acciones dirección`, descarta los `no-op` sin import, rechaza `delete` y compara con `diff`.
- [ ] Configuración **idéntica a lo que existe hoy** (el código actual de la Lambda, el SQL actual). Expected: todo `import+no-op`, salvo `import+update aws_lambda_function.alarma` (solo cambia el hash del zip). **No se aplica**: es la prueba de que la importación es fiel.

### Tarea 3: El cambio real, en un solo apply

**Files:** Modify `alarmas.tf`. Create `almacenamiento.tf`. Modify `pruebas/esperado.txt`.

- [ ] Expected: `import+update` en `aws_lambda_function.alarma`, `aws_iot_topic_rule.alarmas` y `aws_sns_topic.alarmas`; `import+no-op` en el resto de lo importado; `create` en `aws_dynamodb_table.{avisos,telemetria}`, `aws_iam_role_policy.{puede_avisar,recuerda_avisos,puede_guardar}`, `aws_s3_bucket.telemetria`, `aws_s3_bucket_public_access_block.telemetria`, `aws_iam_role.regla_guardar` y `aws_iot_topic_rule.guardar`.
- [ ] SQL de alarmas: `SELECT nivel, temp, topic(3) AS dispositivo FROM 'fablab/planta1/+/telemetria' WHERE alarma = true AND startswith(topic(3), 'test')`
- [ ] SQL de guardar: la de `clase6.yaml` + `WHERE startswith(topic(3), 'test')`. Key S3: `$${topic(3)}/$${parse_time('yyyy/MM/dd', timestamp())}/$${newuuid()}.json`.
- [ ] `plan_seguro.sh` → `PLAN OK` → `terraform apply plan.out` → `terraform plan -detailed-exitcode` = 0.
- [ ] Prueba real con el simulador en alarma: filas en `test-1-telemetria` (solo `test_1`), objetos en S3, **un solo** `correo enviado` y el resto `ya avisado` en los logs, `Failure` = 0.

### Tarea 3b: La clase 7 (añadida el 2026-11-25)

**Files:** Create `infra/terraform/analitica.tf`, `infra/terraform/lambda/api/{lambda_function.py,test_api.py}`. Modify `salidas.tf`, `pruebas/esperado.txt`.

- [x] Código de la API copiado tal cual de `clase7.yaml`, más 3 pruebas con `Stubber`. Una de ellas comprueba que el código no pone `Access-Control-Allow-Origin`.
- [x] Igual que `RolApi`, `Api`, `UrlApi`, `PermisoUrl`, `PermisoInvocar`, `RolMetrica` y `ReglaMetrica`, con cuatro cierres: CORS solo `localhost:8082`, `invoked_via_function_url = true`, `reserved_concurrent_executions = 2` (la cuenta tiene un tope de 40) y métrica solo `test*`, con `cloudwatch:namespace` acotado.
- [x] Plan: 14 a importar, 20 a crear, 4 a cambiar, 0 a borrar → `PLAN OK`.
- [ ] Tras el apply: `curl` a la URL devuelve filas de `test_1`, el panel en `localhost:8082` las muestra y aparece la métrica `FabLab/Tanques · test_1-nivel`.

### Tarea 4: README de `infra/terraform/`

- [ ] Cómo correrlo, qué equivale a qué de la plantilla, qué queda fuera y cómo borrar solo lo creado.
