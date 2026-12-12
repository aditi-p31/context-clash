import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request

import clash_models as models


@unittest.skipUnless(os.name == "posix", "Model installation uses POSIX filesystem primitives")
class ModelSetupTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name) / "models"
        self.files = {a.name: a.name.encode() for a in models._ASSETS}
        assets = tuple(a._replace(size=len(self.files[a.name]),
                                  sha256=hashlib.sha256(self.files[a.name]).hexdigest())
                       for a in models._ASSETS)
        manifest = patch.object(models, "_ASSETS", assets)
        manifest.start()
        self.addCleanup(manifest.stop)
        opener = patch.object(models, "build_opener")
        self.build = opener.start()
        self.addCleanup(opener.stop)
        self.download = self.build.return_value.open
        bodies = {a.url: self.files[a.name] for a in assets}
        self.download.side_effect = lambda url, timeout: io.BytesIO(bodies[url])

    def test_install_verify_and_reuse(self):
        self.assertEqual(set(self.files), {"model.onnx", "tokenizer.json", "encoder.onnx", "encoder.json"})
        self.assertIsNone(models.install_models(self.folder))
        self.assertEqual(self.download.call_count, 4)
        for request in self.download.call_args_list:
            self.assertTrue(request.args[0].startswith("https://huggingface.co/"))
            self.assertGreater(request.kwargs["timeout"], 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, self.files)
        self.build.reset_mock()
        self.assertIsNone(models.verify_models(self.folder))
        models.install_models(self.folder)
        self.build.assert_not_called()
        (self.folder / "encoder.json").unlink()
        with self.assertRaisesRegex(ValueError, "encoder.json"):
            models.verify_models(self.folder)
        self.build.assert_not_called()
        models.install_models(self.folder)
        self.download.assert_called_once()

    def test_verify_missing_folder_has_no_side_effects(self):
        with self.assertRaises(ValueError):
            models.verify_models(self.folder)
        self.assertFalse(self.folder.exists())
        self.build.assert_not_called()

    def test_conflict_prevents_all_downloads(self):
        self.folder.mkdir()
        conflict = self.folder / "encoder.json"
        for body in (b"x", b"x" * len(self.files[conflict.name])):
            conflict.write_bytes(body)
            for action in (models.verify_models, models.install_models):
                with self.assertRaisesRegex(ValueError, "failed verification"):
                    action(self.folder)
            self.assertEqual(conflict.read_bytes(), body)
        self.build.assert_not_called()

    def test_reject_symlinks_and_nonregular_files(self):
        original = self.folder.parent / "original"
        original.mkdir()
        self.folder.symlink_to(original)
        for action in (models.verify_models, models.install_models):
            with self.assertRaises(ValueError):
                action(self.folder)
        self.folder.unlink()
        self.folder.mkdir()
        file = self.folder / "model.onnx"
        target = original / file.name
        target.write_bytes(self.files[file.name])
        file.symlink_to(target)
        for action in (models.verify_models, models.install_models):
            with self.assertRaises(ValueError):
                action(self.folder)
        file.unlink()
        os.mkfifo(file)
        with self.assertRaises(ValueError):
            models.install_models(self.folder)
        self.build.assert_not_called()

    def test_reject_bad_downloads_and_clean_up(self):
        body = self.files["model.onnx"]
        for bad in (body[:-1], body + b"extra", body.upper()):
            self.download.side_effect = [io.BytesIO(bad)]
            with self.assertRaises(ValueError):
                models.install_models(self.folder)
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_oversized_response_stops_at_first_excess_byte(self):
        body = self.files["model.onnx"]
        stream = io.BytesIO(body + b"extra")
        self.assertFalse(models._matches(stream, models._ASSETS[0]))
        self.assertEqual(stream.tell(), len(body) + 1)

    def test_interrupted_download_hides_sensitive_details(self):
        self.download.side_effect = OSError(f"{self.folder} https://host/?token=secret")
        with self.assertRaises(ValueError) as error:
            models.install_models(self.folder)
        self.assertNotIn("secret", str(error.exception))
        self.assertNotIn(str(self.folder), str(error.exception))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_concurrent_writer_wins(self):
        file = self.folder / "model.onnx"

        def concurrent_download(url, timeout):
            file.write_bytes(b"keep")
            return io.BytesIO(self.files[file.name])

        self.download.side_effect = concurrent_download
        with self.assertRaises(ValueError):
            models.install_models(self.folder)
        self.assertEqual(file.read_bytes(), b"keep")
        self.assertEqual(list(self.folder.iterdir()), [file])

    def test_allow_only_public_https_redirects(self):
        handler = models._PublicRedirect()
        request = Request(models._ASSETS[0].url)
        cdn = "https://cas-bridge.xethub.hf.co/example"
        redirected = handler.redirect_request(request, None, 302, "", {}, cdn)
        self.assertEqual(redirected.full_url, cdn)
        self.assertEqual(redirected.get_method(), "GET")
        for url in ("http://huggingface.co/", "https://other.test/", "https://user@huggingface.co/"):
            with self.assertRaises(ValueError):
                handler.redirect_request(request, None, 302, "", {}, url)
