"""
listener.py — Bridge'ten gelen mesajlari oku, DB'ye yaz.
Coklu durum + Doluluk + Lamba + Gece destekli.
"""
import json
import time
import sys
import glob
import serial
import db

BAUD_RATE = 115200
RECONNECT_DELAY = 5


def find_port():
    ports = sorted(glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*'))
    return ports[0] if ports else None


def parse_line(line):
    line = line.strip()
    if not line.startswith("MSG|"):
        return None

    parts = line.split("|", 2)
    if len(parts) != 3:
        print(f"[PARSE] Format hatasi: {line}")
        return None

    _, mesh_from_str, json_str = parts

    try:
        mesh_from = int(mesh_from_str)
    except ValueError:
        print(f"[PARSE] mesh_from int degil: {mesh_from_str}")
        return None

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        print(f"[PARSE] JSON hatasi: {e} | {json_str}")
        return None

    box_id = data.get("id")
    statuses = data.get("statuses")
    box_ts = data.get("ts")
    fillpct = data.get("fillpct")
    lamp = data.get("lamp")
    night = data.get("night")

    if box_id is None or statuses is None:
        print(f"[PARSE] id veya statuses eksik: {data}")
        return None

    if not isinstance(statuses, list):
        print(f"[PARSE] statuses liste degil: {data}")
        return None

    try:
        statuses = [int(s) for s in statuses]
        if box_ts is not None:
            box_ts = int(box_ts)
        if fillpct is not None:
            fillpct = int(fillpct)
        if lamp is not None:
            lamp = int(lamp)
        if night is not None:
            night = int(night)
    except (ValueError, TypeError):
        print(f"[PARSE] integer cevirme hatasi: {data}")
        return None

    return (box_id, statuses, box_ts, mesh_from, line, fillpct, lamp, night)


def listen_loop():
    while True:
        try:
            port = find_port()
            if not port:
                print("[SERIAL] Hicbir ACM/USB portu bulunamadi")
                time.sleep(RECONNECT_DELAY)
                continue

            print(f"[SERIAL] {port} acmaya calisiliyor...")
            ser = serial.Serial(port, BAUD_RATE, timeout=1)
            print(f"[SERIAL] BAGLANDI: {port} @ {BAUD_RATE}")

            ser.reset_input_buffer()

            while True:
                try:
                    raw = ser.readline()
                except serial.SerialException as e:
                    print(f"[SERIAL] Okuma hatasi: {e}")
                    break

                if not raw:
                    continue

                try:
                    line = raw.decode("utf-8", errors="replace")
                except Exception as e:
                    print(f"[DECODE] Hata: {e}")
                    continue

                stripped = line.strip()
                if not stripped:
                    continue

                result = parse_line(line)
                if result is None:
                    if not stripped.startswith("MSG|"):
                        print(f"[BRIDGE] {stripped}")
                    continue

                box_id, statuses, box_ts, mesh_from, raw_line, fillpct, lamp, night = result
                print(f"[RX] {stripped}")

                try:
                    db.insert_message_multi(box_id, statuses, box_ts, mesh_from, raw_line,
                                            fillpct=fillpct, lamp=lamp, night=night)
                    status_strs = []
                    for s in statuses:
                        name = db.STATUS_NAMES.get(s, f"Bilinmeyen({s})")
                        status_strs.append(f"{s}({name})")
                    extra = []
                    if fillpct is not None:
                        extra.append(f"doluluk={fillpct}%")
                    if lamp is not None:
                        extra.append(f"lamba={'AC' if lamp else 'KAP'}")
                    if night is not None:
                        extra.append(f"gece={'E' if night else 'H'}")
                    extra_str = " ".join(extra)
                    print(f"[DB] {box_id} -> {', '.join(status_strs)} {extra_str}")
                except Exception as e:
                    print(f"[DB] Yazma hatasi: {e}")

        except serial.SerialException as e:
            print(f"[SERIAL] Acilamadi: {e}")
        except KeyboardInterrupt:
            print("\n[EXIT] Kullanici durdurdu")
            sys.exit(0)
        except Exception as e:
            print(f"[ERR] Beklenmedik hata: {e}")

        print(f"[SERIAL] {RECONNECT_DELAY} sn sonra tekrar denenecek...")
        time.sleep(RECONNECT_DELAY)


if __name__ == "__main__":
    db.init_db()
    print("=" * 50)
    print("Cop Kutusu Listener (Doluluk + Lamba)")
    print("=" * 50)
    listen_loop()
