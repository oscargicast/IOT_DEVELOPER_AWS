# Clase 8 · Tu sistema, entero

Ocho clases construyendo piezas sueltas. Esta herramienta las junta en una
pantalla para que veas **el conjunto**, y sobre todo para que veas **cómo se
sostiene**: qué autoriza cada flecha, qué línea de YAML creó cada caja y qué
hay de verdad en tu cuenta ahora mismo.

## Para levantarlo

**1. Di quién eres.** Copia el archivo de ejemplo y pon tu nombre de equipo:

```powershell
Copy-Item .env.example .env
```

En macOS o Linux, `cp .env.example .env`.

Dentro, `DISPOSITIVO_ID` es **el mismo nombre de siempre**: el que pusiste en
`NombreObjeto` al desplegar la plantilla, y el que lleva tu dispositivo en su
propio `.env`. De ese nombre salen todos los demás:

```
objeto     mi-dispositivo
tabla      mi-dispositivo-telemetria
bucket     mi-dispositivo-telemetria-<tu número de cuenta>
tema SNS   mi-dispositivo-alarmas
lambdas    mi-dispositivo-alarma  ·  mi-dispositivo-api
reglas     mi_dispositivo_guardar  ·  _alarmas  ·  _metricas
flota      mi-dispositivo-flota-dispositivos  ·  -flota-firmware-<cuenta>  ·  …
```

> Si desplegaste la flota aparte, con `infra/flota.yaml` en vez de
> `laboratorio.yaml`, pon también `FLOTA_PREFIJO=flota` (o el prefijo que
> usaras): sus recursos no llevan tu nombre de equipo delante.

> **Este paso no es opcional.** Si el nombre no coincide con el que
> desplegaste, la plataforma busca recursos que no existen y te sale todo con
> cruces rojas aunque tu cuenta esté perfecta. Y si no encuentra ni la tabla,
> arranca en **modo demostración** con datos inventados: lo avisa arriba en
> naranja, pero es fácil no mirarlo y pensar que la herramienta es así.

**2. Levántalo.**

```bash
docker compose up
```

Y abre <http://localhost:8083>.

> Va en el **8083**: el 8080 es el simulador de reglas (clase 5), el 8081 el
> constructor de plantillas (clase 6) y el 8082 el panel (clase 7). Puedes
> tener los cuatro abiertos.

---

## Las cinco vistas

### Arquitectura

El dibujo de todo lo que montaste, y **se enciende solo**. Cuando tu
dispositivo publica, las flechas de esa rama parpadean durante un segundo.

Debajo de una raya discontinua va **la flota** del laboratorio 09: la placa de
fábrica, Fleet Provisioning, el portero, la tabla de placas, la Lambda de OTA,
IoT Jobs y el bucket de firmware. Está aparte porque es otra cosa: no es el
camino de un mensaje, sino cómo nacen y se actualizan las placas.

Lo importante es **qué rama no se enciende**. Si el nivel va bajo, la rama de
la alarma se queda apagada: ahí estás viendo un `WHERE` funcionar, no leyendo
sobre él.

### Los colores son los de AWS, y dicen algo

Cada caja lleva una banda con su **categoría**, pintada con el color oficial
que AWS le da en sus *Architecture Icons*. No es decoración: es la misma
señal que vas a ver en la consola, en la documentación y en cualquier
diagrama de arquitectura que te encuentres.

| Color | Categoría | Quién la lleva aquí | |
|---|---|---|---|
| 🟢 `#7AA116` | Internet of Things | IoT Core y sus tres reglas | oficial |
| 🟩 `#2D6A4F` | Storage | S3 | **derivado** |
| 🟣 `#C925D1` | Database | DynamoDB | oficial |
| 🟠 `#ED7100` | Compute | las dos Lambda | oficial |
| 🩷 `#E7157B` | Application Integration | SNS | oficial |
| 🟥 `#A4116B` | Management & Governance | CloudWatch | **derivado** |
| ⬜ `#5C6672` | — | tus dos cajas, que no son AWS | — |

**El color es de la categoría, no del servicio.** Eso explica lo que si no
parece una errata: el naranja no significa «Lambda», significa «Compute».
Una EC2 sería igual de naranja.

### Por qué dos colores están marcados como «derivado»

