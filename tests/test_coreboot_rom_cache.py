import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import coreboot_rom_cache as cache


class FirmwareCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.build = Path(self.tmp.name)
        (self.build / cache.FILES[0]).write_bytes(b"fixture-ROM-not-a-real-firmware")
        (self.build / cache.FILES[1]).write_text("\n".join(cache.REQUIRED_CBFS))
        (self.build / cache.FILES[2]).write_text("fixture VGA hash")
        (self.build / "coreboot-qemu.rom.sha256").write_text(cache.digest(self.build / cache.FILES[0]) + "  fixture\n")
        self.key = "a" * 64
        self.source = "b" * 40

    def stage(self):
        return cache.stage(self.build, self.key, self.source, "1234")

    def test_round_trip(self):
        expected = self.stage()
        for name in cache.FILES:
            (self.build / name).unlink()
        self.assertEqual(cache.restore(self.build, self.key), expected)
        self.assertEqual(cache.digest(self.build / cache.FILES[0]), expected["files"][cache.FILES[0]])
        self.assertIn("1234", (self.build / "coreboot-build.log").read_text())

    def test_wrong_inputs(self):
        self.stage()
        with self.assertRaises(ValueError):
            cache.restore(self.build, "c" * 64)

    def test_modified_rom(self):
        self.stage()
        (self.build / "coreboot-verified-cache" / cache.FILES[0]).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            cache.restore(self.build, self.key)

    def test_missing_manifest(self):
        with self.assertRaises(ValueError):
            cache.restore(self.build, self.key)

    def test_source_checksum_mismatch(self):
        (self.build / cache.FILES[0]).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.stage()

    def test_invalid_cbfs(self):
        (self.build / cache.FILES[1]).write_text("bootorder")
        with self.assertRaises(ValueError):
            self.stage()

    def test_symlink(self):
        self.stage()
        entry = self.build / "coreboot-verified-cache" / cache.FILES[0]
        entry.unlink()
        entry.symlink_to(self.build / cache.FILES[0])
        with self.assertRaises(ValueError):
            cache.restore(self.build, self.key)


if __name__ == "__main__":
    unittest.main()
