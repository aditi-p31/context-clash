"""Know which coding agent reads which guide in which place, and read the files of more agents.

AGENTS is the only table. Discovery, --list-agents, --agents, the loading notes
and the pre-commit pattern all come from it. Every entry was read on the page
it names, on the day in VERIFIED. docs/agent-files-reference.md has the details.

The scanner modules stay as they are. reading() adds the table to them for one
run and puts everything back at the end.
"""

import errno
import os
import posixpath
import re
import stat
import sys
from collections import namedtuple
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import clash_compare
import clash_facts
import clash_inputs
import clash_loading
import clash_markdown
import context_clash_review as review

VERIFIED = "2026-12-22"
Agent = namedtuple("Agent", "id title reads page remark")

# How to read a pattern. "NAME.md" is a file in any folder. A "/" at the start means
# the project root only, for a file and for a rule folder. "**" means that the page
# describes subfolders of a rule folder. Without it only the files directly in the
# folder are read. A page that names no place counts as "project root only".
# Case is ignored, like in the scanner, except for the names in _SPELLED.
AGENTS = (
    Agent("aider", "Aider", (), "https://aider.chat/docs/usage/conventions.html",
          "Loads no guide by itself. The user names a file with --read or in .aider.conf.yml."),
    Agent("amazonq", "Amazon Q Developer", ("/.amazonq/rules/*.md",),
          "https://docs.aws.amazon.com/amazonq/latest/qdeveloper-ug/context-project-rules.html", ""),
    Agent("amp", "Amp", ("AGENTS.md", "AGENT.md", "CLAUDE.md", "/.claude/rules/*.md"),
          "https://ampcode.com/docs/markdown/customize/agents-md",
          "AGENT.md or CLAUDE.md counts only in a folder without AGENTS.md. "
          "The page names .claude/rules of the workspace root and no subfolders of it."),
    Agent("antigravity", "Google Antigravity",
          ("AGENTS.md", "GEMINI.md", ".agents/AGENTS.md", ".agents/GEMINI.md", ".agents/rules/*.md",
           ".agent/rules/*.md"),
          "https://antigravity.google/docs/rules/",
          "A rule file needs front matter with a trigger. "
          "Files in a subfolder count only when that subfolder, or one below it, is opened as the workspace."),
    Agent("augment", "Augment Code",
          ("/.augment/rules/**/*.md", "/.augment/rules/**/*.mdc", "/.augment-guidelines", "AGENTS.md", "CLAUDE.md"),
          "https://docs.augmentcode.com/cli/rules.md", "CLAUDE.md counts only in a folder without AGENTS.md."),
    Agent("claude", "Claude Code",
          ("CLAUDE.md", ".claude/CLAUDE.md", ".claude/rules/**/*.md", "AGENTS.md", ".claude/AGENTS.md"),
          "https://code.claude.com/docs/en/memory.md",
          "By default AGENTS.md counts only without a CLAUDE.md in the working folder or above it."),
    Agent("cline", "Cline",
          ("/.clinerules/*.md", "/.cline/rules/*.md", "/.cursorrules", "/.windsurfrules", "/AGENTS.md"),
          "https://docs.cline.bot/customization/cline-rules.md",
          "The page names .cursorrules and .windsurfrules without a place, so only the root counts here."),
    Agent("codex", "OpenAI Codex", ("AGENTS.override.md", "AGENTS.md"),
          "https://learn.chatgpt.com/docs/agent-configuration/agents-md", "One file per folder, override first."),
    Agent("continue", "Continue", ("/.continue/rules/*.md",),
          "https://docs.continue.dev/customize/deep-dives/rules", "YAML rule files are not read here."),
    Agent("copilot", "GitHub Copilot",
          ("/.github/copilot-instructions.md", "/.github/instructions/**/*.instructions.md", "AGENTS.md",
           "/CLAUDE.md", "/GEMINI.md"),
          "https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/"
          "add-custom-instructions/add-repository-instructions",
          "Which files count depends on the Copilot feature and the editor. "
          "See https://docs.github.com/en/copilot/reference/custom-instructions-support."),
    Agent("cursor", "Cursor", ("/.cursor/rules/**/*.mdc", "AGENTS.md", "/CLAUDE.md", "/.cursorrules"),
          "https://docs.grok.com/build/agents-window/rules.md",
          "cursor.com/docs/rules leads to this page. CLAUDE.md and .cursorrules in the project root are on "
          "https://docs.grok.com/build/agents-window/help/customization/rules.md, which calls .cursorrules legacy."),
    Agent("devin", "Devin", ("AGENTS.md",), "https://docs.devin.ai/onboard-devin/agents-md.md", ""),
    Agent("droid", "Factory Droid",
          ("AGENTS.md", "CLAUDE.md", ".factory/AGENTS.md", ".factory/CLAUDE.md", ".agents/AGENTS.md",
           ".agents/CLAUDE.md", ".agent/AGENTS.md", ".agent/CLAUDE.md"),
          "https://docs.factory.com/harness/agents-md.md", ""),
    Agent("firebase", "Firebase Studio", ("/.idx/airules.md", "/GEMINI.md", "/AGENTS.md"),
          "https://firebase.google.com/docs/studio/set-up-gemini",
          "The page names no subfolders. The page announces the end on 2027-03-22."),
    Agent("gemini", "Gemini CLI", ("GEMINI.md",),
          "https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md",
          "Other names need a setting. The page names .gemini/GEMINI.md in the home folder only, not in a project."),
    Agent("goose", "goose", (".goosehints", "AGENTS.md"),
          "https://github.com/block/goose/blob/main/documentation/docs/guides/context-engineering/using-goosehints.md",
          "CONTEXT_FILE_NAMES can change the names."),
    Agent("grok", "Grok Build",
          ("AGENTS.md", "AGENT.md", "CLAUDE.md", ".grok/rules/*.md", ".claude/rules/*.md",
           ".cursor/rules/*.mdc"),
          "https://docs.grok.com/build/features/project-rules.md",
          "Reads only the files directly in a rule folder. This tool does not read plain .md files in .cursor/rules. "
          "https://docs.grok.com/build/agents-window/rules.md says that a manual .mdc rule does not load."),
    Agent("jules", "Google Jules", ("/AGENTS.md",), "https://jules.google/docs/",
          "Root only. https://jules.google/docs/changelog/2026-10-29 says that Jules is read-only after 2026-11-11 "
          "and ends on 2026-12-31."),
    Agent("junie", "JetBrains Junie",
          ("/.junie/AGENTS.md", "/.junie/playbook.md", "/.junie/rules/*.md", "/.junie/guidelines.md",
           "/.junie/guidelines/*.md", "/AGENTS.md"),
          "https://junie.jetbrains.com/docs/guidelines-and-memory.html", ""),
    Agent("kilo", "Kilo Code", ("AGENTS.md", "/AGENT.md", "/CLAUDE.md", "/.kilocode/rules/*.md", "/.kilocoderules"),
          "https://kilo.ai/docs/customize/custom-rules",
          "Files in .kilo/rules count only when kilo.jsonc names them, so they are not read here. "
          "More names are on https://kilo.ai/docs/customize/custom-instructions and "
          "https://kilo.ai/docs/customize/agents-md."),
    Agent("kiro", "Kiro", ("/.kiro/steering/**/*.md", "AGENTS.md"), "https://kiro.dev/docs/steering/",
          "Subfolders of the steering folder count because the page's own pattern for custom agents covers them."),
    Agent("opencode", "OpenCode", ("AGENTS.md", "CLAUDE.md"), "https://opencode.ai/docs/instructions/",
          "CLAUDE.md counts only in a folder without AGENTS.md."),
    Agent("openhands", "OpenHands", ("/AGENTS.md", "/CLAUDE.md", "/GEMINI.md"),
          "https://docs.openhands.dev/overview/skills.md", "Skills are not read here."),
    Agent("qodo", "Qodo", ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", ".github/copilot-instructions.md"),
          "https://docs.qodo.ai/governance/rule-enforcement/configure-rule-import-sources-and-instructions.md",
          "Default import list for code review. The portal can change it."),
    Agent("qwen", "Qwen Code", ("QWEN.md",),
          "https://github.com/QwenLM/qwen-code/blob/main/docs/users/configuration/settings.md",
          "context.fileName can change the name."),
    Agent("replit", "Replit Agent", ("/replit.md",),
          "https://docs.replit.com/features/project-setup/replit-dot-md.md", "Root only."),
    Agent("roo", "Roo Code",
          ("/.roo/rules/**/*.md", "/.roo/rules/**/*.txt", "/.roo/rules-*/**/*.md", "/.roo/rules-*/**/*.txt",
           "/.roorules", "/.roorules-*", "/.clinerules", "/AGENTS.md", "/AGENT.md"),
          "https://roocodeinc.github.io/Roo-Code/features/custom-instructions/",
          "The public repository is archived. /.clinerules means a single file, not the folder of Cline."),
    Agent("trae", "Trae", (".trae/rules/**/*.md", "AGENTS.md", "/CLAUDE.md"), "https://docs.trae.ai/ide/rules?_lang=en",
          "Three levels of subfolders. AGENTS.md and CLAUDE.md need a setting. The text of the page names AGENTS.md "
          "in the project root, and its example tree also shows one in a module folder."),
    Agent("warp", "Warp", ("WARP.md", "AGENTS.md"), "https://docs.warp.dev/agents/capabilities/rules/",
          "WARP.md wins over AGENTS.md in the same folder. "
          "Lower-case warp.md is read in the root only, because it is also a common name for other pages."),
    Agent("windsurf", "Windsurf (now Devin Desktop)",
          (".devin/rules/*.md", ".devin/global_rules.md", ".windsurf/rules/*.md", ".windsurf/global_rules.md",
           ".windsurfrules", "AGENTS.md", "AGENT.md", "CLAUDE.md", ".cursor/rules/*.mdc"),
          "https://docs.devin.ai/cli/extensibility/rules.md",
          "docs.windsurf.com leads to docs.devin.ai. The same files count for Devin CLI. The page says that the agent "
          "also reads .cursor/rules/*.md and the .claude folder. This tool does not read them for this agent."),
    Agent("zed", "Zed",
          ("/.rules", "/.cursorrules", "/.windsurfrules", "/.clinerules", "/.github/copilot-instructions.md",
           "/AGENT.md", "/AGENTS.md", "/CLAUDE.md", "/GEMINI.md"),
          "https://zed.dev/docs/ai/instructions",
          "Only the first match in this list is used. The page names no subfolders. "
          "/.clinerules means a single file, not the folder of Cline."),
)
BY_ID = {agent.id: agent for agent in AGENTS}
# The selection of --agents all. It also reads the guides that no agent reads in their place, as a scan
# without --agents does. A list that names every agent is the same selection.
ALL = tuple(agent.id for agent in AGENTS if agent.reads)
# Longer and older names that people are likely to type. No name may lead to two rows.
LONG_NAMES = {
    "aider": ("aider-chat",),
    "amazonq": ("amazon-q", "q", "amazon-q-developer", "aws-q", "aws-q-developer"),
    "amp": ("ampcode", "amp-code", "sourcegraph-amp"),
    "antigravity": ("google-antigravity",),
    "augment": ("augment-code", "augmentcode"),
    "claude": ("claude-code", "anthropic-claude", "anthropic-claude-code"),
    "cline": ("cline-bot",),
    "codex": ("openai-codex", "codex-cli"),
    "continue": ("continue-dev",),
    "copilot": ("github-copilot",),
    "cursor": ("cursor-ai", "anysphere-cursor"),
    "devin": ("devin-ai", "cognition-devin"),
    "droid": ("factory", "factory-droid", "factory-ai"),
    "firebase": ("firebase-studio", "google-firebase-studio"),
    "gemini": ("gemini-cli", "google-gemini", "google-gemini-cli"),
    "goose": ("block-goose",),
    "grok": ("grok-build", "xai-grok", "xai-grok-build"),
    "jules": ("google-jules",),
    "junie": ("jetbrains-junie",),
    "kilo": ("kilocode", "kilo-code"),
    "kiro": ("aws-kiro", "amazon-kiro"),
    "opencode": ("open-code", "sst-opencode"),
    "openhands": ("open-hands",),
    "qodo": ("qodo-ai",),
    "qwen": ("qwen-code", "alibaba-qwen", "alibaba-qwen-code"),
    "replit": ("replit-agent",),
    "roo": ("roo-code", "roocode"),
    "trae": ("trae-ai", "bytedance-trae"),
    "warp": ("warp-dev", "warp-terminal"),
    "windsurf": ("devin-desktop", "devin-cli", "codeium-windsurf"),
    "zed": ("zed-editor", "zed-industries"),
}
ALIASES = {name: agent for agent, names in LONG_NAMES.items() for name in names}

