# =====================================================================
#  El modelo de la arquitectura
# =====================================================================
#
#  Un sitio y solo uno donde está escrito qué cajas hay, cómo se unen y
#  qué significa cada una. La página no sabe nada: lo pide y lo dibuja.
#
#  Cada nodo apunta a los recursos de infra/laboratorio.yaml que lo
#  crean. De ahí sale la pestaña "cómo lo creamos": el YAML de verdad,
#  con sus comentarios, no un ejemplo.
# =====================================================================

import os
import re

PLANTILLA = os.environ.get("PLANTILLA", "/plantilla/laboratorio.yaml")


# ---------------------------------------------------------------------
#  Los colores, que son los de AWS
# ---------------------------------------------------------------------
#  Salen de las AWS Architecture Icons, y pintan la CATEGORÍA del
#  servicio, no el servicio. Eso explica algo que si no parece un
#  error: las dos Lambda son del mismo naranja que tendría una EC2,
#  porque el naranja no significa «Lambda», significa «Compute».
#
#  PERO la paleta oficial reutiliza colores entre categorías, y eso en
#  un aula no vale. Con los colores tal cual, IoT Core y S3 salían del
#  mismo verde, y SNS y CloudWatch del mismo rosa, así que dos cajas
#  distintas se leían como la misma cosa. Donde pasaba eso, la segunda
#  categoría lleva un tono más oscuro de su propio color: sigue siendo
#  reconocible como de la familia, pero ya no se confunde con la otra.
#  Los dos tonos derivados van marcados abajo.
#
#  Las tres reglas SÍ comparten el verde de IoT Core, y eso se queda
#  así a propósito: no son servicios aparte, viven dentro de IoT Core.
#  Por eso además van de raya discontinua.
#
#  Los valores oficiales salen de source/AWSCommon.puml de awslabs/
#  aws-icons-for-plantuml, que es donde AWS publica la tabla del
#  paquete oficial de iconos.
# ---------------------------------------------------------------------

CATEGORIAS = {
    "iot":            {"nombre": "Internet of Things",      "color": "#7AA116"},
    # Derivado: el oficial de Storage es el mismo #7AA116 de IoT.
    "almacenamiento": {"nombre": "Storage",                 "color": "#2D6A4F"},
    "basededatos":    {"nombre": "Database",                "color": "#C925D1"},
    "computo":        {"nombre": "Compute",                 "color": "#ED7100"},
    "integracion":    {"nombre": "Application Integration", "color": "#E7157B"},
    # Derivado: el oficial de Management & Governance es el mismo
    # #E7157B de Application Integration.
    "gestion":        {"nombre": "Management & Governance",  "color": "#A4116B"},
    # Tus dos cajas no son AWS, así que no llevan color de AWS. Es a
    # propósito: el gris marca dónde acaba la nube y empieza tu mesa.
    "tuyo":           {"nombre": "No es AWS: es tu laptop", "color": "#5C6672"},
}


# ---------------------------------------------------------------------
#  Las cajas
# ---------------------------------------------------------------------
#  x, y, w, h están en el mismo sistema que el viewBox del SVG
#  (ver «lienzo», abajo). Las coordenadas viven aquí y no en el
#  JavaScript para que mover una caja sea tocar un archivo, no dos.
#
#  LA SEPARACIÓN ENTRE COLUMNAS NO ES ESTÉTICA. En el hueco entre dos
#  columnas va la etiqueta de la flecha, así que el hueco tiene que ser
#  más ancho que la etiqueta más larga que pase por ahí. Si acercas dos
#  columnas, el texto se sale por los dos lados y se mete debajo de las
#  cajas. Los huecos de ahora son:
#
#    tuyo → IoT Core    74 px   ("MQTT/TLS")
#    IoT Core → reglas  96 px   ("WHERE alarma", la más larga de su hueco)
#    reglas → almacenes 103 px  ("PutMetricData")
#    almacenes → SNS    92 px   ("Publish")
#
#  En el modo «qué lo autoriza» las etiquetas son frases enteras y no
#  caben de ninguna manera: esas se parten en varias líneas solas, en
#  diagrama.js. El hueco sigue mandando, pero sobre el ancho de línea.
# ---------------------------------------------------------------------

