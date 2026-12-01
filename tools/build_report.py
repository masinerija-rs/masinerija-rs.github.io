#!/usr/bin/env python3
"""Convert the "AI in Serbia 2012-2026" Word report into Hugo pages.

Usage:
    python3 tools/build_report.py "/path/to/AI in Serbia MACHINERY Research 2012-2026_Report.docx"

Requires pandoc (brew install pandoc). Run from the repository root.

What it does
------------
* Converts the .docx to HTML with pandoc. The text is not edited in any way.
* Splits it at each Heading 2 (chapter) into
  content/research/ai-in-serbia-2026/NN-<slug>.html
* Writes the landing page content/research/ai-in-serbia-2026/_index.md
  (title and byline exactly as in the document).
* Copies the images to static/research/ai-in-serbia-2026/media/.
* Presentation-only wrapping: each table goes inside <div class="table-wrap">
  (horizontal scrolling on phones); each image and the caption paragraph that
  follows it become <figure> + <figcaption>. No words are added or removed.
* Copies the CSV files from the "Data Files" folder next to the .docx to
  static/research/ai-in-serbia-2026/data/ and makes their names in the
  section 17.6 table download links (link text = the file name, unchanged).

Re-run it whenever the Word document changes, then rebuild the site.
"""
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SLUG = "ai-in-serbia-2026"
ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "research" / SLUG
MEDIA = ROOT / "static" / "research" / SLUG / "media"
DATA = ROOT / "static" / "research" / SLUG / "data"


def text_of(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def main(docx: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        out = tmp / "report.html"
        subprocess.run(
            ["pandoc", str(docx), "-t", "html5", "--wrap=none",
             "--extract-media", str(tmp / "x"), "-o", str(out)],
            check=True,
        )
        body = out.read_text(encoding="utf-8")

        # Images -> static/, referenced relative to a chapter page URL.
        if MEDIA.exists():
            shutil.rmtree(MEDIA)
        MEDIA.mkdir(parents=True)
        for img in (tmp / "x").rglob("*"):
            if img.is_file():
                shutil.copy2(img, MEDIA / img.name)

    body = re.sub(r'src="[^"]*/([^/"]+)"', r'src="../media/\1"', body)

    # Title and byline (everything before the first chapter heading).
    head, _, rest = body.partition("<h2")
    rest = "<h2" + rest
    m = re.search(r"<h1[^>]*>(.*?)</h1>", head, re.S)
    title = text_of(m.group(1))
    byline_html = re.findall(r"<p>(.*?)</p>", head, re.S)
    byline = " ".join(text_of(p) for p in byline_html)
    leftover = text_of(re.sub(r"<h1.*?</h1>|<p>.*?</p>", "", head, flags=re.S))
    if leftover:
        sys.exit(f"Unexpected content before chapter 1: {leftover[:200]!r}")

    # Presentation wrappers (no text changes).
    def figure(mm):
        img, cap = mm.group(1), mm.group(2)
        return f'<figure>{img}<figcaption>{cap}</figcaption></figure>'
    rest = re.sub(r"<p>(<img [^>]*/>)</p>\s*<p>(.*?)</p>", figure, rest, flags=re.S)
    rest = re.sub(r"<table\b", '<div class="table-wrap"><table', rest)
    rest = re.sub(r"</table>", "</table></div>", rest)

    # Data files: copy the CSVs from "Data Files" next to the .docx and turn
    # each file name in the section 17.6 table into a download link.
    # The visible text (the file name) stays exactly as in the document.
    data_src = docx.parent / "Data Files"
    if DATA.exists():
        shutil.rmtree(DATA)
    DATA.mkdir(parents=True)
    linked = 0
    for csv in sorted(data_src.glob("*.csv")):
        shutil.copy2(csv, DATA / csv.name)
        cell = f"<td>{csv.name}</td>"
        if cell in rest:
            rest = rest.replace(
                cell, f'<td><a class="data-file" href="../data/{csv.name}" download>{csv.name}</a></td>', 1)
            linked += 1
    print(f"{linked} data files linked from {data_src}")

    # Split into chapters.
    parts = re.split(r'(?=<h2 id=")', rest)
    chapters = [p for p in parts if p.strip()]

    if CONTENT.exists():
        shutil.rmtree(CONTENT)
    CONTENT.mkdir(parents=True)

    landing = {
        "title": title,
        "byline": byline,
        "date": "2026-11-09",
        "type": "report",
        "cascade": {"type": "report"},
        "chapters": len(chapters),
        "sections": 0,
        "tables": rest.count("<table"),
        "figures": rest.count("<figure>"),
    }

    for n, chap in enumerate(chapters, start=1):
        h2 = re.match(r'<h2 id="([^"]+)">(.*?)</h2>', chap, re.S)
        chap_id, heading = h2.group(1), text_of(h2.group(2))
        num, sep, name = heading.partition(" · ")
        if not sep or not num.isdigit() or int(num) != n:
            sys.exit(f"Chapter {n} heading not in 'N · Title' form: {heading!r}")
        chap_body = chap[h2.end():].strip()
        sections = [
            {"id": sid, "title": text_of(stitle)}
            for sid, stitle in re.findall(r'<h3 id="([^"]+)">(.*?)</h3>', chap_body, re.S)
        ]
        landing["sections"] += len(sections)
        fm = {
            "title": name,
            "heading": heading,
            "chapter": n,
            "weight": n,
            "anchor": chap_id,
            "sections": sections,
        }
        path = CONTENT / f"{n:02d}-{chap_id}.html"
        path.write_text(json.dumps(fm, ensure_ascii=False, indent=2) + "\n\n" + chap_body + "\n",
                        encoding="utf-8")

    (CONTENT / "_index.md").write_text(
        json.dumps(landing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{title}\n{byline}\n{len(chapters)} chapters, {landing['sections']} sections, "
          f"{landing['tables']} tables, {landing['figures']} figures -> {CONTENT.relative_to(ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