_DEPTH = {".trae/rules": 3}
# Which guides one agent leaves out, by its own page. The steps are for one folder. If a name
# of a step is there, the agent uses that step and none of the later ones. A rule folder
# stands for all of its files. Claude Code, Google Antigravity, OpenHands and the modes of Roo Code
# have rules of their own below.
_ORDER = (
    ("amp", ("AGENTS.md",), ("AGENT.md", "CLAUDE.md")),
    ("augment", ("AGENTS.md",), ("CLAUDE.md",)),
    ("codex", ("AGENTS.override.md",), ("AGENTS.md",)),
    ("firebase", (".idx/airules.md",), ("GEMINI.md",), ("AGENTS.md",)),
    ("junie", (".junie/AGENTS.md",), ("AGENTS.md", ".junie/playbook.md", ".junie/rules"),
     (".junie/guidelines.md", ".junie/guidelines")),
    ("kilo", ("AGENTS.md",), ("AGENT.md",)),
    ("opencode", ("AGENTS.md",), ("CLAUDE.md",)),
    ("roo", ("AGENTS.md",), ("AGENT.md",)),
    ("roo", (".roo/rules",), (".roorules", ".clinerules")),
    ("warp", ("WARP.md",), ("AGENTS.md",)),
    ("windsurf", (".devin/global_rules.md",), (".windsurf/global_rules.md",)),
    ("zed", *((name.lstrip("/"),) for name in BY_ID["zed"].reads)),
)


def _split(pattern):
    """Return folder, file name, subfolder rule and root rule for one table entry."""
    folder, _, name = pattern.lstrip("/").lower().rpartition("/")
    nested = folder.endswith("/**")
    return (folder[:-3] if nested else folder), name, nested, pattern.startswith("/")


# _SPELLED holds the new plain names. They are common words, so docs/qwen.md or
# docs/agent.md is usually an ordinary page. Only the spelling on the page counts.
_FILES, _FOLDERS, _SPELLED = {}, {}, {}
for _agent in AGENTS:
    for _pattern in _agent.reads:
        _folder, _name, _nested, _root = _split(_pattern)
        if _name.startswith("*"):
            _entry = _FOLDERS.setdefault(_folder, {"nested": False, "suffixes": {}})
            _entry["nested"] |= _nested
            _entry["suffixes"].setdefault(_name[1:], []).append((_agent.id, _root, _nested))
        else:
            _FILES.setdefault((_folder, _name), []).append((_agent.id, _root))
            if not _folder and not _name.startswith(".") and _name not in clash_inputs._GUIDES[""]:
                _SPELLED[_name] = _pattern.lstrip("/")
_ANY_CASE_AT_ROOT = {"warp.md"}
_CLINERULES = ".clinerules"  # A folder for Cline, one file for Roo Code and Zed.

_KNOWN_CHILD, _KNOWN_MATCH = clash_inputs._child, clash_inputs._matches
_KNOWN_LOAD, _KNOWN_POLICY_PATH = clash_inputs.load_project, clash_inputs.is_policy_path
_KNOWN_PATHS, _KNOWN_LINES = clash_inputs.changed_paths, clash_inputs.changed_lines
_KNOWN_FRONT_MATTER, _KNOWN_RELATED = clash_markdown.front_matter, clash_markdown.related_directories
_KNOWN_PARSE, _KNOWN_COMPARE = clash_facts.parse_document, clash_compare.compare
_KNOWN_OVERLAP = clash_markdown.scopes_overlap
_KNOWN_NOTES, _KNOWN_SCAN = clash_loading.loading_notes, review.scan_documents
_HIDDEN = {folder.split("/")[0] for folder in [*_FOLDERS, *(folder for folder, _ in _FILES)] if folder}
_NEW_HIDDEN = _HIDDEN - clash_inputs._CONFIG


# Places


def _folder_key(branch):
    if branch.startswith(".roo/rules-") and len(branch) > len(".roo/rules-"):
        return ".roo/rules-*"
    return branch


def _child(mode, name):
    """Extend the scanner's rule for entering folders. A new mode is 'folder|level'."""
    folder, new, level = mode.partition("|")
    if new:
        if name in clash_inputs._IGNORE or name.startswith("."):
            return None
        key = _folder_key(folder)
        if not _FOLDERS[key]["nested"]:
            return None
        if key not in _DEPTH:
            return mode
        return f"{folder}|{int(level) + 1}" if int(level) < _DEPTH[key] else None
    if not mode and name in _NEW_HIDDEN:
        return name + "|0" if name in _FOLDERS else name
    if mode in _NEW_HIDDEN:
        branch = mode + "/" + name
        return branch + "|0" if _folder_key(branch) in _FOLDERS else None
    return _KNOWN_CHILD(mode, name)


Place = namedtuple("Place", "base mode folder depth name")


