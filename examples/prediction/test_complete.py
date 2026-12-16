"""Offline completion checks using the shared prediction transport."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import re
import unittest
from unittest.mock import patch

if find_spec("pydantic_ai") is None:
    raise unittest.SkipTest("Install the predict extra")

from contract import completion_contract, validate_completion
from complete import predict_completion

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "locker"
MODEL = "ollama:test"


def read_json(path):
    return json.loads((FIXTURE / path).read_bytes())


class CompletionTests(unittest.TestCase):
    def test_completion_value_contract_matches_local_validation(self):
        spec = read_json("reference.json")
        schema = completion_contract(spec)["schema"]
        string_schema = schema["$defs"]["entry"]["oneOf"][0]["properties"]["value"]["anyOf"][0]
        pattern = re.compile(string_schema["pattern"])
        for value in ("", " ", "\t\r\n", "\x1c", "\u0085", "\u2003", "\ufeff", " A "):
            with self.subTest(value=value):
                valid = bool(value.strip())
                self.assertEqual(bool(pattern.search(value)), valid)
                entry = {"locker": {"value": value}}
                if valid:
                    self.assertEqual(validate_completion(spec["fields"], entry), entry)
                else:
                    with self.assertRaises(ValueError):
                        validate_completion(spec["fields"], entry)
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                validate_completion(spec["fields"], {"locker": {"value": value}})
        for value in (False, 0, 0.25):
            entry = {"locker": {"value": value}}
            self.assertEqual(validate_completion(spec["fields"], entry), entry)

    def test_failed_validation_blocks_duplicate_dispatch(self):
        with TemporaryDirectory() as temp, patch("complete.dispatch", return_value={"unknown": {"value": "a"}}) as send:
            args = MODEL, read_json("reference.json"), "scenario", Path(temp)
            with self.assertRaises(ValueError):
                predict_completion(*args)
            with self.assertRaisesRegex(RuntimeError, "Previous dispatch"):
                predict_completion(*args)
            send.assert_called_once()

    def test_concurrent_misses_dispatch_once(self):
        entered, release = Event(), Event()

        def dispatch(*args):
            entered.set()
            self.assertTrue(release.wait(10))
            return {"locker": {"value": "B-14"}}

        with TemporaryDirectory() as temp, patch("complete.dispatch", side_effect=dispatch) as send:
            args = MODEL, read_json("reference.json"), "scenario", Path(temp)
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(predict_completion, *args)
                try:
                    self.assertTrue(entered.wait(5))
                    second = pool.submit(predict_completion, *args)
                    with self.assertRaises(TimeoutError):
                        second.result(timeout=0.25)
                finally:
                    release.set()
                self.assertEqual(first.result(), second.result())
            send.assert_called_once()

    def test_track_b_uses_spec_ids_and_scenario(self):
        oracle = read_json("reference.json")
        recovered = read_json("predictions/receipt.json")
        scenario = (FIXTURE / "scenarios/collection.txt").read_text(encoding="utf-8")
        calls = []

        def handler(deployment, request, metrics):
            case = json.loads(request.content[0])
            calls.append(case)
            field = "slot" if "slot" in case["spec"]["fields"] else "locker"
            self.assertIn(field, request.prompt)
            return {field: {"value": "B-14"}}

        with TemporaryDirectory() as temp, patch("complete.dispatch", side_effect=handler):
            cache = Path(temp)
            self.assertEqual(predict_completion(MODEL, oracle, scenario, cache),
                             {"locker": {"value": "B-14"}})
            self.assertEqual(predict_completion(MODEL, oracle, scenario, cache),
                             {"locker": {"value": "B-14"}})
            self.assertEqual(predict_completion(MODEL, recovered, scenario, cache),
                             {"slot": {"value": "B-14"}})
            predict_completion(MODEL, oracle, scenario + " Additional facts.", cache)
            self.assertEqual(calls, [
                {"spec": oracle, "scenario": scenario},
                {"spec": recovered, "scenario": scenario},
                {"spec": oracle, "scenario": scenario + " Additional facts."},
            ])


if __name__ == "__main__":
    unittest.main()
