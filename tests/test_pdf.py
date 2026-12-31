from __future__ import annotations

import base64
import zlib
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from typing import Any

import pytest
from pypdf import PdfWriter
from pypdf.generic import ByteStringObject, NameObject

import app.source as source_module
from app.analyzer import analyze_bytes
from app.settings import settings
from app.source import extract_source
from app.xml_utils import InvoiceInputError


def test_pdf_with_embedded_xml_is_supported(ubl_path, pdf_bytes_factory):
    payload = ubl_path.read_bytes()
    pdf = pdf_bytes_factory(("factur-x.xml", payload))

    result = analyze_bytes(
        pdf,
        "hybrid-rechnung.pdf",
        "application/pdf",
        run_official_validation=False,
    )

    assert result["document"]["id"] == "UBL-DEMO-1"
    assert result["source"]["upload"] == {
        "filename": "hybrid-rechnung.pdf",
        "media_type": "application/pdf",
        "size_bytes": len(pdf),
        "sha256": sha256(pdf).hexdigest(),
    }
    assert result["source"]["invoice_xml"] == {
        "filename": "factur-x.xml",
        "media_type": "application/xml",
        "size_bytes": len(payload),
        "sha256": sha256(payload).hexdigest(),
    }
    assert result["source"]["container"] == {
        "kind": "pdf",
        "page_count": 1,
        "selected_attachment": "factur-x.xml",
        "attachment_count": 1,
    }
    assert result["source"]["attachments"] == [
        {
            "name": "factur-x.xml",
            "size_bytes": len(payload),
            "sha256": sha256(payload).hexdigest(),
            "is_xml": True,
            "selected": True,
        }
    ]


def test_extracted_pdf_xml_preserves_original_bytes_and_metadata(ubl_path, pdf_bytes_factory):
    payload = ubl_path.read_bytes()
    note = b"Synthetic attachment without invoice data."
    pdf = pdf_bytes_factory(
        ("notes.txt", note),
        ("FACTUR-X.XML", payload),
    )

    source = extract_source(pdf, "../hybrid-rechnung.pdf", "application/pdf")

    assert source.xml_bytes == payload
    assert source.xml_filename == "FACTUR-X.XML"
    assert source.original_filename == "hybrid-rechnung.pdf"
    assert source.original_media_type == "application/pdf"
    assert source.original_size == len(pdf)
    assert source.original_sha256 == sha256(pdf).hexdigest()
    assert source.container == {
        "type": "PDF mit eingebetteter XML",
        "page_count": 1,
        "selected_attachment": "FACTUR-X.XML",
        "attachment_count": 2,
    }
    attachments = {row["name"]: row for row in source.attachments}
    assert attachments == {
        "notes.txt": {
            "name": "notes.txt",
            "size": len(note),
            "sha256": sha256(note).hexdigest(),
            "is_xml": False,
        },
        "FACTUR-X.XML": {
            "name": "FACTUR-X.XML",
            "size": len(payload),
            "sha256": sha256(payload).hexdigest(),
            "is_xml": True,
        },
    }


def test_visual_pdf_without_attachments_is_rejected(pdf_bytes_factory):
    pdf = pdf_bytes_factory()

    with pytest.raises(InvoiceInputError, match="keine erkennbare eingebettete XML-Rechnung"):
        extract_source(pdf, "sichtrechnung.pdf", "application/pdf")


def test_pdf_with_only_non_xml_attachment_is_rejected(pdf_bytes_factory):
    pdf = pdf_bytes_factory(("hinweis.txt", b"Nur ein synthetischer Hinweis."))

    with pytest.raises(InvoiceInputError, match="reine Sicht-PDF"):
        extract_source(pdf, "sichtrechnung-mit-anlage.pdf", "application/pdf")


