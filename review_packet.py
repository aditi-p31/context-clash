"""Render a self-contained, offline review. All document content is untrusted text."""

import os
from collections import defaultdict
from html import escape
from pathlib import Path

STYLE = """
* {box-sizing:border-box}
body {margin:0;background:#fafaf7;color:#172e32;font:1rem/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main {max-width:78rem;padding:0 3vw 4rem;margin:auto}
header,.row {display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem}
header {padding:1rem 0;border-bottom:1px solid #d4ddd8}
header b {font:bold 1.5rem Georgia,serif;letter-spacing:-.05rem}
h1,h2,h3,p,dl,ul,pre {margin:0}
h1 {font:normal clamp(2rem,4vw,3.25rem)/1.12 Georgia,serif;letter-spacing:-.04em;margin:1.9rem 0 .7rem}
h2 {font:normal 1.62rem/1.25 Georgia,serif}
h3 {font-size:1.04rem;line-height:1.45}
p {max-width:80ch;margin-top:.5rem}
a {color:#006558;text-underline-offset:.17em;text-decoration-thickness:1px}
a:hover {text-decoration-thickness:2px}
:focus-visible,:target {outline:3px solid #b95315;outline-offset:3px}
[id] {scroll-margin-top:1.25rem}
.tag,.muted,dt,footer {font-size:.87rem;color:#495f63}
.tag {color:#006154;font-weight:700;letter-spacing:.045em;text-transform:uppercase;font-size:.75rem}
.strong {color:#934018}
.stats,.columns {display:grid;gap:.8rem;grid-template-columns:repeat(2,minmax(0,1fr))}
.stats {grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:#d4ddd8;margin:1.4rem 0}
.stats,.box,.finding,article {border:1px solid #d4ddd8;border-radius:.7rem;overflow:hidden}
.stats div {background:white;padding:.85rem 1rem;display:flex;flex-direction:column-reverse}
.stats div:first-child {background:#e1f3ed}
dd {margin:0;font-weight:600}
.stats dd {font:normal 2rem Georgia,serif;color:#006154}
.context {display:flex;gap:.5rem 2rem;flex-wrap:wrap;margin:.75rem 0}
summary {cursor:pointer;font-weight:600;color:#00584e}
.box {background:#fff;padding:.9rem 1rem;margin:.65rem 0}
.warning {background:#fff6e8;border-color:#e4c9a6}
.warning summary {color:#873a13}
ul {padding-left:1.25rem;margin-top:.5rem}
li {padding:.13rem 0}
nav {margin:1.4rem 0}
nav ul {padding:0;list-style:none}
nav a {display:block;padding:.5rem 0}
nav li+li {border-top:1px solid #e0e6e3}
section {margin-top:2rem;padding-top:1.3rem;border-top:1px solid #bacbc4}
.finding {background:#fff;padding:1.15rem;margin:.9rem 0}
.finding h3 {margin:.35rem 0 .8rem}
.evidence {border-left:3px solid #208173;padding:.4rem .8rem;background:#f4f8f6}
.evidence a {font-weight:600;font-size:.88rem}
pre {white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4;font:.88rem/1.6 ui-monospace,monospace}
.evidence pre {margin:.45rem 0}
.coverage {border-left:4px solid #307387}
.coverage .tag {color:#27576a;letter-spacing:.035em}
.coverage h3 {margin:.3rem 0}
.coverage .row {justify-content:flex-start;gap:.4rem}
.coverage a {font-size:.92rem}
article {background:white}
article h3 {background:#edf3ef;padding:.7rem 1rem;font-size:.93rem}
article pre {padding:.95rem}
mark {color:#362b13;background:#ffedb5}
.sources {margin:.8rem 0}
footer {padding-top:1.25rem;margin-top:2rem;border-top:1px solid #d4ddd8}
@media(max-width:48rem) {
  main {padding:0 1rem 2rem}
  .stats {grid-template-columns:repeat(2,minmax(0,1fr))}
  .columns {grid-template-columns:1fr}
  .finding,.box {padding:.8rem}
  .stats div {padding:.7rem}
  article pre {padding:.65rem}
}
@media print {body {background:white} main {max-width:none;padding:0} .finding {break-inside:avoid}}
"""