La paleta oficial **reutiliza colores entre categorías**. Tal cual, «Storage»
sale del mismo verde que «Internet of Things», y «Management & Governance»
del mismo rosa que «Application Integration». En un diagrama de referencia da
igual; proyectado en un aula, no: dos cajas distintas se leen como la misma
cosa.

Donde pasaba eso, la segunda categoría lleva **un tono más oscuro de su propio
color**. Sigue reconociéndose como de la familia, pero ya no se confunde. Son
los dos únicos valores que no vienen tal cual de AWS, y por eso están marcados
en la tabla.

Las reglas **sí** comparten el verde de IoT Core, y eso se queda así: no son un
servicio aparte, son una función de IoT Core. Por eso además van **de raya
discontinua**.

> La tabla está en `CATEGORIAS`, en `arquitectura.py`, y sale de
> `source/AWSCommon.puml` del repositorio `awslabs/aws-icons-for-plantuml`,
> que es donde AWS publica los valores del paquete oficial de iconos. En el
> CSS no hay ni un color de servicio escrito.

El mismo dibujo tiene **tres modos**:

| Modo | Qué enseña |
|---|---|
| **Qué pasa** | Las flechas con lo que viaja por ellas, y el parpadeo en vivo |
| **Qué lo autoriza** | Reetiqueta cada flecha con el permiso que la hace posible: el certificado X.509, el rol de IAM de cada regla, la política de recurso de la Lambda, y el «nadie» de la Function URL. Es la vista que explica por qué los tres tipos de identidad del curso no son lo mismo |
| **Qué se rompe** | Pinchas una caja, la quitas, y el dibujo marca qué deja de funcionar y qué solo se queda sin datos |

Ese tercer modo es el que más cuesta enseñar de otra forma, porque en un
dibujo normal **una flecha parece que existe porque sí**. Y distingue dos
cosas que no son lo mismo: *deja de funcionar* (rojo) y *se queda sin datos
nuevos, pero sigue en pie* (ámbar).

Los casos interesantes son los que no se adivinan:

- Quitas **DynamoDB** y la regla de guardar **no se cae entera**: su otra
  acción sigue escribiendo en S3. Una regla con dos acciones falla a medias.
- Quitas **S3** y la API sigue contestando «cómo está ahora»; solo falla la
  pregunta del día completo.
- Quitas la **regla de alarmas** y no se rompe nada: el sistema sigue
  guardando tan tranquilo. Simplemente nadie se entera de nada.

> El modelo de dependencias está escrito a mano en `arquitectura.py`, no
> deducido del grafo. Un algoritmo genérico del tipo «todo lo que cuelga de
> aquí se cae» se equivoca justo en esos tres casos, que son los que enseñan.

> **Esto no espía el broker.** Mira lo que llegó a la tabla. Cada fila es la
> prueba de que la cadena entera funcionó: publicó el dispositivo, lo recibió
> IoT Core, encajó la regla y se escribió. Por eso hay un par de segundos de
> retraso, y por eso es información de verdad y no una animación decorativa.

### Servicios

Las mismas cajas en forma de ficha. Cada una abre con tres pestañas:

| Pestaña | Qué te da |
|---|---|
| **Qué es** | El servicio en dos frases, cómo lo usamos nosotros, y **lo que cuesta** |
| **Cómo lo creamos** | El bloque de `infra/laboratorio.yaml` que lo crea, **con sus comentarios**. No es un ejemplo: es tu plantilla |
| **Cómo está ahora** | Leído de tu cuenta, en solo lectura: si existe, cuántas filas tiene, si la regla está activa |

### Datos

Las últimas lecturas y un resumen con umbral, con su gráfico y su tabla.
Fíjate en las columnas: **ninguna está declarada en la plantilla salvo las dos
claves**. Aparecieron porque el dispositivo las mandó.

### Flota

La flota del laboratorio 09, operada desde aquí: placas que salen de fábrica
con un certificado genérico, se identifican por su MAC para recibir el suyo, y
se actualizan solas por OTA.

**Registrar una placa.** Escribes su MAC (vale con dos puntos, con guiones o
sin nada) y queda autorizada para pedir su certificado **una sola vez**.

**Las placas**, una por fila, con dos estados que se actualizan solos cada
cinco segundos:

| Aprovisionamiento | Qué significa |
|---|---|
| Esperando a la placa | Registrada; todavía no se ha encendido |
| Aprovisionada | Recibió su certificado |
| Aprovisionada · intento rechazado | Alguien volvió a usar su MAC, y se le dijo que no |

