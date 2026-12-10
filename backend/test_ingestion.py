import asyncio
import json
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import app as collector


WAREHOUSE = "warehouse-demo-150"
BIN = "bin-001"
TOPIC = f"smartbin/{WAREHOUSE}/{BIN}/weight"


def packet(**fields):
    reading = {"warehouseId": WAREHOUSE, "binId": BIN, "weightKg": 12.55}
    return json.dumps(reading | fields).encode("utf-8")


class CollectorIngestionTest(unittest.TestCase):
    def test_bangalore_udp_packet_reports_grams(self):
        for bin_id, grams, kilograms in [(50, 266.07, 0.26607), (27, 256.88, 0.25688), (68, 214.79, 0.21479),
                                         (34, -954.99, -0.95499)]:
            with self.subTest(bin_id=bin_id):
                payload = json.dumps({"id": bin_id, "weight": grams}).encode()
                reading = collector.parse_udp_payload(payload)
                self.assertIsNotNone(reading)
                self.assertEqual((reading.warehouse_id, reading.bin_id), (WAREHOUSE, f"bin-{bin_id:03}"))
                self.assertAlmostEqual(reading.weight_kg, kilograms)
        self.assertIsNone(collector.parse_udp_payload(b'{"id":151,"weight":266.07}'))
        self.assertIsNone(collector.parse_udp_payload(b'{"id":50,"weight":true}'))
        self.assertIsNone(collector.parse_udp_payload(b'{"id":50,"weight":266.07,"simulated":true}'))

    def test_udp_packet_validation(self):
        self.assertEqual(collector.parse_udp_payload(packet()), collector.Reading(WAREHOUSE, BIN, 12.55))
        self.assertEqual(
            collector.parse_udp_payload(b'{"bin_id":70,"weight":279.05,"unit":"g"}'),
            collector.Reading(WAREHOUSE, "bin-070", 0.27905),
        )
        self.assertEqual(
            collector.parse_udp_payload(
                "[UDP] 📦 Bin #34 | Weight: -954.99 g | Timestamp: 2026-12-10 12:44:54".encode()
            ),
            collector.Reading(WAREHOUSE, "bin-034", -0.95499, "2026-12-10T12:44:54"),
        )
        self.assertEqual(
            collector.parse_payload(TOPIC, b'{"weightGrams":12.5}'),
            collector.Reading(WAREHOUSE, BIN, 0.0125),
        )
        self.assertIsNone(collector.parse_payload(TOPIC, b'{"binId":2,"weightGrams":12.5}'))
        self.assertIsNone(collector.parse_payload(TOPIC, b'{"weightKg":12.5,"simulated":true}'))
        self.assertEqual(
            collector.parse_payload("smartbin/warehouse-a/bin-001/weight",
                                    b'{"weightKg":12.5,"simulated":true}'),
            collector.Reading("warehouse-a", BIN, 12.5),
        )
        invalid = [
            b"12.55",
            b"null",
            b"[]",
            b'{"weightKg":12.55}',
            b"\xff",
            packet(weightKg=True),
            packet(weightKg="12.55"),
            packet(weightKg=float("nan")),
            packet(binId=[]),
            packet(extra="x" * 4096),
            b'{"bin":151,"weightGrams":100}',
            b'{"bin":70,"weight":279.05}',
            b'{"bin":70,"weightGrams":100,"weightKg":1}',
            b'{"bin":70,"weightKg":100,"unit":"g"}',
            b'{"bin":70,"weightKg":100,"simulated":true}',
        ]
        for payload in invalid:
            with self.subTest(payload=payload[:80]):
                self.assertIsNone(collector.parse_udp_payload(payload))

    def test_udp_and_mqtt_update_the_same_fleet(self):
        asyncio.run(self.exercise_ingestion(), loop_factory=asyncio.SelectorEventLoop)

    def test_udp_field_mapping_configuration(self):
        settings = {
            "SMARTBIN_UDP_BIN_FIELD": "source.bin",
            "SMARTBIN_UDP_WEIGHT_FIELD": "load.value",
            "SMARTBIN_UDP_WEIGHT_UNIT": "g",
        }
        with patch.dict("os.environ", settings):
            fields = collector.udp_field_mapping()
            self.assertEqual(
                collector.parse_udp_payload(b'{"source":{"bin":70},"load":{"value":279.05}}', fields),
                collector.Reading(WAREHOUSE, "bin-070", 0.27905),
            )
            self.assertEqual(collector.parse_udp_payload(packet(), fields), collector.Reading(WAREHOUSE, BIN, 12.55))
        for invalid in ({"SMARTBIN_UDP_WEIGHT_UNIT": "oz"}, {"SMARTBIN_UDP_BIN_FIELD": "source..bin"},
                        {"SMARTBIN_UDP_WEIGHT_FIELD": ""}, {"SMARTBIN_UDP_WEIGHT_FIELD": "source.bin"}):
            with self.subTest(invalid=invalid), patch.dict("os.environ", settings | invalid):
                with self.assertRaisesRegex(ValueError, "SMARTBIN_UDP_WEIGHT_UNIT"):
                    collector.udp_field_mapping()

    async def exercise_ingestion(self):
        messages = asyncio.Queue()
        subscribed = asyncio.Event()
        received_subscriptions = []

        class TestMqttClient:
            def __init__(self, *_args, **_kwargs):
                self.messages = self

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def subscribe(self, topic, *, qos):
                received_subscriptions.append((topic, qos))
                subscribed.set()

            def __aiter__(self):
                return self

            async def __anext__(self):
                return await messages.get()

        async def wait_for_source(source):
            async with asyncio.timeout(3):
                while True:
                    bin_reading = collector.fleet_snapshot()["bins"][0]
                    if bin_reading["source"] == source:
                        return bin_reading
                    await asyncio.sleep(0.01)

        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "bins.json"
            config.write_text(json.dumps({"bins": [{
                "binId": BIN,
                "warehouseId": WAREHOUSE,
                "capacityKg": 25,
                "alertThresholdPercent": 85,
                "mqttTopic": TOPIC,
                "initialWeightKg": 19,
            }]}), encoding="utf-8")
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            with (
                patch.multiple(collector, CONFIG_PATH=config, DB_PATH=Path(directory) / "test.db",
                               UDP_BIND="127.0.0.1", UDP_PORT=port, UDP_GATEWAY="127.0.0.1",
                               MQTT_ENABLED=True),
                patch.dict("os.environ", {"SMARTBIN_UDP_BIN_FIELD": "source.bin",
                                          "SMARTBIN_UDP_WEIGHT_FIELD": "load.value",
                                          "SMARTBIN_UDP_WEIGHT_UNIT": "g"}),
                patch.object(collector.aiomqtt, "Client", TestMqttClient),
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
            ):
                collector.initialize(collector.load_config())
                self.assertTrue(collector.record_reading(BIN, WAREHOUSE, 3.4, "mqtt-python",
                                                         "2000-01-01T00:00:00.000Z"))
                async with collector.lifespan(collector.app):
                    await asyncio.wait_for(subscribed.wait(), timeout=3)
                    self.assertEqual(received_subscriptions, [("smartbin/+/+/weight", 1)])
                    before = collector.fleet_snapshot()
                    self.assertIsNotNone(before["ingestionStartedAt"])
                    self.assertFalse(before["bins"][0]["hasReading"])

                    await messages.put(SimpleNamespace(topic=TOPIC, payload=b"10", retain=True))
                    await messages.put(SimpleNamespace(topic=TOPIC, payload=b"8.75", retain=False))
                    mqtt_reading = await wait_for_source("mqtt-python")
                    self.assertEqual(mqtt_reading["weightKg"], 8.75)
                    self.assertEqual(mqtt_reading["weightPercent"], 35)

                    target = ("127.0.0.1", port)
                    sender.sendto(packet(warehouseId="other-warehouse"), target)
                    sender.sendto(packet(binId="bin-999"), target)
                    sender.sendto(packet(weightKg=-2_000_001), target)
                    sender.sendto(packet(weightKg=True), target)
                    await asyncio.sleep(0.05)
                    self.assertEqual(collector.fleet_snapshot()["bins"][0], mqtt_reading)

                    sender.sendto(b'{"source":{"bin":1},"load":{"value":-954.99}}', target)
                    udp_reading = await wait_for_source("udp-python")
                    self.assertEqual(udp_reading["id"], mqtt_reading["id"])
                    self.assertEqual(udp_reading["weightKg"], -0.95499)
                    self.assertEqual(udp_reading["status"], "attention")
                    self.assertNotEqual(udp_reading["receivedAt"], mqtt_reading["receivedAt"])
                    status = collector.ingestion_status()
                    self.assertEqual(status["udp"]["accepted"], 1)
                    self.assertEqual(status["udp"]["rejected"], 4)
                    self.assertEqual(status["mqtt"]["accepted"], 1)
                    self.assertEqual(status["mqtt"]["rejected"], 1)


if __name__ == "__main__":
    unittest.main()
