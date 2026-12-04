"""Write a self-contained local review of the instruction files selected by the scanner."""

from html import escape
from pathlib import Path


STYLE = """
* { box-sizing: border-box; }
html { color-scheme: light; }
body { margin: auto; max-width: 100rem; padding: 2rem 3vw 4rem; background: #faf9f6;
       color: #242b2d; font: 1rem/1.55 system-ui, sans-serif; }
h1, h2 { font-family: Georgia, serif; line-height: 1.2; }
h1 { font-size: 2.2rem; margin-bottom: .4rem; }
h2 { margin: 0 0 1rem; font-size: 1.45rem; overflow-wrap: anywhere; }
h3 { font-size: 1rem; margin: 0; padding: .65rem .85rem; background: #edf3ef; }
a { color: #185949; text-underline-offset: .15em; }
nav ul { columns: 2; padding-left: 1.5rem; }
nav li { break-inside: avoid; }
section { border-top: 1px solid #bdc8c2; padding: 1.5rem 0; }
.columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .8rem; }
article { background: white; border: 1px solid #cdd6d1; min-width: 0; }
pre { margin: 0; padding: .85rem; tab-size: 4; white-space: pre-wrap; overflow-wrap: anywhere;
      font: .86rem/1.6 ui-monospace, monospace; }
mark { background: #ffedb5; color: #362b13; }
:target { outline: 2px solid #477b67; outline-offset: 2px; }
@media (max-width: 52rem) { .columns { grid-template-columns: 1fr; } nav ul { columns: 1; } }
"""


def source_panel(stream, path, text, pane, highlighted):
    stream.write(f"<article><h3>{escape(path)}</h3><pre>")
    lines = text.splitlines()
    width = len(str(len(lines)))
    for number, line in enumerate(lines, 1):
        display = f"{number:>{width}}  {escape(line)}"
        if number in highlighted:
            display = f'<mark id="{pane}-{number}">{display}</mark>'
        stream.write(display + "\n")
    stream.write("</pre></article>")


def write_packet(output_path, documents, pairs, findings, *, skipped=()):
    """Create a new report. All source text is displayed literally and stays local."""
    output_path = Path(output_path)
    if output_path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Choose a new .html or .htm file for the review report.")
    by_pair = {}
    for finding in findings:
        paths = frozenset(item["path"] for item in finding["evidence"])
        by_pair.setdefault(paths, []).append(finding)
    with output_path.open("x", encoding="utf-8") as stream:
        stream.write('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                     '<meta name="viewport" content="width=device-width, initial-scale=1">'
                     '<meta http-equiv="Content-Security-Policy" '
                     'content="default-src \'none\'; style-src \'unsafe-inline\'">'
                     f"<title>Context Clash · File review</title><style>{STYLE}</style></head>"
                     "<body><main><h1>Cross-tool instruction review</h1>")
        stream.write(f"<p>{len(documents)} files · {len(pairs)} file pairs · "
                     f"{len(findings)} rule matches</p>")
        if skipped:
            stream.write("<p><strong>Files skipped</strong></p><ul>")
            for item in skipped:
                stream.write(f"<li>{escape(item['path'])} — {escape(item['reason'])}</li>")
            stream.write("</ul>")
        if not pairs:
            stream.write("<p>A comparison needs readable instruction files for two supported tools.</p>")
        else:
            stream.write("<p>For each pair, check whether both instructions apply to the same "
                         "task and whether a maintainer could follow both. Review the full files "
                         "even when neither rule matches.</p><nav aria-label=\"File pairs\"><ul>")
            for i, (a, b) in enumerate(pairs, 1):
                stream.write(f'<li><a href="#pair-{i}">{escape(a)} and {escape(b)}</a></li>')
            stream.write("</ul></nav>")
        for i, (a, b) in enumerate(pairs, 1):
            pair = (a, b)
            marks = {a: set(), b: set()}
            stream.write(f'<section id="pair-{i}"><h2>{escape(a)} and {escape(b)}</h2>')
            matches = by_pair.get(frozenset(pair), [])
            if matches:
                stream.write("<ul>")
                for match in matches:
                    stream.write(f"<li>{escape(match['reason'])} ")
                    links = []
                    for item in match["evidence"]:
                        path, number = item["path"], item["line"]
                        marks[path].add(number)
                        anchor = f"p{i}-{pair.index(path)}-{number}"
                        links.append(f'<a href="#{anchor}">{escape(path)}:{number}</a>')
                    stream.write(" · ".join(links) + "</li>")
                stream.write("</ul>")
            else:
                stream.write("<p>No rule matches in this pair.</p>")
            stream.write('<div class="columns">')
            for pane, path in enumerate(pair):
                source_panel(stream, path, documents[path], f"p{i}-{pane}", marks[path])
            stream.write("</div></section>")
        stream.write("</main></body></html>\n")
