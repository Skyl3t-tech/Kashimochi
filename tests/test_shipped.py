"""What the installers put inside the app (V, 22 Dec): the voice model, llama.cpp's server and the Latin lyrics fonts are
used from there first, and downloaded only by copies without them (run from the source)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kmtest

kmtest.ROOT  # (importing it puts app/ on the path)


class Shipped(unittest.TestCase):
    def test_voice_model_shipped_first(self):
        from plat.base import shipped_or
        d = Path(tempfile.mkdtemp())
        self.assertEqual(shipped_or(d / "app", d / "models", "vocals", "m.onnx"), d / "models" / "vocals" / "m.onnx")
        (d / "app" / "models" / "vocals").mkdir(parents=True)
        (d / "app" / "models" / "vocals" / "m.onnx").write_bytes(b"x")
        self.assertEqual(shipped_or(d / "app", d / "models", "vocals", "m.onnx"), d / "app" / "models" / "vocals" / "m.onnx")

    def test_llama_engine_shipped_first(self):
        import builtin_mt as M
        d = Path(tempfile.mkdtemp())
        (d / "shipped" / "build" / "bin").mkdir(parents=True)
        exe = d / "shipped" / "build" / "bin" / M.SERVER
        exe.write_bytes(b"x")
        with mock.patch.object(M, "SHIPPED_ENGINE", d / "shipped"), mock.patch.object(M, "ENGINE_DIR", d / "dl"):
            self.assertEqual(M.server_path(), exe)
        with mock.patch.object(M, "SHIPPED_ENGINE", d / "none"), mock.patch.object(M, "ENGINE_DIR", d / "dl"):
            self.assertEqual(M.server_path(), d / "dl" / M.SERVER)

    def test_latin_font_copied_not_downloaded(self):
        from features.models import api as A
        from infra import net
        _, api, _ = kmtest.app()
        d = Path(tempfile.mkdtemp())
        (d / "shipped").mkdir()
        (d / "shipped" / "anton.ttf").write_bytes(b"\x00\x01\x00\x00font")
        with mock.patch.object(A, "SHIPPED_FONTS", d / "shipped"), mock.patch.object(A, "FONTS_DIR", d / "fonts"), \
                mock.patch.object(net, "download", side_effect=AssertionError("must not download")):
            self.assertEqual(api.font_ensure("anton"), {"url": "/media/fonts/anton.ttf"})
        self.assertEqual((d / "fonts" / "anton.ttf").read_bytes(), b"\x00\x01\x00\x00font")


if __name__ == "__main__":
    unittest.main()