def test_password_protected_pdf_is_rejected(ubl_path, pdf_bytes_factory):
    pdf = pdf_bytes_factory(("invoice.xml", ubl_path.read_bytes()), password="secret")

    with pytest.raises(InvoiceInputError, match="Kennwortgeschützte PDF-Dateien"):
        extract_source(pdf, "geschuetzt.pdf", "application/pdf")


def test_pdf_encrypted_with_empty_password_is_supported(ubl_path, pdf_bytes_factory):
    payload = ubl_path.read_bytes()
    pdf = pdf_bytes_factory(("invoice.xml", payload), password="")

    source = extract_source(pdf, "leer-verschluesselt.pdf", "application/pdf")

    assert source.xml_bytes == payload
    assert source.xml_filename == "invoice.xml"


def test_known_attachment_name_priority_is_case_insensitive(ubl_path, pdf_bytes_factory):
    preferred = ubl_path.read_bytes()
    pdf = pdf_bytes_factory(
        ("custom.xml", b"<synthetic-generic-invoice />"),
        ("XRECHNUNG.XML", b"<synthetic-xrechnung-invoice />"),
        ("FACTUR-X.XML", preferred),
    )

    source = extract_source(pdf, "mehrere-anlagen.pdf", "application/pdf")

    assert source.xml_filename == "FACTUR-X.XML"
    assert source.xml_bytes == preferred
    assert source.container["attachment_count"] == 3


def test_utf8_encoded_preferred_attachment_name_keeps_priority(ubl_path):
    # PDF 2.0 erlaubt Textstrings in UTF-8 mit vorangestelltem EF BB BF (ISO 32000-2, 7.9.2.2.1). pypdf dekodiert
    # sie seit 7.0.1; davor erschien der Name als "ï»¿factur-x.xml" und verlor seine Priorität an "custom.xml".
    preferred = ubl_path.read_bytes()
    utf8_name = ByteStringObject(b"\xef\xbb\xbffactur-x.xml")
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.add_attachment("custom.xml", b"<synthetic-generic-invoice />")
    embedded_file = writer.add_attachment("name-tree-key.xml", preferred)
    embedded_file.pdf_object[NameObject("/F")] = utf8_name
    embedded_file.pdf_object[NameObject("/UF")] = utf8_name
    writer.write(buffer)

    source = extract_source(buffer.getvalue(), "utf8-anhangsname.pdf", "application/pdf")

    assert source.xml_filename == "factur-x.xml"
    assert source.xml_bytes == preferred
    assert source.container["selected_attachment"] == "factur-x.xml"
    assert sorted(row["name"] for row in source.attachments) == ["custom.xml", "factur-x.xml"]


def _minimal_pdf(*objects: bytes) -> bytes:
    """Schreibt die Objekte 1 bis n mit klassischer Querverweistabelle; Objekt 1 ist der Dokumentkatalog."""
    output = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += b"%d 0 obj\n%b\nendobj\n" % (number, body)
    xref_offset = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        output += b"%010d 00000 n \n" % offset
    output += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref_offset)
    return bytes(output)


def _embedded_file_objects(name: bytes, payload: bytes, *, stream_number: int) -> tuple[bytes, bytes]:
    """Liefert Dateispezifikation und Dateistrom eines Anhangs; der Strom erhält die Objektnummer stream_number."""
    file_specification = b"<< /Type /Filespec /F (%b) /UF (%b) /EF << /F %d 0 R >> >>" % (name, name, stream_number)
    file_stream = b"<< /Type /EmbeddedFile /Length %d >>\nstream\n%b\nendstream" % (len(payload), payload)
    return file_specification, file_stream


_SYNTHETIC_PAGE_TREE = (
    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>",
)


