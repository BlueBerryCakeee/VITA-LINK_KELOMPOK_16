# VITA-Link - Serial Port Bridge Gateway (ESP32 -> Server)
# Kelompok 16 - Desain Proyek FTUI

import argparse
import json
import os
import sys
import threading
import time
import requests
import serial
import serial.tools.list_ports

DEFAULT_SERVER_URL = "http://localhost:8000/api/telemetry/inject"

def list_available_ports():
    ports = serial.tools.list_ports.comports()
    print("\n[INFO] Daftar port serial:")
    for p in ports:
        print(f"  {p.device:<8} : {p.description}")
    print()
    return ports

def auto_detect_esp32_port(preferred_port=None):
    ports = serial.tools.list_ports.comports()
    if not ports:
        return preferred_port or "COM23"
    
    port_devices = [p.device.upper() for p in ports]
    if preferred_port and preferred_port.upper() in port_devices:
        return preferred_port
        
    for p in ports:
        desc = (p.description or "").lower()
        hwid = (p.hwid or "").lower()
        if "bluetooth" in desc:
            continue
        if any(keyword in desc or keyword in hwid for keyword in ["ch340", "cp210", "usb-serial", "uart", "esp32"]):
            return p.device

    non_bt = [p for p in ports if "bluetooth" not in (p.description or "").lower()]
    return non_bt[0].device if non_bt else (preferred_port or "COM23")

def parse_telemetry_line(raw_line):
    raw_line = raw_line.strip()
    if not raw_line:
        return None

    # Format JSON terstruktur dari ESP32 (mendukung JSON penuh maupun JSON ringkas LoRa)
    if raw_line.startswith("{") and raw_line.endswith("}"):
        try:
            obj = json.loads(raw_line)
            if "id" in obj and "device_id" not in obj:
                def _b(v):
                    return bool(int(v)) if isinstance(v, (int, float, str)) and str(v).isdigit() else bool(v)
                expanded = {
                    "device_id": str(obj.get("id", "BRACELET-01")),
                    "name": obj.get("name", "Korban Fisik (Hardware ESP32)"),
                    "spo2": float(obj.get("sp", 0.0)),
                    "bpm": int(float(obj.get("bp", 0))),
                    "temp": float(obj.get("tp", 0.0)),
                    "temp_manual": _b(obj.get("tm", 0)),
                    "manDown": _b(obj.get("md", 0)),
                    "lat": float(obj.get("la", 0.0)),
                    "lng": float(obj.get("ln", 0.0)),
                    "gps_fixed": _b(obj.get("gf", 0)),
                    "nmea_valid": _b(obj.get("nv", 0)),
                    "satellites": int(float(obj.get("st", 0))),
                    "adxl_ok": _b(obj.get("ax", 0)),
                    "adxl345_ok": _b(obj.get("ax", 0)),
                    "max30102_ok": _b(obj.get("mx", 0)),
                    "mlx90614_ok": _b(obj.get("ml", 0)),
                    "finger": _b(obj.get("fg", 0)),
                    "lora_ok": True,
                    "lora_pkts": int(float(obj.get("pk", 0))),
                }
                if "gateway_rssi" in obj:
                    expanded["gateway_rssi"] = obj["gateway_rssi"]
                    expanded["rssi"] = obj["gateway_rssi"]
                elif "rssi" in obj:
                    expanded["rssi"] = obj["rssi"]
                if "gateway_snr" in obj:
                    expanded["gateway_snr"] = obj["gateway_snr"]
                return expanded
            return obj
        except Exception:
            pass

    # Format CSV: device_id,spo2,bpm,temp,man_down,lat,lng,rssi
    parts = raw_line.split(",")
    if len(parts) >= 8:
        try:
            return {
                "device_id": parts[0].strip(),
                "spo2": float(parts[1]),
                "bpm": int(float(parts[2])),
                "temp": float(parts[3]),
                "manDown": bool(int(parts[4])),
                "lat": float(parts[5]),
                "lng": float(parts[6]),
                "rssi": int(float(parts[7]))
            }
        except Exception:
            pass

    return None