def _place(relative):
    """Split a path into the folder it governs, its agent folder, the depth in there and its name."""
    parts = PurePosixPath(relative).parts
    mode, start = "", len(parts) - 1
    for index, directory in enumerate(parts[:-1]):
        before, mode = mode, _child(mode, directory.lower())
        if mode is None:
            return None
        if mode and not before:
            start = index
    folder = mode.partition("|")[0]
    depth = len(parts) - 1 - start - folder.count("/") - 1 if folder else 0
    return Place("/".join(parts[:start]), mode, _folder_key(folder), depth, parts[-1].lower())


def _named(folder, name):
    """List (agent, root only, subfolders too) for a lower-case name in an agent folder, in table order."""
    if folder in _FOLDERS:
        if name.startswith("."):
            return []
        return [entry for suffix, entries in _FOLDERS[folder]["suffixes"].items() if name.endswith(suffix)
                for entry in entries]
    if not folder and re.fullmatch(r"\.roorules-[\w-]+", name):
        name = ".roorules-*"
    return [(agent, root, True) for agent, root in _FILES.get((folder, name), ())]


def _entries(relative):
    """Return the place of a guide and the (agent, root only) entries that fit its name and depth."""
    place = _place(relative)
    if place is None:
        return None, []
    if not place.folder:
        exact = PurePosixPath(relative).name
        if exact != _SPELLED.get(place.name, exact) and (place.base or place.name not in _ANY_CASE_AT_ROOT):
            return place, []
    return place, [(agent, root) for agent, root, nested in _named(place.folder, place.name)
                   if nested or not place.depth]


def readers(relative):
    """List the agents that read this file in this place according to their pages."""
    place, entries = _entries(relative)
    return [agent for agent, root in entries if not (root and place.base)]


def root_readers(relative):
    """List the agents that read an agent file such as this one, but in the project root only."""
    place, entries = _entries(relative)
    if not entries or not place.base or place.name == _CLINERULES or not (
            place.folder or place.name.startswith(".")):
        return []
    return [agent for agent, root in entries if root]


def is_new(relative):
    """True for a guide that only this table makes readable."""
    place, entries = _entries(relative)
    return bool(entries) and not _KNOWN_MATCH(place.mode, place.name) and bool(
        readers(relative) or root_readers(relative))


def parse_agents(value):
    """Read a comma-separated list, or 'all'. Refuse unknown names and agents without files."""
    if value.strip().lower() == "all":
        return ALL
    names = [part.strip().lower() for part in value.split(",") if part.strip()]
    names = [ALIASES.get(name, name) for name in names]
    if not names:
        raise ValueError("Name at least one agent. See --list-agents.")
    for name in names:
        if name not in BY_ID:
            # The user typed this word, so a local message may show it. The Action has a fixed text of its own.
            word = "".join(char if char.isprintable() else "?" for char in name[:40])
            raise ValueError(f"Unknown agent in --agents: '{word}'. The short names are "
                             + ", ".join(agent.id for agent in AGENTS if agent.reads) + ". See --list-agents.")
        if not BY_ID[name].reads:
            raise ValueError(f"{BY_ID[name].title} loads no guide by itself. Use --pair for two named files.")
    return tuple(agent.id for agent in AGENTS if agent.id in names)


# Front matter


def _uncomment(line):
    """Remove a YAML comment. A # inside quotes or inside a word is not a comment."""
    quote = ""
    for index, char in enumerate(line):
        before = line[index - 1] if index else " "
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"" and before in " \t[,":
            quote = char
        elif char == "#" and before in " \t":
            return line[:index].rstrip()
    return line


def _fields(lines):
    """Read plain 'key: value' lines at the top level. Anything else stays unknown."""
    fields = {}
    for line in lines:
        match = re.match(r"^([A-Za-z]+)\s*:\s*(.*?)\s*$", _uncomment(line))
        if match:
            fields[match[1].lower()] = match[2].strip("'\"").lower()
    return fields


def _renamed(lines, *keys):
    """Hand only these keys to the scanner's own selector reader."""
    result = []
    for line in map(_uncomment, lines):
        match = re.match(r"^([A-Za-z]+)(\s*:.*)$", line)
        if match:
            line = ("globs" if match[1].lower() in keys else "other") + match[2]
        result.append(line)
    return clash_markdown._simple_globs(result)


def _without(header, *keys):
    """True if no line of the header names one of these keys, so that the default on the page counts."""
    return not re.search(rf"\b(?:{'|'.join(keys)})\b['\"\s]*:", "\n".join(header), re.I)


def _scope(folder, header):
    """For a scan without named agents, return the selectors, and True if this rule always applies.

    A key counts only where the page of that agent defines it. Without selectors
    the scope is uncertain, unless the rule always applies. The guide is then
    compared with every guide it could overlap, as in the scanner.
    """
    fields = _fields(header)
    if folder == ".kiro/steering":
        mode = fields.get("inclusion")
        return (_renamed(header, "filematchpattern") if mode == "filematch" else ()), (
            mode == "always" or _without(header, "inclusion"))
    if folder in {".devin/rules", ".windsurf/rules"}:
        mode = fields.get("trigger")
        return (_renamed(header, "globs") if mode == "glob" else ()), mode == "always_on"
    if folder in {".agents/rules", ".agent/rules"}:
        mode = fields.get("trigger")
        return (_renamed(header, "globs", "glob") if mode == "glob" else ()), mode == "always_on"
    if folder == ".augment/rules":
        return (), fields.get("type") == "always_apply" or _without(header, "type")
    if folder in {".continue/rules", ".trae/rules"}:
        if fields.get("alwaysapply") == "true" or (
                folder == ".continue/rules" and _without(header, "alwaysApply", "globs", "regex")):
            return (), True
        # The agent can also pick such a rule from its description, whatever the globs say.
        picked = fields.get("alwaysapply") == "false" and fields.get("description")
        # Trae uses a rule with a scene for commit messages, whatever the globs say.
        if picked or (folder == ".trae/rules" and "scene" in fields):
            return (), False
        return _renamed(header, "globs"), False
    if folder in {".clinerules", ".cline/rules"}:
        return _renamed(header, "paths"), _without(header, "paths")
    return (), False


# Scope with named agents
#
# Two guides are left out only if every named agent that reads both would never load them for one
# file: its page names the header key, the header is certainly valid YAML, and the patterns cannot
# meet under the rule of that agent. together() decides this, and nothing else does. A doubt shows the pair.

ALWAYS, UNSURE = "always", "unsure"
APART, REVIEW, STRONG = range(3)
_Header = namedtuple("_Header", "switch limits always missing keys other", defaults=("", "", "", UNSURE, (), ()))
# What the page says about the header of a rule folder. switch is the key that turns the patterns on, with
# its value for patterns and its value for a rule that always loads. missing is the reading of a header that
# has neither the switch nor a pattern. keys hold patterns. With a key in other, more than the patterns decides.
_HEADERS = {
    ".claude/rules": _Header(missing=ALWAYS, keys=("paths",)),
    ".clinerules": _Header(missing=ALWAYS, keys=("paths",)),
    ".cline/rules": _Header(missing=ALWAYS, keys=("paths",)),
    ".github/instructions": _Header(keys=("applyTo",)),
    ".cursor/rules": _Header("alwaysApply", "false", "true", keys=("globs",)),
    ".trae/rules": _Header("alwaysApply", "false", "true", keys=("globs",), other=("scene",)),
    ".continue/rules": _Header("alwaysApply", "false", "true", ALWAYS, ("globs",), ("regex",)),
    ".kiro/steering": _Header("inclusion", "fileMatch", "always", ALWAYS, ("fileMatchPattern",)),
    ".augment/rules": _Header("type", "", "always_apply", ALWAYS),
    ".windsurf/rules": _Header("trigger", "glob", "always_on", keys=("globs",)),
    ".devin/rules": _Header("trigger", "glob", "always_on", keys=("globs",)),
    ".agents/rules": _Header("trigger", "glob", "always_on", keys=("globs", "glob")),
    ".agent/rules": _Header("trigger", "glob", "always_on", keys=("globs", "glob")),
}
_AMP = _Header(keys=("paths", "globs"))
# Plain guides that the page calls always active, whatever their header says. () means all of them.
_PLAIN_ALWAYS = {"antigravity": ("agents.md", "gemini.md"), "cursor": ("claude.md",), "grok": (),
                 "kiro": ("agents.md",), "windsurf": ()}
# What the page says about a header that does not parse. Every other page is silent.
_BROKEN = {"claude": "the header is then ignored and the rule loads without a limit", "cline": "the rule then loads"}
_NOT_YAML_TEXT = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff\ud800-\udfff]")
_FLOW_ITEM = re.compile(r""" *("[^"]*"|'(?:[^']|'')*'|[^'",\[\]{} ][^'",\[\]{}]*) *(,|$)""")
# A value that YAML does not allow after "key: " or "- ", if every line above it is a plain form: a first
# character that needs quotes, also in a [flow, list], or text after a closed quote.
_BROKEN_VALUE = re.compile(r"""(?:\[(?: *(?:"[^"\\]*" *|'(?:[^']|'')*' *|\w[^'",\[\]{}#:]*),)* *)?[*@`%]|"""
                           r""""[^"\\]*" *[^ "#:\t]|'(?:[^']|'')*'(?!') *[^ #:\t]""")
