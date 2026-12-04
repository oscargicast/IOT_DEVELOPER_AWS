# Laboratorio 09 · Una flota de verdad

Hasta ahora cada placa tenía **su** certificado, creado a mano en la consola
y copiado dentro. Con una placa vale. Con quinientas, no: alguien tendría que
crear quinientos certificados y grabar cada uno en su placa, sin equivocarse
de placa ni una vez.

Hoy se hace como en una fábrica:

1. **Todas las placas salen con el mismo certificado**, uno genérico que solo
   sirve para una cosa: pedir identidad.
2. La primera vez que se encienden, **dicen su MAC**. AWS la busca en una
   tabla de placas autorizadas, y solo si está ahí crea el objeto y le firma
   **su propio certificado**. La placa lo guarda y ya no vuelve a usar el
   genérico.
3. Desde entonces, cambiar un campo de esa misma tabla le manda **una
   actualización de firmware por el aire (OTA)**, que la placa descarga,
   comprueba, instala y confirma sola.

```
   APROVISIONAMIENTO (una vez)

   ESP32 de fábrica ──► Fleet Provisioning ──► Lambda «portero» ──► tabla
   cert genérico          (IoT Core)            ¿MAC autorizada?    de placas
        ▲                     │
        └── cert propio ◄── crea el objeto + firma el certificado


   OTA (cada actualización)

   tú cambias firmware_deseado ──► Stream ──► Lambda de OTA ──► IoT Job
                                                                   │
   ESP32 ◄── URL firmada (1 h) ◄───────────────────────────────────┘
     └──► descarga el .bin de S3 ─► comprueba sha256 ─► flashea ─► reinicia ─► SUCCEEDED
```

Hay dos papeles, y **no se mezclan**:

| | Qué tiene | Qué hace |
|---|---|---|
| **La fábrica** (`fabrica.py`) | Tus claves de AWS (IAM) | Crea el certificado genérico, da de alta MAC, sube firmware, pide OTA |
| **La placa** (`dispositivo.py` o el ESP32) | Solo certificados. **Ninguna clave de AWS** | Pide identidad, trabaja, se actualiza |

Es la misma separación de identidades de la clase 4, llevada al extremo.

---

## 0. Desplegar

**Si ya desplegaste `infra/laboratorio.yaml`, no hace falta nada:** la flota
viene dentro, con el nombre `<tu-equipo>-flota-…`. Pon en tu `.env`
`PREFIJO=<tu-equipo>-flota`.

Si quieres solo la flota, para la clase, hay una plantilla con únicamente
esta parte. Crea 15 recursos: la tabla, el bucket de firmware, las dos
políticas, el grupo, la plantilla de aprovisionamiento, las dos Lambda, sus
roles y el rol con el que escribe la plataforma de la clase 8.

```powershell
aws cloudformation deploy --template-file infra/flota.yaml --stack-name flota --capabilities CAPABILITY_NAMED_IAM --region us-east-1 --profile oscar
```

Desde la raíz del repositorio. Cada bloque de la plantilla lleva su porqué
comentado: [`infra/flota.yaml`](../../infra/flota.yaml).

> **También desde la plataforma.** La pestaña **Flota** de la clase 8 hace lo
> mismo que `fabrica.py alta`, `ota` y `lista`, con botones y con los estados
> en pantalla. Este laboratorio sigue siendo donde están la placa simulada y el
> sketch del ESP32.

## 1. Configurar

En esta carpeta:

```powershell
Copy-Item .env.example .env
```

Y rellena `AWS_IOT_ENDPOINT` (el mismo de la clase 3). Si no lo tienes:

```powershell
aws iot describe-endpoint --endpoint-type iot:Data-ATS --profile oscar --region us-east-1
```

## 2. La fábrica crea el certificado genérico

```powershell
docker compose run --rm fabrica python fabrica.py generico
```

Queda en `certificados/generico.*`. Es el que llevarán **todas** las placas.

## 3. Una placa sin permiso

Antes de darla de alta, enciéndela. Tiene que fallar, y conviene verlo:

```powershell
docker compose run --rm dispositivo
```

```
Soy a4cf12b3c4d5 y no tengo certificado propio. Me conecto con el genérico.
  1/2 certificado firmado: c8ce578e22a9…  (aún NO sirve: falta registrarme)
  2/2 RECHAZADA: Access Denied
```

