#!/usr/bin/env python3
"""Write the synthetic upload files that the repository does not ship.

Usage: make_inputs.py <directory>   (called by ``verify.mjs start``, needs pypdf)

PDF files are never committed here, so they are built from the synthetic
fixtures for every run and deleted together with the scratch directory.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[4]
FIXTURES = ROOT / "tests" / "fixtures"


def write_pdf(target: Path, *attachments: tuple[str, bytes], password: str | None = None) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    for name, payload in attachments:
        writer.add_attachment(name, payload)
    if password is not None:
        writer.encrypt(password)
    with target.open("wb") as handle:
        writer.write(handle)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    invoice = (FIXTURES / "xrechnung-3.0-cii-valid.xml").read_bytes()

    write_pdf(target / "hybrid-cii.pdf", ("factur-x.xml", invoice))
    write_pdf(target / "view-only.pdf")
    write_pdf(target / "encrypted.pdf", ("factur-x.xml", invoice), password="synthetic")
    # Every note adds one technical row; the table shows 200 rows per page.
    demo = (ROOT / "app" / "examples" / "cii-rechnung-demo.xml").read_bytes()
    marker = b"  </rsm:ExchangedDocument>"
    notes = b"".join(
        b"    <ram:IncludedNote><ram:Content>Synthetischer Hinweis %d</ram:Content></ram:IncludedNote>\n" % number
        for number in range(1, 301)
    )
    if demo.count(marker) != 1 or invoice.count(b"xrechnung_3.0") != 1:
        raise SystemExit("make_inputs.py: a source invoice changed, adapt the replacements")
    (target / "many-rows.xml").write_bytes(demo.replace(marker, notes + marker))
    (target / "unsupported-profile.xml").write_bytes(invoice.replace(b"xrechnung_3.0", b"xrechnung_2.3"))

    (target / "dtd.xml").write_bytes(b'<?xml version="1.0"?>\n<!DOCTYPE x [<!ENTITY e "synthetic">]>\n<x>&e;</x>\n')
    (target / "malformed.xml").write_bytes(b'<?xml version="1.0"?>\n<Invoice><open></Invoice>\n')
    (target / "empty.xml").write_bytes(b"")
    (target / "not-an-invoice.txt").write_bytes(b"synthetic text, no invoice\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