def test_attachment_below_intermediate_name_tree_node_is_found(ubl_path):
    # Ein Namensbaum darf zwischen Wurzel und Blatt Zwischenknoten haben (ISO 32000-1, 7.9.6). pypdf durchläuft den
    # Baum der eingebetteten Dateien seit 7.2.0 vollständig; davor las es nur die Blätter direkt unter der Wurzel,
    # sodass diese PDF als Sicht-PDF ohne eingebettete XML-Rechnung abgelehnt wurde.
    payload = ubl_path.read_bytes()
    file_specification, file_stream = _embedded_file_objects(b"factur-x.xml", payload, stream_number=8)
    pdf = _minimal_pdf(
        b"<< /Type /Catalog /Pages 2 0 R /Names << /EmbeddedFiles 4 0 R >> >>",
        *_SYNTHETIC_PAGE_TREE,
        b"<< /Kids [5 0 R] >>",
        b"<< /Limits [(factur-x.xml) (factur-x.xml)] /Kids [6 0 R] >>",
        b"<< /Limits [(factur-x.xml) (factur-x.xml)] /Names [(factur-x.xml) 7 0 R] >>",
        file_specification,
        file_stream,
    )

    source = extract_source(pdf, "verschachtelter-namensbaum.pdf", "application/pdf")

    assert source.xml_bytes == payload
    assert source.xml_filename == "factur-x.xml"
    assert source.container == {
        "type": "PDF mit eingebetteter XML",
        "page_count": 1,
        "selected_attachment": "factur-x.xml",
        "attachment_count": 1,
    }


def test_preferred_attachment_below_intermediate_name_tree_node_keeps_priority(ubl_path):
    # Gemischte Tiefe: "custom.xml" liegt in einem Blatt direkt unter der Wurzel, "factur-x.xml" eine Ebene tiefer.
    # Bis pypdf 7.1.1 war nur "custom.xml" sichtbar und wurde ohne Hinweis als Rechnung ausgewählt.
    preferred = ubl_path.read_bytes()
    other = b"<synthetic-generic-invoice />"
    other_specification, other_stream = _embedded_file_objects(b"custom.xml", other, stream_number=9)
    preferred_specification, preferred_stream = _embedded_file_objects(b"factur-x.xml", preferred, stream_number=11)
    pdf = _minimal_pdf(
        b"<< /Type /Catalog /Pages 2 0 R /Names << /EmbeddedFiles 4 0 R >> >>",
        *_SYNTHETIC_PAGE_TREE,
        b"<< /Kids [5 0 R 6 0 R] >>",
        b"<< /Limits [(custom.xml) (custom.xml)] /Names [(custom.xml) 8 0 R] >>",
        b"<< /Limits [(factur-x.xml) (factur-x.xml)] /Kids [7 0 R] >>",
        b"<< /Limits [(factur-x.xml) (factur-x.xml)] /Names [(factur-x.xml) 10 0 R] >>",
        other_specification,
        other_stream,
        preferred_specification,
        preferred_stream,
    )

    source = extract_source(pdf, "gemischter-namensbaum.pdf", "application/pdf")

    assert source.xml_filename == "factur-x.xml"
    assert source.xml_bytes == preferred
    assert source.container["selected_attachment"] == "factur-x.xml"
    assert [row["name"] for row in source.attachments] == ["custom.xml", "factur-x.xml"]