Fíjate en que **el paso 1 sí funcionó**. Firmar la llave ocurre antes de que
nadie mire la MAC. Lo que la para es el paso 2: el portero dijo que no.

## 4. Darla de alta, y que entre

```powershell
docker compose run --rm fabrica python fabrica.py alta a4:cf:12:b3:c4:d5 "mi primera placa"
```

```powershell
docker compose run --rm dispositivo
```

```
  1/2 certificado firmado: …
  2/2 registrada como «esp32-a4cf12b3c4d5». Certificado guardado en mi flash.

Arranco como esp32-a4cf12b3c4d5 con firmware 1.0.0.
  tx {"nivel":54.1,"temp":23.7,"firmware":"1.0.0","ts":1796067704.3}
```

Déjala corriendo. En otra terminal:

```powershell
docker compose run --rm fabrica python fabrica.py lista
```

```
MAC           estado         lleva     deseado   objeto
a4cf12b3c4d5  aprovisionado  1.0.0     —         esp32-a4cf12b3c4d5
```

La columna **lleva** no sale de la tabla: sale del **shadow** de la placa. La
tabla guarda lo que quieres; el shadow, lo que la placa tiene de verdad.

Y su telemetría ya está entrando en la tabla de la clase 6, sin tocar nada:
la regla de guardar escucha `fablab/planta1/+/telemetria`, y la placa nueva
publica ahí.

## 5. La OTA

Una OTA cambia el **programa** de la placa. En un ESP32 el programa es el
`.bin`; en la simulada es [`firmware_simulado.py`](firmware_simulado.py), y
su `medir()` decide qué se manda. El que viene cambia `nivel` y `temp` por
`nivel1` y `temp2`, para que la OTA se note en la telemetría.

Súbelo como versión 1.1.0:

```powershell
docker compose run --rm fabrica python fabrica.py subir firmware_simulado.py 1.1.0
```

Y pídela. Esto **solo escribe un campo en la tabla**; no llama a nada más:

```powershell
docker compose run --rm fabrica python fabrica.py ota a4:cf:12:b3:c4:d5 1.1.0
```

En la terminal de la placa, en unos segundos:

```
  OTA recibida: 1.0.0 → 1.1.0
  descargados 897 bytes · sha256 correcto · firmware válido
  flasheado. Reinicio para arrancar con el nuevo…

--- reinicio ---

Arranco como esp32-a4cf12b3c4d5 con firmware 1.1.0.
  OTA ota-a4cf12b3c4d5-1_1_0-1796067704 confirmada: SUCCEEDED
  tx {"nivel1":48.3,"temp2":21.9,"firmware":"1.1.0","ts":1796067720.4}
```

Fíjate en **cuándo** dice que salió bien: después de reiniciar, no antes.
Confirmar antes sería mentir: el firmware nuevo podría no arrancar.

> **Las claves nuevas no las ve nadie más.** Las reglas de las clases 5 a 7
> leen `nivel` y `temp`: con `nivel1` y `temp2` la telemetría sigue llegando
> a AWS, pero las alarmas y las métricas ya no la cuentan. Para volver, deja
> `medir()` como estaba y súbelo como 1.2.0.

**Un firmware que no lo es, no se instala.** `fabrica.py subir-prueba 1.3.0`
sube bytes al azar. La placa los descarga, la huella cuadra, pero al
comprobar si es un firmware suyo ve que no: deja el trabajo en `FAILED` y
sigue con el que tenía. Un ESP32 de verdad hace lo mismo.

```powershell
docker compose run --rm fabrica python fabrica.py trabajos a4:cf:12:b3:c4:d5
```

## 6. Con un ESP32 de verdad

El firmware de la placa **vive en la clase 8**, porque es lo que gestiona la
plataforma: allí registras su MAC y le subes sus `.bin`. Los pasos completos
están en
[`labs/08-plataforma/firmware`](../08-plataforma/firmware/README.md).

Lo único que sale de este laboratorio es el **certificado genérico** y el
`secretos.h` que lo lleva dentro:

```powershell
docker compose run --rm fabrica python fabrica.py generico
```

```powershell
docker compose run --rm fabrica python generar_secretos.py
```

