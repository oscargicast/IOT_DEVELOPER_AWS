/*
 * =====================================================================
 *  Flota de ESP32: aprovisionamiento por MAC y OTA   (clase 8)
 * =====================================================================
 *
 *  Es el firmware de las placas que gestiona la pestaña FLOTA de la
 *  plataforma: ahí registras su MAC y le subes sus .bin.
 *
 *  Hace exactamente lo mismo que dispositivo.py (labs/09-flota-y-ota),
 *  pero en la placa. Si algo no te cuadra aquí, léelo allí: es más corto.
 *
 *  AL ARRANCAR mira si ya tiene certificado propio en su memoria (NVS):
 *
 *    NO lo tiene  -> está recién salida de fábrica. Se conecta con el
 *                    certificado GENÉRICO (el mismo en todas las placas),
 *                    genera su propia llave privada, pide que se la firmen
 *                    y pide que la registren dando su MAC. Si la MAC no
 *                    está en la tabla, AWS dice que no y aquí se acaba.
 *                    Si dice que sí, guarda el certificado y reinicia.
 *
 *    SÍ lo tiene  -> se conecta con el SUYO, reporta su versión en el
 *                    shadow, manda telemetría y escucha si hay una OTA.
 *
 *  LA LLAVE PRIVADA SE GENERA AQUÍ y no sale nunca de la placa. A AWS
 *  solo le llega la petición de firma (CSR), que lleva la parte pública.
 *
 *  PARA PREPARAR UNA VERSIÓN NUEVA: cambia VERSION_FIRMWARE, compila SIN
 *  subir por USB, y en la plataforma (pestaña Flota) elige el .bin que
 *  sale, escribe la misma versión y pulsa Actualizar:
 *
 *    pio run
 *    -> .pio/build/<entorno>/firmware.bin
 *
 *  PARA EMPEZAR DE CERO (que vuelva a aprovisionarse): mantén pulsado el
 *  botón BOOT durante el arranque. Borra el certificado propio de la NVS.
 *  En la tabla, la MAC sigue marcada como aprovisionada: rehabilítala con
 *  fabrica.py rehabilitar <mac> (labs/09-flota-y-ota).
 * =====================================================================
 */

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <Update.h>
#include <time.h>

#include "mbedtls/pk.h"
#include "mbedtls/ecp.h"
#include "mbedtls/x509_csr.h"
#include "mbedtls/entropy.h"
#include "mbedtls/ctr_drbg.h"
#include "mbedtls/sha256.h"

// Lo genera generar_secretos.py: endpoint, prefijo, certificado
// genérico y certificado raíz. El WiFi lo escribes tú.
#include "secretos.h"

// ---------------------------------------------------------------------
//  LA VERSIÓN DE ESTE FIRMWARE. Es lo único que cambias para una OTA.
// ---------------------------------------------------------------------
const char* VERSION_FIRMWARE = "1.1.0";

const int INTERVALO_MS = 10000;
// El botón BOOT no está en el mismo pin en todas las placas.
#ifdef ARDUINO_XIAO_ESP32C6
const int BOTON_BOOT = 9;
#else
const int BOTON_BOOT = 0;   // ESP32 clásico
#endif

// ---------------------------------------------------------------------

String mac;      // a4cf12b3c4d5: minúsculas y sin dos puntos, como en la tabla
String objeto;   // esp32-a4cf12b3c4d5
String plantilla = String(SECRETO_PREFIJO) + "-aprovisionamiento";

Preferences nvs;
WiFiClientSecure red;
PubSubClient mqtt(red);

// El certificado y la llave propios tienen que seguir vivos mientras
// dure la conexión: WiFiClientSecure guarda el puntero, no una copia.
String miCertificado;
String miLlave;

// Para esperar las respuestas de AWS (.../accepted o .../rejected).
String temaEsperado;
bool hayRespuesta = false;
bool respuestaAceptada = false;
String cuerpoRespuesta;

// Una OTA recibida, para atenderla en loop() y no dentro del callback.
String otaJob, otaUrl, otaSha, otaVersion;
bool otaPendiente = false;