NODOS = [
    {
        "id": "dispositivo",
        "titulo": "Tu dispositivo",
        "servicio": "Contenedor en tu laptop",
        "clase": 3,
        "x": 24, "y": 150, "w": 158, "h": 74,
        "familia": "tuyo",
        "categoria": "tuyo",
        "que_es": (
            "Un programa Python corriendo en Docker que simula un sensor de "
            "nivel. No es AWS: es tuyo, y por eso en el dibujo va en gris "
            "y de raya discontinua, sin ningún color de AWS."
        ),
        "como_lo_usamos": (
            "Publica un mensaje JSON cada diez segundos en el topic "
            "fablab/planta1/<tu-equipo>/telemetria, firmado con su "
            "certificado X.509. Desde la clase 4 además obedece a su shadow."
        ),
        "coste": "Gratis: corre en tu máquina.",
        "recursos": [],
    },
    {
        "id": "iotcore",
        "titulo": "AWS IoT Core",
        "servicio": "AWS::IoT::Thing · Policy",
        "clase": 3,
        "x": 256, "y": 150, "w": 168, "h": 74,
        "familia": "aws",
        "categoria": "iot",
        "que_es": (
            "La puerta de entrada. Un broker MQTT gestionado que autentica "
            "cada dispositivo por su certificado y decide, con una política, "
            "qué topics puede tocar."
        ),
        "como_lo_usamos": (
            "Recibe la telemetría y la pone a disposición de las reglas. "
            "La política usa ${iot:Connection.Thing.ThingName}, así que cada "
            "equipo solo puede publicar en SU topic aunque todos compartan "
            "la plantilla."
        ),
        "coste": "Free Tier: 2,25 M de mensajes al mes durante 12 meses.",
        "recursos": ["Objeto", "PoliticaDispositivo"],
    },
    {
        "id": "regla_guardar",
        "titulo": "Regla: guardar",
        "servicio": "AWS::IoT::TopicRule",
        "clase": 6,
        "x": 520, "y": 44, "w": 172, "h": 74,
        "familia": "regla",
        "categoria": "iot",
        "que_es": (
            "Una consulta SQL que mira todos los mensajes que pasan por el "
            "broker y, con los que encajan, hace algo. Esta no filtra nada."
        ),
        "como_lo_usamos": (
            "SELECT * sin WHERE: guardar todo es el trabajo. Añade dos campos "
            "que el mensaje no traía, topic(3) y parse_time(...), que son "
            "justamente las dos claves de la tabla. Tiene DOS acciones: "
            "escribe en DynamoDB y en S3 con el mismo disparo."
        ),
        "coste": "Free Tier: 250 000 activaciones de regla al mes.",
        "recursos": ["ReglaGuardar", "RolReglaGuardar"],
    },
    {
        "id": "regla_alarmas",
        "titulo": "Regla: alarmas",
        "servicio": "AWS::IoT::TopicRule",
        "clase": 5,
        "x": 520, "y": 180, "w": 172, "h": 74,
        "familia": "regla",
        "categoria": "iot",
        "que_es": (
            "La misma clase de recurso que la de arriba, pero con WHERE. "
            "Dos reglas miran los mismos mensajes sin estorbarse."
        ),
        "como_lo_usamos": (
            "WHERE alarma = true. Solo cuando el nivel pasa del umbral "
            "invoca a la Lambda. Se filtra lo que se AVISA, no lo que se "
            "guarda: avisar de todo es ruido."
        ),
        "coste": "Dentro de las mismas 250 000 activaciones.",
        "recursos": ["ReglaAlarmas", "RolReglaAlarmas"],
    },
    {
        "id": "regla_metrica",
        "titulo": "Regla: métrica",
        "servicio": "AWS::IoT::TopicRule",
        "clase": 7,
        "x": 520, "y": 316, "w": 172, "h": 74,
        "familia": "regla",
        "categoria": "iot",
        "que_es": (
            "La tercera regla. Su acción no escribe ni invoca nada: publica "
            "una métrica."
        ),
        "como_lo_usamos": (
            "Convierte el campo nivel en una métrica de CloudWatch, una por "
            "equipo. Es el contraste de la clase 7: el panel lo construyes "
            "tú, esta curva ya venía hecha."
        ),
        "coste": "Free Tier: 10 métricas personalizadas, para siempre.",
        "recursos": ["ReglaMetrica", "RolMetrica"],
    },
    {
        "id": "dynamodb",
        "titulo": "DynamoDB",
        "servicio": "AWS::DynamoDB::Table",
        "clase": 6,
        "x": 795, "y": 24, "w": 158, "h": 74,
        "familia": "almacen",
        "categoria": "basededatos",
        "que_es": (
            "Una base de datos de clave-valor. Responde en milisegundos si "
            "preguntas por la clave, y no sabe responder a casi nada más."
        ),
        "como_lo_usamos": (
            "El 'cómo está ahora'. Clave de partición dispositivo (DE QUIÉN) "
            "y clave de ordenación momento (CUÁNDO). Solo las claves se "
            "declaran: nivel, temp y lo que venga aparecen solos."
        ),
        "coste": "Free Tier permanente: 25 unidades de lectura y 25 de escritura, "
                 "solo en modo aprovisionado. Bajo demanda se paga desde la primera fila.",
        "recursos": ["Tabla"],
    },
    {
        "id": "s3",
        "titulo": "S3",
        "servicio": "AWS::S3::Bucket",
        "clase": 6,
        "x": 795, "y": 122, "w": 158, "h": 74,
        "familia": "almacen",
        "categoria": "almacenamiento",
        "que_es": (
            "Un almacén de archivos. Solo sabe listar nombres y entregar "
            "archivos: no puede buscar dentro."
        ),
        "como_lo_usamos": (
            "El 'qué pasó'. Un archivo JSON por mensaje, en carpetas "
            "<equipo>/<año>/<mes>/<día>/. Diez veces más barato por gigabyte "
            "que DynamoDB, y por eso aquí va el histórico."
        ),
        "coste": "Free Tier: 5 GB y 2000 PUT al mes, durante 12 meses.",
        "recursos": ["Bucket"],
    },
    {
        "id": "lambda_alarma",
        "titulo": "Lambda: avisar",
        "servicio": "AWS::Lambda::Function",
        "clase": 5,
        "x": 795, "y": 220, "w": 158, "h": 74,
        "familia": "codigo",
        "categoria": "computo",
        "que_es": (
            "Código que corre cuando alguien lo llama, sin servidor que "
            "mantener. Se paga por invocación y por milisegundo."
        ),
        "como_lo_usamos": (
            "Decide el texto del aviso y lo publica en SNS. Ojo con el estado "
            "global: el contenedor se reutiliza entre invocaciones, así que "
            "una variable que creas tuya puede sobrevivir — o desaparecer."
        ),
        "coste": "Free Tier permanente: 1 millón de invocaciones al mes.",
        "recursos": ["Funcion", "RolFuncion", "PermisoDeInvocacion"],
    },
    {
        "id": "sns",
        "titulo": "SNS → tu correo",
        "servicio": "AWS::SNS::Topic · Subscription",
        "clase": 5,
        "x": 1120, "y": 220, "w": 205, "h": 74,
        "familia": "aviso",
        "categoria": "integracion",
        "que_es": (
            "Un servicio de notificaciones. Publicas en un tema y él reparte "
            "a todos los suscritos: correo, SMS, otra Lambda…"
        ),
        "como_lo_usamos": (
            "Un tema estándar con tu correo suscrito. Tienes que confirmar la "
            "suscripción desde el buzón: hasta entonces no llega nada. Los "
            "temas FIFO no admiten correo, por eso este es estándar."
        ),
        "coste": "Free Tier permanente: 1000 correos al mes.",
        "recursos": ["TemaAlarmas", "SuscripcionCorreo"],
    },
    {
        "id": "cloudwatch",
        "titulo": "CloudWatch",
        "servicio": "Métricas y registros",
        "clase": 7,
        "x": 795, "y": 316, "w": 180, "h": 74,
        "familia": "aviso",
        "categoria": "gestion",
        "que_es": (
            "Donde AWS deja los registros y las métricas de todo lo demás. "
            "Si una Lambda falla, el motivo está aquí."
        ),
        "como_lo_usamos": (
            "Recibe la métrica del nivel en el espacio FabLab/Tanques, una "
            "serie por equipo. Es la curva que no hubo que programar."
        ),
        "coste": "Free Tier permanente: 10 métricas, 10 alarmas y 3 paneles.",
        "recursos": [],
    },
    {
        "id": "api",
        "titulo": "Lambda: la API",
        "servicio": "AWS::Lambda::Function · Url",
        "clase": 7,
        "x": 520, "y": 470, "w": 190, "h": 74,
        "familia": "codigo",
        "categoria": "computo",
        "que_es": (
            "Otra función, pero con una dirección HTTPS propia: una Function "
            "URL, sin API Gateway de por medio."
        ),
        "como_lo_usamos": (
            "Recibe la pregunta, busca en DynamoDB o en S3 y contesta JSON. "
            "Su rol es de SOLO LECTURA. La URL va con AuthType NONE: cualquiera "
            "que la tenga puede preguntar, y por eso la pila se borra al acabar."
        ),
        "coste": "Dentro del mismo millón de invocaciones.",
        "recursos": ["Api", "RolApi", "UrlApi", "PermisoUrl", "PermisoInvocarApi"],
    },
    {
        "id": "navegador",
        "titulo": "Tu navegador",
        "servicio": "El panel, en tu laptop",
        "clase": 7,
        "x": 24, "y": 470, "w": 158, "h": 74,
        "familia": "tuyo",
        "categoria": "tuyo",
        "que_es": (
            "Una página estática. No sabe nada de AWS y no tiene credenciales."
        ),
        "como_lo_usamos": (
            "Arma una dirección con lo que quieres preguntar, la pide y pinta "
            "lo que vuelve. Quien tiene los permisos es la Lambda, al otro lado."
        ),
        "coste": "Gratis.",
        "recursos": [],
    },

    # =================================================================
    #  LA FLOTA (laboratorio 09)
    # =================================================================
    #  Una franja aparte, debajo de lo anterior, en tres filas:
    #
    #    y=600  aprovisionar   placa de fábrica → Fleet Provisioning → portero
    #    y=720  trabajar y OTA placa de la flota → Jobs ← OTA ← tabla
    #    y=840  operar         esta plataforma → S3 de firmware
    #
    #  Las columnas son las mismas de arriba (24, 256, 520, 795) para que
    #  los huecos entre ellas, que es donde van las etiquetas, también lo
    #  sean. La columna 520 de la última fila se deja vacía a propósito:
    #  por ahí pasa la flecha de la plataforma a la tabla.
    # =================================================================
    {
        "id": "placa_fabrica",
        "titulo": "Placa de fábrica",
        "servicio": "ESP32 · cert genérico",
        "clase": 9,
        "x": 24, "y": 600, "w": 158, "h": 74,
        "familia": "tuyo",
        "categoria": "tuyo",
        "que_es": (
            "Un ESP32 recién salido de la fábrica. Lleva el MISMO certificado "
            "que todas las demás, y ese certificado solo sirve para una cosa: "
            "pedir identidad."
        ),
        "como_lo_usamos": (
            "Genera su propia llave privada, pide que se la firmen (CSR) y pide "
            "que la registren dando su MAC. La llave no sale nunca de la placa: "
            "a AWS solo le llega la parte pública."
        ),
        "coste": "Gratis: es tu placa.",
        "recursos": ["PoliticaGenerica"],
    },
    {
        "id": "fleet_prov",
        "titulo": "Fleet Provisioning",
        "servicio": "Plantilla de IoT Core",
        "clase": 9,
        "x": 256, "y": 600, "w": 168, "h": 74,
        "familia": "regla",
        "categoria": "iot",
        "que_es": (
            "La puerta de entrada de la flota: una plantilla que dice qué se "
            "crea cuando una placa pide identidad. Es una función de IoT Core, "
            "como las reglas, y por eso va de raya discontinua."
        ),
        "como_lo_usamos": (
            "Antes de crear nada le pregunta al portero. Si dice que sí, crea "
            "el objeto esp32-<mac>, activa el certificado que pidió la placa, "
            "le adjunta la política de trabajo y la mete en el grupo de la flota."
        ),
        "coste": "Sin precio propio: son mensajes y operaciones de IoT Core.",
        "recursos": ["PlantillaAprovisionamiento", "RolAprovisionamiento"],
    },
    {
        "id": "portero",
        "titulo": "Lambda: portero",
        "servicio": "AWS::Lambda::Function",
        "clase": 9,
        "x": 520, "y": 600, "w": 172, "h": 74,
        "familia": "codigo",
        "categoria": "computo",
        "que_es": (
            "Un «pre-provisioning hook»: la Lambda a la que IoT Core pregunta "
            "antes de aprovisionar a nadie. Tiene cinco segundos para decir sí o no."
        ),
        "como_lo_usamos": (
            "Busca la MAC en la tabla de la flota y la marca como usada EN LA "
            "MISMA OPERACIÓN en que la acepta. Un segundo intento con la misma "
            "MAC se rechaza: quien la copie, como mucho, llega tarde."
        ),
        "coste": "Dentro del millón de invocaciones gratis al mes.",
        "recursos": ["FuncionValidar", "RolValidar", "PermisoValidar"],
    },
    {
        "id": "placa_flota",
        "titulo": "Placa de la flota",
        "servicio": "Con su cert propio",
        "clase": 9,
        "x": 24, "y": 720, "w": 158, "h": 74,
        "familia": "tuyo",
        "categoria": "tuyo",
        "que_es": (
            "La misma placa, ya aprovisionada: esp32-<mac>, con su propio "
            "certificado. El genérico ya no lo vuelve a usar."
        ),
        "como_lo_usamos": (
            "Publica telemetría en su topic, y por eso entra sola en la cadena "
            "de arriba. Reporta su firmware en el shadow y escucha si tiene "
            "trabajos. Su política solo la deja tocar lo suyo."
        ),
        "coste": "Gratis: es tu placa.",
        "recursos": ["PoliticaFlota", "GrupoFlota"],
    },
    {
        "id": "jobs",
        "titulo": "IoT Jobs",
        "servicio": "Trabajos de OTA",
        "clase": 9,
        "x": 256, "y": 720, "w": 168, "h": 74,
        "familia": "regla",
        "categoria": "iot",
        "que_es": (
            "Órdenes que IoT Core le entrega a un dispositivo y de las que lleva "
            "la cuenta: en cola, en curso, hecha o fallida."
        ),
        "como_lo_usamos": (
            "Le da a la placa la versión, la huella y una URL firmada al .bin "
            "que caduca en una hora. La placa va diciendo en qué paso está; si "
            "se calla diez minutos a mitad, el trabajo pasa a TIMED_OUT."
        ),
        "coste": "0,003 USD por placa y actualización.",
        "recursos": ["RolUrlFirmada"],
    },
    {
        "id": "lambda_ota",
        "titulo": "Lambda: OTA",
        "servicio": "AWS::Lambda::Function",
        "clase": 9,
        "x": 520, "y": 720, "w": 172, "h": 74,
        "familia": "codigo",
        "categoria": "computo",
        "que_es": (
            "La despierta el Stream de la tabla de la flota cada vez que cambia "
            "una fila. Nadie tiene que estar mirando."
        ),
        "como_lo_usamos": (
            "Si lo que cambió es firmware_deseado, comprueba que el .bin existe, "
            "lee su huella y crea un trabajo para esa placa. Ni ella ni la placa "
            "pueden leer el bucket: la URL la firma IoT Jobs con su propio rol."
        ),
        "coste": "Dentro del millón de invocaciones gratis al mes.",
        "recursos": ["FuncionOta", "RolOta", "DisparadorOta"],
    },
    {
        "id": "tabla_flota",
        "titulo": "Tabla de la flota",
        "servicio": "AWS::DynamoDB::Table",
        "clase": 9,
        "x": 795, "y": 720, "w": 180, "h": 74,
        "familia": "almacen",
        "categoria": "basededatos",
        "que_es": (
            "Una fila por placa: su MAC, su estado y el firmware que se le pide. "
            "Es la lista de quién puede entrar."
        ),
        "como_lo_usamos": (
            "La escriben dos: el portero (aprovisionado) y esta plataforma (el "
            "alta y firmware_deseado). Su Stream le cuenta cada cambio a la "
            "Lambda de OTA."
        ),
        "coste": "Céntimos: bajo demanda, y las lecturas del Stream desde Lambda no se cobran.",
        "recursos": ["TablaFlota"],
    },
    {
        "id": "plataforma",
        "titulo": "Esta plataforma",
        "servicio": "En tu laptop",
        "clase": 8,
        "x": 24, "y": 840, "w": 158, "h": 74,
        "familia": "tuyo",
        "categoria": "tuyo",
        "que_es": (
            "Lo que estás mirando. Para leer usa tus credenciales; para "
            "escribir, un rol aparte."
        ),
        "como_lo_usamos": (
            "En la pestaña Flota da de alta MAC y sube firmware. Lo hace con el "
            "rol <prefijo>-rol-plataforma, que solo puede tocar la tabla de la "
            "flota y la carpeta firmware/. Todo lo demás lo hacen las Lambda."
        ),
        "coste": "Gratis: corre en tu máquina.",
        "recursos": ["RolPlataforma"],
    },
    {
        "id": "s3_firmware",
        "titulo": "S3: firmware",
        "servicio": "AWS::S3::Bucket",
        "clase": 9,
        "x": 256, "y": 840, "w": 168, "h": 74,
        "familia": "almacen",
        "categoria": "almacenamiento",
        "que_es": (
            "Un bucket privado con un archivo por versión: firmware/1.2.0.bin."
        ),
        "como_lo_usamos": (
            "Lo llena esta plataforma al subir un .bin, con su sha256 como "
            "metadato. La placa lo lee solo a través de la URL firmada del trabajo."
        ),
        "coste": "Céntimos: unos pocos MB.",
        "recursos": ["BucketFirmware"],
    },
]


