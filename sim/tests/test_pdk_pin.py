"""The harness refuses a wrong PDK install before anything is simulated.

Run from the repo root:  python3 -m unittest discover -s sim/tests
Needs no PDK and no ngspice: every install here is a scratch directory.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM_DIR))

from harness.pdk import PdkRefused, file_hashes, find_pdk  # noqa: E402

PIN = json.loads((SIM_DIR / "pdk.json").read_text())


class PinTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.variant = self.root / PIN["pdk"]
        models = self.variant / "libs.tech/ngspice/models"
        models.mkdir(parents=True)
        (self.variant / PIN["model_lib"]).write_text(
            ".LIB mos_tt\n.include inner.lib\n.ENDL mos_tt\n")
        (models / "inner.lib").write_text("* model\n")
        for rel in PIN["osdi_preload"]:
            (self.variant / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.variant / rel).write_bytes(b"osdi")
        (self.root / PIN["sibling"] / "libs.tech/ngspice/models").mkdir(parents=True)
        self.set_revision(PIN["revision"])

    def set_revision(self, revision):
        (self.root / ".pdk-revision").write_text(revision + "\n")

    def find(self):
        env = {"PDK_ROOT": str(self.root), "PDK": PIN["pdk"]}
        with mock.patch.dict(os.environ, env):
            os.environ.pop("SG13CMOS5L_PDK_PATH", None)
            return find_pdk(SIM_DIR)

    def test_pinned_install_is_accepted(self):
        self.assertEqual(self.find().version, PIN["revision"])

    def test_store_marker_proves_the_revision(self):
        (self.root / ".pdk-revision").unlink()
        (self.variant / ".pdk-store.json").write_text(
            json.dumps({"name": PIN["pdk"], "version": PIN["revision"]}))
        self.assertEqual(self.find().version, PIN["revision"])

    def test_wrong_revision_is_refused(self):
        self.set_revision("0" * 40)
        with self.assertRaisesRegex(PdkRefused, "PDK_REVISION_MISMATCH"):
            self.find()

    def test_unprovable_revision_is_refused(self):
        (self.root / ".pdk-revision").unlink()
        with self.assertRaisesRegex(PdkRefused, "installed unknown"):
            self.find()

    def test_missing_sibling_is_refused(self):
        (self.root / PIN["sibling"] / "libs.tech/ngspice/models").rmdir()
        with self.assertRaisesRegex(PdkRefused, "SIBLING_MISSING"):
            self.find()

    def test_missing_osdi_is_refused(self):
        (self.variant / PIN["osdi_preload"][0]).unlink()
        with self.assertRaisesRegex(PdkRefused, "OSDI_MISSING"):
            self.find()

    def test_hashes_follow_includes_and_carry_no_host_path(self):
        hashes = file_hashes(self.find())
        self.assertIn(f"{PIN['pdk']}/libs.tech/ngspice/models/inner.lib", hashes["models"])
        self.assertEqual(len(hashes["osdi"]), len(PIN["osdi_preload"]))
        self.assertNotIn(str(self.root), json.dumps(hashes))


class CommittedBenchTest(unittest.TestCase):
    def test_no_bench_holds_an_absolute_path(self):
        for path in SIM_DIR.glob("*/testbench/*"):
            for token in path.read_text().replace('"', " ").split():
                self.assertFalse(token.startswith(("/", "~", "$")), f"{path}: {token}")


if __name__ == "__main__":
    unittest.main()
