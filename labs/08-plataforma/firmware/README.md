# El firmware de las placas

Es lo que corre dentro del ESP32 y lo que gestiona la pestaña **Flota** de la
plataforma. Hace dos cosas:

1. **Aprovisionarse.** Sale de fábrica con un certificado genérico, dice su
   MAC, y si está registrada en la plataforma recibe el suyo propio.
2. **Actualizarse por OTA.** Cuando subes un `.bin` desde la plataforma, lo
   descarga, comprueba que llegó entero, lo instala, reinicia, y **solo
   entonces** dice que salió bien.

Arduino sobre PlatformIO. El código está en
[`flota_esp32/flota_esp32.ino`](flota_esp32/flota_esp32.ino) y está comentado
para leerse.

## ¿Qué placa tengo?

PlatformIO tiene un entorno por cada familia, y **no son intercambiables**:

| Entorno | Para | Ojo |
|---|---|---|
| `esp32dev` *(por defecto)* | ESP32 clásico: Dev Module, NodeMCU-32S, ESP-WROOM-32 | Si tu placa se vende como «ESP32-S», es esta |
| `esp32s2` | ESP32-**S2** | Es **otro chip**, no un ESP32 con otro nombre. Compila, pero **no se ha probado en una placa real** |
| `esp32s3` | ESP32-**S3** (DevKitC-1 y parecidas) | Otro chip más. Por su USB nativo sale como «USB JTAG/serial debug unit» |
| `xiao_esp32c6` | Seeed XIAO ESP32-C6 | |

«ESP32-S», «ESP-32S» y «ESP32-S2» se confunden mucho, y no tienen nada que
ver. Para no adivinar, **pregúntale al chip**:

```powershell
python -m esptool --port COM3 chip_id
```

Te dice `Chip is ESP32-D0WD-V3` (clásico), `ESP32-S2`, `ESP32-C6`… Cambia
`COM3` por tu puerto (`pio device list` te lo dice).

## Paso a paso

### 1. El certificado genérico: de dónde sale

Todas las placas llevan **el mismo certificado**, y solo sirve para pedir
identidad: su política no le deja publicar, ni leer un shadow, ni nada más.

**No se descarga de ningún sitio.** Lo crea la fábrica, **una sola vez por
cuenta de AWS**, porque AWS entrega su llave privada en el momento de crearlo y
**no la guarda**: si no la apuntas entonces, no se puede volver a bajar.

```powershell
cd labs\09-flota-y-ota
```

```powershell
docker compose run --rm fabrica python fabrica.py generico
```

Queda en `labs/09-flota-y-ota/certificados/generico.cert.pem` y
`generico.private.key`. La pestaña Flota te dice si tu cuenta ya tiene uno
(«¿De dónde sale el certificado genérico del firmware?»).

> **Cada alumno crea el suyo, en su cuenta.** Un certificado de una cuenta no
> vale en otra: el genérico del profesor no sirve para las placas de nadie más.

### 2. Meterlo en el firmware

```powershell
docker compose run --rm fabrica python generar_secretos.py
```

Genera `flota_esp32/secretos.h` con el endpoint de tu cuenta, el prefijo de la
flota, el certificado raíz de Amazon y el genérico. Fíjate en lo que **no**
lleva: ningún certificado propio ni ninguna MAC. Por eso **el mismo archivo
vale para todas las placas**; es lo que permite fabricar en serie.

Ábrelo y escribe tu WiFi (`SECRETO_WIFI_SSID` y `SECRETO_WIFI_PASSWORD`). Si
vuelves a generarlo, el script conserva tu WiFi. No se sube a git.

> **El WiFi tiene que ser de 2,4 GHz.** Un ESP32 no ve las redes de 5 GHz, y
> muchos routers y móviles las emiten en esa banda por defecto. Si la placa no
> conecta, lo dice por el puerto serie, con las redes que sí ve.

### 3. Compilar y subir

Desde esta carpeta (`labs/08-plataforma/firmware`):

```powershell
pio run -t upload
```

Para otra placa, `-e esp32s2`, `-e esp32s3` o `-e xiao_esp32c6`.

```powershell
pio device monitor
```

Verás algo así:

```
WiFi "tu-red"... conectado
Soy d4d4da0fe0f8 y no tengo certificado propio. Me conecto con el genérico.
```

### 4. Registrar la placa

Esa MAC es la que tienes que registrar. En la plataforma, pestaña **Flota**,
escríbela en «Registrar una placa». Si la placa ya pidió identidad antes de que
la registraras, aparece sola en «Intentaron entrar sin estar registradas», con
un botón.

