# La cadena de alarmas de la clase 5: regla → republicar + Lambda → correo.
# Con los nombres que pone infra/laboratorio.yaml, que son los que busca la
# plataforma de la clase 8. Cada recurso lleva el nombre lógico de la
# plantilla: TemaAlarmas → aws_sns_topic.tema_alarmas, y así.
#
# La cadena que se montó a mano en la clase 5 (alarmas_a_otro_topic,
# alarma_tanque_v2, alarmas-tanque) está en clase5_a_mano.tf, desactivada.

# ------------------------------------------------------------------ la regla

# ReglaAlarmas. Tres cambios frente a la plantilla:
#   - topic(3) AS dispositivo: la función necesita saber de quién es la
#     alarma para recordar a quién ya avisó.
#   - nivel y temp en lugar de la bandera alarma: la alarma la decide la
#     nube, no el umbral que el dispositivo recibe por el shadow. El nivel es
#     la misma variable que usa la función, para que no se contradigan.
#   - startswith(topic(3), 'test'): solo los dispositivos test*.
resource "aws_iot_topic_rule" "regla_alarmas" {
  name        = "${replace(local.prefijo, "-", "_")}_alarmas"
  description = "Avisa cuando un equipo test* pasa de nivel ${var.nivel_de_alarma} con más de ${var.temp_de_alarma} grados."
  enabled     = true
  sql_version = "2016-03-23"
  sql         = "SELECT nivel, temp, topic(3) AS dispositivo FROM 'fablab/planta1/+/telemetria' WHERE nivel > ${var.nivel_de_alarma} AND temp > ${var.temp_de_alarma} AND startswith(topic(3), 'test')"

  republish {
    role_arn = aws_iam_role.rol_regla_alarmas.arn
    topic    = "fablab/alarmas"
    qos      = 0
  }

  lambda {
    function_arn = aws_lambda_function.funcion.arn
  }
}

# RolReglaAlarmas: la regla solo puede republicar en fablab/alarmas.
resource "aws_iam_role" "rol_regla_alarmas" {
  name = "${local.prefijo}-rol-regla-alarmas"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "iot.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "regla_puede_republicar" {
  name = "puede-republicar"
  role = aws_iam_role.rol_regla_alarmas.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "iot:Publish"
      Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:topic/fablab/alarmas"
    }]
  })
}

# ---------------------------------------------------------------- la función

data "archive_file" "alarma" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/alarma"
  output_path = "${path.module}/build/alarma.zip"
  excludes    = ["test_lambda_function.py", "__pycache__"]
}

# Funcion. El código no es el de la plantilla (variable global, dos correos):
# es el de la tarea, con el «ya avisé» en DynamoDB.
resource "aws_lambda_function" "funcion" {
  function_name    = "${local.prefijo}-alarma"
  role             = aws_iam_role.rol_funcion.arn
  runtime          = "python3.13"
  handler          = "lambda_function.lambda_handler"
  filename         = data.archive_file.alarma.output_path
  source_code_hash = data.archive_file.alarma.output_base64sha256
  timeout          = 10 # paso 8.2 de la clase 5: se paga lo usado, no el límite

  environment {
    variables = {
      TEMA_SNS        = aws_sns_topic.tema_alarmas.arn
      TABLA_AVISOS    = aws_dynamodb_table.avisos.name
      NIVEL_DE_ALARMA = tostring(var.nivel_de_alarma)
      ESPERA_MINUTOS  = tostring(var.espera_minutos)
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.funcion.name
  }

  # Necesita sus permisos desde la primera invocación.
  depends_on = [
    aws_iam_role_policy_attachment.funcion_logs,
    aws_iam_role_policy.funcion_puede_avisar,
    aws_iam_role_policy.funcion_recuerda_avisos,
  ]
}

resource "aws_cloudwatch_log_group" "funcion" {
  name              = "/aws/lambda/${local.prefijo}-alarma"
  retention_in_days = 14
}

# RolFuncion
resource "aws_iam_role" "rol_funcion" {
  name = "${local.prefijo}-rol-funcion"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "funcion_logs" {
  role       = aws_iam_role.rol_funcion.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Paso 10 de la clase 5: una acción, un recurso. Puede mandar correos a ESE
# tema y a nada más.
resource "aws_iam_role_policy" "funcion_puede_avisar" {
  name = "puede-avisar"
  role = aws_iam_role.rol_funcion.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "sns:Publish"
      Resource = aws_sns_topic.tema_alarmas.arn
    }]
  })
}

# La memoria del «ya avisé». Escribe el aviso y lo borra si el correo falla.
resource "aws_iam_role_policy" "funcion_recuerda_avisos" {
  name = "recuerda-avisos"
  role = aws_iam_role.rol_funcion.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["dynamodb:PutItem", "dynamodb:DeleteItem"]
      Resource = aws_dynamodb_table.avisos.arn
    }]
  })
}

# Una fila por dispositivo: {dispositivo, avisado_en}. La clase 5 terminó
# preguntando dónde iría este estado para que fuera fiable: aquí.
resource "aws_dynamodb_table" "avisos" {
  name           = "${local.prefijo}-avisos"
  billing_mode   = "PROVISIONED"
  read_capacity  = 1
  write_capacity = 1
  hash_key       = "dispositivo"

  attribute {
    name = "dispositivo"
    type = "S"
  }
}

# PermisoDeInvocacion. Vive EN LA FUNCIÓN, no en la regla (el error más
# difícil de ver de la clase 5).
resource "aws_lambda_permission" "permiso_de_invocacion" {
  statement_id   = "regla-${aws_iot_topic_rule.regla_alarmas.name}"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.funcion.function_name
  principal      = "iot.amazonaws.com"
  source_account = var.cuenta_aws
  source_arn     = aws_iot_topic_rule.regla_alarmas.arn
}

# ------------------------------------------------------------------- correo

# TemaAlarmas
resource "aws_sns_topic" "tema_alarmas" {
  name         = "${local.prefijo}-alarmas"
  display_name = "Tanque FabLab" # el remitente de los correos (paso 7.5)
}

# SuscripcionCorreo. Llega un correo de confirmación que HAY que abrir: hasta
# entonces SNS no entrega nada. Sin confirmar, AWS la borra a los 3 días.
resource "aws_sns_topic_subscription" "suscripcion_correo" {
  topic_arn = aws_sns_topic.tema_alarmas.arn
  protocol  = "email"
  endpoint  = var.correo_alarmas
}
