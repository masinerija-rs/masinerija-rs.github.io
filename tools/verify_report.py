#!/usr/bin/env python3
"""Check that the built report pages contain exactly the text of the Word file.

Usage:
    hugo -d /tmp/site
    python3 tools/verify_report.py "/path/to/report.docx" /tmp/site

The reference text is read straight from the .docx XML (every <w:t> run,
in document order), independently of pandoc. The site text is taken from
the built pages: the landing page title and byline, then each chapter's
heading and body, in chapter order. Navigation, contents lists and other
page furniture are ignored. Both are compared word by word.
"""
import difflib
import re
import sys
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx_words(path):
    xml = zipfile.ZipFile(path).read("word/document.xml")
    root = ET.fromstring(xml)
    out = []
    for p in root.iter(W + "p"):
        chunks = []
        for el in p.iter():
            if el.tag == W + "t" and el.text:
                chunks.append(el.text)
            elif el.tag in (W + "tab", W + "br"):
                chunks.append(" ")
        out.append("".join(chunks))
    return " ".join(out).split()


class Grab(HTMLParser):
    """Collect text inside elements whose class matches `want`."""

    def __init__(self, want):
        super().__init__(convert_charrefs=True)
        self.want, self.depth, self.parts = want, 0, []

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        if self.depth:
            self.depth += 1
            if tag in ("p", "li", "td", "th", "h3", "figcaption", "br", "tr"):
                self.parts.append(" ")
        elif any(c in cls.split() for c in self.want):
            self.depth = 1

    BLOCK = {"p", "li", "td", "th", "tr", "h1", "h3", "figcaption", "figure",
             "div", "ul", "ol", "table", "thead", "tbody"}

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
            if tag in self.BLOCK:
                self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        if self.depth and tag in ("br", "img"):
            self.parts.append(" ")

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)


def page_text(path, classes):
    g = Grab(classes)
    g.feed(Path(path).read_text(encoding="utf-8"))
    return "".join(g.parts)


def site_words(site):
    base = Path(site) / "research" / "ai-in-serbia-2026"
    text = page_text(base / "index.html", ["rp-title", "rp-byline"])
    for ch in sorted(p for p in base.iterdir() if p.is_dir() and re.match(r"\d\d-", p.name)):
        text += " " + page_text(ch / "index.html", ["rp-ch-title", "rp-body"])
    return text.split()


def main(docx, site):
    a, b = docx_words(docx), site_words(site)
    print(f"Word document: {len(a):,} words   Website: {len(b):,} words")
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    diffs = [op for op in sm.get_opcodes() if op[0] != "equal"]
    for tag, i1, i2, j1, j2 in diffs[:40]:
        ctx = " ".join(a[max(0, i1 - 6):i1])
        print(f"\n{tag.upper()} after …{ctx}")
        print(f"  Word: {' '.join(a[i1:i2])!r}")
        print(f"  Site: {' '.join(b[j1:j2])!r}")
    if diffs:
        print(f"\n{len(diffs)} difference(s).")
        sys.exit(1)
    print("Identical: every word of the Word document is on the website, in order, and nothing else.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
