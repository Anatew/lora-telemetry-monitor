"""Analyze LoRa application packets and serve the local dashboard."""

import argparse
import csv
import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
FIELDS = ("timestamp", "device_id", "sequence", "temperature_c", "battery_pct")


@dataclass(frozen=True)
class Packet:
    timestamp: str
    device_id: str
    sequence: int
    temperature_c: float
    battery_pct: float


def read_packets(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not set(FIELDS).issubset(reader.fieldnames):
            raise ValueError("CSV requires these columns: " + ", ".join(FIELDS))
        packets = []
        for row in reader:
            try:
                timestamp = datetime.fromisoformat(row["timestamp"])
                device = row["device_id"].strip()
                sequence = int(row["sequence"])
                temperature = float(row["temperature_c"])
                battery = float(row["battery_pct"])
                if (timestamp.utcoffset() is None or not device or sequence < 0
                        or not math.isfinite(temperature) or not -80 <= temperature <= 150
                        or not 0 <= battery <= 100):
                    raise ValueError("Values are out of range")
            except (ValueError, TypeError, AttributeError) as exc:
                raise ValueError(f"Invalid packet on CSV line {reader.line_num}") from exc
            packets.append(Packet(timestamp.astimezone(timezone.utc).isoformat(),
                                  device, sequence, temperature, battery))
    if not packets:
        raise ValueError("CSV has no packets")
    return packets


def analyze(packets, spike_threshold=6.0):
    if not math.isfinite(spike_threshold) or spike_threshold <= 0:
        raise ValueError("Spike threshold must be positive and finite")
    grouped = defaultdict(list)
    for packet in packets:
        grouped[packet.device_id].append(packet)

    result = {}
    for device, device_packets in sorted(grouped.items()):
        unique = {}
        for packet in sorted(device_packets, key=lambda p: datetime.fromisoformat(p.timestamp)):
            unique.setdefault(packet.sequence, packet)
        ordered = sorted(unique.values(), key=lambda p: p.sequence)
        events = []
        for previous, current in zip(ordered, ordered[1:]):
            missing = current.sequence - previous.sequence - 1
            if missing:
                events.append({"type": "gap", "sequence": current.sequence,
                               "timestamp": current.timestamp, "missing": missing,
                               "from_sequence": previous.sequence + 1,
                               "to_sequence": current.sequence - 1})
                continue
            change = round(current.temperature_c - previous.temperature_c, 6)
            if abs(change) >= spike_threshold:
                events.append({"type": "spike", "sequence": current.sequence,
                               "timestamp": current.timestamp, "change_c": change})
        missing_count = sum(event.get("missing", 0) for event in events)
        result[device] = {
            "received": len(ordered),
            "missing": missing_count,
            "duplicates": len(device_packets) - len(ordered),
            "delivery_pct": round(100 * len(ordered) / (len(ordered) + missing_count), 1),
            "events": events,
            "packets": [asdict(packet) for packet in ordered],
        }
    return result


def generate_demo(path):
    start = datetime(2026, 1, 1, 9, tzinfo=timezone.utc)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for device, base in (("lab-01", 24), ("roof-02", 29)):
            for seq in range(1, 31):
                if device == "lab-01" and seq in (9, 10, 21):
                    continue
                temperature = base + math.sin(seq / 3) * 1.1
                if device == "lab-01" and 15 <= seq <= 17:
                    temperature += 8
                row = {
                    "timestamp": (start + timedelta(minutes=seq - 1)).isoformat(),
                    "device_id": device, "sequence": seq,
                    "temperature_c": round(temperature, 1),
                    "battery_pct": round(95 - seq * 0.4, 1),
                }
                writer.writerow(row)
                if device == "lab-01" and seq == 12:
                    writer.writerow(row)


def handler_for(report):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                content_type = "text/html; charset=utf-8"
                body = (ROOT / "dashboard.html").read_bytes()
            elif path == "/api/telemetry":
                content_type = "application/json"
                body = json.dumps(report, allow_nan=False).encode()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return Handler


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--csv", type=Path, default=ROOT / "demo.csv")
    cli.add_argument("--generate", type=Path, help="write synthetic demo packets and exit")
    cli.add_argument("--spike-threshold", type=float, default=6.0)
    cli.add_argument("--port", type=int, default=8000)
    cli.add_argument("--summary", action="store_true", help="print metrics and alerts as JSON")
    args = cli.parse_args()
    try:
        if args.generate is not None:
            generate_demo(args.generate)
            return
        report = analyze(read_packets(args.csv), args.spike_threshold)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    if args.summary:
        summary = {device: {key: value for key, value in stats.items() if key != "packets"}
                   for device, stats in report.items()}
        print(json.dumps(summary, indent=2))
        return
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(report)) as server:
        print(f"Telemetry dashboard: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
