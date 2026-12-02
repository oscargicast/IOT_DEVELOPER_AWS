# IoT Developer con AWS

Curso teórico-práctico para diseñar, desarrollar e implementar soluciones **IoT
end-to-end sobre AWS**: desde la conexión segura del dispositivo hasta la
visualización de los datos y las alertas.

Este repositorio contiene el material, el código de los laboratorios y los
recursos de apoyo de las sesiones del curso.

---

## Información general

| | |
|---|---|
| **Duración** | 24 sesiones de 45 minutos (18 horas) |
| **Formato** | 3 sesiones por día · 8 días de curso |
| **Modalidad** | Teórico-práctica, con laboratorio en cada sesión |
| **Prerrequisitos** | Programación básica (Python de preferencia) |
| **Infraestructura** | Cuenta AWS (Free Tier) + Python 3.8 o superior |

## Objetivo general

Capacitar a los participantes en el diseño, desarrollo e implementación de
soluciones IoT completas utilizando los servicios de AWS, aplicando las mejores
prácticas de la industria en seguridad, escalabilidad y arquitectura cloud.

## Competencias a desarrollar

Al finalizar el curso, el participante será capaz de:

1. **Conectar dispositivos IoT a AWS IoT Core** de forma segura, usando MQTT y
   certificados X.509.
2. **Recolectar y filtrar datos en tiempo real** con el IoT Rules Engine y
   procesarlos con AWS Lambda.
3. **Almacenar telemetría** en la base de datos adecuada a cada caso de uso
   (DynamoDB, S3, Timestream).
4. **Consultar y visualizar** lo que guardaste: una API propia con Lambda y su
   dirección HTTPS, métricas en CloudWatch y un panel que las usa.
5. **Implementar seguridad IoT**: políticas de mínimo privilegio, monitoreo con
   Device Defender y un sistema de alertas.
6. **Integrar múltiples servicios AWS** en soluciones end-to-end, del
   dispositivo a la aplicación.

---

## Programa

### Día 1 — Fundamentos de IoT
1. Introducción a IoT: ¿qué es y por qué AWS?
2. Arquitecturas IoT y casos de uso reales
3. Setup de AWS + simulador de dispositivo IoT

### Día 2 — Protocolos y comunicación
4. Protocolos IoT: MQTT, HTTP, CoAP
5. MQTT Pub/Sub: cliente Python básico
6. **Lab:** comunicación bidireccional con MQTT

### Día 3 — AWS IoT Core (parte 1)
7. Things, certificados y seguridad
8. **Lab:** crear un Thing y conectar el dispositivo
9. Políticas y permisos en AWS IoT

### Día 4 — AWS IoT Core (parte 2)
10. Device Shadow: el gemelo digital
11. **Lab:** Shadow para control remoto
12. Sincronización de estados y manejo offline

### Día 5 — Procesamiento de datos
13. IoT Rules Engine: SQL para IoT
14. **Lab:** filtrado y transformación de datos
15. AWS Lambda para procesamiento serverless

### Día 6 — Almacenamiento
16. DynamoDB para datos IoT
17. **Lab:** almacenar telemetría en DynamoDB
18. S3 y Timestream para datos históricos

### Día 7 — Preguntar y ver
19. Lo que va **delante** de los datos: una Lambda que recibe preguntas por
    HTTPS y contesta
20. **Lab:** la API con su Function URL, y un panel que la consulta
21. La métrica que no hubo que programar: del Rules Engine a CloudWatch

### Día 8 — Seguridad y proyecto final
22. Seguridad IoT: las tres identidades del curso y el mínimo privilegio
23. **Lab:** tu sistema entero en una pantalla — qué autoriza cada flecha, qué
    línea de YAML creó cada caja y qué hay de verdad en tu cuenta
24. **Proyecto integrador:** desplegar el sistema completo desde la plantilla

---

## Proyecto final

Sistema de monitoreo completo, construido de forma incremental a lo largo del
curso:

```
Dispositivo IoT  ──►  AWS IoT Core  ──►  Rules Engine
                                               │
                        ┌──────────────────────┼──────────────────────┐
                        ▼                      ▼                      ▼
                  DynamoDB + S3          Lambda + SNS            CloudWatch
                 (almacenamiento)          (alertas)              (métricas)
                        ▲
                        │ HTTPS
                  Lambda + Function URL  ◄──  tu panel
                     (la API)                (clase 7)
```

---

## Requisitos previos a la primera sesión

- **Docker Desktop instalado y probado** → sigue la
  [guía de instalación paso a paso](docs/instalar-docker.md). Es la que usan
  los laboratorios; dedícale 20 minutos **antes** de la primera clase.
- Cuenta de AWS activa (el curso se trabaja dentro del **Free Tier**).
- A partir de la clase 4, un **usuario de IAM con sus claves** para que tus
  programas entren a AWS → [guía paso a paso](docs/acceso-desde-tu-laptop.md).
- Python 3.8 o superior instalado.
- Git y un editor de código (se recomienda VS Code).

No hace falta tener experiencia con Docker: la guía explica cada comando y
trae una sección de problemas frecuentes con su solución.

> **Importante — costos y seguridad:** los laboratorios usan servicios que
> pueden generar cargos si quedan activos. Al final de cada día se indica qué
> recursos eliminar. **Nunca** subas al repositorio certificados, claves
> privadas ni credenciales de AWS.

