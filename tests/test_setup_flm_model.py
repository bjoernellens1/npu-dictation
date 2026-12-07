import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts.setup_flm_model import setup_model


class ModelSetupTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.contents = {"config.json": b"config", "model.q4nx": b"weights"}
        self.model = {
            "directory": "Model-NPU2",
            "source": "https://example.test/model/revision",
            "sha256": {name: hashlib.sha256(data).hexdigest()
                       for name, data in self.contents.items()},
        }
        self.final = self.root / self.model["directory"]

    def test_interrupted_setup_keeps_verified_files_for_retry(self):
        def interrupted(url, path):
            name = url.rsplit("/", 1)[1]
            path.write_bytes(self.contents[name])
            if name == "model.q4nx":
                raise OSError("download interrupted")

        with self.assertRaisesRegex(OSError, "interrupted"):
            setup_model(self.root, self.model, interrupted)
        self.assertFalse(self.final.exists())
        downloads = []

        def download(url, path):
            name = url.rsplit("/", 1)[1]
            downloads.append(name)
            path.write_bytes(self.contents[name])

        setup_model(self.root, self.model, download)
        self.assertEqual(downloads, ["model.q4nx"])
        self.assertEqual(self.final.joinpath("model.q4nx").read_bytes(), b"weights")
        setup_model(self.root, self.model, download)
        self.assertEqual(downloads, ["model.q4nx"])

    def test_wrong_digest_prevents_activation(self):
        def download(url, path):
            path.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            setup_model(self.root, self.model, download)
        self.assertFalse(self.final.exists())

    def test_preserves_existing_directory_with_wrong_digest(self):
        self.final.mkdir()
        config = self.final / "config.json"
        config.write_bytes(b"existing")
        with self.assertRaisesRegex(ValueError, "existing model"):
            setup_model(self.root, self.model, lambda *_: self.fail("unexpected download"))
        self.assertEqual(config.read_bytes(), b"existing")

    def test_discards_leftover_partial_before_downloading_replacement(self):
        staging = self.root / ".Model-NPU2.setup"
        staging.mkdir()
        partial = staging / ".download-interrupted"
        partial.write_bytes(b"partial")

        def download(url, path):
            self.assertFalse(partial.exists())
            path.write_bytes(self.contents[url.rsplit("/", 1)[1]])

        setup_model(self.root, self.model, download)
        self.assertTrue(self.final.is_dir())

    def test_refuses_staged_symlink(self):
        staging = self.root / ".Model-NPU2.setup"
        staging.mkdir()
        target = self.root / "keep"
        target.write_bytes(b"keep")
        (staging / "config.json").symlink_to(target)
        with self.assertRaisesRegex(ValueError, "unexpected file"):
            setup_model(self.root, self.model, lambda *_: self.fail("unexpected download"))
        self.assertEqual(target.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