# A last part such as v1.2 can be the name of a folder. A file ending has letters only.
_FOLDER_LIKE = re.compile(r"(?:.*/)?[^/*]+\.(?![a-zA-Z]*$)[^/*.]+")
_NOT_A_STRING = re.compile(r"~|null|true|false|yes|no|on|off|y|n|[-+]?\.(?:inf|nan)|[-+]?\.?\d.*", re.I)


def _scalar(text):
    """Return (quoted, value) for a value that is certainly valid YAML on one line, or None."""
    text = text.strip(" ")
    closed = re.fullmatch(r"""("[^"\\]*"|'(?:[^']|'')*')(?: +#.*)?""", text)
    if closed:
        value = closed[1][1:-1]
        return True, value.replace("''", "'") if text[0] == "'" else value
    if (text[:1] in tuple("'\"*&!%@`|>[]{}#,?:=") or text == "-" or text.startswith("- ")
            or ": " in text or " #" in text or text.endswith(":")):
        return None
    return False, text


def _values(text):
    """Return the scalars of a value or of a [flow, list], or None in doubt."""
    text = text.strip(" ")
    if not text.startswith("["):
        value = _scalar(text)
        return value and [value]
    if not text.endswith("]"):
        return None
    inner, found, start = text[1:-1].strip(" "), [], 0
    while start < len(inner) or found and inner.endswith(",") and start == len(inner):
        item = _FLOW_ITEM.match(inner, start)
        value = _scalar(item[1]) if item else None
        if value is None:
            return None
        found.append(value)
        start = item.end()
    return found


def _opens_header(text):
    lines = text.splitlines()
    return bool(lines) and lines[0].strip() == "---"


def _is_broken(value, below, after_key):
    """Say whether this value certainly does not parse. below holds the later lines of the header."""
    value = value.strip(" ")
    if _BROKEN_VALUE.match(value):
        return True
    if value[:1] in ("'", '"'):
        return value[0] not in value[1:] and not any(value[0] in line for line in below)
    plain = value.partition(" #")[0]
    return after_key and bool(re.match(r"[\w./]", plain)) and (": " in plain or plain.endswith(":"))


def _header(text):
    """Return ({key: (is a list, values)}, False) for a header that is certainly valid YAML.

    Else return (None, True) if it certainly does not parse, and (None, False) in doubt. This is no
    YAML reader. It accepts a few plain forms: "key: value", "- value" and "[a, b]" on one line, blank
    lines, and a comment on its own line or after a closed quote. None never leaves a pair out.
    """
    if not any(line.strip().startswith(("---", "...")) for line in text.splitlines()[1:]):
        return None, True  # No end marker.
    lines = [line[:-1] if line.endswith("\r") else line for line in text.split("\n")[:101]]
    end = next((index for index, line in enumerate(lines) if index and line.rstrip(" ") == "---"), 0)
    if not end or lines[0].rstrip(" ") != "---" or any(map(_NOT_YAML_TEXT.search, lines[1:end])):
        return None, False
    fields, items, indent = {}, None, None
    for number, line in enumerate(lines[1:end], 2):
        if re.fullmatch(r" *(?:#.*)?", line):
            continue
        field = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_-]*):(?: (.*))?", line)
        item = re.fullmatch(r"( *)-(?: (.*))?", line)
        if field and field[1] not in fields:
            values = _values(field[2] or "")
            if values is None:
                return None, _is_broken(field[2], lines[number:end], True)
            fields[field[1]] = (field[2] or "").lstrip(" ").startswith("["), values
            items, indent = (field[1] if not (field[2] or "").strip(" ") else None), None
        elif item and items is not None and indent in (None, len(item[1])):
            value = _scalar(item[2] or "")
            if value is None:
                return None, _is_broken(item[2], lines[number:end], False)
            # The first item takes the place of the empty value after the key.
            fields[items] = True, [value] if indent is None else [*fields[items][1], value]
            indent = len(item[1])
        else:
            return None, False
    return fields, False


def _selectors(agent, values):
    """Return the patterns as paths from the folder that the rule governs, or () in doubt."""
    found = []
    for quoted, value in values:
        if not quoted and _NOT_A_STRING.fullmatch(value):
            return ()
        for pattern in value.split(","):
            pattern = pattern.strip(" ")
            if agent == "amp" and pattern.startswith("./"):
                return ()  # Relative to the rule file itself.
            anywhere = "/" not in pattern.rstrip("/")
            pattern = re.sub(r"^(?:\./|/)", "", pattern)
            if pattern.endswith("/"):
                pattern += "**"  # A folder stands for the files in it.
            elif _FOLDER_LIKE.fullmatch(pattern):
                pattern += "/**"
            if (not re.fullmatch(r"[a-zA-Z0-9_.*/-]+", pattern)
                    or not {"", ".", ".."}.isdisjoint(pattern.split("/"))):
                return ()
            # Amp puts **/ before every pattern. The page of Claude Code says that a pattern
            # without a slash matches in any folder, and the examples of Kiro and Antigravity point to it.
            if agent == "amp" or agent in {"antigravity", "claude", "kiro"} and anywhere:
                pattern = "**/" + pattern
            found.append(pattern)
    return tuple(found) if len(found) <= 40 else ()


@lru_cache(maxsize=1024)
def _reading(agent, path, text):
    """Say when this agent loads this guide by its page: ALWAYS, UNSURE, or the patterns that limit it."""
    if not _opens_header(text):
        return ALWAYS
    place = _place(path)
    if agent == "grok" and place.folder != ".cursor/rules":
        return ALWAYS  # Its page says that these files are loaded in full, without the header.
    if place.folder not in _FOLDERS:
        names = _PLAIN_ALWAYS.get(agent)
        return ALWAYS if names is not None and (not names or place.name in names) else UNSURE
    if place.folder not in _HEADERS:
        return UNSURE
    fields, broken = _header(text)
    if fields is None:
        return ALWAYS if broken and agent in _BROKEN else UNSURE
    header = _AMP if agent == "amp" else _HEADERS[place.folder]
    known = (header.switch, *header.keys, *header.other)
    if any(name not in known and name.lower() in map(str.lower, known) for name in fields):
        return UNSURE  # The page spells this key in another way.
    if header.switch in fields:
        listed, values = fields[header.switch]
        quoted, mode = (False, "") if listed else values[0]
        if header.switch == "alwaysApply":
            mode = "" if quoted else mode.lower() if mode in {"True", "TRUE", "False", "FALSE"} else mode
        if mode == header.always:
            return ALWAYS
        if not mode or mode != header.limits:
            return UNSURE
        # The agent can also pick such a rule from its description, whatever the globs say.
        if place.folder in {".continue/rules", ".trae/rules"} and "description" in fields:
            return UNSURE
    elif header.switch and header.switch != "alwaysApply":
        return header.missing
    if any(name in fields for name in header.other):
        return UNSURE
    values = [value for key in header.keys for value in fields.get(key, (False, ()))[1]]
    if not any(key in fields for key in header.keys):
        return UNSURE if header.switch in fields else header.missing
    return _selectors(agent, values) or UNSURE


def _could_meet(first, second):
    """Say whether one file could match both patterns. A doubt counts as yes."""
    for a, b in zip(first.split("/"), second.split("/")):
        if "*" in a or "*" in b:
            break
        if a.casefold() != b.casefold():
            return False
    else:
        return True  # The two are equal, or one is a folder of the other.
    return clash_markdown._could_intersect(first, second)


def _based(path, patterns):
    base = _place(path).base
    return [base + "/" + pattern if base else pattern for pattern in patterns]


def _level(paths, first, second):
    """Hold two readings against each other: APART, REVIEW or STRONG."""
    if first == second == ALWAYS:
        return STRONG
    if (isinstance(first, str) or isinstance(second, str) or any(
            _could_meet(x, y) for x in _based(paths[0], first) for y in _based(paths[1], second))):
        return REVIEW
    return APART