## Estructura del repositorio

El contenido se irá publicando por sesión a medida que avanza el curso.

```
.
├── README.md                    Este archivo
├── docs/
│   ├── instalar-docker.md       Prepara tu computadora (empieza aquí)
│   ├── acceso-desde-tu-laptop.md  Tu usuario de IAM y sus claves
│   ├── con-ayuda-de-un-agente.md  Montarlo todo con Claude o ChatGPT
│   ├── clases/                  Las diapositivas de cada clase
│   └── img/                     Diagramas de las clases
├── infra/
│   ├── laboratorio.yaml        Todo el laboratorio: la plantilla de producción
│   ├── clase5-alarmas.yaml     Solo el tema de SNS (parte de laboratorio.yaml)
│   ├── clase6.yaml             Documenta el almacenamiento (parte de laboratorio.yaml)
│   ├── clase7.yaml             Documenta la API y la métrica (parte de laboratorio.yaml)
│   └── flota.yaml              Aprovisionamiento por MAC y OTA (laboratorio 09)
└── labs/
    ├── 02-protocolos/           HTTP y MQTT, con broker real
    ├── 03-iot-core/             Tu primer dispositivo en AWS
    ├── 04-device-shadow/        El gemelo digital
    ├── 05-rules-engine/         Reglas, Lambda y alertas por correo
    ├── 06-almacenamiento/       DynamoDB, S3 y CloudFormation
    ├── 07-analitica/            La API con Function URL, y un panel
    ├── 08-plataforma/           Tu sistema entero en una pantalla
    └── 09-flota-y-ota/          Fabricar en serie: identidad por MAC y OTA
```

### Diapositivas

| Clase | Tema |
|---|---|
| 4 | [AWS IoT Core (parte 2) — Device Shadow](docs/clases/clase-04-aws-iot-core-parte-2.pdf) |
| 5 | [Rules Engine y Lambda](docs/clases/clase-05-rules-engine-y-lambda.pdf) |
| 6 | [Almacenamiento y CloudFormation](docs/clases/clase-06-almacenamiento-y-cloudformation.pdf) |

### Laboratorios disponibles

| Laboratorio | Qué practicas |
|---|---|
| [02 · Protocolos IoT](labs/02-protocolos/) | HTTP y MQTT paso a paso, y un banco de pruebas en vivo con broker real |
| [03 · AWS IoT Core](labs/03-iot-core/) | Crear tu dispositivo, conectarlo con certificado X.509 y publicar telemetría de verdad en AWS |
| [04 · Device Shadow](labs/04-device-shadow/) | Controlar un equipo que puede estar apagado, y las dos identidades: certificado para el dispositivo, IAM para la aplicación |
| [05 · Rules Engine y Lambda](labs/05-rules-engine/) | Que los datos hagan algo solos: una regla que filtra, una Lambda que decide y un correo cuando el tanque se desborda. Trae un simulador local para entender la regla antes de tocar la consola |
| [06 · Almacenamiento](labs/06-almacenamiento/) | Que los datos queden guardados, en DynamoDB y en S3 — y montado **sin un solo clic**, con una plantilla de CloudFormation que se lee, se cambia y se borra entera |
| [07 · Preguntar y ver](labs/07-analitica/) | Lo que va **delante** de los datos: una Lambda con su propia dirección HTTPS que recibe preguntas y contesta, un panel que la usa, y la métrica de CloudWatch que no hubo que programar |
| [08 · Tu sistema, entero](labs/08-plataforma/) | Las ocho clases en una pantalla: qué autoriza cada flecha, qué línea de YAML creó cada caja, qué se rompe si quitas una, y **qué hay de verdad en tu cuenta ahora mismo** |
| [09 · Una flota de verdad](labs/09-flota-y-ota/) | El cierre: todas las placas salen de fábrica con el mismo certificado, se identifican por su MAC para recibir el suyo, y se actualizan **solas por OTA** cuando cambias un campo de una tabla |

Cada laboratorio tiene su propio `README.md` con el paso a paso. Los que
tocan tu cuenta de AWS —**03, 04 y 06**— traen además un `comprobar.py` que
revisa que todo esté en su sitio antes de empezar: si algo falla, ejecútalo y
te dice exactamente qué falta y cómo arreglarlo.

Del 07 en adelante esa comprobación la hace la propia herramienta en
pantalla, que para eso la abres.

> **¿Te perdiste una clase, o quieres volver a empezar de cero?**
> [`infra/laboratorio.yaml`](infra/) levanta todo lo de las clases 3 a 7 con
> un comando — y lo borra con otro, que es lo que de verdad se agradece al
> terminar el curso.

> **¿Y hacerlo con un agente?** Cuando ya hayas hecho los laboratorios a
> mano, [esta guía](docs/con-ayuda-de-un-agente.md) trae los prompts para
> montarlo todo con Claude o ChatGPT desde la línea de comandos — y, sobre
> todo, cómo comprobar que el agente no se equivocó. **Antes no: si no sabes
> qué debería haber hecho, no vas a notar que lo hizo mal.**

> **Los laboratorios 03 y 04 van encadenados.** El 04 reutiliza los
> certificados y el `.env` del 03, así que hazlos en orden y no borres nada
> entre medias.

---

## Autor

**César Cruz** — FabLab ESAN