// Por qué el router nos echó (o no nos dejó entrar) la última vez. Lo anota
// el propio WiFi en un evento; explicarFalloWifi() lo imprime.
volatile uint8_t motivoWifi = 0;


// =====================================================================
//  Lo de siempre: WiFi y hora
// =====================================================================

// Cuando el WiFi no conecta, lo peor que puede hacer una placa es quedarse
// imprimiendo puntos: quien la mira no sabe si esperar, si es la clave o si
// la red no existe. Esto dice cuál de las dos cosas pasa, y qué redes ve.
void explicarFalloWifi() {
  Serial.println();
  switch (WiFi.status()) {
    case WL_NO_SSID_AVAIL:
      Serial.println("  No veo la red \"" SECRETO_WIFI_SSID "\". ¿Está encendida? ¿Tu móvil tiene");
      Serial.println("  el punto de acceso activado? OJO: un ESP32 solo ve redes de 2,4 GHz.");
      Serial.println("  Si tu router o tu móvil emiten en 5 GHz, no la verá nunca.");
      break;
    case WL_CONNECT_FAILED:
      Serial.println("  Veo la red pero no me deja entrar: revisa la clave en secretos.h.");
      break;
    default:
      Serial.println("  Sin respuesta de \"" SECRETO_WIFI_SSID "\" todavía.");
  }
  if (motivoWifi) {
    Serial.printf("  Motivo que da el WiFi: %u (%s)\n", motivoWifi,
                  WiFi.disconnectReasonName((wifi_err_reason_t)motivoWifi));
  }
  // No se puede escanear con un intento de conexión a medias: devuelve -2.
  WiFi.disconnect();
  delay(300);
  int n = WiFi.scanNetworks();
  if (n < 0) {
    Serial.println("  No pude escanear las redes.");
    return;
  }
  Serial.printf("  Redes de 2,4 GHz que veo ahora: %d\n", n);
  for (int i = 0; i < n && i < 8; i++) {
    Serial.printf("    %-32s %d dBm\n", WiFi.SSID(i).c_str(), (int)WiFi.RSSI(i));
  }
  WiFi.scanDelete();
}

// Hay placas (S3 y C3 pequeñas, con la antena mal adaptada) que OYEN la red
// pero, emitiendo a toda potencia, el router no las oye bien a ellas: no
// llegan a entrar, o entran y luego se pierden los paquetes (DNS Failed,
// start_ssl_client -1). Con menos potencia funcionan. La placa que lo
// necesitó una vez lo apunta en la NVS y en el siguiente arranque ya
// empieza así.
bool potenciaBaja = false;

void bajarPotencia() {
  if (potenciaBaja) return;
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
  potenciaBaja = true;
  nvs.putBool("wifi_baja", true);
  Serial.println("  Bajo la potencia de emisión a 8,5 dBm (y lo recuerdo).");
}

void conectarWifi() {
  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t info) {
    motivoWifi = info.wifi_sta_disconnected.reason;
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA);
  // Con repetidores o una red en malla hay varios puntos de acceso con el
  // mismo nombre. Por defecto la placa se engancha al PRIMERO que encuentra,
  // aunque esté lejos; así los mira todos y entra por el de más señal.
  WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN);
  WiFi.begin(SECRETO_WIFI_SSID, SECRETO_WIFI_PASSWORD);
  if (nvs.isKey("wifi_baja")) {
    WiFi.setTxPower(WIFI_POWER_8_5dBm);
    potenciaBaja = true;
  }
  Serial.print("WiFi \"" SECRETO_WIFI_SSID "\"");
  if (potenciaBaja) Serial.print(" (potencia baja)");
  unsigned long inicio = millis();
  while (WiFi.status() != WL_CONNECTED) {
    delay(400);
    Serial.print(".");
    if (millis() - inicio > 20000) {
      explicarFalloWifi();
      // Y se vuelve a intentar: el móvil se puede encender después.
      WiFi.disconnect();
      delay(500);
      motivoWifi = 0;
      WiFi.begin(SECRETO_WIFI_SSID, SECRETO_WIFI_PASSWORD);
      bajarPotencia();
      Serial.print("Reintento");
      inicio = millis();
    }
  }
  Serial.println(" conectado");
}