# ---------------------------------------------------------------------
#  Las flechas
# ---------------------------------------------------------------------
#  "autoriza" es lo que hace posible esa flecha. Es la capa que se
#  enciende con el interruptor de permisos, y la que más cuesta ver:
#  en el dibujo normal una flecha parece que existe porque sí.
#
#  "rama" agrupa las flechas que se encienden juntas cuando llega un
#  mensaje de verdad.
# ---------------------------------------------------------------------

ARISTAS = [
    {"de": "dispositivo", "a": "iotcore", "etiqueta": "MQTT/TLS",
     "autoriza": "Certificado X.509 del dispositivo", "rama": "entrada"},

    {"de": "iotcore", "a": "regla_guardar", "etiqueta": "SELECT *",
     "autoriza": "La regla vive dentro de IoT Core", "rama": "guardar"},
    {"de": "iotcore", "a": "regla_alarmas", "etiqueta": "WHERE alarma",
     "autoriza": "La regla vive dentro de IoT Core", "rama": "alarma"},
    {"de": "iotcore", "a": "regla_metrica", "etiqueta": "SELECT *",
     "autoriza": "La regla vive dentro de IoT Core", "rama": "metrica"},

    {"de": "regla_guardar", "a": "dynamodb", "etiqueta": "PutItem",
     "autoriza": "Rol de IAM de la regla (dynamodb:PutItem)", "rama": "guardar"},
    {"de": "regla_guardar", "a": "s3", "etiqueta": "PutObject",
     "autoriza": "Rol de IAM de la regla (s3:PutObject)", "rama": "guardar"},

    {"de": "regla_alarmas", "a": "lambda_alarma", "etiqueta": "invoca",
     "autoriza": "Rol de la regla + política de recurso de la Lambda", "rama": "alarma"},
    {"de": "lambda_alarma", "a": "sns", "etiqueta": "Publish",
     "autoriza": "Rol de IAM de la función (sns:Publish)", "rama": "alarma"},

    {"de": "regla_metrica", "a": "cloudwatch", "etiqueta": "PutMetricData",
     "autoriza": "Rol de IAM de la regla (cloudwatch:PutMetricData)", "rama": "metrica"},

    {"de": "navegador", "a": "api", "etiqueta": "HTTPS",
     "autoriza": "Nadie: AuthType NONE. La URL es pública", "rama": "consulta"},
    {"de": "api", "a": "dynamodb", "etiqueta": "Query", "via": "pasillo",
     "autoriza": "Rol de IAM de la API (solo lectura)", "rama": "consulta"},
    {"de": "api", "a": "s3", "etiqueta": "GetObject", "via": "pasillo",
     "autoriza": "Rol de IAM de la API (solo lectura)", "rama": "consulta"},

    # --- La flota ---------------------------------------------------
    #  Tres formas nuevas de ir de una caja a otra (ver diagrama.js):
    #    codo-abajo  sale por la derecha y entra por ARRIBA de la otra
    #    izquierda   recta hacia atrás, por la misma fila
    #    subir       sale por arriba, cruza por el hueco entre filas y
    #                entra por DEBAJO de la otra
    {"de": "placa_fabrica", "a": "fleet_prov", "etiqueta": "CSR + MAC",
     "autoriza": "Cert genérico: solo pedir identidad", "rama": "aprov"},
    {"de": "fleet_prov", "a": "portero", "etiqueta": "¿MAC?",
     "autoriza": "Política de recurso de la Lambda", "rama": "aprov"},
    {"de": "portero", "a": "tabla_flota", "etiqueta": "UpdateItem", "via": "codo-abajo",
     "autoriza": "Rol del portero: solo UpdateItem en esta tabla", "rama": "aprov"},
    {"de": "tabla_flota", "a": "lambda_ota", "etiqueta": "Stream", "via": "izquierda",
     "autoriza": "Rol de la OTA: lee el Stream", "rama": "ota"},
    {"de": "lambda_ota", "a": "jobs", "etiqueta": "CreateJob", "via": "izquierda",
     "autoriza": "Rol de la OTA: CreateJob y PassRole", "rama": "ota"},
    {"de": "placa_flota", "a": "jobs", "etiqueta": "MQTT",
     "autoriza": "Su cert propio", "rama": "ota"},
    {"de": "placa_flota", "a": "s3_firmware", "etiqueta": "GET .bin",
     "autoriza": "URL firmada por IoT Jobs (1 h)", "rama": "ota"},
    {"de": "plataforma", "a": "s3_firmware", "etiqueta": "PutObject",
     "autoriza": "Rol de la plataforma: solo firmware/*", "rama": "alta"},
    {"de": "plataforma", "a": "tabla_flota", "etiqueta": "alta y firmware_deseado", "via": "subir",
     "autoriza": "Rol de la plataforma: solo esta tabla", "rama": "alta"},
]


