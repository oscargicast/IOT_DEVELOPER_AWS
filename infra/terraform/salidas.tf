output "endpoint_iot" {
  description = "La dirección MQTT de la cuenta (AWS_IOT_ENDPOINT en el .env)."
  value       = data.aws_iot_endpoint.datos.endpoint_address
}
