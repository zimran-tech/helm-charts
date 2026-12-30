# /// script
# dependencies = ["pyyaml>=6"]
# ///
"""Run with Helm on PATH and `uv run tests/test_app_service_account.py`."""

import json
import subprocess
import unittest
from pathlib import Path

import yaml

CHART = Path(__file__).resolve().parents[1] / "charts" / "app"


def render(**worker_settings):
    resources = {"requests": {"memory": "96M", "cpu": "50m"}}
    values = {
        "serviceAccount": {"name": "release-sa"},
        "apps": [
            {"name": "web", "resources": resources},
            {"name": "worker", "resources": resources, **worker_settings},
            {"name": "scheduler", "resources": resources},
        ],
        "jobs": [{"name": "migration", "resources": resources, "restartPolicy": "Never"}],
    }
    return subprocess.run(
        ["helm", "template", "test", CHART, "-f", "-"],
        input=json.dumps(values),
        text=True,
        capture_output=True,
        timeout=15,
    )


class ServiceAccountTest(unittest.TestCase):
    def manifests(self, **settings):
        result = render(**settings)
        self.assertEqual(result.returncode, 0, result.stderr)
        return list(yaml.safe_load_all(result.stdout))

    def test_only_selected_deployment_changes(self):
        expected = self.manifests()
        pods = {
            obj["metadata"]["name"]: obj["spec"]["template"]["spec"]
            for obj in expected
            if obj["kind"] in ("Deployment", "Job")
        }
        self.assertEqual(
            set(pods),
            {"test-web-deploy", "test-worker-deploy", "test-scheduler-deploy", "test-migration"},
        )
        for pod in pods.values():
            self.assertEqual(pod["serviceAccountName"], "release-sa")
        for name in ("worker-sa", "a.b", "true", "001", "null", "a" * 253):
            with self.subTest(name=name):
                pods["test-worker-deploy"]["serviceAccountName"] = name
                self.assertEqual(self.manifests(serviceAccountName=name), expected)

    def test_invalid_override_never_falls_back(self):
        invalid = (
            None, "", " ", False, 123, [], {}, "Bad", "a_b", "a.-b", "a..b",
            "-a", "a-", "a.", "a\nb", "a" * 254,
        )
        for name in invalid:
            with self.subTest(name=name):
                result = render(serviceAccountName=name)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("apps[worker].serviceAccountName", result.stderr)


if __name__ == "__main__":
    unittest.main()
