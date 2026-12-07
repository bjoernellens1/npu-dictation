import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts" / "install_pilot.sh"
LEVELDB_SEED = ROOT / "packaging" / "fedora" / "openwhispr-pilot-leveldb"
RPM = os.environ.get("OPENWHISPR_PILOT_TEST_RPM")


class InstallPilotTest(unittest.TestCase):
    def install(self, rpm, data):
        return subprocess.run(
            ["bash", str(INSTALLER), str(rpm)],
            env={**os.environ, "XDG_DATA_HOME": str(data)},
            capture_output=True, text=True, timeout=90,
        )

    def test_digest_mismatch_leaves_xdg_data_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rpm = root / "invalid.rpm"
            rpm.write_bytes(b"not the pinned RPM")
            data = root / "data"

            result = self.install(rpm, data)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("SHA-256", result.stderr)
            self.assertFalse(data.exists())

    @unittest.skipUnless(RPM, "set OPENWHISPR_PILOT_TEST_RPM to the pinned RPM")
    def test_pinned_install_preserves_profile_and_desktop_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data with spaces"
            apps = data / "applications"
            apps.mkdir(parents=True)
            unrelated = apps / "unrelated.desktop"
            unrelated.write_text("unrelated\n")
            desktop = apps / "npu-dictation-pilot.desktop"
            desktop.write_text("unknown pilot launcher\n")

            refused = self.install(RPM, data)
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(desktop.read_text(), "unknown pilot launcher\n")
            self.assertFalse((data / "npu-dictation").exists())
            desktop.unlink()

            profile = data / "npu-dictation" / "pilot"
            profile.mkdir(parents=True)
            profile_mode = profile.stat().st_mode
            settings = profile / "settings"
            settings.write_text("profile\n")
            result = self.install(RPM, data)
            self.assertEqual(result.returncode, 0, result.stderr)

            leveldb = profile / "config" / "open-whispr" / "Local Storage" / "leveldb"
            self.assertTrue(leveldb.is_dir())
            self.assertEqual((profile / "config").stat().st_mode & 0o777, 0o700)
            self.assertEqual(leveldb.stat().st_mode & 0o777, 0o700)
            seed = {path.name: path.read_bytes() for path in LEVELDB_SEED.iterdir()}
            self.assertIn("CURRENT", seed)
            self.assertEqual({path.name: path.read_bytes() for path in leveldb.iterdir()}, seed)

            (leveldb / "CURRENT").write_bytes(b"existing pilot database\n")
            result = self.install(RPM, data)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((leveldb / "CURRENT").read_bytes(), b"existing pilot database\n")

            release = data / "npu-dictation" / "releases" / "openwhispr-1.12.2"
            launcher = release / "run_dictation.sh"
            frontend = release / "OpenWhispr" / "open-whispr-app"
            self.assertIn(f'Exec="{launcher}" -- "{frontend}" --ozone-platform=wayland\n',
                          desktop.read_text())
            self.assertTrue(os.access(frontend, os.X_OK))
            self.assertTrue((release / "OpenWhispr" / "LICENSE.electron.txt").is_file())
            self.assertTrue((release / "OpenWhispr" / "LICENSES.chromium.html").is_file())
            self.assertEqual(unrelated.read_text(), "unrelated\n")
            self.assertEqual(settings.read_text(), "profile\n")
            self.assertEqual(profile.stat().st_mode, profile_mode)
            self.assertEqual(sorted(path.name for path in apps.iterdir()),
                             ["npu-dictation-pilot.desktop", "unrelated.desktop"])


if __name__ == "__main__":
    unittest.main()