// TLS comprueba la fecha de caducidad de los certificados. Con el reloj
// en 1970 todo parece "aún no válido" y la conexión falla sin explicar por qué.
void ponerEnHora() {
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  Serial.print("Hora");
  while (time(nullptr) < 1700000000) {
    delay(300);
    Serial.print(".");
  }
  Serial.println(" ok");
}

String miMac() {
  String m = WiFi.macAddress();   // "A4:CF:12:B3:C4:D5"
  m.replace(":", "");
  m.toLowerCase();
  return m;
}


// =====================================================================
//  MQTT: publicar y esperar la respuesta de AWS
// =====================================================================

void alRecibir(char* tema, byte* datos, unsigned int largo);

bool conectarMqtt(const char* cert, const char* llave, const String& cliente) {
  red.setCACert(AWS_ROOT_CA);
  red.setCertificate(cert);
  red.setPrivateKey(llave);
  mqtt.setServer(SECRETO_AWS_ENDPOINT, 8883);
  mqtt.setCallback(alRecibir);
  // La respuesta con el certificado firmado y la URL firmada de la OTA
  // pasan de 2 KB. Con los 256 bytes por defecto llegan cortadas, o no
  // llegan, y PubSubClient no avisa.
  mqtt.setBufferSize(6144);
  for (int i = 0; i < 5; i++) {
    if (mqtt.connect(cliente.c_str())) return true;
    Serial.printf("  MQTT rc=%d, reintento\n", mqtt.state());
    // WiFi "conectado" pero sin poder ni preguntar la IP del endpoint: el
    // router no nos oye bien. Un certificado malo no daría este fallo.
    IPAddress ip;
    if (!WiFi.hostByName(SECRETO_AWS_ENDPOINT, ip)) bajarPotencia();
    delay(2000);
  }
  return false;
}

// Publica y espera a que llegue .../accepted o .../rejected.
bool pedir(const String& tema, const String& cuerpo, unsigned long espera = 15000) {
  temaEsperado = tema;
  hayRespuesta = false;
  cuerpoRespuesta = "";
  mqtt.publish(tema.c_str(), cuerpo.c_str());
  unsigned long inicio = millis();
  while (!hayRespuesta && millis() - inicio < espera) {
    mqtt.loop();
    delay(10);
  }
  return hayRespuesta && respuestaAceptada;
}

void suscribir(const String& tema) {
  mqtt.subscribe(tema.c_str(), 1);
  // PubSubClient no avisa de cuándo AWS confirma la suscripción. Si se
  // publica la petición justo después, la respuesta puede llegar antes
  // de que haya nadie escuchando, y se pierde.
  for (int i = 0; i < 20; i++) { mqtt.loop(); delay(25); }
}


// =====================================================================
//  1. Recién salida de fábrica: pedir identidad
// =====================================================================

// Genera una llave EC P-256 y la petición de firma, las dos en PEM.
bool generarLlaveYCsr(String& llavePem, String& csrPem) {
  mbedtls_pk_context pk;
  mbedtls_entropy_context entropia;
  mbedtls_ctr_drbg_context azar;
  mbedtls_x509write_csr csr;
  static unsigned char buf[1600];
  const char* semilla = "flota-esp32";
  String sujeto = "CN=" + objeto;
  bool ok = false;

  mbedtls_pk_init(&pk);
  mbedtls_entropy_init(&entropia);
  mbedtls_ctr_drbg_init(&azar);
  mbedtls_x509write_csr_init(&csr);

  if (mbedtls_ctr_drbg_seed(&azar, mbedtls_entropy_func, &entropia,
                            (const unsigned char*)semilla, strlen(semilla)) != 0) goto fin;
  if (mbedtls_pk_setup(&pk, mbedtls_pk_info_from_type(MBEDTLS_PK_ECKEY)) != 0) goto fin;
  if (mbedtls_ecp_gen_key(MBEDTLS_ECP_DP_SECP256R1, mbedtls_pk_ec(pk),
                          mbedtls_ctr_drbg_random, &azar) != 0) goto fin;

  memset(buf, 0, sizeof(buf));
  if (mbedtls_pk_write_key_pem(&pk, buf, sizeof(buf)) != 0) goto fin;
  llavePem = String((char*)buf);

  mbedtls_x509write_csr_set_key(&csr, &pk);
  mbedtls_x509write_csr_set_md_alg(&csr, MBEDTLS_MD_SHA256);
  if (mbedtls_x509write_csr_set_subject_name(&csr, sujeto.c_str()) != 0) goto fin;

  memset(buf, 0, sizeof(buf));
  if (mbedtls_x509write_csr_pem(&csr, buf, sizeof(buf), mbedtls_ctr_drbg_random, &azar) != 0) goto fin;
  csrPem = String((char*)buf);
  ok = true;

fin:
  mbedtls_x509write_csr_free(&csr);
  mbedtls_ctr_drbg_free(&azar);
  mbedtls_entropy_free(&entropia);
  mbedtls_pk_free(&pk);
  return ok;
}

