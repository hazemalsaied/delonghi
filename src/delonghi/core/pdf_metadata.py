"""XMP metadata helpers (P0-04, NAM-02, ADR-024). Pure parsing, no PDF library.

Only the document's own packet counts: the stream referenced by `/Metadata` in the
catalog. Packets attached to images (logos, stamps) are ignored, otherwise an image
title could become the immutable slug (NAM-05). A compressed metadata stream, or one
inside an object stream, is not read (ADR-024): the Info dictionary remains.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

_CATALOG = re.compile(rb"/Type\s*/Catalog\b")
_OBJECT = re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj", re.S)
_METADATA_REF = re.compile(rb"/Metadata\s+(\d+)\s+(\d+)\s+R")
_PACKET = re.compile(rb"<x:xmpmeta\b.*?</x:xmpmeta>", re.S)
_DC = "{http://purl.org/dc/elements/1.1/}"
_RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
_XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
DUBLIN_CORE = (
    "title",
    "creator",
    "description",
    "subject",
    "publisher",
    "contributor",
    "date",
    "language",
    "identifier",
    "rights",
)


def find_xmp_packet(data: bytes) -> str | None:
    """The XMP packet of the catalog's `/Metadata` stream, if found uncompressed."""
    objects = {(m.group(1), m.group(2)): m.group(3) for m in _OBJECT.finditer(data)}
    for body in objects.values():
        if not _CATALOG.search(body):
            continue
        reference = _METADATA_REF.search(body)
        if reference is None:
            continue
        stream = objects.get((reference.group(1), reference.group(2)))
        packet = _PACKET.search(stream) if stream is not None else None
        if packet is not None:
            return str(packet.group(0).decode("utf-8", errors="replace"))
    return None


def _parse(packet: str | None) -> ET.Element | None:
    if not packet:
        return None
    try:
        return ET.fromstring(packet)
    except ET.ParseError:
        return None


def xmp_dublin_core(packet: str | None) -> dict[str, list[str]]:
    """Dublin Core fields (`dc:*`) of the packet; `x-default` first for language alternatives."""
    root = _parse(packet)
    if root is None:
        return {}
    fields: dict[str, list[str]] = {}
    for name in DUBLIN_CORE:
        values: list[str] = []
        for element in root.iter(f"{_DC}{name}"):
            items = list(element.iter(f"{_RDF}li"))
            items.sort(key=lambda li: li.get(_XML_LANG) != "x-default")
            values += [li.text.strip() for li in items if li.text and li.text.strip()]
            if not items and element.text and element.text.strip():
                values.append(element.text.strip())
        if values:
            fields[name] = values
    return fields


def xmp_title(packet: str | None) -> str | None:
    """`dc:title`, preferring the `x-default` alternative."""
    titles = xmp_dublin_core(packet).get("title")
    return titles[0] if titles else None
