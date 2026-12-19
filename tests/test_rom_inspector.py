import tempfile, unittest
from pathlib import Path
from core.rom_inspector import inspect_project, parse_build_prop, verify_tar_md5

class RomInspectorTests(unittest.TestCase):
    def test_parse_build_prop(self):
        props = parse_build_prop("# c\nro.product.model=Pixel 8\nro.build.version.release=14\n")
        self.assertEqual(props["ro.product.model"], "Pixel 8")
        self.assertEqual(props["ro.build.version.release"], "14")

    def test_inspect_project_reads_build_prop(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "system").mkdir()
            (root / "system" / "build.prop").write_text(
                "ro.product.model=SM-G998B\nro.product.manufacturer=samsung\nro.product.device=o1s\n"
                "ro.build.version.release=13\nro.build.version.sdk=33\nro.build.version.security_patch=2024-05-01\n",
                encoding="utf-8",
            )
            info = inspect_project(root)
            self.assertEqual(info.device.model, "SM-G998B")
            self.assertEqual(info.device.manufacturer, "samsung")
            self.assertEqual(info.device.codename, "o1s")
            self.assertIn("Android 13", info.device.android)
            self.assertEqual(info.device.security_patch, "2024-05-01")

    def test_verify_tar_md5_non_tar(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.zip"
            p.write_bytes(b"abc")
            ok, _ = verify_tar_md5(p)
            self.assertTrue(ok)

if __name__ == "__main__":
    unittest.main()