void aprovisionar() {
  Serial.printf("\nSoy %s y no tengo certificado propio. Me conecto con el genérico.\n", mac.c_str());

  String llavePem, csrPem;
  if (!generarLlaveYCsr(llavePem, csrPem)) {
    Serial.println("No pude generar la llave. Reinicio.");
    delay(5000);
    ESP.restart();
  }

  if (!conectarMqtt(CERT_GENERICO, LLAVE_GENERICA, "aprov-" + mac)) {
    Serial.println("No me pude conectar con el genérico. ¿Endpoint correcto? ¿Política adjunta?");
    delay(10000);
    ESP.restart();
  }

  // Paso 1: que me firmen la llave.
  String base = "$aws/certificates/create-from-csr/json";
  suscribir(base + "/accepted");
  suscribir(base + "/rejected");
  JsonDocument peticion;
  peticion["certificateSigningRequest"] = csrPem;
  String cuerpo;
  serializeJson(peticion, cuerpo);
  if (!pedir(base, cuerpo)) {
    Serial.println("AWS no firmó mi CSR: " + cuerpoRespuesta);
    delay(10000);
    ESP.restart();
  }
  JsonDocument firmado;
  deserializeJson(firmado, cuerpoRespuesta);
  String certificado = firmado["certificatePem"].as<String>();
  String token = firmado["certificateOwnershipToken"].as<String>();
  Serial.println("  1/2 certificado firmado (aún NO sirve: falta registrarme)");

  // Paso 2: que me registren. Aquí es donde se mira la MAC.
  base = "$aws/provisioning-templates/" + plantilla + "/provision/json";
  suscribir(base + "/accepted");
  suscribir(base + "/rejected");
  JsonDocument registro;
  registro["certificateOwnershipToken"] = token;
  registro["parameters"]["MAC"] = mac;
  cuerpo = "";
  serializeJson(registro, cuerpo);
  bool ok = pedir(base, cuerpo);
  mqtt.disconnect();

  if (!ok) {
    Serial.println("  2/2 RECHAZADA: " + cuerpoRespuesta);
    Serial.println("  ¿Está mi MAC dada de alta? fabrica.py alta " + mac);
    // No reintentar en bucle: la respuesta no va a cambiar sola. Pero
    // tampoco esperar mucho: quien la registra en la plataforma quiere
    // verla entrar, no pulsar reset. Dos minutos son pocos intentos al
    // día (cada uno deja un certificado sin usar, que fabrica.py limpiar
    // borra) y ninguna espera larga.
    Serial.println("  Vuelvo a intentarlo en 2 minutos (o pulsa RESET).");
    delay(120000UL);
    ESP.restart();
  }

  nvs.putString("cert", certificado);
  nvs.putString("llave", llavePem);
  Serial.println("  2/2 registrada como " + objeto + ". Certificado guardado. Reinicio.");
  delay(1000);
  ESP.restart();
}


// =====================================================================
//  2. Trabajando: telemetría, shadow y OTA
// =====================================================================

