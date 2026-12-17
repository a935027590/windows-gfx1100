"""Container metadata selection and patch precedence without a device or plugin execution."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

WIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WIN / "dashboard"))
import model_plugins as mp


class ModelPlugins(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "unrelated-file.rad"
        self.rad()

    def rad(self, arch="qwen4exp", quant="", model="qwen4_moe", scheme=b"plain", layers=40):
        strings = bytearray(b"\0")

        def ref(text):
            p = len(strings)
            strings.extend(text.encode() + b"\0")
            return p

        h = [b"RAD1", 2] + [0] * 30
        h[3], h[5] = ref(arch), ref(quant)
        keys = [("model_type", 2, ref(model)), ("n_layers", 1, layers), ("n_embd", 1, 2048)]
        meta = b"".join(mp.KV.pack(ref(name), t, 0, v) for name, t, v in keys)
        h[8], h[9] = mp.HEADER.size, len(strings)
        h[10], h[11] = h[8] + h[9], len(keys)
        h[16], h[17] = h[10] + len(meta), 2
        h[2] = h[16] + h[17] * mp.ENC_SIZE
        self.path.write_bytes(mp.HEADER.pack(*h) + strings + meta +
                              b"plain".ljust(mp.ENC_SIZE, b"\0") + scheme.ljust(mp.ENC_SIZE, b"\0"))

    def patch(self, name="second", **change):
        home = self.root / "share" / ("radiance-" + name)
        (home / "kernels").mkdir(parents=True)
        (home / "kernels" / "fast.dll").touch()
        row = dict(id=name, label="Developer B", arch="qwen4exp", quant="", kernel="fast")
        (home / "brilliance-plugin.json").write_text(json.dumps({**row, **change}), encoding="utf8")

    def choose(self, source="", plugin=""):
        return mp.resolve(self.path, source, self.root, plugin)

    def test_gfx1100_source_build_uses_stock_and_keeps_developer_choices(self):
        self.root = self.root / "win"
        kernels = self.root.parent / "build-win/hip/radiance_home/kernels"
        kernels.mkdir(parents=True)
        (kernels / "libr3d.dll").touch()
        self.assertEqual(self.choose()[0]["choices"], [])
        self.assertIsNone(self.choose()[1])
        self.assertEqual(self.choose(plugin="off")[1][0], "libr3d")
        with self.assertRaises(ValueError):
            self.choose(plugin="qwen4")
        source = "server:\n  kernels: libr4d_qwen4,libr4d,spechub\n"
        self.assertIsNone(self.choose(source)[1])
        self.assertEqual(self.choose(source, "off")[1], ["libr3d", "spechub"])
        self.patch()
        self.assertEqual(self.choose()[1][:2], ["fast", "libr3d"])
        self.rad(quant="ktq", scheme=b"ktqi")
        self.assertEqual(self.choose()[0]["choices"], [])
        self.assertIn("RDNA4", self.choose()[0]["off_warning"])

    def test_effective_kernel_homes_override_launcher_location(self):
        rdna3, rdna4 = self.root / "external", self.root / "stock"
        for home, name in [(rdna3, "libr3d.dll"), (rdna4, "libr4d.dll")]:
            (home / "kernels").mkdir(parents=True)
            (home / "kernels" / name).touch()
        self.assertEqual(mp.resolve(self.path, "", self.root, homes=[rdna3])[0]["choices"], [])
        self.assertEqual(mp.resolve(self.path, "", self.root, homes=[rdna4])[0]["selected"], "qwen4")
        with self.assertRaisesRegex(ValueError, "RDNA3 and RDNA4"):
            mp.resolve(self.path, "", self.root, homes=[rdna4, rdna3])

    def test_installed_package_wins_over_neighboring_source_build(self):
        self.root = self.root / "win"
        kernels = self.root.parent / "build-win/hip/radiance_home/kernels"
        kernels.mkdir(parents=True)
        (kernels / "libr3d.dll").touch()
        (self.root / "bin").mkdir(parents=True)
        (self.root / "bin/radiance.exe").touch()
        self.assertEqual(self.choose()[0]["selected"], "qwen4")
        self.assertEqual(self.choose(plugin="off")[1][0], "libr4d")

    def test_model_geometry_and_quant_are_not_filename_guesses(self):
        self.assertEqual(self.choose()[0]["selected"], "qwen4")
        self.rad(model="qwen4_exp", layers=48)
        self.assertFalse(self.choose()[0]["choices"])
        self.rad(quant="ktq", scheme=b"ktqi")
        self.assertEqual(self.choose()[0]["selected"], "ktq")
        with self.assertRaises(ValueError):
            self.choose(plugin="qwen4")

    def test_mixed_experts(self):
        self.rad("hyv4flash", model="hy_v4_flash", scheme=b"exl3i")
        self.assertIn("ktqi", self.choose()[1])
        self.assertNotIn("ktqi", self.choose(plugin="off")[1])
        self.assertIn("EXL3", self.choose(plugin="off")[0]["off_warning"])
        self.rad("bailinghybrid", quant="exl3")
        self.assertEqual(self.choose()[0]["selected"], "ktq")
        self.rad("bailinghybrid")
        self.assertFalse(self.choose()[0]["choices"])

    def test_multiple_choices_require_selection(self):
        self.patch()
        self.assertTrue(self.choose()[0]["required"])
        for choice in ("", "auto"):
            with self.assertRaisesRegex(ValueError, "second"):
                mp.validate(self.path, "", self.root, choice)
        _, order, home = self.choose(plugin="second")
        self.assertEqual((order[0], home), ("fast", "second"))
        self.assertFalse(self.choose(plugin="off")[0]["required"])

    def test_profile_and_command_precedence(self):
        self.patch()
        profile = "server:\n  kernels: libr4d_qwen4,libr4d,spechub\n"
        self.assertEqual(self.choose(profile)[1:], (None, ""))
        self.assertEqual(self.choose(profile, "off")[1], ["libr4d", "spechub"])
        self.assertEqual(self.choose("# brilliance-plugin: second\n" + profile)[1],
                         ["fast", "libr4d", "spechub"])
        self.assertTrue(self.choose(profile, "auto")[0]["required"])
        self.assertEqual(self.choose("# brilliance-plugin: second\n" + profile, "qwen4")[1][0],
                         "libr4d_qwen4")

    def test_shipped_qwen4_defaults_and_auto_override(self):
        for name in ("2card-df2", "iq8r-df2-2card", "2card-df2-fixed", "1card-df2-fixed",
                     "1card-df2", "1card-16g", "1card-mtp"):
            source = (WIN / "profiles" / f"qwen4-35b-{name}.yaml").read_text(encoding="utf8")
            with self.subTest(name=name):
                standard = "2card" in name or "fixed" in name
                self.assertEqual(self.choose(source)[0]["selected"], "off" if standard else "qwen4")
                self.assertEqual(self.choose(source, "auto")[0]["selected"], "qwen4")
                self.assertNotIn("libr4d_qwen4", self.choose(source, "off")[1])

    def test_container_folder_is_not_a_plugin_home(self):
        (self.root / "brilliance-plugin.json").write_text("{}", encoding="utf8")
        self.patch(kernel="../fast")
        self.patch("opencast")
        self.assertEqual([r["id"] for r in self.choose()[0]["choices"]], ["qwen4"])
        self.path.write_bytes(b"RAD1")
        self.assertFalse(self.choose()[0]["choices"])
        with self.assertRaises(ValueError):
            self.choose(plugin="qwen4")

    def test_bounded_reads(self):
        h = list(mp.HEADER.unpack(self.path.read_bytes()[:mp.HEADER.size]))
        for i in (3, 8, 11, 16, 17):
            bad = h.copy()
            bad[i] = 2**63
            with self.path.open("r+b") as stream:
                stream.write(mp.HEADER.pack(*bad))
            self.assertFalse(self.choose()[0]["choices"])


if __name__ == "__main__":
    unittest.main()
