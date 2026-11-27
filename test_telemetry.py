import tempfile
import unittest
from pathlib import Path

from telemetry import Packet, analyze, generate_demo, read_packets


def packet(sequence, temperature=24, device="node"):
    return Packet(f"2026-01-01T00:{sequence:02}:00+00:00", device, sequence, temperature, 85)


class TelemetryTests(unittest.TestCase):
    def test_gaps_duplicates_and_reordered_input(self):
        result = analyze([packet(4), packet(2), packet(1), packet(2), packet(1, device="other")])
        self.assertEqual(result["node"]["received"], 3)
        self.assertEqual(result["node"]["missing"], 1)
        self.assertEqual(result["node"]["duplicates"], 1)
        self.assertEqual(result["node"]["delivery_pct"], 75)
        self.assertEqual(result["node"]["events"][0]["from_sequence"], 3)
        self.assertEqual(result["other"]["missing"], 0)

    def test_spike_requires_adjacent_sequences(self):
        stats = analyze([packet(1), packet(4, 40), packet(5, 34)])["node"]
        self.assertEqual([event["type"] for event in stats["events"]], ["gap", "spike"])
        self.assertEqual(stats["events"][1]["change_c"], -6)

    def test_demo_and_invalid_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "demo.csv"
            generate_demo(path)
            self.assertEqual(analyze(read_packets(path))["lab-01"]["missing"], 3)
            path.write_text("timestamp,device_id,sequence,temperature_c,battery_pct\n"
                            "2026-01-01T00:00:00+00:00,node,1,nan,90\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 2"):
                read_packets(path)