void alRecibir(char* tema, byte* datos, unsigned int largo) {
  String t(tema);
  String cuerpo;
  cuerpo.reserve(largo);
  for (unsigned int i = 0; i < largo; i++) cuerpo += (char)datos[i];

  // ¿Es la respuesta que estamos esperando?
  if (temaEsperado.length() && t.startsWith(temaEsperado + "/")) {
    respuestaAceptada = t.endsWith("/accepted");
    cuerpoRespuesta = cuerpo;
    hayRespuesta = true;
    return;
  }

  // ¿Es un trabajo nuevo? Llega por notify-next o al preguntar por $next.
  if (t.endsWith("/jobs/notify-next") || t.endsWith("/jobs/$next/get/accepted")) {
    JsonDocument doc;
    if (deserializeJson(doc, cuerpo)) return;
    JsonObject ejecucion = doc["execution"];
    if (ejecucion.isNull()) return;
    String job = ejecucion["jobId"].as<String>();
    if (job == otaJob) return;   // ya lo tengo
    JsonObject jd = ejecucion["jobDocument"];
    if (jd["operacion"] != "ota") return;
    otaJob = job;
    otaUrl = jd["url"].as<String>();
    otaSha = jd["sha256"].as<String>();
    otaVersion = jd["version"].as<String>();
    otaPendiente = true;   // se atiende en loop(), no aquí
  }
}

void estadoJob(const String& job, const char* estado, const String& detalle) {
  JsonDocument d;
  d["status"] = estado;
  d["statusDetails"]["detalle"] = detalle;
  d["statusDetails"]["version"] = VERSION_FIRMWARE;
  String cuerpo;
  serializeJson(d, cuerpo);
  mqtt.publish(("$aws/things/" + objeto + "/jobs/" + job + "/update").c_str(), cuerpo.c_str());
}