def together(paths, reads, unused):
    """Decide the scope of two guides for each named agent, and for each two agents that load one of them each.

    reads has the reading of each named agent for the two guides. unused has the guides that each agent
    leaves out. Return ({agent: level}, [(level, agents with the first guide, agents with the second)]).
    An agent that reads both guides decides on its own, also about its order: if it leaves one of them
    out, its answer is REVIEW at most. It then loads the other one only, like an agent that reads no more.
    Nothing here depends on the other names in the list, so one more name never changes an answer.
    """
    own, sides = {}, ({}, {})
    for agent in dict.fromkeys((*reads[0], *reads[1])):
        here = [read.get(agent) for read in reads]
        out = [path in unused.get(agent, ()) for path in paths]
        both, either = None not in here, _never_together(agent, paths)
        if both:
            level = _level(paths, *here)
            own[agent] = min(level, REVIEW) if any(out) or either else level
        for side in (0, 1):
            if here[side] is not None and (not both or either or out[1 - side] and not out[side]):
                sides[side].setdefault((here[side], out[side]), []).append(agent)
    mixed = []
    for (first, gone), left in sides[0].items():
        for (second, lost), right in sides[1].items():
            level = _level(paths, first, second)
            pairs = [(a, b) for a in left for b in right if a != b]
            if pairs and level != APART:
                mixed.append((min(level, REVIEW) if gone or lost else level,
                              [a for a in left if any(a == x for x, _ in pairs)],
                              [b for b in right if any(b == y for _, y in pairs)]))
    return own, mixed


def holders(verdict, strong):
    """Name the agents for which a finding holds with its strength: both guides, or one guide each."""
    own, mixed = verdict
    least = STRONG if strong else REVIEW
    result = {"both": {agent for agent, level in own.items() if level >= least}, "first": set(), "second": set()}
    for level, left, right in mixed:
        if level >= least:
            result["first"].update(left)
            result["second"].update(right)
    return {name: [agent for agent in ALL if agent in agents] for name, agents in result.items()}


def holds(item):
    """Say in one sentence for which agents a finding holds. A finding without named agents gets nothing."""
    if "agents" not in item:
        return ""

    def names(agents):
        return ", ".join(BY_ID[agent].title for agent in agents) if len(agents) <= 3 else f"{len(agents)} agents"

    both, first, second = (item["agents"][name] for name in ("both", "first", "second"))
    word = "Loads" if item["confidence"] == "strong" else "May load"
    if both:
        return f"{word} both guides: {names(both)}."
    if first:
        return f"{word} the first guide: {names(first)}. {word} the second guide: {names(second)}."
    return "No agent in the table is known to load both guides."


def _header_notes(documents, selected):
    """Name each rule file whose header may not be valid YAML, and what the pages say. Quote nothing."""
    notes = []
    for path, text in documents.items():
        agents = [agent for agent in readers(path) if agent in selected]
        if _place(path).folder not in _HEADERS or not _opens_header(text):
            continue
        fields, broken = _header(str(text))
        if fields is not None:
            continue
        said, silent, loads = [], [], False
        for agent in agents:
            title = BY_ID[agent].title
            if agent == "grok" and _place(path).folder != ".cursor/rules":
                said.append(f"By the page of {title}, the header is removed and the whole file loads.")
            elif agent in _BROKEN:
                said.append(f"By the page of {title}, {_BROKEN[agent]}.")
                if not broken:
                    said.append("This tool cannot tell whether the header parses, so its scope stays unclear here.")
                loads = broken
            else:
                silent.append(title)
        said += [f"The page of {title} does not say what happens then, so its scope stays unclear here."
                 for title in silent]
        notes.append(_note(
            "agent-header-loads" if loads else "agent-header-unclear", path, None,
            " ".join(["The header of this rule file may not be valid YAML as written.", *said]),
            "Put the pattern in quotes. Use simple lines, without a tab."))
    return notes


class _Lines(list):
    globs = ()


class _Guide(str):
    """The text of one guide in a rule folder, with the scope that its agent gives to its header.

    The scanner parses text without a path. The scope travels with the text, so
    that a file with the same header in another folder keeps its own meaning.
    """

    globs, always = (), False

    def splitlines(self, keepends=False):
        lines = _Lines(super().splitlines(keepends))
        lines.globs = self.globs
        return lines


class _Documents(dict):
    """The guides of one project, and the paths that only a note mentions.

    links are links with a new name that lead to an unread guide. elsewhere are
    guides in a subfolder that a selected agent reads in the project root only.
    """

    links, elsewhere = (), ()


def _guide(relative, text, selected=()):
    if set(selected) & set(readers(relative)):
        # together() decides the scope. The Action compares these readings between two snapshots.
        guide = _Guide(text)
        guide.globs = tuple((agent, _reading(agent, relative, text))
                            for agent in readers(relative) if agent in selected)
        return guide
    place = _place(relative)
    folder = place.folder if place else ""
    if folder not in _FOLDERS or folder in clash_inputs._RULES:
        return text
    guide = _Guide(text)
    lines = text.splitlines()
    start = _KNOWN_FRONT_MATTER(lines)[0]
    if start:
        guide.globs, guide.always = _scope(folder, lines[1:start - 1])
    return guide


def _front_matter(lines):
    start, globs = _KNOWN_FRONT_MATTER(lines)
    return start, getattr(lines, "globs", globs)


def _parse_document(text, **options):
    document = _KNOWN_PARSE(text, **options)
    if getattr(text, "always", False):
        document.uncertain = False
    return document


# Pairs


def _roo_mode(relative):
    """Return the mode of a guide that Roo Code uses in one mode only."""
    key = _key(relative)[1]
    return next((key[len(start):] for start in (".roo/rules-", ".roorules-") if key.startswith(start)), "")


def _related_directories(left, right):
    """Two guides for different Roo Code modes never apply together."""
    modes = {_roo_mode(left), _roo_mode(right)}
    return _KNOWN_RELATED(left, right) and ("" in modes or len(modes) == 1)


def _key(relative):
    """Return the folder that a guide governs, and its name in _ORDER."""
    place = _place(relative)
    if place is None:
        return "", ""
    folder = place.mode.partition("|")[0]
    if place.folder in _FOLDERS:
        return place.base, folder
    return place.base, folder + "/" + place.name if folder else place.name


# Google Antigravity includes a file with @[label](path). Its plain @path is a reference only.
_INCLUDE = re.compile(r"@\[[^\]\n]*\]\(([^)\n]+)\)")


def _mention_reader(agent, targets, documents, root, seen):
    """Return a reader for the scanner's trace. It also follows files that are no guides.

    A mention stays unknown if it leaves the project, if its file cannot be read, or if it
    looks like one of the targets. A mention of a folder or of no file leads nowhere.
    seen keeps (state, text) for each path that was looked up.
    """
    targets = {path.casefold() for path in targets}
    names = {path.rpartition("/")[2] for path in targets}
    left = {"files": clash_inputs.MAX_FILES, "bytes": clash_inputs.MAX_TOTAL_BYTES}

    def look(path):
        try:
            if stat.S_ISDIR(os.lstat(os.path.join(str(root), path)).st_mode):
                return "folder", ""
            if min(left.values()) <= 0:
                return "not-read", ""
            text, size = clash_inputs._read(Path(root) / path)
        except (FileNotFoundError, NotADirectoryError):
            return "absent", ""
        except (OSError, ValueError):
            return "unreadable", ""
        left["files"] -= 1
        left["bytes"] -= size
        return "read", text

    @lru_cache(maxsize=None)
    def read(path):
        guide = clash_loading._Guide()
        found = []
        for line, _ in clash_loading._prose(documents[path] if path in documents else seen[path][1]):
            if agent == "antigravity":
                found += [name.strip() for name in _INCLUDE.findall(line)]
            else:
                found += [name.replace("\\ ", " ").rstrip(".,;:!?)") for name in clash_loading._IMPORT.findall(line)]
        guide.unknown = len(found) > clash_loading._MAX_IMPORTS
        for name in found[:clash_loading._MAX_IMPORTS]:
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
            if target in documents:
                guide.imports.add(target)
            elif (root is None or name.startswith(("/", "~")) or re.match(r"[A-Za-z]:", name)
                  or target.split("/")[0] == ".." or target.casefold() in targets
                  or (agent == "amp" and re.search(r"[*?\[{]", name))):
                guide.unknown = True
            else:
                if target not in seen:
                    seen[target] = look(target)
                state = seen[target][0]
                if state == "read":
                    guide.imports.add(target)
                elif state != "folder" and (state != "absent" or any(part in name.casefold() for part in names)):
                    guide.unknown = True
        return guide

    return read


def _discarded(path, documents):
    """True for a rule file that Google Antigravity drops, because its header has no known trigger."""
    if "antigravity" not in readers(path) or _place(path).folder not in {".agents/rules", ".agent/rules"}:
        return False
    lines = documents[path].splitlines()
    start = _KNOWN_FRONT_MATTER(lines)[0]
    trigger = _fields(lines[1:start]).get("trigger", "")
    # Stay quiet about a header or a value that this reader does not understand.
    unclear = (not start and "".join(lines[:1]).strip() == "---") or not re.fullmatch(r"[\w-]*", trigger)
    return not unclear and trigger not in {"always_on", "model_decision", "glob", "manual"}


