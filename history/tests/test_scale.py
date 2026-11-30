from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

from twin_history.ditto import DittoClient
from twin_history.fleet import write_fleet
from twin_history.profiles import load_profile, describe
from twin_history.scale import generate_history
from twin_history.store import Store
from twin_history.streaming import iter_input_batches, stage_database, stream_export
from twin_history.workloads import run_jobs, verify_inputs
from test_pipeline import thing


class ScaleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="smartbin-scale-test-")
        self.root = Path(self.temp.name)
        self.assertTrue(self.root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.assertTrue(self.root.name.startswith("smartbin-scale-test-"))
        self.addCleanup(self.temp.cleanup)
        self.profile = {**load_profile("laptop"), "warehouses": 2, "bins_per_warehouse": 3, "steps": 3, "batch_size": 2}

    def test_profiles_distinguish_logical_rate_and_measured_throughput(self):
        scale = describe(load_profile("offline-scale"))
        self.assertEqual(scale["total_bins"], 22500)
        self.assertEqual(scale["total_things"], 22650)
        self.assertEqual(scale["generated_bin_rows"], 45000)
        self.assertIsNone(scale["measured_realtime_throughput"])
        self.assertEqual(load_profile("laptop")["workers"], 1)
        invalid = self.root / "bad.json"
        invalid.write_text(json.dumps({**self.profile, "row_budget": 1}))
        with self.assertRaisesRegex(ValueError, "budget"):
            load_profile(invalid)

    def test_generated_owl_is_importable_and_retains_synthetic_lineage(self):
        report = write_fleet(self.profile, self.root / "fleet")
        self.assertEqual(report["bins"], 6)
        root = Path(__file__).resolve().parents[2]
        spec = importlib.util.spec_from_file_location("scale_owl_test", root / "ontology/import_ontology.py")
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        targets = module.parse_ontology(self.root / "fleet/fleet.owl", namespace="smartbin-scale")
        self.assertEqual(len(targets), 8)
        self.assertTrue(all(t["attributes"]["isSynthetic"] for t in targets))
        self.assertEqual(len({t["thingId"] for t in targets}), 8)
        bins = [t for t in targets if t["attributes"]["type"] == "SmartBin"]
        self.assertTrue(all(t["attributes"]["sourceBinId"].startswith("template-") for t in bins))
        self.assertTrue(all(t["attributes"]["warehouseThingId"].startswith("smartbin-scale:wh-") for t in bins))

    def test_offline_dataset_is_bounded_preserves_repeats_and_has_two_clocks(self):
        report = generate_history(self.profile, self.root / "dataset")
        self.assertEqual(report["rows"], 18)
        self.assertLessEqual(report["peak_batch_rows"], 2)
        rows = [r for batch in iter_input_batches(report["database"], batch_size=2) for r in batch]
        self.assertEqual(len(rows), 18)
        selected = [r for r in rows if r["bin_id"] == "wh-001-bin-001"]
        self.assertEqual(len(selected), 3)
        self.assertEqual(len({r["weight_kg"] for r in selected}), 1)
        self.assertEqual(len({r["reading_at"] for r in selected}), 1)
        self.assertEqual(len({r["simulation_time"] for r in selected}), 3)
        self.assertEqual({r["input_kind"] for r in rows}, {"synthetic-offline"})
        self.assertNotEqual(selected[0]["simulation_time"], selected[0]["sampled_at"])
        with self.assertRaisesRegex(ValueError, "not be overwritten"):
            generate_history(self.profile, self.root / "dataset")

    def test_batch_failure_rolls_back_all_snapshots_and_sample_links(self):
        store = Store(self.root / "atomic.sqlite3"); self.addCleanup(store.close)
        invalid = thing(0)
        with self.assertRaises(ValueError):
            store.record_sample_batch([thing(), invalid])
        self.assertEqual(store.metrics()["counts"]["snapshots"], 0)
        self.assertEqual(store.metrics()["counts"]["samples"], 0)

    def test_stream_export_has_no_global_row_cap_and_is_complete_and_exclusive(self):
        report = generate_history(self.profile, self.root / "dataset")
        result = stream_export(report["database"], self.root / "rows.jsonl", format="jsonl", batch_size=2)
        rows = [json.loads(line) for line in (self.root / "rows.jsonl").read_text().splitlines()]
        self.assertEqual(result["rows"], 18)
        self.assertEqual(len(rows), 18)
        with self.assertRaises(ValueError):
            stream_export(report["database"], self.root / "rows.jsonl")
        with self.assertRaises(ValueError):
            stream_export(self.root / "missing.sqlite3", self.root / "missing.csv")
        self.assertFalse((self.root / "missing.csv").exists())

    def test_models_are_identical_across_one_and_two_workers_and_inputs_replay(self):
        data = generate_history(self.profile, self.root / "dataset")
        one = run_jobs(data["database"], self.root / "one", self.profile, workers=1)
        two = run_jobs(data["database"], self.root / "two", self.profile, workers=2, scratch=self.root / "scratch")
        self.assertEqual(one["status"], "completed"); self.assertEqual(two["status"], "completed")
        self.assertEqual(one["input_rows"], 18)
        for a, b in zip(one["tasks"], two["tasks"]):
            left = json.loads((Path(one["result_directory"]) / a["result"]).read_text())
            right = json.loads((Path(two["result_directory"]) / b["result"]).read_text())
            self.assertEqual(left["output"], right["output"])
            self.assertEqual(left["manifest"]["input_sha256"], right["manifest"]["input_sha256"])
            self.assertTrue(verify_inputs(one["result_directory"], a["result"])["verified"])
        store = Store(data["database"]); self.addCleanup(store.close)
        store.record_sample_batch([thing()], "2026-11-27T12:00:00Z")
        self.assertTrue(verify_inputs(one["result_directory"], one["tasks"][0]["result"])["verified"])

    def test_model_partition_and_window_limits_fail_visibly(self):
        data = generate_history(self.profile, self.root / "dataset")
        adapter = self.root / "global.py"
        adapter.write_text('MODEL_NAME="global"\nMODEL_VERSION="1"\ndef run(rows, context):\n    return {"rows":len(rows)}\n')
        failed = run_jobs(data["database"], self.root / "bad", self.profile, adapter=adapter)
        self.assertEqual(failed["status"], "failed")
        success = run_jobs(data["database"], self.root / "global", self.profile, adapter=adapter, partition="fleet")
        self.assertEqual(success["input_rows"], 18)
        self.assertEqual(success["status"], "completed")
        limited = run_jobs(data["database"], self.root / "limited", {**self.profile, "max_rows_per_task": 2})
        self.assertEqual(limited["status"], "failed")
        record = json.loads((Path(limited["result_directory"]) / limited["tasks"][0]["result"]).read_text())
        self.assertIn("truncated", record["error"])

    def test_ditto_cursor_discovery_reads_more_than_200_in_bounded_gets(self):
        requests = []
        class Client(DittoClient):
            def _json(self, path):
                query = parse_qs(urlsplit(path).query); requests.append(query)
                if path.startswith('/search/'):
                    ids = range(200) if 'cursor(next-page)' not in query['option'][0] else range(200, 351)
                    result = {'items':[{'thingId':'smartbin:bin-'+str(i)} for i in ids]}
                    if ids.start == 0: result['cursor']='next-page'
                    return result
                return [{'thingId':identity} for identity in query['ids'][0].split(',')]
        batches = list(Client().iter_thing_batches())
        self.assertEqual(sum(map(len,batches)), 351)
        self.assertLessEqual(max(map(len,batches)), 50)
        self.assertTrue(any('cursor(next-page)' in q.get('option',[''])[0] for q in requests))


if __name__ == '__main__':
    unittest.main()