// Descarga el .bin, lo va escribiendo en la otra partición y calcula su
// huella a la vez. Si la huella no coincide con la del Job, se aborta y
// la placa sigue con el firmware de siempre.
//
// Con un WiFi flojo la conexión se corta o se estanca a mitad. En vez de
// empezar de cero (y volver a tardar minutos), se reanuda donde se quedó
// pidiéndole a S3 solo lo que falta (cabecera Range). La huella no se
// pierde: se va calculando por trozos, así que da igual en cuántas
// conexiones llegue el archivo.
bool aplicarOta(String& motivo) {
  mbedtls_sha256_context sha;
  mbedtls_sha256_init(&sha);
  mbedtls_sha256_starts(&sha, 0);

  size_t total = 0;          // bytes ya escritos y ya contados en la huella
  int largo = -1;            // tamaño completo: lo dice el primer GET
  bool empezado = false;     // Update.begin ya se hizo
  const unsigned long inicio = millis();
  unsigned long ultimoAviso = 0;
  const int INTENTOS = 6;

  // Cualquier salida con error pasa por aquí: se limpia lo que se abrió.
  auto fallo = [&](const String& m) {
    motivo = m;
    if (empezado) Update.abort();
    mbedtls_sha256_free(&sha);
    return false;
  };

  for (int intento = 1; intento <= INTENTOS; intento++) {
    WiFiClientSecure web;
    web.setCACert(AWS_ROOT_CA);   // S3 usa la misma raíz que IoT Core
    // Los plazos por defecto son de 5 segundos, y el apretón de manos TLS con
    // S3 más la primera respuesta, con un WiFi flojo, pueden tardar más. Con
    // el plazo por defecto la descarga fallaba con HTTP -11 (read timeout)
    // sin llegar a empezar. Visto en una placa real con la red a -67 dBm.
    web.setHandshakeTimeout(30);
    HTTPClient http;
    http.setConnectTimeout(20000);
    http.setTimeout(30000);
    http.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
    if (!http.begin(web, otaUrl)) return fallo("URL no válida");
    // Si ya hay algo descargado, solo lo que falta.
    if (total > 0) http.addHeader("Range", "bytes=" + String(total) + "-");

    int codigo = http.GET();
    const int esperado = total > 0 ? 206 : 200;
    if (codigo != esperado) {
      String m = "HTTP " + String(codigo);
      if (codigo < 0) m += " (" + HTTPClient::errorToString(codigo) + ")";
      http.end();
      // Un código positivo (403: la URL caducó, dura una hora; 404...) no
      // se arregla reintentando. Un negativo es un fallo de red, y sí.
      if (codigo > 0 || intento == INTENTOS) return fallo(m);
      Serial.println("  " + m + ": reintento");
      delay(2000);
      continue;
    }

    if (!empezado) {
      largo = http.getSize();
      if (!Update.begin(largo > 0 ? largo : UPDATE_SIZE_UNKNOWN)) {
        http.end();
        return fallo("no cabe: " + String(Update.errorString()));
      }
      empezado = true;
      Serial.printf("  descargando %d bytes\n", largo);
    }

    auto* flujo = http.getStreamPtr();
    uint8_t buf[2048];
    unsigned long ultimoDato = millis();
    while (largo < 0 || total < (size_t)largo) {
      size_t hay = flujo->available();
      if (!hay) {
        // 20 s sin una sola palabra: la conexión está muerta aunque
        // no lo diga. Se sale a reanudar.
        if (millis() - ultimoDato > 20000 || !http.connected()) break;
        mqtt.loop();
        delay(5);
        continue;
      }
      size_t n = flujo->readBytes(buf, hay < sizeof(buf) ? hay : sizeof(buf));
      mbedtls_sha256_update(&sha, buf, n);
      if (Update.write(buf, n) != n) {
        http.end();
        return fallo("fallo al escribir: " + String(Update.errorString()));
      }
      total += n;
      ultimoDato = millis();
      mqtt.loop();   // que la conexión MQTT no se caiga mientras descarga
      if (millis() - ultimoAviso > 10000) {
        ultimoAviso = millis();
        Serial.printf("  %u / %d bytes · %lu s\n", (unsigned)total, largo, (millis() - inicio) / 1000);
      }
    }
    http.end();

    if (largo < 0 || total >= (size_t)largo) break;   // llegó entero
    Serial.printf("  conexión cortada en %u de %d bytes · reanudo (intento %d de %d)\n",
                  (unsigned)total, largo, intento + 1, INTENTOS);
    delay(1000);
  }

  // Primero ¿llegó entero? Una descarga incompleta daría una huella
  // distinta y se acusaría al archivo cuando el problema fue la red.
  if (largo > 0 && total != (size_t)largo) {
    return fallo("descarga incompleta: " + String((unsigned)total) + " de " + String(largo) + " bytes");
  }

  unsigned char huella[32];
  mbedtls_sha256_finish(&sha, huella);
  mbedtls_sha256_free(&sha);
  char hex[65];
  for (int i = 0; i < 32; i++) sprintf(hex + i * 2, "%02x", huella[i]);
  hex[64] = 0;

  if (otaSha.length() && otaSha != String(hex)) {
    Update.abort();
    motivo = "sha256 no coincide";
    return false;
  }
  // Update.end comprueba además que sea una imagen de ESP32 válida. Un
  // .bin de prueba (fabrica.py subir-prueba) falla aquí, y está bien:
  // la placa sigue con su firmware y el Job queda como FAILED.
  if (!Update.end(true)) {
    motivo = "imagen no válida: " + String(Update.errorString());
    return false;
  }
  Serial.printf("  %u bytes en %lu s · sha256 correcto · imagen válida\n",
                (unsigned)total, (millis() - inicio) / 1000);
  return true;
}

void atenderOta() {
  otaPendiente = false;
  Serial.printf("\nOTA recibida: %s -> %s\n", VERSION_FIRMWARE, otaVersion.c_str());
  estadoJob(otaJob, "IN_PROGRESS", "descargando");
  mqtt.loop();

  String motivo;
  if (!aplicarOta(motivo)) {
    Serial.println("  OTA fallida: " + motivo);
    estadoJob(otaJob, "FAILED", motivo);
    mqtt.loop();
    return;
  }
  // NO se dice SUCCEEDED todavía: eso se dice al arrancar con la versión
  // nueva. Se apunta el Job en la NVS para acordarse tras el reinicio.
  nvs.putString("ota_job", otaJob);
  nvs.putString("ota_ver", otaVersion);
  Serial.println("  Flasheado. Reinicio para arrancar con el nuevo...");
  delay(500);
  ESP.restart();
}

