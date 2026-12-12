import unittest

from clash_facts import parse_document as document
from clash_paths import path_rules


class PathPolicyTests(unittest.TestCase):
    ban = "Do not hand-edit anything under `src/generated/`."
    edit = "Manually append its export to `src/generated/index.ts`."

    def test_directory_prohibition_keeps_source_order_in_both_directions(self):
        for a, b in ((self.ban, self.edit), (self.edit, self.ban)):
            found, = path_rules(document("# Rules\n" + a), document(b))
            kind, reason, check, left, right = found
            self.assertEqual(kind, "protected-edit")
            self.assertIn("src/generated/index.ts", reason)
            self.assertIn("regenerate", check)
            self.assertEqual((left.original, left.number, right.original), (a, 2, b))

    def test_exact_paths_and_tracking(self):
        for a, b, rule in [
            ("Never commit files in `dist/**`.", "Commit `./dist/package.js`.", "protected-tracking"),
            ("Don't track `.env`.", "Check in `.env`.", "protected-tracking"),
            ("Never manually modify `src/settings.py`.", "Edit src/settings.py.", "protected-edit"),
            ("`src/index.ts` is generated. Do not edit it.", "Update `src/index.ts`.", "protected-edit"),
            (self.ban, "Add a file under `src/generated/`.", "protected-edit"),
            (self.ban, "When adding a new module, manually append its export to `src/generated/index.ts`.", "protected-edit"),
            (self.ban, "If you generate a new client, manually edit `src/generated/index.ts`.", "protected-edit"),
        ]:
            with self.subTest(a=a, b=b):
                found, = path_rules(document(a), document(b))
                self.assertEqual(found[0], rule)

    def test_distinguish_scope_exceptions_and_automation(self):
        for other in [
            "Generate `src/generated/index.ts`.",
            "Update `src/generated/index.ts` by running codegen.",
            "Commit `src/generated/index.ts`.",
            "Edit `src/generated-old/index.ts`.",
            "Edit `src/generated/../source.ts`.",
            "Edit `src/generated/index.ts` with approval.",
            "Edit `src/generated/index.ts` only if authorized.",
            "Never edit `src/generated/index.ts`.",
            "Add `src/generated/index.ts` to .gitignore.",
            "Edit `/src/generated/index.ts`.",
            "Edit `src/generated/index.ts` and `other.ts`.",
            "## Exceptions\nEdit `src/generated/index.ts`.",
            "Read `src/generated/index.ts`.",
        ]:
            with self.subTest(other=other):
                self.assertFalse(list(path_rules(document(self.ban), document(other))))
        self.assertFalse(list(path_rules(document(self.ban + " Unless approved."), document(self.edit))))

    def test_limits_repeated_findings(self):
        targets = "\n".join(f"Edit `src/generated/{i}.ts`." for i in range(90))
        self.assertEqual(len(list(path_rules(document(self.ban), document(targets)))), 16)


if __name__ == "__main__":
    unittest.main()
