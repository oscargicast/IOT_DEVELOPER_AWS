variable "region" {
  type    = string
  default = "us-east-1"
}

variable "cuenta_aws" {
  type        = string
  description = "Número de la cuenta. Terraform se niega a trabajar en cualquier otra."
}

variable "correo_alarmas" {
  type        = string
  sensitive   = true
  description = "El correo ya suscrito al tema de alarmas. Si no coincide, Terraform querría recrear la suscripción."
}

variable "nivel_de_alarma" {
  type        = number
  default     = 80
  description = "Nivel por encima del cual hay alarma. Lo usan la regla test_1_alarmas (WHERE) y la función (NivelDeAlarma en la plantilla del profesor)."
}

variable "temp_de_alarma" {
  type        = number
  default     = 30
  description = "Temperatura por encima de la cual hay alarma. Lo usa la regla test_1_alarmas (WHERE)."
}

variable "espera_minutos" {
  type        = number
  default     = 30
  description = "Tras un aviso, cuánto esperar antes de volver a avisar del mismo dispositivo."
}
