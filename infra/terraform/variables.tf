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
  default     = 90
  description = "A partir de qué nivel la función manda el aviso (NivelDeAlarma en la plantilla del profesor)."
}

variable "espera_minutos" {
  type        = number
  default     = 30
  description = "Tras un aviso, cuánto esperar antes de volver a avisar del mismo dispositivo."
}