# ---------------------------------------------------------------------
#  Qué se rompe si quitas una caja
# ---------------------------------------------------------------------
#  Esto está escrito a mano, nodo por nodo, y no deducido del grafo a
#  propósito. Un algoritmo genérico "todo lo que cuelga de aquí se cae"
#  se equivoca justo en los casos que más enseñan:
#
#    · Si quitas DynamoDB, la regla de guardar NO se cae entera: su otra
#      acción sigue escribiendo en S3. Una regla con dos acciones falla
#      a medias, y eso hay que decirlo.
#    · Si quitas S3, la API sigue respondiendo a "cómo está ahora" y
#      solo falla la pregunta del día completo.
#    · Si quitas la regla de alarmas, no se cae nada: simplemente deja
#      de avisar. El sistema sigue guardando y nadie se entera.
#
#  "grave" marca lo que deja de funcionar; sin él, lo que solo se queda
#  sin datos nuevos.
# ---------------------------------------------------------------------

SI_FALTA = {
    "dispositivo": [
        ("iotcore", "no entra nada: el broker se queda sin tráfico", False),
        ("regla_guardar", "no se activa nunca", False),
        ("regla_alarmas", "no se activa nunca", False),
        ("regla_metrica", "no se activa nunca", False),
        ("dynamodb", "deja de crecer; lo guardado sigue ahí", False),
        ("s3", "deja de crecer; lo guardado sigue ahí", False),
        ("cloudwatch", "la curva se queda plana", False),
        ("sns", "no llega ningún aviso", False),
        ("api", "sigue en pie y contesta, pero solo lo viejo", False),
    ],
    "iotcore": [
        ("regla_guardar", "las reglas viven dentro: desaparecen con él", True),
        ("regla_alarmas", "las reglas viven dentro: desaparecen con él", True),
        ("regla_metrica", "las reglas viven dentro: desaparecen con él", True),
        ("dispositivo", "no tiene dónde publicar; se queda reintentando", True),
        ("dynamodb", "deja de recibir", False),
        ("s3", "deja de recibir", False),
        ("sns", "no llega ningún aviso", False),
        ("cloudwatch", "sin métrica", False),
        # Fleet Provisioning y Jobs son funciones de IoT Core, igual que
        # las reglas: sin él no queda puerta ni canal para la OTA.
        ("fleet_prov", "es una función de IoT Core: desaparece con él", True),
        ("jobs", "es una función de IoT Core: desaparece con él", True),
        ("placa_flota", "no tiene dónde conectarse", True),
    ],
    "regla_guardar": [
        ("dynamodb", "deja de recibir filas", False),
        ("s3", "deja de recibir archivos", False),
        ("api", "contestará listas vacías: no hay nada nuevo que leer", False),
    ],
    "regla_alarmas": [
        ("lambda_alarma", "no se invoca nunca", True),
        ("sns", "no se publica nada", True),
    ],
    "regla_metrica": [
        ("cloudwatch", "sin métrica que dibujar", True),
    ],
    "dynamodb": [
        ("regla_guardar", "su acción de DynamoDB falla; la de S3 sigue escribiendo", False),
        ("api", "la pregunta «cómo está ahora» falla; el día completo sigue", False),
    ],
    "s3": [
        ("regla_guardar", "su acción de S3 falla; la de DynamoDB sigue escribiendo", False),
        ("api", "la pregunta del día completo falla; las últimas lecturas siguen", False),
    ],
    "lambda_alarma": [
        ("sns", "nadie publica en el tema", True),
    ],
    "sns": [],
    "cloudwatch": [],
    "api": [
        ("navegador", "el panel no tiene a quién preguntar", True),
    ],
    "navegador": [],

    # --- La flota ---------------------------------------------------
    #  Los dos casos que enseñan algo:
    #    · Quitar el portero NO deja pasar a todo el mundo: deja pasar a
    #      nadie. Si IoT Core no puede preguntarle, dice que no.
    #    · Quitar la tabla rompe las dos mitades a la vez, porque el
    #      portero mira ahí y la OTA se dispara desde ahí.
    "placa_fabrica": [],
    "fleet_prov": [
        ("placa_fabrica", "no tiene a quién pedir identidad: se queda con el genérico", True),
        ("portero", "nadie le pregunta nada", False),
    ],
    "portero": [
        ("fleet_prov", "sin portero que conteste, no aprovisiona a nadie", True),
        ("placa_fabrica", "la rechazan siempre, esté o no en la tabla", True),
    ],
    "tabla_flota": [
        ("portero", "no tiene dónde mirar las MAC: rechaza a todas", True),
        ("lambda_ota", "sin Stream, nada la despierta", True),
        ("jobs", "no se crean trabajos nuevos", False),
        ("plataforma", "no puede registrar placas ni pedir OTA", True),
    ],
    "lambda_ota": [
        ("jobs", "firmware_deseado queda escrito y no pasa nada", False),
    ],
    "jobs": [
        ("placa_flota", "no se entera de las OTA; sigue con su firmware", False),
    ],
    "s3_firmware": [
        ("placa_flota", "recibe el trabajo pero no puede descargar: FAILED", False),
        ("plataforma", "no puede subir firmware", True),
    ],
    "placa_flota": [],
    "plataforma": [],
}