def unused_guides(agent, documents, root=None, seen=None):
    """Map each guide that this agent leaves out to the guide that it uses instead, or to None.

    An empty guide replaces nothing. A guide that another one includes with an
    @ mention is loaded, for the three agents whose pages describe both. With a
    root, files that are no guides are followed too, and seen keeps what was found.
    """
    # Guides of other agents are left aside, so that the answer is the same for this agent in every list.
    documents = {path: text for path, text in documents.items() if agent in readers(path)}
    present = {}
    for path in documents:
        base, key = _key(path)
        present.setdefault(base, {}).setdefault(key, []).append(path)

    def full(base, *names):
        return next((path for name in names for path in present.get(base, {}).get(name, ())
                     if documents[path].strip()), None)

    unused = {}
    for base, here in sorted(present.items()):
        if agent == "claude":
            # A guide in the root or in the same folder counts wherever the session starts.
            used = full(base, "claude.md", ".claude/claude.md") or full("", "claude.md", ".claude/claude.md")
            for name in ("agents.md", ".claude/agents.md") if used else ():
                unused.update((path, used) for path in here.get(name, ()))
        orders = [steps for name, *steps in _ORDER if name == agent]
        if agent == "roo":
            orders += [((key,), (".roorules-" + key[len(".roo/rules-"):],))
                       for key in sorted(here) if key.startswith(".roo/rules-")]
        for steps in orders:
            used = None
            for step in steps:
                if used:
                    for name in step:
                        for path in here.get(name.lower(), ()):
                            unused.setdefault(path, used)
                else:
                    used = full(base, *map(str.lower, step))
    if agent == "antigravity":
        unused = {path: None for path in documents if _discarded(path, documents)}
    if unused and agent in {"amp", "antigravity", "claude"}:
        read = _mention_reader(agent, unused, documents, root, {} if seen is None else seen)
        traced = [clash_loading._trace(path, None, read)[:2]
                  for path in documents if path not in unused]
        if any(unknown for _, unknown in traced):
            return {}
        unused = {path: used for path, used in unused.items() if not any(path in visited for visited, _ in traced)}
    return unused


def _never_together(agent, paths):
    """OpenHands calls these two files model-specific, and one session has one model."""
    return agent == "openhands" and {path.lower() for path in paths} == {"claude.md", "gemini.md"}


# Links


def _plain(mode, name):
    """Give an entry of a rule folder a name that the scan reads. It passes over dot names and names like build."""
    if _folder_key(mode.partition("|")[0]) in _FOLDERS and name != ".git" and (
            name.startswith(".") or name in clash_inputs._IGNORE):
        return "-" + name
    return name


def _wanted(path, mode, selected):
    """Say whether a selected agent reads this guide, or a guide in this folder if there is a mode."""
    if selected == ALL:
        return True
    key = _folder_key(mode.partition("|")[0])
    if mode and key not in _FOLDERS:
        return bool(_folder_agents(mode) & set(selected))
    names = [f"{path}/-{suffix}" for suffix in _FOLDERS[key]["suffixes"]] if mode else [path]
    return any(set(selected) & set(readers(name)) for name in names)


def _covers(wide, narrow):
    """Say whether one reading of a text meets all that another one meets, and at least as strongly."""
    return wide in (narrow, ALWAYS) or (wide == UNSURE and narrow != ALWAYS)


def _known_scope(path, text):
    return _front_matter(_guide(path, str(text)).splitlines())[1]


def _stands_in(root, link, target, documents, selected):
    """Say whether the guide that a link leads to already gives each finding that a copy in its place would give.

    Both govern one folder. Each selected agent that reads the link also reads the target, and with the copy it
    would leave out the same guides. Every selected agent that reads the target loads it at least as widely.
    All of this is asked for each agent on its own, so one more agent never turns a no into a yes.
    """
    if _place(link).base != _place(target).base or _roo_mode(target) not in ("", _roo_mode(link)):
        return False
    text = str(documents[target])
    more, both = {**documents, link: text}, set(selected) & set(readers(target))
    for agent in set(selected) & set(readers(link)):
        before, after = (set(unused_guides(agent, guides, root)) for guides in (documents, more))
        own = _reading(agent, link, text)
        if (agent not in both or (before ^ after) - {link, target} or (target in before and link not in after)
                or not all(_covers(_reading(other, target, text), own) for other in both)):
            return False
    return selected != ALL or _known_scope(target, text) in ((), _known_scope(link, text))


def _holds_unread(root, link, mode, documents, selected=(), alias=None):
    """Say whether a link leads to a guide that was not read under its own name. Read no text.

    With selected agents only their guides count, and a guide that was read must also stand in for the link.
    A target that cannot be opened then counts as unread. An entry that the scan passes over for its name is
    asked in the same way. alias is then its path with a name that the scan reads.
    """
    base, target = os.path.realpath(str(root)), os.path.realpath(os.path.join(str(root), link))
    alias = alias or link

    def unread(path, alias):
        own = Path(os.path.relpath(path, base)).as_posix()
        return own not in documents or bool(selected) and not _stands_in(root, alias, own, documents, selected)

    try:
        if selected and not _wanted(alias, mode, selected):
            return False
        if os.path.commonpath([base, target]) != base:
            return True
        if os.path.isfile(target):
            return unread(target, alias)
        pending, budget = [(target, mode, alias)], 1000
        while pending:
            folder, mode, alias = pending.pop()
            with os.scandir(folder) as listing:
                for entry in listing:
                    budget -= 1
                    if not budget:
                        return True
                    name = _plain(mode, entry.name.lower()) if selected else entry.name.lower()
                    path = alias + "/" + name
                    if _named(_folder_key(mode.partition("|")[0]), name) and entry.is_file():
                        if (not selected or _wanted(path, "", selected)) and (
                                entry.is_symlink() or unread(entry.path, path)):
                            return True
                        continue
                    child = _child(mode, name)
                    if child is not None and entry.is_symlink() and entry.is_dir():
                        if not selected or _wanted(path, child, selected):
                            return True
                    elif child is not None and entry.is_dir(follow_symlinks=False):
                        pending.append((entry.path, child, path))
    except ValueError:  # Another drive on Windows.
        return True
    except OSError:
        return bool(selected)
    return False


def _folder_agents(mode):
    folder = _folder_key(mode.partition("|")[0])
    return {agent.id for agent in AGENTS for pattern in agent.reads
            if (_split(pattern)[0] + "/").startswith(folder + "/")}


# Notes


class _Kind(str):
    """The kind of a note about one agent. The shared files name the agent, but copy no message."""

    agent = ""


def _about(kind, agent):
    kind = _Kind(kind)
    kind.agent = BY_ID[agent].title
    return kind


def _note(kind, path, target, message, check):
    return {"kind": kind, "path": path, "line": None, "target": target, "message": message, "check": check}


def _claude_notes(documents, root, told):
    """Name each AGENTS.md that Claude Code leaves out because of a CLAUDE.md in another folder.

    The scanner has this note for two guides in one folder. told holds the guides that it named.
    """
    return [_note(
        "claude-no-import", used, path,
        "Claude Code may not load the second guide. By its page it leaves an AGENTS.md out by default "
        "if a CLAUDE.md is in the same folder or in the project root. No @ mention leads to the second guide.",
        f"If its rules should count, import it in a CLAUDE.md. Verify with /memory. Page: {BY_ID['claude'].page}")
        for path, used in unused_guides("claude", documents, root).items()
        if path not in told and _folder(path) != _folder(used)]


def _folder(path):
    """The folder of a guide. A CLAUDE.md in .claude counts for the folder that holds .claude."""
    base, key = _key(path)
    return base, key == ".claude/agents.md"


def agent_notes(documents, selected=(), changes=None, root=None, told=()):
    """Say which guide an agent skips, only where its page states the rule.

    With every agent these are the notes of a scan without --agents, and those about headers.
    """
    notes, roots, chosen = [], set(), selected
    selected = () if selected == ALL else selected
    elsewhere = getattr(documents, "elsewhere", ())
    # Without --agents these guides are read. With it they are left out, and only this note names them.
    for path in elsewhere if selected else filter(is_new, documents):
        base = _place(path).base
        for agent in root_readers(path):
            if (base, agent) in roots or (selected and agent not in selected):
                continue
            roots.add((base, agent))
            notes.append(_note(
                _about("agent-root-only", agent), path, None,
                f"{BY_ID[agent].title} reads this kind of guide from the project root. This one is in a subfolder"
                + (" and was not read." if selected else "."),
                "It counts only when that subfolder is opened as the project. Scan the subfolder on its own."))
    for path in documents:
        if (not selected or "antigravity" in selected) and _discarded(path, documents):
            notes.append(_note(
                "agent-rule-discarded", path, None,
                "Google Antigravity drops a rule file without a known trigger in its front matter.",
                "Add a trigger of always_on, model_decision, glob or manual."))
    notes.extend(_header_notes(documents, chosen) if chosen else ())
    notes.extend(_claude_notes(documents, root, told) if "claude" in selected else ())
    for agent in dict.fromkeys(name for name, *_ in _ORDER):
        if selected and agent not in selected:
            continue
        groups = {}
        for path, used in unused_guides(agent, documents, root).items():
            groups.setdefault(used, []).append(path)
        for used, left_out in groups.items():
            # Without --agents, speak only about an agent whose own file is here.
            if not selected and not any(is_new(path) and readers(path) == [agent] for path in (used, *left_out)):
                continue
            title = BY_ID[agent].title
            notes.append(_note(
                "agent-first-match", used, left_out[0],
                f"{title} prefers the first of these two guides when one folder holds both.",
                f"Check that {title} does not need a rule that is only in the second guide."))
    notes.extend(_note(
        "agent-link-skipped", link, None, "This link can lead to a guide that was not read"
        + (" under this name" if chosen else "") + ". The scan follows no links.",
        "Read the target yourself, or scan the folder that holds it.") for link in getattr(documents, "links", ()))
    if changes is not None:
        notes = [n for n in notes if n["path"] in changes or n["target"] in changes]
    return notes