def console_input_loop(ser):
    """Thread latar belakang untuk mengirimkan input interaktif jika pengguna mengetik angka atau perintah"""
    while True:
        try:
            user_input = sys.stdin.readline().strip()
            if user_input and ser and ser.is_open:
                ser.write((user_input + "\n").encode("utf-8"))
                print(f"  [PERINTAH DIKIRIM KE ESP32] -> {user_input}")
        except Exception:
            break

def run_serial_bridge(port_name="auto", baud_rate=115200, server_url=None, bridge_key=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

    target_port = auto_detect_esp32_port(port_name if port_name and port_name.lower() != "auto" else None)
    inject_url = server_url or DEFAULT_SERVER_URL
    if not inject_url.endswith("/api/telemetry/inject"):
        inject_url = inject_url.rstrip("/") + "/api/telemetry/inject"
    api_key = (bridge_key if bridge_key is not None else os.environ.get("BRIDGE_API_KEY", "")).strip()
    post_headers = {"X-Bridge-Key": api_key} if api_key else {}

    print(f"\n[BRIDGE] VITA-Link Serial Bridge")
    print(f"Port  : {target_port} ({baud_rate} baud)")
    print(f"Server: {inject_url}")
    if api_key:
        print("Auth  : X-Bridge-Key Aktif")
    print("Kontrol: 'jatuh' (alarm), 'swap' (pin GPS), 'baud' (baudrate), angka (suhu)\n", flush=True)

    while True:
        ser = None
        try:
            print(f"[*] Menghubungkan ke port {target_port}...", flush=True)
            ser = serial.Serial(target_port, baud_rate, timeout=1.0)
            time.sleep(1.5)
            print(f"[OK] Terhubung ke {target_port}. ESP32 siap berkomunikasi.\n", flush=True)

            # Mulai thread input console jika belum aktif
            input_thread = threading.Thread(target=console_input_loop, args=(ser,), daemon=True)
            input_thread.start()

            while True:
                if ser.in_waiting > 0:
                    raw = ser.readline().decode("utf-8", errors="replace").strip().replace("\r", "")
                    if not raw:
                        continue

                    # Tampilkan notifikasi event penting dari ESP32
                    if raw.startswith("[CMD]") or raw.startswith("[ALERT]") or raw.startswith("[GPS") or raw.startswith("[I2C HOTPLUG]"):
                        print(f"[EVENT] {raw}\n", flush=True)
                        continue

                    # Saring baris header atau debug mentah agar tidak menumpuk di terminal
                    if (raw.startswith("---") or raw.startswith("===") or "VITA-Link" in raw or 
                        "STATUS DETEKSI" in raw or "Departemen" in raw or raw.startswith("- Akselerometer") or 
                        raw.startswith("- Sensor") or raw.startswith("- GPS") or raw.startswith("[DATA TELEMETRI]") or 
                        raw.startswith("  SPO2") or raw.startswith("  BPM") or raw.startswith("  Suhu") or 
                        raw.startswith("  GPS") or raw.startswith("  Status") or raw.startswith("  Gerak")):
                        continue

                    data = parse_telemetry_line(raw)
                    if data:
                        bpm_val    = data.get('bpm', 0)
                        spo2_val   = data.get('spo2', 0)
                        temp_val   = data.get('temp', 0)
                        lat_val    = data.get('lat', 0.0)
                        lng_val    = data.get('lng', 0.0)
                        gps_fixed  = data.get('gps_fixed', False)
                        gps_bytes  = data.get('gps_bytes', 0)
                        nmea_valid = data.get('nmea_valid', False)
                        gps_baud   = data.get('gps_baud', 9600)
                        sats_seen  = data.get('satellites', 0)
                        adxl_ok    = data.get('adxl345_ok', False) or data.get('adxl_ok', False)
                        max_ok     = data.get('max30102_ok', False)
                        finger     = data.get('finger', False)
                        man_down   = data.get('manDown', False)
                        gps_pin    = data.get('gps_pin', 16)

                        if max_ok and finger:
                            if bpm_val > 0:
                                spo2_str = f"{spo2_val:.1f} %"
                                bpm_str  = f"{bpm_val} bpm"
                            else:
                                spo2_str = "Mengukur Denyut..."
                                bpm_str  = "Mengukur Denyut..."
                        elif max_ok and not finger:
                            spo2_str = "-- (Tempelkan Jari)"
                            bpm_str  = "-- (Tempelkan Jari)"
                        else:
                            spo2_str = "-- (Belum Terpasang)"
                            bpm_str  = "-- (Belum Terpasang)"

                        mlx_ok = data.get('mlx90614_ok', False)
                        temp_manual = data.get('temp_manual', False)
                        if mlx_ok:
                            temp_str = f"{temp_val:.1f} C"
                        elif temp_manual:
                            temp_str = f"{temp_val:.1f} C (Manual)"
                        else:
                            temp_str = "-- (Belum Terpasang)"

                        if gps_fixed and lat_val != 0.0:
                            gps_str = f"{lat_val:.6f}, {lng_val:.6f} (FIX - Satelit: {sats_seen})"
                        elif nmea_valid:
                            gps_str = f"Sinyal NMEA Aktif ({gps_bytes} byte di Pin {gps_pin}, {gps_baud} bps) - Menunggu Kunci Satelit"
                        elif gps_bytes > 10:
                            gps_str = f"Menerima Data UART ({gps_bytes} byte di Pin {gps_pin}) - Mencari Baudrate/NMEA"
                        else:
                            gps_str = f"Menunggu Sinyal UART (0 byte di Pin {gps_pin})"

                        status_str = "[ALERT] MAN-DOWN (JATUH)" if man_down else "[OK] Normal"

                        # Kirim ke backend Web GIS (timeout 5.0s agar aman untuk server cloud)
                        web_status = ""
                        try:
                            res = requests.post(inject_url, json=data, headers=post_headers, timeout=5.0)
                            if res.status_code == 200:
                                web_status = "[OK] Terkirim ke Web GIS"
                            elif res.status_code == 401:
                                web_status = "[AUTH ERROR] X-Bridge-Key tidak cocok"
                            else:
                                web_status = f"[WARN] HTTP {res.status_code}"
                        except requests.exceptions.ConnectionError:
                            web_status = "[WARN] Server offline"
                        except requests.exceptions.Timeout:
                            web_status = "[WARN] Server timeout (>5s)"
                        except Exception as err:
                            web_status = f"[ERROR] {err}"

                        rssi_val = data.get('gateway_rssi', data.get('rssi'))
                        snr_val = data.get('gateway_snr')
                        rf_str = f" | LoRa: {rssi_val} dBm" + (f" (SNR {snr_val} dB)" if snr_val is not None else "") if rssi_val is not None else ""
                        print(f"[DATA] SpO2: {spo2_str} | BPM: {bpm_str} | Suhu: {temp_str} | GPS: {gps_str}{rf_str} | Status: {status_str} | {web_status}", flush=True)
                    else:
                        print(f"[RAW] {raw}")
                time.sleep(0.02)

        except serial.serialutil.SerialException as se:
            print(f"\n[WARN] Port terkunci atau terputus: {se}")
            print("       Tutup Serial Monitor di Arduino IDE jika masih terbuka.")
            print("       Mencoba menghubungkan kembali dalam 3 detik...\n")
            if ser and ser.is_open:
                try:
                    ser.close()
                except Exception:
                    pass
            time.sleep(3)
        except KeyboardInterrupt:
            print("\n[*] Menutup serial bridge atas permintaan pengguna.")
            if ser and ser.is_open:
                ser.close()
            break
        except Exception as e:
            print(f"[ERROR] Terjadi error: {e}. Mengulang dalam 3 detik...")
            time.sleep(3)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VITA-Link Serial Port Ingestion Bridge")
    parser.add_argument("--port", type=str, default="auto", help="Nama port COM ESP32 (default: auto-detect)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("--server", type=str, default=DEFAULT_SERVER_URL, help="URL Backend Web GIS (misal: https://vitalink.onrender.com)")
    parser.add_argument("--key", type=str, default=None, help="Opsional: X-Bridge-Key jika server cloud memakai BRIDGE_API_KEY")
    args = parser.parse_args()

    run_serial_bridge(args.port, args.baud, args.server, args.key)