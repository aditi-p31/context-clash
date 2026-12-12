"""Standalone checks of file format and tenant predicate evidence."""

import unittest
from types import SimpleNamespace

from clash_artifacts import artifact_difference, artifact_facts
from clash_markdown import Passage


def extracted(body, shell=False, section=""):
    p = Passage(5, body, section, body, shell=shell)
    return [SimpleNamespace(kind=k, subject=s, value=v, source=p, directory=d)
            for k, s, v, d in artifact_facts(p)]


class ArtifactTests(unittest.TestCase):
    def check_pair(self, left, right, expected):
        a, = left
        b, = right
        self.assertEqual((a.kind, a.subject, a.directory), (b.kind, b.subject, ""))
        for x, y in ((a, b), (b, a)):
            result = artifact_difference(x.kind, x, y)
            if expected is None:
                self.assertIsNone(result)
                continue
            rule, reason, check, strong = result
            self.assertEqual(rule, expected)
            self.assertIn(x.value, reason)
            self.assertIn(y.value, reason)
            self.assertTrue(check)
            self.assertFalse(strong)

    def test_catalog_tree_and_editor_instructions(self):
        tree = extracted("│   ├── fr_CA.xlf   # French Canadian localization", shell=True)
        self.check_pair(tree, extracted("Save i18n changes in `fr-CA.yaml`."), "locale-format")
        self.check_pair(tree, extracted("Save i18n changes in `fr-CA.xliff`."), None)
        self.check_pair(tree, extracted("Edit the localization catalog `es.po`."), None)
        self.check_pair(extracted("└── i18n/  # it.po, nl.po", shell=True),
                        extracted("Maintain translations in `{locale}.resx`."), "locale-format")

    def test_ambiguous_catalogs(self):
        for line in ("Edit `fr.yaml` for the customer service.",
                     "Keep i18n source `it.po` and `it.xml` in sync.",
                     "Export translations from `it.po`.",
                     "You may update `it.po` for i18n.",
                     "Edit the translation script `es.yaml.bak`.",
                     "Add translations to `messages.yaml`."):
            with self.subTest(line=line):
                self.assertFalse(extracted(line))
        self.assertFalse(extracted("update i18n it.yaml", shell=True))

    def test_tenant_binding(self):
        clause = extracted("Every tenant query must filter rows by `shop_key`.")
        self.check_pair(clause, extracted("Queries must be scoped by `ownerId`.", section="Tenancy"),
                        "tenant-filter")
        self.check_pair(clause, extracted("Always filter tenant queries by `cart.shop_key`."), None)
        self.check_pair(clause, extracted("Tenant data is partitioned on `store_uuid` and queries must respect this."),
                        "tenant-filter")

    def test_unrelated_keys(self):
        for line in ("Each query must include `ticket_id`.",
                     "Tenant billing must use `store_uuid`.",
                     "Tenant queries sometimes use `shop_key`.",
                     "Tenant queries must include `shop_key` in the output.",
                     "Tenant queries on the invoices table must filter by `store_uuid`.",
                     "Tenant queries must filter by `shop_key` and `ticket_id`.",
                     "Tenant queries must never filter by `vendor_id`.",
                     "Tenant queries must filter by `shop_key` unless the user has global access.",
                     "Always include `shop_key` for tenant caching. Select all using the query builder."):
            with self.subTest(line=line):
                self.assertFalse(extracted(line))
        self.assertFalse(extracted("Always use store_uuid in tenant queries", shell=True))
