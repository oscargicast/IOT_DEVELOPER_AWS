"""La placa: un ESP32 simulado que hace lo mismo que hará el de verdad.

    docker compose run --rm dispositivo

Al arrancar mira si ya tiene certificado propio en su "flash" (la
carpeta certificados/placas/<mac>/):

  - Si NO lo tiene, está recién salida de fábrica. Se conecta con el
    certificado GENÉRICO, genera su propia llave, pide que se la firmen y
    pide que la registren dando su MAC. Si la MAC no está autorizada, AWS
    le dice que no y aquí se acaba.

  - Si lo tiene, se conecta con el SUYO, manda telemetría, reporta su
    versión de firmware en el shadow y escucha si hay una OTA pendiente.

Lo que mide lo decide su firmware. El de fábrica está aquí abajo
(medir_de_fabrica); uno nuevo llega por OTA (firmware_simulado.py), se
guarda en la flash y se ejecuta al reiniciar, como en un ESP32.

Para simular varias placas, cambia MAC en el .env (o pásala delante:
docker compose run --rm -e MAC=11:22:33:44:55:66 dispositivo).
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import ssl
import sys
import threading
import time
import urllib.request
from pathlib import Path

import paho.mqtt.client as mqtt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

# ---------------------------------------------------------------------
#  Quién soy y dónde guardo las cosas
# ---------------------------------------------------------------------

ENDPOINT = os.getenv("AWS_IOT_ENDPOINT", "").strip()
PREFIJO = os.getenv("PREFIJO", "flota")
MAC = "".join(c for c in os.getenv("MAC", "").lower() if c in "0123456789abcdef")

CARPETA = Path(os.getenv("CARPETA_CERTIFICADOS", "/certificados"))
RAIZ = os.getenv("CERT_RAIZ", "/raiz/AmazonRootCA1.pem")

# Lo que grabó la fábrica: igual en todas las placas.
GENERICO_CERT = CARPETA / "generico.cert.pem"
GENERICO_LLAVE = CARPETA / "generico.private.key"

# La memoria flash de ESTA placa.
FLASH = CARPETA / "placas" / MAC
MI_CERT = FLASH / "dispositivo.cert.pem"
MI_LLAVE = FLASH / "dispositivo.private.key"
MI_VERSION = FLASH / "version.txt"
# El firmware instalado por OTA. Si no hay, corre el de fábrica.
MI_FIRMWARE = FLASH / "firmware.bin"
VERSION_FABRICA = "1.0.0"
# Una OTA flasheada pero aún no confirmada: se confirma DESPUÉS de
# reiniciar, que es cuando se sabe que el firmware nuevo arranca.
PENDIENTE = FLASH / "ota-pendiente.json"

PLANTILLA = f"{PREFIJO}-aprovisionamiento"
OBJETO = f"esp32-{MAC}"
INTERVALO = 10


def comprobar_configuracion() -> None:
    faltan = []
    if not ENDPOINT:
        faltan.append("AWS_IOT_ENDPOINT en el .env")
    if len(MAC) != 12:
        faltan.append("una MAC válida en el .env (12 cifras hexadecimales)")
    if not Path(RAIZ).exists():
        faltan.append(f"el certificado raíz de Amazon en {RAIZ}")
    if faltan:
        sys.exit("Falta: " + "; ".join(faltan))


# ---------------------------------------------------------------------
#  Una conexión MQTT que sabe esperar respuestas
# ---------------------------------------------------------------------
#  AWS contesta a cada petición en dos topics: .../accepted y
#  .../rejected. Esta clase publica, espera la que llegue primero y la
#  devuelve. Es todo el "protocolo" que hay en el aprovisionamiento.
# ---------------------------------------------------------------------

class Conexion:
    def __init__(self, cert: Path, llave: Path, cliente: str):
        self.respuestas: dict[str, dict] = {}
        self.llego = threading.Condition()
        self.al_recibir = None
        self.subs: dict[int, threading.Event] = {}

        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cliente)
        self.c.tls_set(ca_certs=RAIZ, certfile=str(cert), keyfile=str(llave),
                       tls_version=ssl.PROTOCOL_TLS_CLIENT)
        self.c.on_message = self._mensaje
        self.c.on_subscribe = self._suscrito
        conectado = threading.Event()
        self.c.on_connect = lambda *a: conectado.set()
        self.c.connect(ENDPOINT, 8883, keepalive=60)
        self.c.loop_start()
        if not conectado.wait(15):
            sys.exit("No me pude conectar. ¿El endpoint es el de tu cuenta? "
                     "¿El certificado está activo?")

    def _suscrito(self, cliente, datos, mid, codigos, props):
        if mid in self.subs:
            self.subs[mid].set()

    def suscribir(self, *topics: str) -> None:
        # Esperar al SUBACK de verdad. Si publicas la petición antes de
        # que AWS confirme la suscripción, la respuesta llega a un sitio
        # donde aún no escucha nadie, y se pierde.
        for t in topics:
            listo = threading.Event()
            _, mid = self.c.subscribe(t, qos=1)
            self.subs[mid] = listo
            listo.wait(10)

    def _mensaje(self, cliente, datos, m):
        try:
            cuerpo = json.loads(m.payload or b"{}")
        except json.JSONDecodeError:
            cuerpo = {}
        with self.llego:
            self.respuestas[m.topic] = cuerpo
            self.llego.notify_all()
        if self.al_recibir:
            self.al_recibir(m.topic, cuerpo)

    def pedir(self, topic: str, cuerpo: dict, espera: int = 15) -> tuple[bool, dict]:
        """Publica y devuelve (aceptado, respuesta)."""
        si, no = f"{topic}/accepted", f"{topic}/rejected"
        with self.llego:
            self.respuestas.pop(si, None)
            self.respuestas.pop(no, None)
        self.c.publish(topic, json.dumps(cuerpo), qos=1)
        limite = time.time() + espera
        with self.llego:
            while si not in self.respuestas and no not in self.respuestas:
                restante = limite - time.time()
                if restante <= 0:
                    return False, {"errorMessage": f"sin respuesta en {espera} s"}
                self.llego.wait(restante)
            if si in self.respuestas:
                return True, self.respuestas[si]
            return False, self.respuestas[no]

    def publicar(self, topic: str, cuerpo: dict) -> None:
        self.c.publish(topic, json.dumps(cuerpo), qos=1)

    def cerrar(self) -> None:
        self.c.loop_stop()
        self.c.disconnect()


# ---------------------------------------------------------------------
#  1. Recién salida de fábrica: pedir identidad
# ---------------------------------------------------------------------

def aprovisionar() -> None:
    if not GENERICO_CERT.exists():
        sys.exit("No hay certificado genérico. La fábrica tiene que crearlo antes:\n"
                 "  docker compose run --rm fabrica python fabrica.py generico")

    print(f"Soy {MAC} y no tengo certificado propio. Me conecto con el genérico.")

    # La llave se genera AQUÍ y no sale nunca de la placa. A AWS solo le
    # mandamos la petición de firma (CSR), que lleva la parte pública.
    llave = ec.generate_private_key(ec.SECP256R1())
    csr = (x509.CertificateSigningRequestBuilder()
           .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, OBJETO)]))
           .sign(llave, hashes.SHA256()))
    csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode()

    con = Conexion(GENERICO_CERT, GENERICO_LLAVE, f"aprov-{MAC}")

    # Paso 1: que me firmen la llave.
    base = "$aws/certificates/create-from-csr/json"
    con.suscribir(f"{base}/accepted", f"{base}/rejected")
    ok, r = con.pedir(base, {"certificateSigningRequest": csr_pem})
    if not ok:
        con.cerrar()
        sys.exit(f"AWS no firmó mi CSR: {r.get('errorMessage', r)}")
    print(f"  1/2 certificado firmado: {r['certificateId'][:12]}…  (aún NO sirve: falta registrarme)")

    # Paso 2: que me registren. Aquí es donde se mira la MAC.
    base = f"$aws/provisioning-templates/{PLANTILLA}/provision/json"
    con.suscribir(f"{base}/accepted", f"{base}/rejected")
    ok, r2 = con.pedir(base, {
        "certificateOwnershipToken": r["certificateOwnershipToken"],
        "parameters": {"MAC": MAC},
    })
    con.cerrar()
    if not ok:
        sys.exit(
            f"  2/2 RECHAZADA: {r2.get('errorMessage', r2)}\n\n"
            "Lo normal es que la MAC no esté dada de alta, o que ya se\n"
            "aprovisionara antes. Desde la fábrica:\n"
            f"  docker compose run --rm fabrica python fabrica.py alta {MAC}")

    FLASH.mkdir(parents=True, exist_ok=True)
    MI_LLAVE.write_bytes(llave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    MI_CERT.write_text(r["certificatePem"])
    if not MI_VERSION.exists():
        MI_VERSION.write_text(VERSION_FABRICA)
    print(f"  2/2 registrada como «{r2['thingName']}». Certificado guardado en mi flash.")
    print("  El genérico ya no lo vuelvo a usar.\n")


# ---------------------------------------------------------------------
#  2. Trabajando: telemetría, shadow y OTA
# ---------------------------------------------------------------------

def version() -> str:
    return MI_VERSION.read_text().strip() if MI_VERSION.exists() else VERSION_FABRICA


def medir_de_fabrica() -> dict:
    # El nivel se mantiene por debajo de 80 a propósito: con la regla de
    # alarmas de la clase 5 activa, cada lectura alta te mandaría un correo.
    return {"nivel": round(random.uniform(30, 70), 1),
            "temp": round(random.uniform(18, 28), 1)}


def cargar_firmware(datos: bytes):
    """Devuelve el medir() de un firmware, o lanza si no lo es.

    Es lo que hace el ESP32 antes de flashear: comprobar que la imagen es
    suya. Un .bin cualquiera, como el de subir-prueba, no pasa de aquí.
    """
    ns: dict = {"__name__": "firmware"}
    exec(compile(datos.decode("utf-8"), "firmware", "exec"), ns)
    medir = ns.get("medir")
    if not callable(medir):
        raise ValueError("no tiene medir()")
    muestra = medir()
    if not isinstance(muestra, dict):
        raise ValueError("medir() no devuelve un diccionario")
    json.dumps(muestra)  # que se pueda mandar por MQTT
    return medir


class Placa:
    def __init__(self):
        self.reiniciar = threading.Event()
        self.atendidos: set[str] = set()
        self.con = Conexion(MI_CERT, MI_LLAVE, OBJETO)
        self.jobs = f"$aws/things/{OBJETO}/jobs"

    def arrancar(self) -> None:
        self.medir, fallo = self.firmware_instalado()
        print(f"Arranco como {OBJETO} con firmware {version()}.")
        self.confirmar_ota_pendiente(fallo)

        # Lo que tengo de verdad, en el shadow. La fábrica lo lee de aquí.
        self.con.publicar(f"$aws/things/{OBJETO}/shadow/update",
                          {"state": {"reported": {"firmware": version(), "mac": MAC}}})

        # Avísame si hay un trabajo nuevo, y dime si ya hay uno esperando.
        self.con.al_recibir = self.recibir
        self.con.suscribir(f"{self.jobs}/notify-next",
                           f"{self.jobs}/$next/get/accepted")
        self.con.publicar(f"{self.jobs}/$next/get", {})

    def firmware_instalado(self):
        """El medir() del firmware de la flash, o el de fábrica si no hay.

        Devuelve también el error si el de la flash no arranca. Antes de
        flashear ya se comprobó, así que solo pasa con uno estropeado a
        mano o con uno de antes de este cambio.
        """
        if not MI_FIRMWARE.exists():
            return medir_de_fabrica, None
        try:
            return cargar_firmware(MI_FIRMWARE.read_bytes()), None
        except Exception as e:
            print(f"  el firmware de la flash no arranca ({e}). Vuelvo al de fábrica.")
            MI_FIRMWARE.unlink()
            MI_VERSION.write_text(VERSION_FABRICA)
            return medir_de_fabrica, str(e)

    def confirmar_ota_pendiente(self, fallo: str | None) -> None:
        """Si acabo de reiniciar tras una OTA, ahora sí digo cómo salió.

        Confirmar ANTES de reiniciar sería mentir: el firmware podría no
        arrancar. Es la misma razón por la que el ESP32 de verdad marca la
        partición nueva como válida solo después de arrancar con ella.
        """
        if not PENDIENTE.exists():
            return
        p = json.loads(PENDIENTE.read_text())
        tema = f"{self.jobs}/{p['jobId']}/update"
        estado = "FAILED" if fallo else "SUCCEEDED"
        detalles = ({"motivo": f"no arrancó: {fallo}"[:200]} if fallo
                    else {"version": version(), "resultado": "arrancó bien"})
        self.con.suscribir(f"{tema}/accepted", f"{tema}/rejected")
        ok, r = self.con.pedir(tema, {"status": estado, "statusDetails": detalles})
        PENDIENTE.unlink()
        print(f"  OTA {p['jobId']} confirmada: {estado if ok else r}")

    def recibir(self, topic: str, cuerpo: dict) -> None:
        if not topic.startswith(self.jobs):
            return
        ejecucion = cuerpo.get("execution")
        if not ejecucion or ejecucion["jobId"] in self.atendidos:
            return
        self.atendidos.add(ejecucion["jobId"])
        # Fuera del hilo de MQTT: la descarga tarda, y si bloqueara este
        # hilo la conexión dejaría de responder mientras tanto.
        threading.Thread(target=self.ota, args=(ejecucion,), daemon=True).start()

    def ota(self, ejecucion: dict) -> None:
        job, doc = ejecucion["jobId"], ejecucion.get("jobDocument", {})
        tema = f"{self.jobs}/{job}/update"
        if doc.get("operacion") != "ota":
            self.con.publicar(tema, {"status": "REJECTED",
                                     "statusDetails": {"motivo": "no sé hacer eso"}})
            return

        nueva = doc["version"]
        print(f"\n  OTA recibida: {version()} → {nueva}")
        self.con.publicar(tema, {"status": "IN_PROGRESS", "statusDetails": {"paso": "descargando"}})

        try:
            with urllib.request.urlopen(doc["url"], timeout=60) as r:
                datos = r.read()
        except Exception as e:
            print(f"  descarga fallida: {e}")
            self.con.publicar(tema, {"status": "FAILED",
                                     "statusDetails": {"motivo": f"descarga: {e}"[:200]}})
            return

        huella = hashlib.sha256(datos).hexdigest()
        if doc.get("sha256") and huella != doc["sha256"]:
            print("  la huella no coincide: NO flasheo")
            self.con.publicar(tema, {"status": "FAILED",
                                     "statusDetails": {"motivo": "sha256 no coincide"}})
            return

        try:
            cargar_firmware(datos)
        except Exception as e:
            print(f"  no es un firmware de esta placa ({e}): NO flasheo")
            self.con.publicar(tema, {"status": "FAILED", "statusDetails": {
                "motivo": f"no es un firmware de esta placa: {e}"[:200]}})
            return

        print(f"  descargados {len(datos)} bytes · sha256 correcto · firmware válido")
        MI_FIRMWARE.write_bytes(datos)
        MI_VERSION.write_text(nueva)
        PENDIENTE.write_text(json.dumps({"jobId": job}))
        print("  flasheado. Reinicio para arrancar con el nuevo…")
        self.reiniciar.set()

    def trabajar(self) -> bool:
        """Devuelve True si hay que reiniciar."""
        while not self.reiniciar.is_set():
            muestra = {**self.medir(), "firmware": version(),
                       "ts": round(time.time(), 1)}
            self.con.publicar(f"fablab/planta1/{OBJETO}/telemetria", muestra)
            # Lo mismo que imprime el ESP32 por el monitor serie: el JSON
            # entero, tal cual sale hacia AWS.
            print(f"  tx {json.dumps(muestra, separators=(',', ':'))}")
            self.reiniciar.wait(INTERVALO)
        self.con.cerrar()
        return True


def main() -> None:
    comprobar_configuracion()
    if not MI_CERT.exists():
        aprovisionar()
    while True:
        placa = Placa()
        placa.arrancar()
        if placa.trabajar():
            print("\n--- reinicio ---\n")
            time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nApagada.")
