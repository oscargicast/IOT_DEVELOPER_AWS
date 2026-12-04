/*
 * Ejemplo mínimo de MQTT en un ESP32, con ESP-IDF (sin Arduino).
 *
 * Hace lo mismo que ../mqtt_esp32/mqtt_esp32.ino:
 *   TRANSMITE  una muestra cada 5 segundos en  fablab/planta1/<ID>/telemetria
 *   RECIBE     órdenes en                      fablab/planta1/<ID>/comandos
 *
 * El Wi-Fi, la IP del broker y el ID no están en el código: se cambian con
 *   make menuconfig   →   "Laboratorio MQTT"
 * y quedan en sdkconfig, que no se sube a git.
 */

#include <errno.h>
#include <stdlib.h>
#include <string.h>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mqtt_client.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

static const char *TAG = "lab";

#define TOPIC_TELEMETRIA "fablab/planta1/" CONFIG_LAB_DEVICE_ID "/telemetria"
#define TOPIC_COMANDOS   "fablab/planta1/" CONFIG_LAB_DEVICE_ID "/comandos"

static esp_mqtt_client_handle_t mqtt;
static volatile bool mqtt_conectado;
static volatile uint32_t intervalo_ms = 5000; // un comando puede cambiarlo

// ------------------------------------------------------------------- MQTT

// Se ejecuta solo cuando LLEGA un mensaje: el broker nos lo empuja,
// no hace falta preguntar nada.
static void al_recibir(const esp_mqtt_event_t *evento)
{
    char texto[128];
    int n = evento->data_len < (int)sizeof(texto) - 1 ? evento->data_len : (int)sizeof(texto) - 1;
    memcpy(texto, evento->data, n);
    texto[n] = '\0';

    // El topic no termina en '\0': se imprime indicando su largo
    ESP_LOGI(TAG, "Comando recibido en %.*s: %s", evento->topic_len, evento->topic, texto);

    // Si el mensaje es un número, lo tomamos como el nuevo intervalo en segundos.
    long segundos = atol(texto);
    if (segundos >= 1 && segundos <= 3600) {
        intervalo_ms = segundos * 1000;
        ESP_LOGI(TAG, "Nuevo intervalo: %ld s", segundos);
    }
}

static void al_evento_mqtt(void *arg, esp_event_base_t base, int32_t id, void *datos)
{
    esp_mqtt_event_handle_t evento = datos;

    switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED:
        ESP_LOGI(TAG, "Conectado al broker.");
        mqtt_conectado = true;
        // En cada conexión: el broker no recuerda suscripciones de una sesión limpia
        esp_mqtt_client_subscribe(mqtt, TOPIC_COMANDOS, 0);
        ESP_LOGI(TAG, "Suscrito a %s", TOPIC_COMANDOS);
        break;
    case MQTT_EVENT_DISCONNECTED:
        mqtt_conectado = false;
        ESP_LOGW(TAG, "Desconectado del broker. Reintento automático en 10 s.");
        break;
    case MQTT_EVENT_DATA:
        al_recibir(evento);
        break;
    case MQTT_EVENT_ERROR:
        // Suele ser IP equivocada, otra red Wi-Fi o el cortafuegos del PC
        if (evento->error_handle->error_type == MQTT_ERROR_TYPE_TCP_TRANSPORT) {
            int e = evento->error_handle->esp_transport_sock_errno;
            ESP_LOGE(TAG, "No llego a %s:%d (errno %d: %s)",
                     CONFIG_LAB_MQTT_HOST, CONFIG_LAB_MQTT_PORT, e, strerror(e));
        }
        break;
    default:
        break;
    }
}

static void iniciar_mqtt(void)
{
    ESP_LOGI(TAG, "Conectando al broker %s:%d ...", CONFIG_LAB_MQTT_HOST, CONFIG_LAB_MQTT_PORT);

    const esp_mqtt_client_config_t config = {
        .broker.address = {
            .hostname = CONFIG_LAB_MQTT_HOST,
            .port = CONFIG_LAB_MQTT_PORT,
            .transport = MQTT_TRANSPORT_OVER_TCP,
        },
        .credentials.client_id = CONFIG_LAB_DEVICE_ID,
    };
    mqtt = esp_mqtt_client_init(&config);
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(mqtt, ESP_EVENT_ANY_ID, al_evento_mqtt, NULL));
    ESP_ERROR_CHECK(esp_mqtt_client_start(mqtt));
}

// ------------------------------------------------------------------ Wi-Fi

static void al_evento_wifi(void *arg, esp_event_base_t base, int32_t id, void *datos)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        // Motivo 201: no encuentra la red · 15 o 202: contraseña incorrecta
        const wifi_event_sta_disconnected_t *d = datos;
        ESP_LOGW(TAG, "Sin Wi-Fi (motivo %d). Reintentando...", d->reason);
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *e = datos;
        ESP_LOGI(TAG, "Conectado. Mi IP es " IPSTR, IP2STR(&e->ip_info.ip));
        // esp-mqtt se reconecta solo: basta con arrancarlo la primera vez
        if (!mqtt) {
            iniciar_mqtt();
        }
    }
}

static void conectar_wifi(void)
{
    ESP_LOGI(TAG, "Conectando a la red %s", CONFIG_LAB_WIFI_SSID);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    const wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, al_evento_wifi, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, al_evento_wifi, NULL));

    wifi_config_t config = { 0 };
    strlcpy((char *)config.sta.ssid, CONFIG_LAB_WIFI_SSID, sizeof(config.sta.ssid));
    strlcpy((char *)config.sta.password, CONFIG_LAB_WIFI_PASSWORD, sizeof(config.sta.password));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &config));
    ESP_ERROR_CHECK(esp_wifi_start());
}

// ------------------------------------------------------------------ programa

void app_main(void)
{
    if (CONFIG_LAB_WIFI_SSID[0] == '\0') {
        ESP_LOGE(TAG, "Falta el Wi-Fi: make menuconfig → Laboratorio MQTT");
        return;
    }

    // El Wi-Fi guarda su calibración en la memoria NVS
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    conectar_wifi();

    int64_t ultimo_envio_ms = 0;
    while (true) {
        int64_t ahora_ms = esp_timer_get_time() / 1000;

        if (mqtt_conectado && ahora_ms - ultimo_envio_ms >= intervalo_ms) {
            ultimo_envio_ms = ahora_ms;

            // Aquí leerías tu sensor de verdad. Por ahora, valores inventados.
            int decimas = 180 + esp_random() % 180; // 18.0 a 35.9 °C, en décimas
            int nivel = esp_random() % 101;

            char carga[64];
            snprintf(carga, sizeof(carga), "{\"temp\":%d.%d,\"nivel\":%d}",
                     decimas / 10, decimas % 10, nivel);

            esp_mqtt_client_publish(mqtt, TOPIC_TELEMETRIA, carga, 0, 0, 0);
            ESP_LOGI(TAG, "Enviado a %s: %s", TOPIC_TELEMETRIA, carga);
        }

        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
