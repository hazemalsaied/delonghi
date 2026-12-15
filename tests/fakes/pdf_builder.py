"""Minimal PDF writer for adapter tests (no corpus, no extra dependency).

Produces pages with Helvetica text, an optional outline, Info dictionary, uncompressed
XMP packet, and optionally an `/Encrypt` entry (Standard handler with a user password).
"""

from __future__ import annotations

from dataclasses import dataclass, field


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


@dataclass
class OutlineSpec:
    title: str
    page: int  # 1-based
    children: list[OutlineSpec] = field(default_factory=list)


class _Objects:
    def __init__(self) -> None:
        self.bodies: list[bytes] = []

    def add(self, body: bytes = b"") -> int:
        self.bodies.append(body)
        return len(self.bodies)

    def set(self, number: int, body: bytes) -> None:
        self.bodies[number - 1] = body


def _outline(
    objs: _Objects, items: list[OutlineSpec], parent: int, page_ids: list[int], height: int
) -> tuple[int, int, int]:
    ids = [objs.add() for _ in items]
    total = len(items)
    for i, (item, oid) in enumerate(zip(items, ids, strict=True)):
        parts = [
            b"/Title (" + _escape(item.title).encode("latin-1") + b")",
            b"/Parent %d 0 R" % parent,
            b"/Dest [%d 0 R /XYZ 0 %d 0]" % (page_ids[item.page - 1], height),
        ]
        if i > 0:
            parts.append(b"/Prev %d 0 R" % ids[i - 1])
        if i < len(ids) - 1:
            parts.append(b"/Next %d 0 R" % ids[i + 1])
        if item.children:
            first, last, count = _outline(objs, item.children, oid, page_ids, height)
            parts.append(b"/First %d 0 R /Last %d 0 R /Count %d" % (first, last, count))
            total += count
        objs.set(oid, b"<< " + b" ".join(parts) + b" >>")
    return ids[0], ids[-1], total


def _xmp(title: str) -> bytes:
    return (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>'
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
        '<?xpacket end="w"?>'
    ).encode()


def build_pdf(
    pages: list[str],
    *,
    outline: list[OutlineSpec] | None = None,
    info: dict[str, str] | None = None,
    xmp_title: str | None = None,
    encrypted: bool = False,
    image_xmp_title: str | None = None,
    full_page_image: bool = False,
    image_data: bytes | None = None,
    image_width: int = 2,
    image_height: int = 2,
    width: int = 595,
    height: int = 842,
) -> bytes:
    """`image_data` overrides the fixed 2x2 placeholder (`image_width`/`image_height` must
    then match it): raw 8-bit grayscale samples, row-major, no filter — exactly what an
    OCR-able synthetic scan needs, without a human-provided corpus (QA-04 removed)."""
    objs = _Objects()
    catalog = objs.add()
    pages_obj = objs.add()
    font = objs.add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []
    raw_image = image_data if image_data is not None else b"\x10\x80\x80\xf0"
    image = (
        objs.add(
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray "
            b"/BitsPerComponent 8 /Length %d >>\nstream\n"
            % (image_width, image_height, len(raw_image))
            + raw_image
            + b"\nendstream"
        )
        if full_page_image
        else None
    )
    for text in pages:
        ops = [f"q {width} 0 0 {height} 0 0 cm /Im1 Do Q"] if image else []
        ops += ["BT", "/F1 11 Tf", "14 TL", f"50 {height - 60} Td"]
        ops += [f"({_escape(line)}) '" for line in text.split("\n")]
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1", errors="replace")
        content = objs.add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page_ids.append(
            objs.add(
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] "
                b"/Resources << /Font << /F1 %d 0 R >>%s >> /Contents %d 0 R >>"
                % (
                    pages_obj,
                    width,
                    height,
                    font,
                    b" /XObject << /Im1 %d 0 R >>" % image if image else b"",
                    content,
                )
            )
        )
    kids = b" ".join(b"%d 0 R" % p for p in page_ids)
    objs.set(pages_obj, b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(page_ids))

    extra = b""
    if outline:
        root = objs.add()
        first, last, count = _outline(objs, outline, root, page_ids, height)
        objs.set(
            root,
            b"<< /Type /Outlines /First %d 0 R /Last %d 0 R /Count %d >>" % (first, last, count),
        )
        extra += b" /Outlines %d 0 R" % root
    if xmp_title is not None:
        packet = _xmp(xmp_title)
        metadata = objs.add(
            b"<< /Type /Metadata /Subtype /XML /Length %d >>\nstream\n" % len(packet)
            + packet
            + b"\nendstream"
        )
        extra += b" /Metadata %d 0 R" % metadata
    if image_xmp_title is not None:  # an image XObject with its own XMP (a logo)
        packet = _xmp(image_xmp_title)
        image_meta = objs.add(
            b"<< /Type /Metadata /Subtype /XML /Length %d >>\nstream\n" % len(packet)
            + packet
            + b"\nendstream"
        )
        objs.add(
            b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /Metadata %d 0 R >>" % image_meta
        )
    objs.set(catalog, b"<< /Type /Catalog /Pages %d 0 R" % pages_obj + extra + b" >>")

    trailer = b"/Root %d 0 R" % catalog
    if info:
        entries = b" ".join(
            b"/" + k.encode("ascii") + b" (" + _escape(v).encode("latin-1") + b")"
            for k, v in info.items()
        )
        trailer += b" /Info %d 0 R" % objs.add(b"<< " + entries + b" >>")
    if encrypted:
        encrypt = objs.add(
            b"<< /Filter /Standard /V 2 /R 3 /Length 128 /P -3904 /O <"
            + b"11" * 32
            + b"> /U <"
            + b"22" * 32
            + b"> >>"
        )
        trailer += b" /Encrypt %d 0 R /ID [<" % encrypt + b"ab" * 16 + b"> <" + b"ab" * 16 + b">]"

    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objs.bodies, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs.bodies) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d " % (len(objs.bodies) + 1) + trailer + b" >>\n"
    out += b"startxref\n%d\n%%%%EOF\n" % xref
    return bytes(out)