def _pdf_with_cross_reference_stream(attachment_name: bytes, payload: bytes) -> bytes:
    """Baut eine PDF 1.5 mit Querverweis-Strom, Objektstrom und FlateDecode-komprimiertem Anhang.

    Namensbaum (Objekt 4) und Dateispezifikation (Objekt 5) liegen im Objektstrom 7. Der Querverweis-Strom
    (Objekt 8) ist mit dem PNG-Prädiktor "Up" kodiert, wie ihn gängige PDF-Erzeuger schreiben.
    """
    compressed_payload = zlib.compress(payload)
    name_tree = b"<< /Names [(%b) 5 0 R] >>" % attachment_name
    file_specification = b"<< /Type /Filespec /F (%b) /UF (%b) /EF << /F 6 0 R >> >>" % (
        attachment_name,
        attachment_name,
    )
    object_stream_index = b"4 0 5 %d " % (len(name_tree) + 1)
    object_stream = zlib.compress(object_stream_index + name_tree + b" " + file_specification)
    plain_objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R /Names << /EmbeddedFiles 4 0 R >> >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>",
        6: b"<< /Type /EmbeddedFile /Filter /FlateDecode /Length %d >>\nstream\n%b\nendstream"
        % (len(compressed_payload), compressed_payload),
        7: b"<< /Type /ObjStm /N 2 /First %d /Filter /FlateDecode /Length %d >>\nstream\n%b\nendstream"
        % (len(object_stream_index), len(object_stream), object_stream),
    }

    output = bytearray(b"%PDF-1.5\n")
    offsets: dict[int, int] = {}
    for number, body in plain_objects.items():
        offsets[number] = len(output)
        output += b"%d 0 obj\n%b\nendobj\n" % (number, body)
    offsets[8] = len(output)

    # Je Objekt eine Zeile aus Typ (1 Byte), Position bzw. Objektstromnummer (4 Bytes) und Generation bzw. Index.
    entries = [
        (0, 0, 255),
        (1, offsets[1], 0),
        (1, offsets[2], 0),
        (1, offsets[3], 0),
        (2, 7, 0),
        (2, 7, 1),
        (1, offsets[6], 0),
        (1, offsets[7], 0),
        (1, offsets[8], 0),
    ]
    predicted = bytearray()
    previous_row = bytes(6)
    for entry_type, position, generation in entries:
        row = bytes([entry_type]) + position.to_bytes(4, "big") + bytes([generation])
        predicted += b"\x02" + bytes((value - above) % 256 for value, above in zip(row, previous_row, strict=True))
        previous_row = row
    cross_reference_stream = zlib.compress(bytes(predicted))
    output += (
        b"8 0 obj\n<< /Type /XRef /Size 9 /Root 1 0 R /W [1 4 1] /Filter /FlateDecode"
        b" /DecodeParms << /Predictor 12 /Columns 6 >> /Length %d >>\nstream\n%b\nendstream\nendobj\n"
        % (len(cross_reference_stream), cross_reference_stream)
    )
    output += b"startxref\n%d\n%%%%EOF\n" % offsets[8]
    return bytes(output)


def test_pdf_with_cross_reference_stream_and_object_stream_is_supported(ubl_path):
    # PdfWriter schreibt eine klassische Querverweistabelle und unkomprimierte Objekte. Gängige Erzeuger schreiben
    # seit PDF 1.5 dagegen Querverweis-Ströme mit PNG-Prädiktor und Objektströme (ISO 32000-1, 7.5.7 und 7.5.8).
    # Diese byteweise gebaute PDF deckt den Lesepfad ab, den pypdf beim Öffnen solcher Dateien nimmt.
    payload = ubl_path.read_bytes()
    pdf = _pdf_with_cross_reference_stream(b"factur-x.xml", payload)

    source = extract_source(pdf, "querverweis-strom.pdf", "application/pdf")

    assert source.xml_bytes == payload
    assert source.xml_filename == "factur-x.xml"
    assert source.container == {
        "type": "PDF mit eingebetteter XML",
        "page_count": 1,
        "selected_attachment": "factur-x.xml",
        "attachment_count": 1,
    }
    assert source.attachments == [
        {
            "name": "factur-x.xml",
            "size": len(payload),
            "sha256": sha256(payload).hexdigest(),
            "is_xml": True,
        }
    ]


def _pdf_with_filtered_attachment(name: bytes, filters: bytes, encoded: bytes) -> bytes:
    """Baut eine PDF mit einem Anhang, dessen Strom die angegebenen Filter trägt."""
    file_specification, _ = _embedded_file_objects(name, b"", stream_number=6)
    return _minimal_pdf(
        b"<< /Type /Catalog /Pages 2 0 R /Names << /EmbeddedFiles 4 0 R >> >>",
        *_SYNTHETIC_PAGE_TREE,
        b"<< /Names [(%b) 5 0 R] >>" % name,
        file_specification,
        b"<< /Type /EmbeddedFile /Filter %b /Length %d >>\nstream\n%b\nendstream" % (filters, len(encoded), encoded),
    )