def si_falta(nodo_id):
    return [{"nodo": n, "efecto": e, "grave": g}
            for n, e, g in SI_FALTA.get(nodo_id, [])]


# ---------------------------------------------------------------------
#  Sacar un recurso de la plantilla, con sus comentarios
# ---------------------------------------------------------------------
#  A propósito NO se usa un analizador de YAML: PyYAML devolvería la
#  estructura y tiraría los comentarios, que es justo lo que queremos
#  enseñar. Se recorta por indentación, como lo haría una persona.
# ---------------------------------------------------------------------

def bloque_de(texto, logico):
    lineas = texto.split("\n")

    cabecera = None
    for i, l in enumerate(lineas):
        if re.match(r"^  " + re.escape(logico) + r":\s*$", l):
            cabecera = i
            break
    if cabecera is None:
        return None

    # Sube por los comentarios pegados encima: explican por qué existe el
    # recurso, y sin ellos el bloque pierde la mitad de su valor.
    inicio = cabecera
    while inicio > 0 and lineas[inicio - 1].lstrip().startswith("#"):
        inicio -= 1

    # Baja hasta la siguiente línea de primer nivel (dos espacios o menos),
    # que ya es otro recurso o el final de la sección.
    fin = len(lineas)
    for i in range(cabecera + 1, len(lineas)):
        l = lineas[i]
        if l.strip() == "":
            continue
        if len(l) - len(l.lstrip()) <= 2:
            fin = i
            break

    # Los comentarios del final son la cabecera del recurso siguiente.
    recorte = lineas[inicio:fin]
    while recorte and (recorte[-1].strip() == "" or recorte[-1].lstrip().startswith("#")):
        recorte.pop()
    return "\n".join(recorte)


