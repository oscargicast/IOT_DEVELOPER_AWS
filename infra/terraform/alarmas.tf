# La cadena de alarmas de la clase 5: regla → republicar + Lambda → correo.
# En la plantilla del profesor: ReglaAlarmas, RolReglaAlarmas, Funcion,
# RolFuncion, PermisoDeInvocacion, TemaAlarmas y SuscripcionCorreo.
# Todo ya existe en la cuenta: se importa (ver importar.tf).

# ------------------------------------------------------------------ la regla

resource "aws_iot_topic_rule" "alarmas" {
  name        = "alarmas_a_otro_topic"
  enabled     = true
  sql_version = "2016-03-23"
  sql         = "SELECT nivel, temp FROM 'fablab/planta1/+/telemetria' WHERE alarma = true"

  republish {
    role_arn = aws_iam_role.regla_republicar.arn
    topic    = "fablab/alarmas"
    qos      = 0
  }

  lambda {
    function_arn = aws_lambda_function.alarma.arn
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_iam_role" "regla_republicar" {
  name = "rol-regla-iot"
  path = "/service-role/" # cambiarlo obligaría a recrear el rol

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "iot.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_iam_policy" "regla_republicar" {
  name = "aws-iot-rule-alarmas_a_otro_topic-action-1-role-rol-regla-iot"
  path = "/service-role/"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = {
      Effect   = "Allow"
      Action   = "iot:Publish"
      Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:topic/fablab/alarmas"
    }
  })

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_iam_role_policy_attachment" "regla_republicar" {
  role       = aws_iam_role.regla_republicar.name
  policy_arn = aws_iam_policy.regla_republicar.arn
}

# ---------------------------------------------------------------- la función

data "archive_file" "alarma" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/alarma"
  output_path = "${path.module}/build/alarma.zip"
  excludes    = ["test_lambda_function.py", "__pycache__"]
}

resource "aws_lambda_function" "alarma" {
  function_name    = "alarma_tanque_v2"
  role             = aws_iam_role.alarma.arn
  runtime          = "python3.15"
  handler          = "lambda_function.lambda_handler"
  filename         = data.archive_file.alarma.output_path
  source_code_hash = data.archive_file.alarma.output_base64sha256
  timeout          = 3

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.alarma.name
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_iam_role" "alarma" {
  name = "alarma_tanque_v2-role-45mrnbhh"
  path = "/service-role/"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  lifecycle {
    prevent_destroy = true
  }
}

# La política que creó la consola: escribir SOLO en sus propios registros.
resource "aws_iam_policy" "alarma_logs" {
  name = "AWSLambdaBasicExecutionRole-7abdf30a-9195-45cf-9c5a-518b9d7febec"
  path = "/service-role/"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "logs:CreateLogGroup"
        Resource = "arn:aws:logs:${var.region}:${var.cuenta_aws}:*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = ["arn:aws:logs:${var.region}:${var.cuenta_aws}:log-group:/aws/lambda/alarma_tanque_v2:*"]
      },
    ]
  })

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_iam_role_policy_attachment" "alarma_logs" {
  role       = aws_iam_role.alarma.name
  policy_arn = aws_iam_policy.alarma_logs.arn
}

resource "aws_cloudwatch_log_group" "alarma" {
  name = "/aws/lambda/alarma_tanque_v2"

  lifecycle {
    prevent_destroy = true
  }
}

# El permiso que deja a la regla invocar la función. Vive EN LA FUNCIÓN, no
# en la regla (el error más difícil de ver de la clase 5). Cualquier cambio
# aquí obliga a recrearlo; por eso no lleva el SourceAccount de la plantilla.
resource "aws_lambda_permission" "regla_invoca_alarma" {
  statement_id  = "alarmas_a_otro_topic"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.alarma.function_name
  principal     = "iot.amazonaws.com"
  source_arn    = aws_iot_topic_rule.alarmas.arn

  lifecycle {
    prevent_destroy = true
  }
}

# ------------------------------------------------------------------- correo

resource "aws_sns_topic" "alarmas" {
  name = "alarmas-tanque"

  lifecycle {
    prevent_destroy = true
  }
}

# Si el correo no coincide con el suscrito, Terraform querría recrear la
# suscripción y habría que volver a confirmarla.
resource "aws_sns_topic_subscription" "correo" {
  topic_arn = aws_sns_topic.alarmas.arn
  protocol  = "email"
  endpoint  = var.correo_alarmas

  lifecycle {
    prevent_destroy = true
  }
}