def source_panel(stream, path, text, pane, highlighted):
    stream.write(f'<article id="{pane}"><h3>{escape(path)}</h3><pre>')
    lines = text.splitlines()
    width = len(str(len(lines)))
    for number, line in enumerate(lines, 1):
        display = f"{number:>{width}}  {escape(line)}"
        if number in highlighted:
            display = f'<mark id="{pane}-{number}">{display}</mark>'
        stream.write(display + "\n")
    stream.write("</pre></article>")


def overview(stream, documents, pairs, flagged, matches, skipped, context, coverage):
    lookup = context and "Focus" in context
    editing = context and "Edit review" in context
    if editing:
        title = "Review edited instructions"
        guidance = ("Check possible conflicts first. Expand the related passages to see other rules that may need "
                    "updating. Related passages can agree with the edit. A quiet scan can miss conflicts.")
        if context["Edit review"] == "no searchable changes":
            title = "No searchable additions or replacements"
            guidance = "Only added or replaced instructions are checked. Review any removed lines in the Git diff."
    elif lookup:
        title = "Related instructions" if matches else "No close passages found"
        guidance = ("Use these passages to check what else might need updating. "
                    "Rank reflects similarity. A match can also mean the two guides agree.")
    elif not pairs:
        title = "No files compared"
        guidance = ("Provide two readable instruction files to start a comparison."
                    if len(documents) < 2 else
                    "No pair met the selection criteria. Check the file list and any filters.")
    elif not flagged and coverage:
        title = "Review guide coverage"
        guidance = ("No conflict candidates surfaced. Check which guides each tool loads and "
                    "where project instructions will survive an update. A scan can miss conflicts.")
    elif not flagged:
        title = "No rule matches"
        guidance = "The scanner can miss conflicts. Check the instructions for the same task in both files."
    else:
        title = "Review the flagged instructions"
        guidance = ("Check whether the instructions apply to the same task and whether both can be followed. "
                    "A match is a lead for review. The scanner can miss conflicts in other passages.")
    stream.write(f'<h1>{title}</h1><p>{guidance}</p><dl class="stats">')
    summary = (("Matched pairs" if lookup else "Flagged pairs", flagged), ("Pairs compared", len(pairs)),
               ("Related lines" if lookup else "Rule matches", matches), ("Files read", len(documents)))
    if editing:
        summary = (("Possible conflicts", context["Possible conflicts"]), ("Other related passages", context["Other related passages"]),
                   ("Pairs compared", len(pairs)), ("Files read", len(documents)))
    for label, value in summary:
        stream.write(f"<div><dt>{label}</dt><dd>{value}</dd></div>")
    stream.write("</dl>")
    if context:
        stream.write('<dl class="context">')
        for key, value in context.items():
            if editing and key in {"Possible conflicts", "Other related passages"}:
                continue
            stream.write(f"<div><dt>{escape(str(key))}</dt><dd>{escape(str(value))}</dd></div>")
        stream.write("</dl>")
    if skipped:
        stream.write(f'<details class="box warning" open><summary>Files skipped ({len(skipped)})</summary><ul>')
        for item in skipped:
            stream.write(f"<li><b>{escape(item['path'])}</b> · {escape(item['reason'])}</li>")
        stream.write("</ul></details>")
    if documents:
        stream.write(f'<details class="box"><summary>Files read ({len(documents)})</summary><ul>')
        for path in documents:
            stream.write(f"<li>{escape(path)}</li>")
        stream.write("</ul></details>")
    stream.write('<p class="muted">Check this local report for private information before sharing.</p>')


def coverage_section(stream, notes, anchors):
    """Link loading advice and managed ranges to the original local sources."""
    stream.write('<section id="coverage"><h2>Guide coverage</h2>'
                 '<p>These advisory notes describe the files on disk. Tool settings can change what loads. '
                 'Notes never affect the conflict count.</p>')
    for i, note in enumerate(notes):
        if i == 6:
            stream.write(f'<details class="box"><summary>More coverage notes ({len(notes) - i})</summary>')
        path, start = note["path"], note["line"]
        label = "Next.js markers" if note["kind"] == "nextjs-marker" else (
            "Managed block" if start else "Guide loading")
        stream.write(f'<div class="box coverage"><span class="tag">{label}</span>'
                     f'<h3>{escape(note["message"])}</h3><div class="row">')
        anchor = anchors[path]
        location = escape(path)
        if start is not None:
            anchor += f"-{start}"
            location += f":{start}"
            if note.get("end_line", start) > start:
                location += f'–{note["end_line"]}'
        stream.write(f'<a href="#{anchor}">{location}</a>')
        if note.get("target"):
            other = note["target"]
            stream.write(f' → <a href="#{anchors[other]}">{escape(other)}</a>')
        stream.write(f'</div><p>{escape(note["check"])}</p></div>')
    if len(notes) > 6:
        stream.write('</details>')
    stream.write('</section>')