// Al arrancar: ¿vengo de una OTA? Entonces ahora sí sé si salió bien.
void confirmarOtaPendiente() {
  if (!nvs.isKey("ota_job")) return;
  String job = nvs.getString("ota_job");
  if (!job.length()) return;
  String esperada = nvs.isKey("ota_ver") ? nvs.getString("ota_ver") : "";
  if (esperada == VERSION_FIRMWARE) {
    estadoJob(job, "SUCCEEDED", "arrancó bien");
    Serial.println("OTA " + job + " confirmada: SUCCEEDED");
  } else {
    // Arrancó, pero con otra versión: el .bin subido no era el que dice
    // la versión pedida, o el gestor de arranque volvió al anterior.
    estadoJob(job, "FAILED", "arrancó con " + String(VERSION_FIRMWARE) + " y se esperaba " + esperada);
    Serial.println("OTA " + job + ": arrancó con otra versión, FAILED");
  }
  nvs.remove("ota_job");
  nvs.remove("ota_ver");
}

void operar() {
  if (!conectarMqtt(miCertificado.c_str(), miLlave.c_str(), objeto)) {
    Serial.println("No me pude conectar con mi certificado. Reinicio.");
    delay(10000);
    ESP.restart();
  }
  Serial.printf("\nArranco como %s con firmware %s\n", objeto.c_str(), VERSION_FIRMWARE);

  String jobs = "$aws/things/" + objeto + "/jobs";
  suscribir(jobs + "/notify-next");
  suscribir(jobs + "/$next/get/accepted");
  confirmarOtaPendiente();

  // Lo que tengo de verdad, en el shadow. La fábrica lo lee de aquí.
  JsonDocument sombra;
  sombra["state"]["reported"]["firmware"] = VERSION_FIRMWARE;
  sombra["state"]["reported"]["mac"] = mac;
  String cuerpo;
  serializeJson(sombra, cuerpo);
  mqtt.publish(("$aws/things/" + objeto + "/shadow/update").c_str(), cuerpo.c_str());

  // ¿Hay ya un trabajo esperándome?
  mqtt.publish((jobs + "/$next/get").c_str(), "{}");
}


// =====================================================================

void setup() {
  Serial.begin(115200);
  delay(1500);
  pinMode(BOTON_BOOT, INPUT_PULLUP);
  nvs.begin("flota", false);

  conectarWifi();
  ponerEnHora();
  mac = miMac();
  objeto = "esp32-" + mac;

  if (digitalRead(BOTON_BOOT) == LOW) {
    Serial.println("BOOT pulsado: borro mi certificado propio.");
    nvs.remove("cert");
    nvs.remove("llave");
  }

  // isKey antes de leer: pedir una clave que no existe imprime un error
  // rojo (nvs_get_str ... NOT_FOUND) en cada primer arranque. No es un
  // fallo, es lo normal en una placa recién salida de fábrica, y asusta.
  miCertificado = nvs.isKey("cert") ? nvs.getString("cert") : "";
  miLlave = nvs.isKey("llave") ? nvs.getString("llave") : "";
  if (!miCertificado.length() || !miLlave.length()) {
    aprovisionar();   // termina siempre en un reinicio
  }
  operar();
}

void loop() {
  static unsigned long ultima = 0;

  if (!mqtt.connected()) operar();
  mqtt.loop();
  if (otaPendiente) atenderOta();

  if (millis() - ultima > INTERVALO_MS) {
    ultima = millis();
    JsonDocument d;
    d["nivel1"] = random(300, 700) / 10.0;   // por debajo de 80: sin correos de alarma
    d["temp2"] = random(180, 280) / 10.0;
    d["firmware"] = VERSION_FIRMWARE;
    d["ts"] = time(nullptr);
    String cuerpo;
    serializeJson(d, cuerpo);
    mqtt.publish(("fablab/planta1/" + objeto + "/telemetria").c_str(), cuerpo.c_str());
    Serial.println("tx " + cuerpo);
  }
}
