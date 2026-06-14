/*
 * Nepal Police CRM + OSINT — ESP32 WiFi Sniffer Node
 * ---------------------------------------------------
 * Puts the ESP32 in promiscuous (monitor) mode, captures the SOURCE MAC + RSSI of
 * nearby 802.11 management frames (probe requests / beacons), and POSTs batches to
 * the platform's ingest endpoint:
 *
 *     POST https://<SERVER>/api/sensor/ingest
 *     { "sensor_id": "...", "lat": .., "lng": .., "detections": [ {mac,rssi,channel} ] }
 *
 * The backend (device_tracking.py) correlates those MACs against the MDMS device
 * registry to pinpoint a suspect. Channel-hops so it sees devices on all 2.4GHz APs.
 *
 * Board: any ESP32 dev module.  Arduino core: esp32 by Espressif (Boards Manager).
 * Libraries: WiFi, HTTPClient, WiFiClientSecure (all bundled with the esp32 core).
 *
 * LEGAL: only capture frames where you are authorised to (this is an authorised
 * Nepal Police field-deployment demo). MAC randomisation means modern phones rotate
 * their probe MAC; correlate the operator/MDMS-registered MAC for real identification.
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include "esp_wifi.h"

// ============================ CONFIG — edit these ============================
const char* WIFI_SSID = "YOUR_WIFI";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

// Server runs HTTPS with a self-signed cert; we skip cert validation on-device.
const char* SERVER_HOST = "192.168.1.100";   // laptop/server IP running main.py
const int   SERVER_PORT = 8000;

const char* SENSOR_ID = "sensor-esp32-01";   // unique per node
const float SENSOR_LAT = 27.7044;            // this node's fixed location
const float SENSOR_LNG = 85.3140;
const char* SENSOR_KEY = "";                 // set if server has OSINT_SENSOR_KEY

const uint32_t POST_EVERY_MS  = 4000;        // flush batch this often
const uint32_t HOP_EVERY_MS   = 250;         // channel-hop cadence
const int      MAX_BATCH      = 60;          // cap detections per POST
// ============================================================================

struct Det { uint8_t mac[6]; int8_t rssi; uint8_t ch; };
static Det   batch[MAX_BATCH];
static int   batchN = 0;
static uint8_t channel = 1;
static uint32_t lastPost = 0, lastHop = 0;
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

// promiscuous RX callback — runs in WiFi task context, keep it tiny
void IRAM_ATTR sniffer(void* buf, wifi_promiscuous_pkt_type_t type) {
  if (type != WIFI_PKT_MGMT) return;
  const wifi_promiscuous_pkt_t* p = (wifi_promiscuous_pkt_t*)buf;
  const uint8_t* payload = p->payload;
  // 802.11 source address = bytes 10..15 of the MAC header
  const uint8_t* src = payload + 10;
  portENTER_CRITICAL(&mux);
  if (batchN < MAX_BATCH) {
    memcpy(batch[batchN].mac, src, 6);
    batch[batchN].rssi = p->rx_ctrl.rssi;
    batch[batchN].ch   = channel;
    batchN++;
  }
  portEXIT_CRITICAL(&mux);
}

void startSniffer() {
  wifi_promiscuous_filter_t filter = { .filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT };
  esp_wifi_set_promiscuous_filter(&filter);
  esp_wifi_set_promiscuous_rx_cb(&sniffer);
  esp_wifi_set_promiscuous(true);
}

void macToStr(const uint8_t* m, char* out) {
  sprintf(out, "%02x:%02x:%02x:%02x:%02x:%02x", m[0], m[1], m[2], m[3], m[4], m[5]);
}

void flushBatch() {
  Det local[MAX_BATCH]; int n;
  portENTER_CRITICAL(&mux);
  n = batchN; memcpy(local, batch, sizeof(Det) * n); batchN = 0;
  portEXIT_CRITICAL(&mux);
  if (n == 0) return;

  // build JSON
  String json = "{\"sensor_id\":\"" + String(SENSOR_ID) + "\",\"lat\":" + String(SENSOR_LAT, 6) +
                ",\"lng\":" + String(SENSOR_LNG, 6) + ",\"detections\":[";
  char macs[18];
  for (int i = 0; i < n; i++) {
    macToStr(local[i].mac, macs);
    json += "{\"mac\":\"" + String(macs) + "\",\"rssi\":" + String(local[i].rssi) +
            ",\"channel\":" + String(local[i].ch) + "}";
    if (i < n - 1) json += ",";
  }
  json += "]}";

  // POST (promiscuous + STA briefly coexist; we re-enable sniffer after)
  WiFiClientSecure client; client.setInsecure();
  HTTPClient http;
  String url = "https://" + String(SERVER_HOST) + ":" + String(SERVER_PORT) + "/api/sensor/ingest";
  if (http.begin(client, url)) {
    http.addHeader("Content-Type", "application/json");
    if (strlen(SENSOR_KEY)) http.addHeader("X-Sensor-Key", SENSOR_KEY);
    int code = http.POST(json);
    Serial.printf("[POST] %d detections -> HTTP %d\n", n, code);
    http.end();
  }
}

void setup() {
  Serial.begin(115200);
  delay(300);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting WiFi");
  while (WiFi.status() != WL_CONNECTED) { delay(400); Serial.print("."); }
  Serial.printf("\nWiFi OK  IP=%s\n", WiFi.localIP().toString().c_str());
  startSniffer();
  esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
  Serial.printf("Sniffer up. sensor_id=%s\n", SENSOR_ID);
}

void loop() {
  uint32_t now = millis();
  if (now - lastHop > HOP_EVERY_MS) {       // hop 1..13 so we see every AP's clients
    channel = (channel % 13) + 1;
    esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
    lastHop = now;
  }
  if (now - lastPost > POST_EVERY_MS) {
    flushBatch();
    lastPost = now;
  }
  delay(10);
}