def finding_card(stream, match, panes, excerpts):
    strong = match.get("confidence") == "strong"
    label = "Strong match" if strong else "Review scope"
    if match.get("confidence") == "related":
        label = "Related prose"
    if match.get("confidence") == "semantic":
        label = "Semantic suggestion"
    if match.get("confidence") == "lookup":
        label = "Line lookup"
    tag = "tag strong" if strong else "tag"
    stream.write(f'<div class="finding"><span class="{tag}">{label}</span>'
                 f' <span class="muted">· {escape(match["rule"])}</span>'
                 f'<h3>{escape(match["reason"])}</h3><div class="columns">')
    for item in match["evidence"]:
        path, number = item["path"], item["line"]
        anchor = f"{panes[path]}-{number}"
        stream.write(f'<div class="evidence"><a href="#{anchor}">{escape(path)}:{number}</a>')
        if item.get("section"):
            stream.write(f'<div class="muted">{escape(item["section"])}</div>')
        stream.write(f'<pre>{escape(excerpts[path][number])}</pre></div>')
    stream.write("</div>")
    if match.get("check"):
        stream.write(f'<p><b>Next check</b> · {escape(match["check"])}</p>')
    stream.write("</div>")


def write_packet(output_path, documents, pairs, findings, *, skipped=(), context=None, coverage=()):
    """Create a new HTML file. Fragment links use generated IDs and verified line numbers."""
    output_path = Path(output_path)
    if output_path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Choose a new .html or .htm file for the review report.")

    pairs = [tuple(pair) for pair in pairs]
    by_pair = {frozenset(pair): [] for pair in pairs}
    marked = defaultdict(set)
    for match in findings:
        paths = frozenset(item["path"] for item in match["evidence"])
        if paths not in by_pair:
            raise ValueError("Evidence must refer to a compared file pair.")
        by_pair[paths].append(match)
        for item in match["evidence"]:
            number = item["line"]
            if type(number) is not int or number < 1:
                raise ValueError("Evidence needs a positive line number.")
            marked[item["path"]].add(number)
    note_files = set()
    note_lines = defaultdict(set)
    for note in coverage:
        path, start = note["path"], note["line"]
        if path not in documents or (note.get("target") and note["target"] not in documents):
            raise ValueError("Coverage notes must refer to a scanned file.")
        note_files.add(path)
        if note.get("target"):
            note_files.add(note["target"])
        if start is not None:
            end = note.get("end_line", start)
            if type(start) is not int or type(end) is not int or not 1 <= start <= end:
                raise ValueError("Invalid coverage line range.")
            note_lines[path].update((start, end))
            marked[path].update((start, end))
    # Quote the actual source line, including any Markdown or inline comment.
    excerpts = {}
    for path, numbers in marked.items():
        lines = documents[path].splitlines()
        if max(numbers) > len(lines):
            raise ValueError("Evidence points outside the source file.")
        excerpts[path] = {number: lines[number - 1] for number in numbers}

    editing = context and "Edit review" in context
    for matches in by_pair.values():
        matches.sort(key=lambda m: (m.get("confidence") != "strong", m.get("rank", 0)))

    def priority(pair):
        matches = by_pair[frozenset(pair)]
        if not matches:
            return (4, 0)
        if "rank" in matches[0]:
            return (3 if editing else 0, matches[0]["rank"])
        tier = matches[0].get("confidence")
        return ({"strong": 0, "semantic": 2, "related": 3}.get(tier, 1), -len(matches))

    pairs.sort(key=priority)
    flagged = sum(bool(matches) for matches in by_pair.values())
    # On large projects, avoid copying every full instruction file into every pair.
    shared = len(pairs) > 12 or sum(len(documents[p]) for pair in pairs for p in pair) > 512_000
    # A filtered review may read extra files that never entered a comparison.
    compared = {path for pair in pairs for path in pair}
    sources = {path: f"file-{n}" for n, path in enumerate(documents, 1) if path in compared or path in note_files}
    anchors = dict(sources) if shared else {}
    if not shared:
        for i, pair in enumerate(pairs, 1):
            for n, path in enumerate(pair):
                anchors.setdefault(path, f"p{i}-{n}")
        for path in note_files - compared:
            anchors[path] = sources[path]
    # The report embeds private guide text. Never create a world-readable
    # file, even briefly, or follow an existing output link.
    def private_output(name, flags):
        return os.open(name, flags, 0o600)

    with open(output_path, "x", encoding="utf-8", errors="backslashreplace", opener=private_output) as stream:
        stream.write('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     '<meta name="viewport" content="width=device-width, initial-scale=1">'
                     '<meta http-equiv="Content-Security-Policy" '
                     'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
                     f"<title>Context Clash · Instruction review</title><style>{STYLE}</style></head>"
                     '<body><main id="top"><header><b>Context Clash</b>'
                     '<span class="tag">Local instruction review</span></header>')
        overview(stream, documents, pairs, flagged, len(findings), skipped, context, coverage)
        if coverage:
            coverage_section(stream, coverage, anchors)
        if flagged:
            heading = "Related file pairs" if context and "Focus" in context else "Flagged file pairs"
            if editing:
                heading = "Edit review queue"
            stream.write(f'<nav aria-label="{heading}"><h2>Review queue</h2><ul>')
            for i, (a, b) in enumerate(pairs[:flagged], 1):
                count = len(by_pair[frozenset((a, b))])
                label = "match" if count == 1 else "matches"
                totals = f"{count} {label}"
                if editing:
                    alerts = sum(m["confidence"] != "lookup" for m in by_pair[frozenset((a, b))])
                    totals = f"Alerts {alerts} · Related {count - alerts}"
                stream.write(f'<li class="row"><a href="#pair-{i}">{escape(a)} and {escape(b)}</a>'
                             f'<span class="muted">{totals}</span></li>')
            stream.write("</ul></nav>")
        for i, pair in enumerate(pairs, 1):
            a, b = pair
            matches = by_pair[frozenset(pair)]
            title = f"{escape(a)} and {escape(b)}"
            panes = sources if shared else {p: f"p{i}-{n}" for n, p in enumerate(pair)}
            if matches:
                stream.write(f'<section id="pair-{i}"><div class="row"><h2>{title}</h2>'
                             '<a class="muted" href="#top">Back to summary ↑</a></div>')
            else:
                if i == flagged + 1:
                    stream.write(f'<section><h2>Pairs without matches ({len(pairs) - flagged})</h2>')
                if editing:
                    note = "No matches for the edited lines in this pair."
                elif context and "Focus" in context:
                    note = "No top-ranked lines in this pair."
                else:
                    note = "No rule matches in this pair."
                stream.write(f'<details class="box"><summary>{title}</summary><p>{note}</p>')
            folded = False
            for match in matches:
                if not folded and match.get("confidence") == "lookup" and match["rank"] > 1:
                    stream.write('<details class="box"><summary>Other related passages · check for agreement</summary>')
                    folded = True
                finding_card(stream, match, panes, excerpts)
            if folded:
                stream.write("</details>")
            stream.write('<div class="columns sources">')
            for path in pair:
                if shared:
                    stream.write(f'<a href="#{sources[path]}">Read {escape(path)}</a>')
                else:
                    numbers = {e["line"] for m in matches for e in m["evidence"] if e["path"] == path}
                    source_panel(stream, path, documents[path], panes[path], numbers | note_lines[path])
            stream.write("</div></section>" if matches else "</div></details>")
        if flagged < len(pairs):
            stream.write("</section>")
        if shared or note_files - compared:
            stream.write('<section><h2>Source files</h2>')
            for path, pane in sources.items():
                if not shared and path in compared:
                    continue
                stream.write('<div class="row sources"><a href="#top">Back to summary ↑</a></div>')
                source_panel(stream, path, documents[path], pane, marked[path])
            stream.write("</section>")
        stream.write('<footer><a href="#top">Back to summary ↑</a></footer></main></body></html>\n')
