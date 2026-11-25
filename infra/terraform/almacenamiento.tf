# La clase 6: lo que describe infra/clase6.yaml (Tabla, Bucket, RolRegla,
# ReglaGuardar), con los nombres de la plantilla y NombreObjeto = test-1.
#
# Una diferencia: la plantilla guarda TODOS los dispositivos (sin WHERE).
# Aquí solo los test*. La regla de alarmas filtra mensajes; esta filtra
# dispositivos: de test_1 se guarda todo.

resource "aws_dynamodb_table" "telemetria" {
  name           = "${local.prefijo}-telemetria"
  billing_mode   = "PROVISIONED" # dentro del Free Tier; bajo demanda no lo está
  read_capacity  = 1
  write_capacity = 1
  hash_key       = "dispositivo" # DE QUIÉN es la fila
  range_key      = "momento"     # CUÁNDO

  attribute {
    name = "dispositivo"
    type = "S"
  }

  attribute {
    name = "momento"
    type = "S" # por eso la regla usa parse_time: timestamp() es un número
  }
}

resource "aws_s3_bucket" "telemetria" {
  bucket = "${local.prefijo}-telemetria-${var.cuenta_aws}"
}

resource "aws_s3_bucket_public_access_block" "telemetria" {
  bucket = aws_s3_bucket.telemetria.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_iam_role" "regla_guardar" {
  name = "${local.prefijo}-rol-regla-guardar"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "iot.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Solo escribir, y solo en esa tabla y ese bucket.
resource "aws_iam_role_policy" "puede_guardar" {
  name = "puede-guardar"
  role = aws_iam_role.regla_guardar.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "dynamodb:PutItem"
        Resource = aws_dynamodb_table.telemetria.arn
      },
      {
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "${aws_s3_bucket.telemetria.arn}/*"
      },
    ]
  })
}

resource "aws_iot_topic_rule" "guardar" {
  name        = "${replace(local.prefijo, "-", "_")}_guardar"
  description = "Guarda cada mensaje de los equipos test* en la tabla y en el bucket."
  enabled     = true
  sql_version = "2016-03-23"
  sql         = "SELECT *, topic(3) AS dispositivo, parse_time(\"yyyy-MM-dd'T'HH:mm:ss.SSS'Z'\", timestamp()) AS momento FROM 'fablab/planta1/+/telemetria' WHERE startswith(topic(3), 'test')"

  # DynamoDBv2 escribe cada campo del mensaje en su propia columna.
  dynamodbv2 {
    role_arn = aws_iam_role.regla_guardar.arn
    put_item {
      table_name = aws_dynamodb_table.telemetria.name
    }
  }

  # $${...} llega a AWS como ${...}: es una plantilla de la regla, no de
  # Terraform. Queda test_1/2026/11/25/<uuid>.json
  s3 {
    role_arn    = aws_iam_role.regla_guardar.arn
    bucket_name = aws_s3_bucket.telemetria.bucket
    key         = "$${topic(3)}/$${parse_time('yyyy/MM/dd', timestamp())}/$${newuuid()}.json"
  }

  depends_on = [aws_iam_role_policy.puede_guardar]
}
