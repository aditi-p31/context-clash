"""The agent skill names only options that the checker has, and keeps to the limits of the skill format."""

import json
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "find-conflicting-agent-rules"
SKILL = ROOT / "skills" / NAME / "SKILL.md"


def commands(text):
    """Every checker command line in the code blocks and between single backticks."""
    blocks = "".join(re.findall(r"^```sh\n(.*?)^```", text, re.M | re.S))
    lines = blocks.splitlines() + re.findall(r"`([^`\n]+)`", re.sub(r"^```.*?^```", "", text, flags=re.M | re.S))
    lines = [line[4:] if line.startswith("uvx ") else line for line in lines]
    return [shlex.split(line)[1:] for line in lines if line.startswith("context-clash ")]


class AgentSkill(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_every_option_exists(self):
        shown = subprocess.run([sys.executable, str(ROOT / "clash_options.py"), "--help"], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        found = commands(self.text)
        self.assertGreater(len(found), 8)
        options = [word for words in found for word in words if word.startswith("--")]
        for option in options + re.findall(r"`(--[a-z-]+)", self.text):
            self.assertRegex(shown.stdout, re.escape(option) + r"(?![\w-])")

    def test_the_format(self):
        """https://agentskills.io/specification, and names that no agent refuses"""
        head = re.match(r"---\n(.*?)\n---\n", self.text, re.S).group(1)
        body = self.text[len(head) + 9:]
        fields = dict(re.findall(r"^([a-z-]+): *(.*)$", head, re.M))
        self.assertLessEqual(set(fields), {"name", "description", "license", "compatibility", "metadata"})
        self.assertEqual(fields["name"], SKILL.parent.name)
        self.assertRegex(NAME, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        description = json.loads(fields["description"])
        self.assertLessEqual(len(description), 1024)
        self.assertNotRegex(description, "[<>]")
        self.assertLess(len(body.splitlines()), 500)
        self.assertLess(len(body.split()), 1500)
        self.assertNotRegex(body, r"\$\d|curl|wget|\| *(ba|z)?sh\b")

    def test_the_marketplace_file_and_the_guide_name_the_skill(self):
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        plugin = market["plugins"][0]
        self.assertEqual((ROOT / plugin["source"] / plugin["skills"][0] / NAME / "SKILL.md").resolve(), SKILL)
        guide = (ROOT / "docs/agent-skill.md").read_text(encoding="utf-8")
        self.assertIn("claude plugin install {}@{}".format(plugin["name"], market["name"]), guide)
        self.assertIn("--skill " + NAME, guide)


if __name__ == "__main__":
    unittest.main()
