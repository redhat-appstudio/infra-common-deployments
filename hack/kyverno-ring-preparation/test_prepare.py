from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import yaml

from prepare import GENERATOR, IMAGES, KONFLUX, KUSTOMIZATION, UPSTREAM, prepare


TAG = "3" * 40
VERSION = "3.9.1"


class PrepareTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.checkout = Path(tmp.name)
        self.ring = self.checkout / "components/kyverno/rings"

    def overlay(self, ring, name):
        path = self.ring / ring / name
        path.mkdir(parents=True)
        images = [
            {"name": UPSTREAM + old, "newName": KONFLUX + new, "newTag": "a" * 40}
            for old, new in IMAGES.items()
        ]
        (path / KUSTOMIZATION).write_text("# preserve this comment\n" + yaml.safe_dump({"images": images}))
        (path / GENERATOR).write_text(
            "kind: HelmChartInflationGenerator\nname: kyverno\nversion: 3.9.0 # preserve this too\n"
            "valuesFile: kyverno-helm-values.yaml\n"
        )
        return path

    def test_discovers_100_clusters_and_preserves_local_values(self):
        for i in range(100):
            self.overlay("ring-1", f"cluster-{i:03}")
        (self.ring / "ring-1/base").mkdir()
        placeholder = self.ring / "ring-1/spoke"
        placeholder.mkdir()
        (placeholder / KUSTOMIZATION).write_text("resources: []\n")
        targets, files = prepare(self.checkout, "ring-1", TAG, VERSION)
        self.assertEqual(targets, [f"cluster-{i:03}" for i in range(100)])
        self.assertEqual(len(files), 200)
        for target in targets:
            kustomization = files[f"{target}/{KUSTOMIZATION}"]
            generator = files[f"{target}/{GENERATOR}"]
            self.assertEqual({i["newTag"] for i in yaml.safe_load(kustomization)["images"]}, {TAG})
            self.assertEqual(yaml.safe_load(generator)["version"], VERSION)
            self.assertIn("valuesFile: kyverno-helm-values.yaml", generator)
            self.assertIn("# preserve this too", generator)
            self.assertTrue(kustomization.startswith("# preserve this comment\n"))

    def test_ring_zero_uses_shared_base(self):
        self.overlay("ring-0", "base")
        self.assertEqual(prepare(self.checkout, "ring-0", TAG, VERSION)[0], ["base"])

    def test_partial_overlay_fails_with_cluster_name(self):
        self.overlay("ring-1", "valid")
        broken = self.overlay("ring-1", "invalid")
        (broken / GENERATOR).unlink()
        with self.assertRaisesRegex(ValueError, "ring-1/invalid"):
            prepare(self.checkout, "ring-1", TAG, VERSION)
