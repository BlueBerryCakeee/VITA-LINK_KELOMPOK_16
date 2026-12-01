/*
 * VITA-Link Gateway LoRa Receiver (Posko Base Station)
 * Kelompok 16 - Desain Proyek FTUI
 *
 * Pinout SPI SX1276:
 * SCK: 18, MISO: 19, MOSI: 23, NSS: 5, RST: 2, DIO0: 4
 * Frekuensi: 915 MHz
 */

#include <Arduino.h>
#include <SPI.h>

#define LORA_SCK_PIN   18
#define LORA_MISO_PIN  19
#define LORA_MOSI_PIN  23
#define LORA_SS_PIN    5
#define LORA_RST_PIN   2
#define LORA_DIO0_PIN  4
#define LORA_FREQUENCY 915E6 // 915 MHz (Frekuensi Indonesia SDPPI)

// Register SX1276 LoRa
#define LORA_REG_FIFO                 0x00
#define LORA_REG_OP_MODE              0x01
#define LORA_REG_FRF_MSB              0x06
#define LORA_REG_FRF_MID              0x07
#define LORA_REG_FRF_LSB              0x08
#define LORA_REG_PA_CONFIG            0x09
#define LORA_REG_FIFO_ADDR_PTR        0x0D
#define LORA_REG_FIFO_TX_BASE_ADDR    0x0E
#define LORA_REG_FIFO_RX_BASE_ADDR    0x0F
#define LORA_REG_FIFO_RX_CURRENT_ADDR 0x10
#define LORA_REG_IRQ_FLAGS            0x12
#define LORA_REG_RX_NB_BYTES          0x13
#define LORA_REG_PKT_SNR_VALUE        0x19
#define LORA_REG_PKT_RSSI_VALUE       0x1A
#define LORA_REG_MODEM_CONFIG_1       0x1D
#define LORA_REG_MODEM_CONFIG_2       0x1E
#define LORA_REG_PREAMBLE_MSB         0x20
#define LORA_REG_PREAMBLE_LSB         0x21
#define LORA_REG_MODEM_CONFIG_3       0x26
#define LORA_REG_SYNC_WORD            0x39
#define LORA_REG_VERSION              0x42

// Mode Operasi
#define LORA_MODE_LONG_RANGE          0x80
#define LORA_MODE_SLEEP               0x00
#define LORA_MODE_STDBY               0x01
#define LORA_MODE_RX_CONTINUOUS       0x05

bool lora_ok = false;
unsigned long packets_received = 0;

uint8_t loraReadRegister(uint8_t address) {
  SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  digitalWrite(LORA_SS_PIN, LOW);
  SPI.transfer(address & 0x7F);
  uint8_t val = SPI.transfer(0x00);
  digitalWrite(LORA_SS_PIN, HIGH);
  SPI.endTransaction();
  return val;
}

void loraWriteRegister(uint8_t address, uint8_t val) {
  SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  digitalWrite(LORA_SS_PIN, LOW);
  SPI.transfer(address | 0x80);
  SPI.transfer(val);
  digitalWrite(LORA_SS_PIN, HIGH);
  SPI.endTransaction();
}

bool initLoRaReceiver() {
  pinMode(LORA_SS_PIN, OUTPUT);
  pinMode(LORA_RST_PIN, OUTPUT);
  digitalWrite(LORA_SS_PIN, HIGH);

  // Reset Hardware
  digitalWrite(LORA_RST_PIN, LOW);
  delay(20);
  digitalWrite(LORA_RST_PIN, HIGH);
  delay(20);

  SPI.begin(LORA_SCK_PIN, LORA_MISO_PIN, LORA_MOSI_PIN, -1);

  uint8_t version = loraReadRegister(LORA_REG_VERSION);
  if (version != 0x12) {
    Serial.printf("[GATEWAY] Chip ID terbaca 0x%02X (diharapkan 0x12). Modul LoRa belum terdeteksi!\n", version);
    return false;
  }

  // Masuk Sleep Mode
  loraWriteRegister(LORA_REG_OP_MODE, LORA_MODE_LONG_RANGE | LORA_MODE_SLEEP);
  delay(10);

  // Set Frekuensi
  uint64_t frf = ((uint64_t)LORA_FREQUENCY << 19) / 32000000;
  loraWriteRegister(LORA_REG_FRF_MSB, (uint8_t)(frf >> 16));
  loraWriteRegister(LORA_REG_FRF_MID, (uint8_t)(frf >> 8));
  loraWriteRegister(LORA_REG_FRF_LSB, (uint8_t)(frf >> 0));

  // FIFO Base Address
  loraWriteRegister(LORA_REG_FIFO_TX_BASE_ADDR, 0x00);
  loraWriteRegister(LORA_REG_FIFO_RX_BASE_ADDR, 0x00);

  // PA Config
  loraWriteRegister(LORA_REG_PA_CONFIG, 0x8F);

  // Modem Config: BW 125kHz, CR 4/5, SF7, CRC On
  loraWriteRegister(LORA_REG_MODEM_CONFIG_1, 0x72);
  loraWriteRegister(LORA_REG_MODEM_CONFIG_2, 0x74);
  loraWriteRegister(LORA_REG_MODEM_CONFIG_3, 0x04);

  // Preamble 8 & Sync Word 0x12
  loraWriteRegister(LORA_REG_PREAMBLE_MSB, 0x00);
  loraWriteRegister(LORA_REG_PREAMBLE_LSB, 0x08);
  loraWriteRegister(LORA_REG_SYNC_WORD, 0x12);

  // Masuk Mode RX Continuous (Mendengarkan paket terus menerus)
  loraWriteRegister(LORA_REG_OP_MODE, LORA_MODE_LONG_RANGE | LORA_MODE_RX_CONTINUOUS);

  Serial.printf("[GATEWAY] LoRa Receiver Siap pada %.1f MHz (SF7, BW 125kHz, SyncWord 0x12)\n", (double)(LORA_FREQUENCY / 1E6));
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n[GATEWAY] VITA-Link LoRa Receiver Posko SAR Siap");

  lora_ok = initLoRaReceiver();
  if (!lora_ok) {
    Serial.println("[ERROR] Inisialisasi LoRa gagal! Cek jumper SPI: SCK=18, MISO=19, MOSI=23, NSS=5, RST=2");
  }
}

