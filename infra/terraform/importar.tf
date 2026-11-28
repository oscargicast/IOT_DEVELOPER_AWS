# Lo que ya existe en la cuenta entra aquí. Importar NO crea ni cambia nada
# en AWS: solo le dice a Terraform «esto ya está, anótalo». Los bloques se
# quedan: una vez importado, volver a leerlos no hace nada.
#
# La cadena de alarmas de la clase 5 también entró por aquí, y el 2026-11-28
# salió: ver clase5_a_mano.tf.

# --- El dispositivo (clase 3 y 4)
import {
  to = aws_iot_thing.dispositivo
  id = "test_1"
}
import {
  to = aws_iot_policy.dispositivo
  id = "test_1-Policy"
}
