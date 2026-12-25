"""Offline tests for independent detectors on paired guide edits."""
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from benchmarks import score_edits as scorer


PAIR = ("example/repo", "AGENTS.md", 2, 3)
TARGETS = {"positive": (True, PAIR, 4), "control": (False, PAIR, 4)}


def rows(**answers):
    return "\n".join(json.dumps(dict(id=k, **v)) for k, v in answers.items())


class MetricTests(unittest.TestCase):
    def test_exact_hit_requires_the_reference_and_silent_control(self):
        for hit, control, correct in (([1], [], 0), ([2], [3], 0), ([3, 2], [], 1), ([], [], 0)):
            result = scorer.score(rows(positive=dict(lines=hit), control=dict(lines=control)), TARGETS)
            self.assertEqual(result["pairs"], dict(total=1, both_evaluated=1, both_correct=correct))
            self.assertEqual(result["conflict"]["other_lines"], len(set(hit) - {2}))
            self.assertEqual(result["conflict"]["reference_flagged"], int(2 in hit))
            self.assertEqual(result["compatible"]["flagged"], int(bool(control)))

    def test_decisions_cannot_claim_localization(self):
        result = scorer.score(rows(control=dict(flagged=False), positive=dict(flagged=True)), TARGETS)
        self.assertEqual(result["pairs"], dict(total=1, both_evaluated=1, both_decisions_correct=1))
        self.assertNotIn("reference_flagged", result["conflict"])
        self.assertEqual(result["status"], "complete")

    def test_suggestions_are_never_alerts(self):
        result = scorer.score(rows(control=dict(related=[2]), positive=dict(related=[3, 2, 1])), TARGETS)
        self.assertEqual(result["conflict"]["first"], 0)
        self.assertEqual(result["compatible"]["first"], 1)
        self.assertEqual(result["conflict"]["suggestions"], 3)
        self.assertEqual(result["conflict"]["top_three"], 1)
        self.assertNotIn("flagged", result["compatible"])
        self.assertNotIn("both_correct", result["pairs"])

    def test_missing_and_skips_never_count_as_silence(self):
        for sample in ("", rows(positive=dict(skipped=True)), rows(positive=dict(lines=[2]))):
            result = scorer.score(sample, TARGETS)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["pairs"]["both_evaluated"], 0)
            self.assertEqual(result["compatible"]["total"], 1)
            self.assertEqual(result["compatible"]["missing"], 1)
            self.assertEqual(result["compatible"].get("silent", 0), 0)
            self.assertEqual(result["conflict"]["skipped"], int("skipped" in sample))

    def test_malformed_rows_and_unknown_ids_fail_closed(self):
        ok = rows(positive=dict(lines=[]))
        for bad in [None, [], {}, {"id": "positive"}, {"id": "other", "lines": []},
                    {"id": [], "lines": []}, {"id": "positive", "lines": [], "note": "hidden"},
                    *[dict(id="positive", lines=x) for x in (True, "", [0], [5], [False], [1.0], [1, 1], [[2]])],
                    *[dict(id="positive", **r) for r in (dict(flagged=1), dict(skipped=False), dict(skip=True),
                                                        dict(related=[1, 2, 3, 4]))]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                scorer.score(json.dumps(bad), TARGETS)
        for text in (ok + "\n" + ok, '{"id":"positive","lines":[],"lines":[]}', "bad",
                     ok + "\n\n", ok + "\n" + rows(control=dict(flagged=True)),
                     ok + "\n" + rows(control=dict(related=[1]))):
            with self.subTest(text=text), self.assertRaises(ValueError):
                scorer.score(text, TARGETS)

    def test_portable_json_lines(self):
        a, b = rows(positive=dict(lines=[2])), rows(control=dict(lines=[]))
        self.assertEqual(scorer.score(a + "\r\n" + b + "\r\n", TARGETS), scorer.score(b + "\n" + a, TARGETS))
        for separator in ("\v", "\f", "\x1e", "\u0085", "\u2028"):
            with self.assertRaises(ValueError):
                scorer.score(a + separator + b, TARGETS)
        text = {"unicode": "Δ\u2028中"}
        self.assertEqual(json.loads(scorer.encode(text).decode("ascii")), text)

    def test_example_excludes_unchanged_lines_and_incomplete_reports(self):
        row = dict(id="x", documents={"left": "one\ntwo", "right": "three\nfour"},
                   changed_path="left", changed_line=2)
        def evidence(a, b):
            return dict(evidence=[dict(path=k, line=n, text=row["documents"][k].splitlines()[n-1])
                                  for k, n in (("right", b), ("left", a))])
        report = dict(status="complete", candidates=[evidence(1, 1), evidence(2, 2), evidence(2, 2)])
        with patch.object(scorer, "scan_documents", return_value=report):
            self.assertEqual(scorer.example(row), dict(id="x", lines=[2]))
            report["candidates"][0]["evidence"][0]["text"] = "mismatch"
            with self.assertRaises(ValueError):
                scorer.example(row)
            report["status"] = "partial"
            self.assertEqual(scorer.example(row), dict(id="x", skipped=True))


class LocalExercise(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        project = self.root / "example/repo"
        project.mkdir(parents=True)
        guides = {}
        for file, text in (("AGENTS.md", "One.\nUse red.\n"), ("CLAUDE.md", "Docs.\nEnd.\n")):
            (project / file).write_bytes(text.encode())
            guides[file] = {"sha256": hashlib.sha256(text.encode()).hexdigest()}
        cases = [dict(source="AGENTS.md", line=2, after=1, expected=label, addition=addition)
                 for label, addition in [(True, "Use blue."), (False, "Use red.")]]
        data = json.dumps([dict(repository="example/repo", guides=guides, edits=cases)]).encode()
        self.manifest = self.root / "manifest.json"
        self.manifest.write_bytes(data)
        for change in (patch.dict(scorer.MANIFESTS, {"mid-file": self.manifest}),
                       patch.object(scorer, "DIGEST", hashlib.sha256(data).hexdigest())):
            change.start()
            self.addCleanup(change.stop)

    def run_cli(self, status, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = scorer.main(["--guides", str(self.root), *map(str, args)])
            except SystemExit as e:
                code = e.code
        self.assertEqual(code, status, err.getvalue())
        self.assertNotIn(str(self.root), out.getvalue() + err.getvalue())
        if code == 2:
            self.assertFalse(out.getvalue())
        return out.getvalue()

    def test_roundtrip_and_input_privacy(self):
        path = self.root / "cases.jsonl"
        self.run_cli(0, "--export", path)
        raw = path.read_bytes()
        self.run_cli(2, "--example", path)
        self.assertEqual(path.read_bytes(), raw)
        first, second = map(json.loads, raw.splitlines())
        self.assertLess(first["id"], second["id"])
        for row in (first, second):
            self.assertEqual(set(row), {"id", "documents", "changed_path", "changed_line"})
            self.assertEqual((row["changed_path"], row["changed_line"]), ("CLAUDE.md", 2))
        output = self.root / "predictions"
        self.run_cli(0, "--example", output)
        result = self.run_cli(0, "--predictions", output)
        self.assertEqual(json.loads(result)["pairs"]["both_evaluated"], 1)
        self.assertNotIn(first["id"], result)
        self.assertNotIn("Use red.", result)

    def test_incomplete_partial_and_broken_inputs(self):
        path = self.root / "predictions"
        self.run_cli(2, "--predictions", path)
        path.write_bytes(b"")
        self.assertEqual(json.loads(self.run_cli(1, "--predictions", path))["conflict"]["missing"], 1)
        key = next(iter(scorer.prepare(self.root)[0]))
        path.write_text(json.dumps(dict(id=key, skipped=True)), encoding="utf-8")
        result = json.loads(self.run_cli(1, "--predictions", path))
        self.assertEqual(sum(result[s]["skipped"] for s in ["conflict", "compatible"]), 1)
        for raw in (b"{}", b"\xff", b"\x00", b"x" * (1024 * 1024 + 1)):
            path.write_bytes(raw)
            self.run_cli(2, "--predictions", path)

    def test_modified_sources_cannot_create_outputs(self):
        target = self.root / "never"
        (self.root / "example/repo/AGENTS.md").write_bytes(b"changed")
        self.run_cli(2, "--export", target)
        self.assertFalse(target.exists())
        self.manifest.write_bytes(b"[]")
        self.run_cli(2, "--example", target)
        self.assertFalse(target.exists())

    def test_manifest_hash_is_pinned(self):
        source = Path(scorer.__file__).with_name("paired-guide-edits.json")
        from benchmarks.fetch_edit_guides import DIGEST
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), DIGEST)