def _codex_or_claude(note, selected):
    """Keep a note of the scanner if it is about a selected agent and not about copies in agent folders."""
    codex = note["kind"] == "codex-no-auto-load"
    if selected and ("codex" if codex else "claude") not in selected:
        return False
    place = _place(note["path"] if codex else note["target"])
    return not place.folder or (place.folder == ".claude" and not codex)


# One run


def _printable(relative):
    return relative if relative.isprintable() else ascii(relative)


def _leads(check, doubt):
    """Ask what a link leads to. A link in a circle leads nowhere. doubt is the answer if nobody can tell."""
    try:
        return check()
    except OSError as error:
        return doubt and error.errno != errno.ELOOP


def _walk(root, selected):
    """List guides by place, name and kind of entry. Read no text.

    Without a selection this lists only the new guides, and the scanner's own
    discovery finds the rest. A new name counts if it is a regular file where the
    table has a file, or a readable folder where the table has a folder. Anything
    else with such a name gets the scanner's own treatment. With a selection
    this lists the files of those agents, also the ones the scanner knows.
    With every agent it lists the new guides, and like any selection it says
    what it could not open.
    """
    found = SimpleNamespace(files=[], links=[], elsewhere=[], skipped=[], passed=[], full="")
    chosen, entries, pending = set() if selected == ALL else set(selected), 0, [("", "", False)]
    while pending:
        relative, mode, new = pending.pop()
        folder = os.path.join(str(root), relative)
        try:
            clash_inputs._check_links(Path(folder))
            with os.scandir(folder) as listing:
                for entry in listing:
                    # The scanner has counted the folders that it knows.
                    entries += bool(new or chosen)
                    if entries > clash_inputs.MAX_ENTRIES:
                        found.full = f"scan exceeds {clash_inputs.MAX_ENTRIES} entries, choose a smaller directory"
                        return found
                    name = entry.name.lower()
                    path = relative + "/" + entry.name if relative else entry.name
                    plain = _plain(mode, name) if selected else name
                    if plain != name:
                        # The page of an agent may count this file or subfolder. The scan does not read it.
                        child = _child(mode, plain)
                        if _named(_folder_key(mode.partition("|")[0]), plain) and _leads(entry.is_file, True):
                            found.passed.append((path, "", relative + "/" + plain))
                        elif child is not None and _leads(entry.is_dir, True):
                            found.passed.append((path, child, relative + "/" + plain))
                        continue
                    known = _KNOWN_MATCH(mode, name)
                    if known or _named(_folder_key(mode.partition("|")[0]), name):
                        take = bool(chosen & set(readers(path))) if chosen else is_new(path)
                        away = bool(chosen & set(root_readers(path)))
                        if entry.is_file(follow_symlinks=False) or (known and take):
                            if take or away:
                                (found.files if take else found.elsewhere).append(path)
                            continue
                        if take and not known and entry.is_symlink() and _leads(entry.is_file, bool(selected)):
                            found.links.append((path, ""))
                            continue
                    # A folder named like the guide of an agent that is not selected is an ordinary folder.
                    child = None if known and not chosen else _child(mode, name)
                    if child is None or (child and chosen and not chosen & _folder_agents(child)):
                        continue
                    fresh = new or child != _KNOWN_CHILD(mode, name)
                    if entry.is_dir(follow_symlinks=False):
                        if selected or not fresh or os.access(entry.path, os.R_OK | os.X_OK):
                            pending.append((path, child, fresh))
                    elif entry.is_symlink() and child != mode:
                        if not fresh and chosen:
                            found.skipped.append({"path": _printable(path),
                                                  "reason": "linked configuration directory is skipped"})
                        elif fresh and _leads(entry.is_dir, bool(selected)) and (
                                selected or os.access(entry.path, os.R_OK | os.X_OK)):
                            found.links.append((path, child))
                    elif selected and child and entry.is_symlink() and _leads(entry.is_dir, True):
                        found.links.append((path, child))  # A subfolder of a rule folder.
        except (OSError, ValueError) as error:
            if chosen or (selected and new):
                found.skipped.append({"path": _printable(relative or "."), "reason": clash_inputs._reason(error)})
    return found


def _load(root, selected):
    """Read the guides. Only files that were really read count toward the limits."""
    root = clash_inputs._project_root(root)
    listed = selected and selected != ALL
    documents, skipped = ({}, []) if listed else _KNOWN_LOAD(root)
    if not documents and any(entry["path"] == "." for entry in skipped):
        return documents, skipped  # The scanner stopped at a limit of its own.
    found = _walk(root, selected)
    result = _Documents((path, _guide(path, text, selected) if selected else text) for path, text in documents.items())
    total = sum(len(text.encode("utf-8")) for text in documents.values())
    skipped, full = skipped + found.skipped, found.full
    for path in [] if full else sorted(found.files, key=Path):
        try:
            if not path.isprintable():
                raise ValueError("unsafe input filename")
            text, size = clash_inputs._read(Path(root) / path)
        except (OSError, ValueError) as error:
            skipped.append({"path": _printable(path), "reason": clash_inputs._reason(error)})
            continue
        total += size
        result[path] = _guide(path, text, selected)
        if len(result) > clash_inputs.MAX_FILES:
            full = f"more than {clash_inputs.MAX_FILES} instruction files, choose a smaller directory"
        elif total > clash_inputs.MAX_TOTAL_BYTES:
            full = "instruction files exceed 8 MiB in total, choose a smaller directory"
        if full:
            break
    if full and listed:
        return {}, [{"path": ".", "reason": full}]
    # The same holds for a CLAUDE.md that links to an AGENTS.md above it or beside it.
    skipped = [entry for entry in skipped if entry["reason"] != "symbolic links are skipped"
               or not _same_guide(root, entry["path"], result, selected)]
    if full:
        # The new files must not hide the guides that were readable before.
        skipped = [entry for entry in skipped if _KNOWN_POLICY_PATH(entry["path"]) or not is_new(entry["path"])]
        return documents, [{"path": ".", "reason": full + ". Guides of the added agents were left out"}] + skipped
    result = _Documents(sorted(result.items(), key=lambda item: Path(item[0])))
    # A link such as .agents -> .claude or WARP.md -> AGENTS.md is no gap when its guides were read.
    result.links = sorted(link for link, mode in found.links if _holds_unread(root, link, mode, result, selected))
    if selected:
        # Someone who names an agent must hear that a guide of this agent was not read.
        skipped += [{"path": _printable(link), "reason": "linked guide is skipped"} for link in result.links]
        skipped += [{"path": _printable(path), "reason": f"{'subfolder' if mode else 'file'} with this name is skipped"}
                    for path, mode, alias in found.passed if _holds_unread(root, path, mode, result, selected, alias)]
    result.elsewhere = sorted(found.elsewhere)
    return result, sorted(skipped, key=lambda entry: entry["path"])


def _same_guide(root, link, documents, selected):
    """Say whether a linked guide was read under its own name, for at least the same folder."""
    base, target = os.path.realpath(str(root)), os.path.realpath(os.path.join(str(root), link))
    if not os.path.isfile(target) or _holds_unread(root, link, "", documents, selected):
        return False
    home = os.path.dirname(target)
    return os.path.commonpath([home, os.path.realpath(os.path.dirname(os.path.join(str(root), link)))]) == home


def _deleted_files(root, base):
    """List the regular files that were deleted since the revision. Git keeps the kind of each entry."""
    raw = clash_inputs._git_reader(root)(
        *clash_inputs._DIFF, "--raw", "--diff-filter=D", "-z", base + "^{commit}", "--", ".",
        limit=3 * clash_inputs.MAX_GIT_PATH_BYTES).split(b"\0")
    return {os.fsdecode(path) for kind, path in zip(raw[::2], raw[1::2]) if kind.startswith(b":100")}


@contextmanager
def _changed(values):
    before = [(module, name, getattr(module, name)) for module, name, _ in values]
    try:
        for module, name, value in values:
            setattr(module, name, value)
        yield
    finally:
        for module, name, value in before:
            setattr(module, name, value)


