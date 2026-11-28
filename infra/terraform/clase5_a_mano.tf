# La cadena de alarmas que se montó a mano en la clase 5, antes de la
# plantilla: alarmas_a_otro_topic → alarma_tanque_v2 → alarmas-tanque.
# Desde el 2026-11-28 la sustituye la de alarmas.tf, con los nombres de
# laboratorio.yaml.
#
# Terraform la importó, desactivó la regla y aquí la suelta: `destroy = false`
# la saca del state SIN borrarla de AWS. Sigue en la cuenta, con la regla
# desactivada, por si hay que volver atrás:
#
#   aws iot enable-topic-rule --rule-name alarmas_a_otro_topic --profile oscar
#
# y enabled = false en aws_iot_topic_rule.regla_alarmas (si no, dos correos).

removed {
  from = aws_iot_topic_rule.alarmas
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_role.regla_republicar
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_policy.regla_republicar
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_role_policy_attachment.regla_republicar
  lifecycle { destroy = false }
}
removed {
  from = aws_lambda_function.alarma
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_role.alarma
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_policy.alarma_logs
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_role_policy_attachment.alarma_logs
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_role_policy.puede_avisar
  lifecycle { destroy = false }
}
removed {
  from = aws_iam_role_policy.recuerda_avisos
  lifecycle { destroy = false }
}
removed {
  from = aws_cloudwatch_log_group.alarma
  lifecycle { destroy = false }
}
removed {
  from = aws_lambda_permission.regla_invoca_alarma
  lifecycle { destroy = false }
}
removed {
  from = aws_sns_topic.alarmas
  lifecycle { destroy = false }
}
removed {
  from = aws_sns_topic_subscription.correo
  lifecycle { destroy = false }
}