def yaml_de(nodo_id):
    """Todos los bloques de la plantilla que crean ese nodo."""
    nodo = next((n for n in NODOS if n["id"] == nodo_id), None)
    if nodo is None:
        return []
    if not nodo["recursos"]:
        return []
    try:
        with open(PLANTILLA, encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return []
    salida = []
    for logico in nodo["recursos"]:
        bloque = bloque_de(texto, logico)
        if bloque:
            salida.append({"logico": logico, "yaml": bloque})
    return salida


def leyenda():
    """Las categorías que de verdad salen en el dibujo, en el orden en
    que aparecen de izquierda a derecha. No devolvemos la tabla entera:
    una leyenda con filas que no están en pantalla no explica nada."""
    vistas, salida = [], []
    for n in NODOS:
        c = n["categoria"]
        if c not in vistas:
            vistas.append(c)
            salida.append(dict(CATEGORIAS[c], id=c))
    return salida


def para_la_pagina():
    """Lo que la página necesita para dibujar, sin el YAML (va aparte)."""
    return {
        # «cat» va resuelto aquí y no en el JavaScript: el color es un
        # dato del modelo, igual que las coordenadas.
        "nodos": [dict(n, si_falta=si_falta(n["id"]),
                       cat=CATEGORIAS[n["categoria"]]) for n in NODOS],
        "aristas": ARISTAS,
        "leyenda": leyenda(),
        # El alto va justo por debajo de la caja más baja (544) más un
        # respiro para las etiquetas que cuelgan encima de los nodos.
        #
        # «pasillo» es la columna vertical por la que suben las flechas
        # que van hacia atrás: la API está abajo y lee de los almacenes,
        # que están arriba. Tiene que caer en tierra de nadie, a la
        # derecha de CloudWatch (termina en 975) y a la izquierda de SNS
        # (empieza en 1045). Si se mete dentro de una caja, la flecha la
        # atraviesa.
        #
        # La franja de la flota empieza en 600; la raya que la separa va
        # en 572, en el hueco entre la API (acaba en 544) y la flota. La
        # caja más baja acaba en 914.
        "lienzo": {"w": 1400, "h": 930, "pasillo": 1045,
                   "franja": {"y": 572, "titulo": "La flota · aprovisionamiento por MAC y OTA · laboratorio 09"}},
    }
