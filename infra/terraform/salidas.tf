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
