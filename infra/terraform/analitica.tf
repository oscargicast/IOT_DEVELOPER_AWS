# La clase 7: lo que describe infra/clase7.yaml. Dos cosas que responden
# preguntas distintas:
#   1. Una Lambda que hace de API (RolApi, Api, UrlApi, PermisoUrl,
#      PermisoInvocar). LEE lo que guarda la clase 6; no escribe nada.
#   2. Una regla que convierte el nivel en una métrica de CloudWatch
#      (RolMetrica, ReglaMetrica).
#
# Cuatro diferencias con la plantilla, todas para cerrar la API pública:
#   - CORS solo para el panel (localhost:8082), no para "*".
#   - El permiso lambda:InvokeFunction con Principal "*" solo vale para las
#     llamadas que entran por la URL (invoked_via_function_url).
#   - Como mucho 2 ejecuciones a la vez: una URL pública se puede martillar,
#     y la cuenta tiene un tope de 40 Lambdas simultáneas.
#   - La métrica solo de los test*, y el rol solo puede escribir en
#     FabLab/Tanques.

# ------------------------------------------------------------------ la API

resource "aws_iam_role" "api" {
  name = "${local.prefijo}-rol-api"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "api_logs" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Leer, y solo lo de la clase 6. La API no puede escribir ni borrar nada.
resource "aws_iam_role_policy" "puede_leer" {
  name = "puede-leer"
  role = aws_iam_role.api.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "dynamodb:Query"
        Resource = aws_dynamodb_table.telemetria.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = [aws_s3_bucket.telemetria.arn, "${aws_s3_bucket.telemetria.arn}/*"]
      },
    ]
  })
}

data "archive_file" "api" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/api"
  output_path = "${path.module}/build/api.zip"
  excludes    = ["test_api.py", "__pycache__"]
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.prefijo}-api"
  retention_in_days = 14
}

resource "aws_lambda_function" "api" {
  function_name    = "${local.prefijo}-api"
  role             = aws_iam_role.api.arn
  runtime          = "python3.13"
  handler          = "lambda_function.lambda_handler"
  filename         = data.archive_file.api.output_path
  source_code_hash = data.archive_file.api.output_base64sha256
  timeout          = 20
  memory_size      = 256

  reserved_concurrent_executions = 2

  environment {
    variables = {
      TABLA  = aws_dynamodb_table.telemetria.name
      BUCKET = aws_s3_bucket.telemetria.bucket
    }
  }

  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.api.name
  }

  depends_on = [aws_iam_role_policy_attachment.api_logs, aws_iam_role_policy.puede_leer]
}

# Una dirección HTTPS para la función, sin API Gateway de por medio.
# Sin autenticación: el panel es una página en tu navegador y no sabe firmar
# peticiones. Quien tenga la URL puede leer la telemetría de test_1.
resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"

  # La cabecera Access-Control-Allow-Origin la pone la URL, no el código: si
  # la pusieran los dos, el navegador rechaza la respuesta (lección de la
  # clase 7). Y aquí solo para el panel, que corre en el puerto 8082.
  cors {
    allow_origins = ["http://localhost:8082", "http://127.0.0.1:8082"]
    allow_methods = ["GET"]
  }
}

# Desde octubre de 2025 una Function URL nueva necesita DOS permisos.
resource "aws_lambda_permission" "api_url" {
  statement_id           = "url-publica"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.api.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "api_invocar" {
  statement_id             = "invocar-solo-por-la-url"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.api.function_name
  principal                = "*"
  invoked_via_function_url = true # sin esto, cualquiera podría invocarla directo
}

# --------------------------------------------------------------- la métrica

resource "aws_iam_role" "regla_metrica" {
  name = "${local.prefijo}-rol-metrica"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "iot.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# PutMetricData no admite un ARN concreto (por eso el "*"), pero sí acotar el
# espacio de nombres.
resource "aws_iam_role_policy" "puede_medir" {
  name = "puede-medir"
  role = aws_iam_role.regla_metrica.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "cloudwatch:PutMetricData"
      Resource  = "*"
      Condition = { StringEquals = { "cloudwatch:namespace" = "FabLab/Tanques" } }
    }]
  })
}

resource "aws_iot_topic_rule" "metricas" {
  name        = "${replace(local.prefijo, "-", "_")}_metricas"
  description = "Convierte el nivel de los equipos test* en una métrica de CloudWatch."
  enabled     = true
  sql_version = "2016-03-23"
  sql         = "SELECT * FROM 'fablab/planta1/+/telemetria' WHERE startswith(topic(3), 'test')"

  # $${...} llega a AWS como ${...}: lo rellena la regla con cada mensaje.
  cloudwatch_metric {
    role_arn         = aws_iam_role.regla_metrica.arn
    metric_namespace = "FabLab/Tanques"
    metric_name      = "$${topic(3)}-nivel"
    metric_value     = "$${nivel}"
    metric_unit      = "None"
  }

  depends_on = [aws_iam_role_policy.puede_medir]
}
