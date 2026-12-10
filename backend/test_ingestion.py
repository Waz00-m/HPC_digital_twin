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
    def test_udp_packet_validation(self):
        self.assertEqual(collector.parse_udp_payload(packet()), (WAREHOUSE, BIN, 12.55))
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
        ]
        for payload in invalid:
            with self.subTest(payload=payload[:80]):
                self.assertIsNone(collector.parse_udp_payload(payload))

    def test_udp_and_mqtt_update_the_same_fleet(self):
        asyncio.run(self.exercise_ingestion(), loop_factory=asyncio.SelectorEventLoop)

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
            }]}), encoding="utf-8")
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            with (
                patch.multiple(collector, CONFIG_PATH=config, DB_PATH=Path(directory) / "test.db",
                               UDP_BIND="127.0.0.1", UDP_PORT=port, UDP_GATEWAY="127.0.0.1",
                               MQTT_ENABLED=True),
                patch.object(collector.aiomqtt, "Client", TestMqttClient),
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
            ):
                async with collector.lifespan(collector.app):
                    await asyncio.wait_for(subscribed.wait(), timeout=3)
                    self.assertEqual(received_subscriptions, [("smartbin/+/+/weight", 1)])
                    await messages.put(SimpleNamespace(topic=TOPIC, payload=b"8.75"))
                    mqtt_reading = await wait_for_source("mqtt-python")
                    self.assertEqual(mqtt_reading["weightKg"], 8.75)
                    self.assertEqual(mqtt_reading["weightPercent"], 35)

                    target = ("127.0.0.1", port)
                    sender.sendto(packet(warehouseId="other-warehouse"), target)
                    sender.sendto(packet(binId="bin-999"), target)
                    sender.sendto(packet(weightKg=-1), target)
                    sender.sendto(packet(weightKg=True), target)
                    await asyncio.sleep(0.05)
                    self.assertEqual(collector.fleet_snapshot()["bins"][0], mqtt_reading)

                    sender.sendto(packet(), target)
                    udp_reading = await wait_for_source("udp-python")
                    self.assertEqual(udp_reading["id"], mqtt_reading["id"])
                    self.assertEqual(udp_reading["weightKg"], 12.55)
                    self.assertNotEqual(udp_reading["receivedAt"], mqtt_reading["receivedAt"])


if __name__ == "__main__":
    unittest.main()