String extractJsonVal(const String& json, const String& key) {
  String pat = "\"" + key + "\":";
  int idx = json.indexOf(pat);
  if (idx < 0) return "";
  int start = idx + pat.length();
  if (start < (int)json.length() && json[start] == '"') {
    start++;
    int end = json.indexOf('"', start);
    return (end > start) ? json.substring(start, end) : "";
  }
  int endComma = json.indexOf(',', start);
  int endBrace = json.indexOf('}', start);
  int end = (endComma >= 0 && (endBrace < 0 || endComma < endBrace)) ? endComma : endBrace;
  return (end > start) ? json.substring(start, end) : "";
}

void loop() {
  if (!lora_ok) {
    delay(1000);
    return;
  }

  // Cek apakah ada IRQ RxDone (Bit 6 RegIrqFlags)
  uint8_t irq = loraReadRegister(LORA_REG_IRQ_FLAGS);
  if (irq & 0x40) { // RxDone
    // Cek CRC error (Bit 5)
    bool crc_error = (irq & 0x20) != 0;

    // Clear IRQ flags
    loraWriteRegister(LORA_REG_IRQ_FLAGS, 0xFF);

    if (!crc_error) {
      uint8_t current_addr = loraReadRegister(LORA_REG_FIFO_RX_CURRENT_ADDR);
      uint8_t nb_bytes = loraReadRegister(LORA_REG_RX_NB_BYTES);

      loraWriteRegister(LORA_REG_FIFO_ADDR_PTR, current_addr);

      String packet = "";
      for (int i = 0; i < nb_bytes; i++) {
        packet += (char)loraReadRegister(LORA_REG_FIFO);
      }

      // Hitung RSSI dan SNR
      int raw_rssi = loraReadRegister(LORA_REG_PKT_RSSI_VALUE);
      int rssi = -157 + raw_rssi; // 915 MHz offset -157
      int raw_snr = (int8_t)loraReadRegister(LORA_REG_PKT_SNR_VALUE);
      float snr = raw_snr * 0.25;

      packets_received++;

      // Jika menerima JSON ringkas dari gelang ({"id":...}), ekspansi ke JSON lengkap untuk serial_bridge.py & Web GIS
      if (packet.startsWith("{\"id\":") && packet.endsWith("}")) {
        String id  = extractJsonVal(packet, "id");
        String sp  = extractJsonVal(packet, "sp");
        String bp  = extractJsonVal(packet, "bp");
        String tp  = extractJsonVal(packet, "tp");
        String tm  = extractJsonVal(packet, "tm") == "1" ? "true" : "false";
        String md  = extractJsonVal(packet, "md") == "1" ? "true" : "false";
        String la  = extractJsonVal(packet, "la");
        String ln  = extractJsonVal(packet, "ln");
        String gf  = extractJsonVal(packet, "gf") == "1" ? "true" : "false";
        String nv  = extractJsonVal(packet, "nv") == "1" ? "true" : "false";
        String st  = extractJsonVal(packet, "st");
        String ax  = extractJsonVal(packet, "ax") == "1" ? "true" : "false";
        String mx  = extractJsonVal(packet, "mx") == "1" ? "true" : "false";
        String ml  = extractJsonVal(packet, "ml") == "1" ? "true" : "false";
        String fg  = extractJsonVal(packet, "fg") == "1" ? "true" : "false";
        String pk  = extractJsonVal(packet, "pk");

        packet = "{\"device_id\":\"" + id + "\"" +
                 ",\"name\":\"Korban Fisik (Hardware ESP32)\"" +
                 ",\"spo2\":" + sp +
                 ",\"bpm\":" + bp +
                 ",\"temp\":" + tp +
                 ",\"temp_manual\":" + tm +
                 ",\"manDown\":" + md +
                 ",\"lat\":" + la +
                 ",\"lng\":" + ln +
                 ",\"rssi\":" + String(rssi) +
                 ",\"gateway_rssi\":" + String(rssi) +
                 ",\"gateway_snr\":" + String(snr, 1) +
                 ",\"gps_fixed\":" + gf +
                 ",\"nmea_valid\":" + nv +
                 ",\"satellites\":" + st +
                 ",\"adxl_ok\":" + ax +
                 ",\"adxl345_ok\":" + ax +
                 ",\"max30102_ok\":" + mx +
                 ",\"mlx90614_ok\":" + ml +
                 ",\"finger\":" + fg +
                 ",\"lora_ok\":true" +
                 ",\"lora_pkts\":" + pk + "}";
      } else if (packet.startsWith("{") && packet.endsWith("}")) {
        packet = packet.substring(0, packet.length() - 1); // Buang '}' penutup
        packet += ",\"gateway_rssi\":" + String(rssi) + ",\"gateway_snr\":" + String(snr, 1) + "}";
      }

      // Cetak payload JSON ke Serial Monitor / serial_bridge.py
      Serial.println(packet);
    }
  }
}
