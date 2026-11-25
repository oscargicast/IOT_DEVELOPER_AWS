# El dispositivo de las clases 3 y 4. En la plantilla del profesor son
# Objeto y PoliticaDispositivo; aquí se importan, no se crean.
#
# Solo test_1. esp32_1, su política y los certificados quedan fuera de
# Terraform: si un atributo no coincidiera, Terraform querría recrearlos y el
# dispositivo se quedaría sin conexión.

locals {
  dispositivo = "test_1"
  # S3 no acepta "_" en los nombres: los recursos nuevos usan guiones, como
  # la plantilla del profesor (NombreObjeto solo admite [a-z0-9-]).
  prefijo = "test-1"
}

resource "aws_iot_thing" "dispositivo" {
  name = local.dispositivo

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_iot_policy" "dispositivo" {
  name = "${local.dispositivo}-Policy"

  # $${...} llega a AWS como ${...}: es la variable de la política IoT, no
  # una de Terraform. Sin el $ doble, Terraform intentaría resolverla.
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ConectarseSoloConSuPropioNombre"
        Effect   = "Allow"
        Action   = "iot:Connect"
        Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:client/$${iot:Connection.Thing.ThingName}"
      },
      {
        Sid      = "PublicarEnLosTopicsDelCurso"
        Effect   = "Allow"
        Action   = ["iot:Publish", "iot:Receive"]
        Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:topic/fablab/planta1/*"
      },
      {
        Sid      = "SuscribirseALosTopicsDelCurso"
        Effect   = "Allow"
        Action   = "iot:Subscribe"
        Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:topicfilter/fablab/planta1/*"
      },
      {
        Sid      = "UsarSuPropioShadow"
        Effect   = "Allow"
        Action   = ["iot:Publish", "iot:Receive"]
        Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:topic/$aws/things/$${iot:Connection.Thing.ThingName}/shadow/*"
      },
      {
        Sid      = "EscucharLasRespuestasDeSuPropioShadow"
        Effect   = "Allow"
        Action   = "iot:Subscribe"
        Resource = "arn:aws:iot:${var.region}:${var.cuenta_aws}:topicfilter/$aws/things/$${iot:Connection.Thing.ThingName}/shadow/*"
      },
    ]
  })

  lifecycle {
    prevent_destroy = true
  }
}
