"""Builds a minimal blank single-page PDF from scratch for tests to sign."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.generic import pdf_name
from pyhanko.pdf_utils.writer import PdfFileWriter


def make_blank_pdf(path: Path) -> Path:
    w = PdfFileWriter()
    page = generic.DictionaryObject(
        {
            pdf_name("/Type"): pdf_name("/Page"),
            pdf_name("/MediaBox"): generic.ArrayObject(
                [generic.NumberObject(x) for x in (0, 0, 612, 792)]
            ),
            pdf_name("/Resources"): generic.DictionaryObject(),
        }
    )
    w.insert_page(page)
    buf = BytesIO()
    w.write(buf)
    path.write_bytes(buf.getvalue())
    return path
