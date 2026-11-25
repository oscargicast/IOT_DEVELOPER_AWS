output "endpoint_iot" {
  description = "La dirección MQTT de la cuenta (AWS_IOT_ENDPOINT en el .env)."
  value       = data.aws_iot_endpoint.datos.endpoint_address
}

output "tabla_telemetria" {
  description = "Ponlo en TABLA, en el .env del laboratorio 06."
  value       = aws_dynamodb_table.telemetria.name
}

output "bucket_telemetria" {
  description = "Ponlo en BUCKET, en el .env del laboratorio 06."
  value       = aws_s3_bucket.telemetria.bucket
}

output "tabla_avisos" {
  description = "Una fila por dispositivo: cuándo se le avisó por última vez."
  value       = aws_dynamodb_table.avisos.name
}

output "direccion_api" {
  description = "Pégala en el panel del laboratorio 07 (http://localhost:8082)."
  value       = aws_lambda_function_url.api.function_url
}

output "probar_api" {
  description = "Para ver que la API responde, sin salir de la terminal."
  value       = "curl '${aws_lambda_function_url.api.function_url}?accion=resumen&dispositivo=${local.dispositivo}'"
}

output "metrica" {
  description = "Búscala en CloudWatch → Métricas."
  value       = "FabLab/Tanques · ${local.dispositivo}-nivel"
}
