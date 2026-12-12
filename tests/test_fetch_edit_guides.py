"""Offline checks for the optional public example downloader."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from benchmarks.fetch_edit_guides import fetch

MANIFEST = (Path(__file__).resolve().parents[1] / "benchmarks" / "paired-guide-edits.json").read_bytes()


class PinnedDownloadTests(unittest.TestCase):
    def test_modified_manifest_fails_before_fetch(self):
        client = Mock()
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(ValueError, "manifest"):
            fetch(Path(d), MANIFEST + b" ", client)
        client.open.assert_not_called()

    def test_bad_response_never_saved(self):
        client = Mock()
        client.open.return_value = io.BytesIO(b"different bytes")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "Content mismatch"):
                fetch(Path(d), MANIFEST, client)
            self.assertFalse(list(Path(d).rglob("*.md")))
        client.open.assert_called_once()

    def test_existing_file_never_overwritten(self):
        client = Mock()
        with tempfile.TemporaryDirectory() as d:
            first = Path(d) / "redhat-et" / "ripwire" / "AGENTS.md"
            first.parent.mkdir(parents=True)
            first.write_bytes(b"keep")
            with self.assertRaisesRegex(ValueError, "Content mismatch"):
                fetch(Path(d), MANIFEST, client)
            self.assertEqual(first.read_bytes(), b"keep")
        client.open.assert_not_called()