@contextmanager
def reading(selected=()):
    """Read the guides of every agent in the table, or only those of the selected ones."""
    selected = tuple(selected)
    run = {"root": None, "base": None, "deleted": None, "unused": {}, "scanned": None, "texts": {}, "reads": {},
           "pairs": {}}

    def load_project(root):
        documents, skipped = _load(root, selected)
        run.update(texts=documents, reads={}, pairs={})
        return documents, skipped

    def is_policy_path(relative):
        if PurePosixPath(relative).is_absolute():
            return False
        if not (set(selected) & set(readers(relative)) if selected and selected != ALL else
                _KNOWN_POLICY_PATH(relative) or is_new(relative)):
            return False
        if run["root"] is not None and is_new(relative):
            # A deleted guide is a change. A link or a folder with a new name is no guide, also a deleted one.
            try:
                return stat.S_ISREG(os.lstat(os.path.join(str(run["root"]), relative)).st_mode)
            except (FileNotFoundError, NotADirectoryError):
                return was_file(relative)
            except OSError:
                return False  # Its folder cannot be read, so nobody knows. The scanner ignores the folder.
        return True

    def was_file(relative):
        if run["deleted"] is None:
            run["deleted"] = _deleted_files(run["root"], run["base"])
        return relative in run["deleted"]

    def changed_paths(root, base, *args, **options):
        run.update(root=root, base=base, deleted=None)
        return _KNOWN_PATHS(root, base, *args, **options)

    def changed_lines(root, base, *args, **options):
        run.update(root=root, base=base, deleted=None)
        return _KNOWN_LINES(root, base, *args, **options)

    def readings(path):
        if path not in run["reads"]:
            text = str(run["texts"][path])
            run["reads"][path] = {agent: _reading(agent, path, text) for agent in readers(path) if agent in selected}
        return run["reads"][path]

    def verdict(paths):
        if paths not in run["pairs"]:
            run["pairs"][paths] = together(paths, [readings(path) for path in paths], run["unused"])
        return run["pairs"][paths]

    def scope(paths):
        own, mixed = verdict(paths)
        answer = max([*own.values(), *(level for level, *_ in mixed)], default=APART)
        if answer == APART and selected == ALL:
            # Never hide a pair that a scan without --agents compares.
            globs = [_known_scope(path, run["texts"][path]) for path in paths]
            return REVIEW if _KNOWN_OVERLAP(*globs, *paths) else APART
        return answer

    def scopes_overlap(first, second, *paths):
        return scope(paths) != APART if selected else _KNOWN_OVERLAP(first, second, *paths)

    def note_unused(documents, root):
        run.update(scanned=root, texts=documents, reads={}, pairs={})
        run["unused"] = {agent: unused_guides(agent, documents, root) for agent in selected}

    def name_agents(candidates):
        for item in candidates if selected else ():
            paths = tuple(place["path"] for place in item["evidence"])
            item["agents"] = holders(verdict(paths), item["confidence"] == "strong")
        return candidates

    def scan_documents(documents, *args, **options):
        note_unused(documents, options.get("root"))
        report = _KNOWN_SCAN(documents, *args, **options)
        name_agents(report["candidates"])
        return report

    def observations(report, documents, root):
        note_unused(documents, root)
        return name_agents(known_observations(report, documents, root))

    def compare(paths, left, right, *args, **options):
        if selected:
            # The scanner ranks by selectors and by one flag. Hand it the decision in that flag.
            left = replace(left, globs=(), uncertain=scope(paths) != STRONG)
            right = replace(right, globs=(), uncertain=False)
        return _KNOWN_COMPARE(paths, left, right, *args, **options)

    def loading_notes(documents, **options):
        if selected and "claude" not in selected:
            options["resolved"] = None  # The traced imports describe Claude Code.
        notes = [n for n in _KNOWN_NOTES(documents, **options) if _codex_or_claude(n, selected)]
        if "claude" in selected:
            # The scanner follows guides only. Do not call an import uncertain that was followed to its end.
            notes = [dict(n, kind="claude-no-import",
                          message="No @ mention leads to AGENTS.md. Claude Code defaults to CLAUDE.md here.",
                          check="If these rules should be shared, import AGENTS.md in CLAUDE.md. Verify with /memory.")
                     if n["kind"] == "claude-import-unresolved" and n["target"] in run["unused"]["claude"] else n
                     for n in notes]
        told = [n["target"] for n in notes if n["kind"].startswith("claude-")]
        return notes + agent_notes(documents, selected, options.get("changes"), run["scanned"], told)

    changes = [(clash_markdown, "POLICY_DIRS", clash_markdown.POLICY_DIRS | _HIDDEN)]
    # The Action compares two snapshots with a function of its own.
    known_observations = getattr(sys.modules.get("scripts.action_evidence"), "observations", None)
    # Several modules, also the Action's script, hold these functions under their own names.
    for name, known, new in (
            ("load_project", _KNOWN_LOAD, load_project), ("is_policy_path", _KNOWN_POLICY_PATH, is_policy_path),
            ("changed_paths", _KNOWN_PATHS, changed_paths), ("changed_lines", _KNOWN_LINES, changed_lines),
            ("front_matter", _KNOWN_FRONT_MATTER, _front_matter), ("parse_document", _KNOWN_PARSE, _parse_document),
            ("related_directories", _KNOWN_RELATED, _related_directories), ("compare", _KNOWN_COMPARE, compare),
            ("scopes_overlap", _KNOWN_OVERLAP, scopes_overlap),
            ("scan_documents", _KNOWN_SCAN, scan_documents), ("observations", known_observations, observations),
            ("loading_notes", _KNOWN_NOTES, loading_notes)):
        changes.extend((module, name, new) for module in list(sys.modules.values())
                       if known is not None and module is not None
                       and getattr(module, "__dict__", {}).get(name) is known)
    if selected and selected != ALL:
        kept = [tuple(path for path in paths if set(readers(path)) & set(selected)) for paths in review.TOOL_PATHS]
        changes.append((review, "TOOL_PATHS", tuple(paths for paths in kept if paths)))
    with _changed(changes):
        try:
            yield
        finally:
            _reading.cache_clear()


# Output


def guide_agents(documents, selected=()):
    """Name the agents that read each guide. A selection leaves the other agents out."""
    return {path: [agent for agent in readers(path) if not selected or agent in selected] for path in documents}


NO_GUIDE = "The named agents read no guide in this scan. See --list-agents for the files that each agent reads."


def describe(guides):
    """One entry per guide for the text and HTML reports. Long lists point to --list-agents."""
    parts = []
    for path, agents in guides.items():
        names = ", ".join(BY_ID[agent].title for agent in agents)
        if len(agents) > 3:
            names = f"{len(agents)} agents, see --list-agents"
        elif not agents:
            names = ", ".join(BY_ID[agent].title for agent in root_readers(path))
            names = f"in the project root only: {names}" if names else "no page in the table names this place"
        parts.append(f"{path} ({names})")
    return parts


def listing():
    return [{"agent": agent.id, "title": agent.title, "reads": list(agent.reads), "page": agent.page,
             "pages_read": VERIFIED, "remark": agent.remark} for agent in AGENTS]


def print_listing():
    print(f"Coding agents and the project guides that this tool reads for them. Pages read on {VERIFIED}.")
    print("A name or folder that starts with / is read in the project root only.")
    for agent in AGENTS:
        print(f"\n{agent.id}  {agent.title}")
        print("  reads  " + (", ".join(agent.reads) or "no guide by default"))
        print("  page   " + agent.page)
        if agent.remark:
            print("  note   " + agent.remark)


def precommit_lines():
    """The lines that .pre-commit-hooks.yaml needs for the new files, in table order."""
    names, folders = set(), set()
    for folder, name in _FILES:
        # The present pattern already finds AGENTS.md, CLAUDE.md and GEMINI.md in any folder.
        if name not in clash_inputs._GUIDES[""] and not _KNOWN_MATCH(folder, name):
            text = re.escape(name).replace(r"\*", r"[\w-]+").replace(r"\-", "-")
            (folders if folder else names).add((re.escape(folder) + "/" if folder else "") + text)
    for folder, entry in _FOLDERS.items():
        if folder in clash_inputs._RULES:
            continue
        ends = "|".join(sorted(re.escape(suffix[1:]) for suffix in entry["suffixes"]))
        place = re.escape(folder).replace(r"\-", "-").replace(r"\*", "[^/]+")
        deeper = "(?:[^/]+/)*" if entry["nested"] and folder not in _DEPTH else ""
        if folder in _DEPTH:
            deeper = "(?:[^/]+/){0,%d}" % _DEPTH[folder]
        folders.add(f"{place}/{deeper}[^/]+\\.(?:{ends})")
    return [*sorted(names), *sorted(folders)]