| OTA | Qué significa |
|---|---|
| Pedida | Subido el `.bin`; la Lambda aún no ha creado el trabajo |
| En cola | El trabajo existe y la placa no lo ha recogido (¿está encendida?) |
| En curso | La placa está descargando o instalando |
| Actualizada a 1.2.0 | La placa confirmó **después de reiniciar** y su shadow dice esa versión |
| Falló | Con el motivo que dio la placa: «sha256 no coincide», «HTTP 403»… |
| Sin respuesta | Empezó y dejó de contestar diez minutos |

**Actualizar el firmware.** En la fila de la placa eliges el `.bin`, escribes
qué versión es y pulsas *Actualizar*. El `.bin` que hay que subir es el que
sale al compilar: `.pio/build/<placa>/firmware.bin`. La plataforma **comprueba
que sea una imagen de ESP32** antes de mandarlo (empieza por el byte `0xE9`),
así que si te equivocas de archivo te lo dice ahí, no en la placa.

**Intentaron entrar sin estar registradas.** Si una placa pide identidad con
una MAC que no está en la tabla, sale aquí durante una hora, con un botón para
registrarla. Es lo que necesitas cuando escribiste la MAC con un dígito mal.

> Lo que hace esta pestaña es lo mismo que `fabrica.py` del laboratorio 09,
> con botones. El simulador de placa sigue allí; el firmware del ESP32 está
> en [`firmware/`](firmware/README.md), con su paso a paso.

### Cuenta

Arriba, en qué cuenta y región estás, con qué usuario entra la plataforma y
cuál es tu topic. Si algo «no aparece», mira la región antes que nada: los
recursos de una región no se ven desde otra, y ese es el despiste número uno.

Debajo, **las direcciones que conviene guardar**. Son los datos que AWS te da
una sola vez —al final de un comando, o enterrados en una pantalla de la
consola— y que necesitas en la clase siguiente:

| | Para qué |
|---|---|
| Endpoint de datos de IoT Core | El broker. Va en el `.env` del dispositivo |
| Tema de SNS (ARN) | Lo que se pega en una política o en otro servicio |
| Dirección HTTPS de la API | La Function URL que se pega en el panel |
| Tabla de DynamoDB (ARN) | Lo que pide un rol al darle permiso de escritura |
| Bucket de S3 | El histórico |
| Roles de IAM de tus reglas | Leídos de las reglas, no deducidos del nombre |
| Endpoint de credenciales | **No hace falta aquí**, pero conviene no confundirlo |

Tres cosas que no son evidentes:

- **No hay nada guardado.** Se lee de tu cuenta cada vez que abres la pestaña,
  así que lo que sale es lo que hay, no lo que había cuando alguien lo apuntó.
- **Cada ficha trae el comando que lo saca.** A propósito: esta herramienta no
  va a estar el día que trabajes de verdad, y lo que tiene que quedarse es el
  comando.
- **Si falta, dice qué nombre buscó.** Un «no existe» a secas hace pensar que
  no creaste el recurso, cuando lo normal es que lo crearas a mano con otro
  nombre. Eso es deriva otra vez.

---

## La cruz roja no siempre es un fallo

La pestaña «cómo está ahora» busca los nombres **que dice la plantilla**. Si un
recurso existe pero lo creaste a mano en la consola con otro nombre, aquí sale
una cruz aunque funcione perfectamente.

Eso tiene nombre: **deriva**. Es la diferencia entre lo que tu arquitectura
*dice* y lo que tu cuenta *tiene*, y es exactamente el motivo por el que
conviene que todo salga de un archivo.

En la práctica te va a pasar con lo de las clases 3 a 5, que montaste a clics.

Y de paso es la herramienta de soporte: cuando alguien diga «a mí no me
funciona», abre esta vista y en cinco segundos ves en qué eslabón se rompió.

---

## Las credenciales

La plataforma **lee tu cuenta**, y desde la pestaña Flota **escribe** en
ella. Por eso conviene saber exactamente qué hace con tus claves:

- Monta `~/.aws` **en solo lectura** dentro del contenedor.
- Usa el perfil `curso`.
- **Las claves no bajan nunca al navegador.** La página le pregunta al
  servidor local, y el servidor habla con AWS. Es el mismo reparto que la
  Lambda de la clase 7, pero en tu laptop.