El primero se ejecuta **una vez por cuenta**; el segundo, cada vez que
quieras regenerar el `secretos.h` del firmware.

> El firmware de `subir-prueba` **no** es una imagen de ESP32. Una placa de
> verdad lo descarga, ve que no lo es, y deja el trabajo en `FAILED` sin
> tocar lo que tenía. Está bien que falle: es la prueba de que comprueba lo
> que instala.

---

## La lección de seguridad

**El certificado genérico es el punto débil.** Está en todas las placas: hay
que dar por hecho que alguien lo sacará de una. Por eso su política no deja
hacer nada salvo pedir identidad. Con él no se publica, no se lee un shadow,
no se escucha a nadie. Solo se llama a la puerta.

**La MAC identifica, pero no autentica.** Se puede copiar. Por eso el portero
la marca como `aprovisionado` en la misma operación en que la acepta, y un
segundo intento con la misma MAC se rechaza. Quien copie una MAC, como mucho,
llega tarde.

**La llave privada nace en la placa.** A AWS solo le llega la petición de
firma (CSR). Nadie más que la placa la ha visto nunca, ni siquiera tú.

**La política de trabajo es más estrecha que la de laboratorio.yaml.** Allí
una placa podía publicar en el topic de otra; aquí, cada una solo toca lo
suyo. Con una flota, eso no es opcional.

**Lo que falta para producción**, y no montamos: **firmar el firmware**
(AWS Signer). Hoy la placa comprueba que el `.bin` llegó entero (sha256), pero
no que lo hiciste tú. Si alguien con acceso al bucket cambiara el archivo y su
huella, la placa lo instalaría.

---

## Si algo falla

**«Access Denied» al aprovisionar.** Puede ser el portero diciendo que no (lo
normal) o la política genérica no dejando llegar a él. Se distinguen mirando si
la Lambda se ejecutó:

```powershell
aws logs tail /aws/lambda/flota-validar-mac --since 10m --profile oscar --region us-east-1
```

Si sale `RECHAZO-DESCONOCIDA <mac>`, es el portero y esa MAC no está en la
tabla (¿un dígito mal al registrarla?). Si sale `RECHAZO-YA-USADA <mac>`, la
MAC ya se aprovisionó antes. Si no sale nada, es la política.

Las dos cosas las enseña también la pestaña **Flota** de la plataforma: las
MAC desconocidas en «Intentaron entrar sin estar registradas», y las ya usadas
en la fila de su placa.

**Pedí la OTA y no pasa nada.** `fabrica.py ota` comprueba que el `.bin`
existe antes de pedirla, así que eso no debería pasarte. Si escribiste el
campo a mano en la consola, ten en cuenta que **poner el mismo valor que ya
tenía no es un cambio**: el Stream no se entera. `fabrica.py ota` lo resuelve
solo; a mano, cambia a otra versión.

**Volví a encender una placa ya aprovisionada después de borrarle la memoria,
y la rechazan.** Es lo que tiene que pasar: la MAC ya se usó. Si es tuya:

```powershell
docker compose run --rm fabrica python fabrica.py rehabilitar <mac>
```

**Se acumulan certificados en «PENDING_ACTIVATION».** Los deja cada intento
rechazado (el paso 1 ocurre antes del portero). No sirven para conectarse.

```powershell
docker compose run --rm fabrica python fabrica.py limpiar
```

**La OTA falla con «HTTP 403».** La URL firmada dura una hora. Si la placa
estaba apagada más tiempo, pide la OTA otra vez.

## Lo que cuesta

Lambda y DynamoDB Streams: **siempre gratis** a esta escala. IoT Jobs cobra
**0,003 USD por placa y actualización**: treinta placas actualizadas tres
veces son 0,27 USD. El resto son céntimos.

## Para borrar

```powershell
aws s3 rm s3://flota-firmware-<tu-cuenta> --recursive --profile oscar
```

```powershell
aws cloudformation delete-stack --stack-name flota --profile oscar --region us-east-1
```

El bucket hay que vaciarlo antes: CloudFormation no borra un bucket con cosas.
Los objetos `esp32-*` y sus certificados no los creó CloudFormation, sino la
plantilla de aprovisionamiento, así que **no se borran con la pila**: quítalos
en la consola de IoT Core, o déjalos, que no cuestan nada.