La placa lo vuelve a intentar sola cada **2 minutos**, así que en cuanto la
registres entra. Si no quieres esperar, reiníciala (botón EN/RESET). Ahora sí:

```
  1/2 certificado firmado (aún NO sirve: falta registrarme)
  2/2 registrada como esp32-d4d4da0fe0f8. Certificado guardado. Reinicio.
Arranco como esp32-d4d4da0fe0f8 con firmware 1.0.0
```

En la plataforma pasa a **Aprovisionada**.

### 5. Actualizarla por OTA

1. Cambia `VERSION_FIRMWARE` al principio del `.ino` (por ejemplo a `1.1.0`).
2. Compila **sin subir**: `pio run`.
3. En la pestaña Flota, en la fila de la placa: elige
   `.pio/build/<entorno>/firmware.bin`, escribe `1.1.0` y pulsa **Actualizar**.

La plataforma comprueba que el archivo sea una imagen de ESP32 antes de
subirlo. La columna OTA va de **En cola** a **Actualizada a 1.1.0**.

> **El `.bin` tiene que ser del mismo entorno que la placa.** El de un ESP32
> clásico no sirve en un S2. La placa lo detecta al comprobar la imagen, deja
> el trabajo en **Falló** y sigue con el firmware que tenía.

## Si algo falla

**Se queda en `WiFi......`** La placa lo dice a los 20 segundos: si no ve la red
(¿encendida? ¿2,4 GHz?) o si la ve pero no la deja entrar (la clave). Y lista las
redes que ve, para que compruebes que la tuya está.

**`2/2 RECHAZADA: Access Denied`.** El portero dijo que no: la MAC no está
registrada, o ya se aprovisionó antes. La pestaña Flota distingue las dos.

**Quiero que vuelva a aprovisionarse.** Mantén pulsado el botón BOOT mientras
arranca: borra su certificado propio. Y en `labs/09-flota-y-ota`:
`fabrica.py rehabilitar <mac>`, porque en la tabla su MAC sigue marcada como
usada.

**La OTA se queda «En cola».** El trabajo existe, pero la placa no lo ha
recogido: está apagada, o todavía conectándose. Con un WiFi flojo, conectar a
AWS puede tardar **más de dos minutos** (se vio con la red del laboratorio, a
−67 dBm). Cuando conecte, lo recoge sola.

**La OTA tarda.** Son casi 1 MB. Con ese mismo WiFi flojo fueron **unos dos
minutos**. Si la conexión se corta o se estanca a mitad, la placa **reanuda
donde se quedó** en vez de empezar de nuevo, y por el puerto serie va diciendo
cuántos bytes lleva.

**La OTA falla con «HTTP 403».** La URL de descarga dura una hora. Si la placa
estaba apagada más tiempo, pide la OTA otra vez.

**La OTA falla con «descarga incompleta».** Se cortó y no pudo reanudarse
(seis intentos). Es la red, no el archivo: vuelve a pedirla con mejor señal.

## Cuánto ocupa

| Entorno | De su partición |
|---|---|
| `esp32dev` | 72,6 % |
| `esp32s2` | 69,2 % |
| `esp32s3` | 68,7 % |
| `xiao_esp32c6` | 85,1 % |

La partición es **la mitad de la flash**: la otra mitad es el hueco donde se
escribe el firmware nuevo mientras el viejo sigue corriendo. Por eso una OTA no
deja la placa inservible si se corta a medias.

## Qué se ha probado, y en qué

| | Probado |
|---|---|
| `esp32dev` | **En una placa real** (ESP32-D0WD-V3): aprovisionamiento por MAC, y una OTA de `1.0.0` a `1.0.1` completa, con la confirmación tras reiniciar |
| `esp32s2` | Solo compila. **No se ha probado en un S2 real** |
| `esp32s3` | Compila. Aún no se ha probado en un S3 real |
| `xiao_esp32c6` | Compila; la versión anterior del sketch llegó a probarse con el simulador, no en la placa |

Esa OTA real necesitó **tres intentos**, y los dos fallos son la razón de que el
código sea como es: el primero se agotó con `HTTP -11` (plazos de 5 segundos,
demasiado cortos para un WiFi flojo), y el segundo acabó en «sha256 no
coincide», muy probablemente por llegar incompleto. De ahí salieron los plazos
largos, la reanudación y el aviso de «descarga incompleta».