@pytest.mark.parametrize("wrap_column", [0, 76], ids=["one-line", "wrapped"])
def test_ascii85_attachment_is_extracted_byte_for_byte(wrap_column):
    # pypdf dekodiert ASCII85 seit 7.4.1 in Blöcken von 65.535 Zeichen. Die Rechnung überschreitet mehrere
    # Blockgrenzen und enthält Nullbytefolgen, die ASCII85 zu einem einzelnen "z" verkürzt; dadurch liegen die
    # Fünfergruppen nicht mehr auf den Blockgrenzen. Die XML-Bytes müssen trotzdem unverändert bleiben.
    payload = b"<synthetic-invoice>" + b"".join(b"%d\0\0\0\0\0\0\0" % number for number in range(30_000))
    encoded = base64.a85encode(payload, wrapcol=wrap_column) + b"~>"
    assert len(encoded) > 3 * 65_535
    assert encoded.count(b"z") > 1_000

    source = extract_source(
        _pdf_with_filtered_attachment(b"factur-x.xml", b"/ASCII85Decode", encoded),
        "ascii85.pdf",
        "application/pdf",
    )

    assert source.xml_bytes == payload


def test_ascii85_expansion_is_limited_while_decoding():
    # GHSA-rv89-cpj4-746j: Ein "z" steht für vier Nullbytes, und FlateDecode verkleinert lange z-Folgen auf wenige
    # Kilobyte. pypdf 7.4.0 dekodierte solche Anhänge ohne eigene Grenze, 7.4.1 erst ab 750 MB; seit 7.4.2 gelten
    # 75 MB. Die Prüfung läuft ohne max_embedded_bytes, weil die Grenze der Anwendung erst nach dem Dekodieren greift.
    encoded = zlib.compress(b"z" * 18_750_001 + b"~>")
    pdf = _pdf_with_filtered_attachment(b"factur-x.xml", b"[/FlateDecode /ASCII85Decode]", encoded)
    assert len(pdf) < 50_000

    with pytest.raises(InvoiceInputError, match="Limit reached while decompressing"):
        extract_source(pdf, "ascii85-grenze.pdf", "application/pdf")


def test_same_named_candidates_with_different_content_are_rejected(pdf_bytes_factory):
    pdf = pdf_bytes_factory(
        ("invoice.xml", b"<first-synthetic-invoice />"),
        ("invoice.xml", b"<second-synthetic-invoice />"),
    )

    with pytest.raises(InvoiceInputError, match="mehrere gleichnamige XML-Rechnungskandidaten"):
        extract_source(pdf, "mehrdeutig.pdf", "application/pdf")


def test_same_named_candidates_with_identical_content_are_not_ambiguous(pdf_bytes_factory):
    payload = b"<synthetic-invoice />"
    pdf = pdf_bytes_factory(
        ("invoice.xml", payload),
        ("invoice.xml", payload),
    )

    source = extract_source(pdf, "duplikat.pdf", "application/pdf")

    assert source.xml_bytes == payload
    assert [row["name"] for row in source.attachments] == ["invoice.xml (1)", "invoice.xml (2)"]


def test_malformed_preferred_xml_does_not_fall_back_to_valid_candidate(ubl_path, pdf_bytes_factory):
    pdf = pdf_bytes_factory(
        ("invoice.xml", ubl_path.read_bytes()),
        ("factur-x.xml", b"<Invoice>"),
    )

    with pytest.raises(InvoiceInputError, match="nicht wohlgeformt"):
        analyze_bytes(
            pdf,
            "fehlerhafte-bevorzugte-xml.pdf",
            "application/pdf",
            run_official_validation=False,
        )