- **Para leer** usa tus credenciales, y solo hace llamadas de lectura:
  `describe`, `list`, `get`, `query`.
- **Para escribir NO usa tus credenciales.** Asume el rol
  `<prefijo>-rol-plataforma`, que solo puede hacer dos cosas: tocar filas de
  la tabla de la flota y dejar archivos en `firmware/` del bucket de firmware.
  No puede borrar, ni crear nada, ni tocar ningún otro recurso.

Lo último es a propósito, y es la misma idea de mínimo privilegio de todo el
curso. Escribir con tus credenciales de administrador sería darle a una página
web tu cuenta entera; con el rol, si la página tuviera un fallo, lo peor que
podría pasar es una fila de más en la tabla de la flota.

En Mac o Linux, cambia `${USERPROFILE}` por `${HOME}` en el `docker-compose.yml`.

---

## Si no hay cuenta, sigue funcionando

Si no encuentra credenciales, o la tabla no existe, arranca en **modo
demostración** con lecturas inventadas y lo dice con un aviso arriba. La
arquitectura y el YAML siguen siendo reales; lo único falso son los datos.

Es a propósito: el día que falle el wifi del aula, la clase continúa.

---

## Si no arranca

Los dos fallos de abajo no se adivinan mirando la pantalla, y los dos dan
síntomas que apuntan al sitio equivocado. Empieza siempre por distinguir
**«no carga nada»** de **«carga pero sale mal»**: son problemas distintos.

### No carga nada

El navegador dice que no puede acceder al sitio. Casi siempre es que el
contenedor no está vivo:

```bash
docker ps -a --filter name=plataforma-iot
```

Si pone `Exited (255)`, **se reinició Docker por debajo** — una actualización
de Docker Desktop, la laptop suspendida, o WSL reiniciado. Los contenedores no
tienen política de reinicio, así que no vuelven solos. Se levanta otra vez:

```bash
docker compose up -d
```

Si pone `Exited (0)` lo paraste tú, y si no aparece nada es que nunca llegó a
crearse. En los dos casos, el mismo comando.

> Si te cansa levantarlo a mano, añade `restart: unless-stopped` al servicio
> en el `docker-compose.yml`: entonces vuelve solo cuando arranque Docker, y
> solo se queda parado si lo paras tú a propósito.

Y si el contenedor está arriba pero sigue sin cargar, mira que el puerto sea
suyo:

```bash
docker port plataforma-iot
```

### Carga, pero sale en blanco o a medias

Esto es **el navegador, no el servidor**. Pasa cuando se ha quedado con una
versión vieja de algún archivo y la mezcla con el `index.html` nuevo: la
consola suelta algo como `TypeError: X is not a function`, que no lleva a
ninguna parte porque el servidor está sirviendo lo correcto.

La solución es recargar saltándose la caché:

**Ctrl + Shift + R** (o Cmd + Shift + R en Mac)

El servidor ya manda `Cache-Control: no-store`, así que esto solo debería
pasarle a quien abriera la página antes de ese arreglo. Si te vuelve a pasar
de forma habitual, no lo asumas como normal: es un aviso de que algo está
cacheando por el medio.

### Carga bien, pero sale todo con cruces rojas

Eso no es un fallo de arranque. Es deriva, y está explicado arriba en
[«La cruz roja no siempre es un fallo»](#la-cruz-roja-no-siempre-es-un-fallo).

---

## Qué hay dentro

| Archivo | Qué hace |
|---|---|
| `arquitectura.py` | **El modelo**: qué cajas hay, cómo se unen, qué significa cada una y de qué recursos de la plantilla sale. Si quieres cambiar el dibujo, se cambia aquí |
| `servidor.py` | Sirve la página, lee la cuenta y empuja los eventos por SSE |
| `flota.py` | La pestaña Flota: lo único que escribe, y con el rol estrecho |
| `firmware/` | **El firmware de las placas**: aprovisionarse por MAC y actualizarse por OTA. Arduino sobre PlatformIO, para ESP32, ESP32-S2 y XIAO C6. [Su README](firmware/README.md) lleva el paso a paso |
| `web/js/diagrama.js` | La geometría de las flechas |
| `web/js/app.js` | El pegamento |

El extractor de YAML **no usa un analizador**: recorta el texto por
indentación, a propósito. Un analizador devolvería la estructura y tiraría los
comentarios, que es justo lo que queremos enseñar.

---

## Para parar

```bash
docker compose down
```
