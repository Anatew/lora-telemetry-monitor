# LoRa Telemetry Monitor

A Python dashboard for reviewing temperature readings and packet delivery from simulated LoRa sensor nodes. Select a device to see received packets, internal sequence gaps, duplicate packets, and abrupt temperature changes.

## Run the demo

With Python 3.11 or newer:

```sh
python telemetry.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The bundled data includes a node with missing packets, a duplicate, and a temperature excursion. Select **roof-02** for a clean comparison.

```sh
python telemetry.py --summary
python telemetry.py --csv readings.csv --spike-threshold 5
python -m unittest -v
```

## Data and detection

The CSV contains a timezone-aware ISO 8601 timestamp, device ID, nonnegative sequence number, temperature in Celsius, and battery percentage. The analyzer groups records by device and retains the earliest timestamp for repeated sequences. Delivery rate is computed over the range between the first and last sequence observed. The temperature rule compares consecutive sequence numbers and flags changes at or above the configured threshold.

The demo uses synthetic records and measures application-level delivery. Each device ID represents one capture session, so use a new ID if a device resets its counter. The current detector reports abrupt changes rather than sustained drift. Generate a fresh copy of the fixture with `python telemetry.py --generate demo.csv`.

![LoRa Telemetry Monitor demo](docs/dashboard.png)