def test_non_xml_preferred_candidate_does_not_fall_back_to_valid_candidate(ubl_path, pdf_bytes_factory):
    pdf = pdf_bytes_factory(
        ("invoice.xml", ubl_path.read_bytes()),
        ("factur-x.xml", b"not xml"),
    )

    with pytest.raises(InvoiceInputError, match="bevorzugte eingebettete Rechnungskandidat"):
        extract_source(pdf, "nicht-xml-bevorzugt.pdf", "application/pdf")


@pytest.mark.parametrize(
    "payload",
    [
        b'<!DOCTYPE Invoice SYSTEM "synthetic.dtd"><Invoice />',
        b'<Invoice><!ENTITY synthetic "value"></Invoice>',
    ],
    ids=["doctype", "entity"],
)
def test_forbidden_xml_declarations_in_pdf_are_rejected(payload, pdf_bytes_factory):
    pdf = pdf_bytes_factory(("invoice.xml", payload))

    with pytest.raises(InvoiceInputError, match="DTD- oder ENTITY-Deklarationen"):
        analyze_bytes(
            pdf,
            "unsichere-xml.pdf",
            "application/pdf",
            run_official_validation=False,
        )


def test_damaged_pdf_is_reported_as_input_error():
    damaged_pdf = b"%PDF-1.7\nsynthetic but damaged"

    with pytest.raises(InvoiceInputError, match="PDF-Datei konnte nicht gelesen werden"):
        extract_source(damaged_pdf, "beschaedigt.pdf", "application/pdf")


def test_attachment_access_error_is_reported_as_input_error(monkeypatch):
    class BrokenAttachmentReader:
        is_encrypted = False

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        @property
        def attachment_list(self):
            raise RuntimeError("synthetisch beschädigter Anhangsbaum")

    monkeypatch.setattr(source_module, "PdfReader", BrokenAttachmentReader)

    with pytest.raises(InvoiceInputError, match="Eingebettete PDF-Dateien konnten nicht ausgelesen werden"):
        extract_source(b"%PDF-1.7\n", "defekter-anhang.pdf", "application/pdf")


def test_page_access_error_is_reported_as_input_error(monkeypatch):
    class SyntheticEmbeddedFile:
        name = "invoice.xml"
        alternative_name = None
        size = None
        content = b"<synthetic-invoice />"

    class BrokenPageReader:
        is_encrypted = False
        attachment_list = [SyntheticEmbeddedFile()]

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        @property
        def pages(self):
            raise RuntimeError("synthetisch beschädigter Seitenbaum")

    monkeypatch.setattr(source_module, "PdfReader", BrokenPageReader)

    with pytest.raises(InvoiceInputError, match="Eingebettete PDF-Dateien konnten nicht ausgelesen werden"):
        extract_source(b"%PDF-1.7\n", "defekte-seiten.pdf", "application/pdf")


def test_alternative_attachment_name_is_used_once(monkeypatch):
    class SyntheticEmbeddedFile:
        name = "name-tree-key"
        alternative_name = "invoice.xml"
        size = None
        content = b"<synthetic-invoice />"

    class SyntheticReader:
        is_encrypted = False
        attachment_list = [SyntheticEmbeddedFile()]
        pages = [object()]

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

    monkeypatch.setattr(source_module, "PdfReader", SyntheticReader)

    source = extract_source(b"%PDF-1.7\n", "alternativer-name.pdf", "application/pdf")

    assert source.xml_filename == "invoice.xml"
    assert source.container["attachment_count"] == 1
    assert [row["name"] for row in source.attachments] == ["invoice.xml"]


