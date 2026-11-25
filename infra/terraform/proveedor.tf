# El profile NO va aquí: se pasa al ejecutar (AWS_PROFILE=oscar terraform plan).
# allowed_account_ids hace que Terraform se niegue a tocar cualquier otra
# cuenta, aunque el profile apunte a otra por error.
provider "aws" {
  region              = var.region
  allowed_account_ids = [var.cuenta_aws]
}

# La dirección MQTT de la cuenta. Nadie la crea: AWS la asigna por cuenta y
# región. Es el AWS_IOT_ENDPOINT del .env de los laboratorios.
data "aws_iot_endpoint" "datos" {
  endpoint_type = "iot:Data-ATS"
}
