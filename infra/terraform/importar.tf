# Lo que ya existe en la cuenta entra aquí. Importar NO crea ni cambia nada
# en AWS: solo le dice a Terraform «esto ya está, anótalo». Los bloques se
# quedan: una vez importado, volver a leerlos no hace nada.

locals {
  politica_regla = "arn:aws:iam::${var.cuenta_aws}:policy/service-role/aws-iot-rule-alarmas_a_otro_topic-action-1-role-rol-regla-iot"
  politica_logs  = "arn:aws:iam::${var.cuenta_aws}:policy/service-role/AWSLambdaBasicExecutionRole-7abdf30a-9195-45cf-9c5a-518b9d7febec"
  tema_alarmas   = "arn:aws:sns:${var.region}:${var.cuenta_aws}:alarmas-tanque"
}

# --- El dispositivo (clase 3 y 4)
import {
  to = aws_iot_thing.dispositivo
  id = "test_1"
}
import {
  to = aws_iot_policy.dispositivo
  id = "test_1-Policy"
}

# --- La regla de alarmas y su rol (clase 5)
import {
  to = aws_iot_topic_rule.alarmas
  id = "alarmas_a_otro_topic"
}
import {
  to = aws_iam_role.regla_republicar
  id = "rol-regla-iot"
}
import {
  to = aws_iam_policy.regla_republicar
  id = local.politica_regla
}
import {
  to = aws_iam_role_policy_attachment.regla_republicar
  id = "rol-regla-iot/${local.politica_regla}"
}

# --- La función, su rol, sus registros y el permiso que la regla necesita
import {
  to = aws_lambda_function.alarma
  id = "alarma_tanque_v2"
}
import {
  to = aws_iam_role.alarma
  id = "alarma_tanque_v2-role-45mrnbhh"
}
import {
  to = aws_iam_policy.alarma_logs
  id = local.politica_logs
}
import {
  to = aws_iam_role_policy_attachment.alarma_logs
  id = "alarma_tanque_v2-role-45mrnbhh/${local.politica_logs}"
}
import {
  to = aws_cloudwatch_log_group.alarma
  id = "/aws/lambda/alarma_tanque_v2"
}
import {
  to = aws_lambda_permission.regla_invoca_alarma
  id = "alarma_tanque_v2/alarmas_a_otro_topic"
}

# --- El tema de correo y tu suscripción
import {
  to = aws_sns_topic.alarmas
  id = local.tema_alarmas
}
import {
  to = aws_sns_topic_subscription.correo
  id = "${local.tema_alarmas}:fb71cf6c-1996-4b7c-a130-8d10c4b70c88"
}