def test_declared_attachment_size_is_checked_before_content(monkeypatch):
    class OversizedEmbeddedFile:
        name = "invoice.xml"
        alternative_name = None
        size = 11

        @property
        def content(self):
            raise AssertionError("content must not be decoded")

    class SyntheticReader:
        is_encrypted = False
        attachment_list = [OversizedEmbeddedFile()]
        pages = [object()]

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

    monkeypatch.setattr(source_module, "PdfReader", SyntheticReader)

    with pytest.raises(InvoiceInputError, match="XML-Datei überschreitet"):
        extract_source(
            b"%PDF-1.7\n",
            "deklarierte-groesse.pdf",
            "application/pdf",
            max_embedded_bytes=10,
        )


def test_pdf_attachment_count_is_limited(monkeypatch, pdf_bytes_factory):
    monkeypatch.setattr(source_module, "MAX_PDF_ATTACHMENTS", 2)
    pdf = pdf_bytes_factory(
        ("one.txt", b"one"),
        ("two.txt", b"two"),
        ("invoice.xml", b"<Invoice />"),
    )

    with pytest.raises(InvoiceInputError, match="mehr als 2 eingebettete Dateien"):
        extract_source(pdf, "zu-viele-anlagen.pdf", "application/pdf")


def test_single_embedded_xml_must_fit_size_budget(pdf_bytes_factory):
    payload = b"<Invoice>" + (b"x" * 64) + b"</Invoice>"
    pdf = pdf_bytes_factory(("invoice.xml", payload))

    with pytest.raises(InvoiceInputError, match="XML-Datei überschreitet"):
        extract_source(
            pdf,
            "zu-grosse-xml.pdf",
            "application/pdf",
            max_embedded_bytes=len(payload) - 1,
        )


def test_single_non_xml_attachment_must_fit_size_budget(pdf_bytes_factory):
    pdf = pdf_bytes_factory(
        ("anlage.bin", b"x" * 11),
        ("invoice.xml", b"<Invoice />"),
    )

    with pytest.raises(InvoiceInputError, match="PDF-Datei überschreitet"):
        extract_source(
            pdf,
            "zu-grosse-anlage.pdf",
            "application/pdf",
            max_embedded_bytes=10,
        )


def test_decoded_attachments_share_cumulative_size_budget(pdf_bytes_factory):
    pdf = pdf_bytes_factory(
        ("anlage.bin", b"123456"),
        ("invoice.xml", b"<x />"),
    )

    with pytest.raises(InvoiceInputError, match="zusammen die zulässige Größenbegrenzung"):
        extract_source(
            pdf,
            "zu-viele-anlagen.pdf",
            "application/pdf",
            max_embedded_bytes=10,
        )


def test_decoded_attachments_may_exactly_fill_size_budget(pdf_bytes_factory):
    first = b"12345"
    selected = b"<x />"
    pdf = pdf_bytes_factory(
        ("anlage.bin", first),
        ("invoice.xml", selected),
    )

    source = extract_source(
        pdf,
        "passende-anlagen.pdf",
        "application/pdf",
        max_embedded_bytes=len(first) + len(selected),
    )

    assert source.xml_bytes == selected


def test_analysis_rejects_compressed_xml_larger_than_upload_budget(pdf_bytes_factory):
    payload = b"<Invoice>" + (b"x" * 200_000) + b"</Invoice>"
    pdf = pdf_bytes_factory(("invoice.xml", payload), compress_attachments=True)
    assert len(pdf) < len(payload)
    limit = (len(pdf) + len(payload)) // 2

    with pytest.raises(InvoiceInputError, match="XML-Datei überschreitet"):
        analyze_bytes(
            pdf,
            "komprimierte-xml.pdf",
            "application/pdf",
            run_official_validation=False,
            app_settings=replace(settings, max_upload_bytes=limit),
        )


def test_unsupported_input_is_rejected():
    with pytest.raises(InvoiceInputError, match="Unterstützt werden XML-Rechnungen sowie PDF-Dateien"):
        extract_source(b"synthetic unsupported input", "rechnung.bin", "application/octet-stream")
