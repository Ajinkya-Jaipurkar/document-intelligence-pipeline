"""Turn a contract PDF into text, one string per page.

Two interchangeable parsers:
- pypdfium2 reads the text stored in the PDF. Fast, no models. This is the default.
- Docling also detects layout, so it can rebuild tables and drop page headers and footers.
  It needs the "docling" extra. docs/decisions.md explains why it is not the default.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pypdfium2


@dataclass(frozen=True)
class ParsedDocument:
    pages: tuple[str, ...]

    @property
    def text(self) -> str:
        return "\n".join(self.pages)


class NoTextError(ValueError):
    """The PDF holds no readable text, for example because it is a scan."""


def _checked(pages: list[str]) -> ParsedDocument:
    if not any(page.strip() for page in pages):
        raise NoTextError("No text found in the PDF. Scanned contracts are not supported.")
    return ParsedDocument(tuple(pages))


def parse_with_pypdfium2(path: Path) -> ParsedDocument:
    with pypdfium2.PdfDocument(path) as pdf:
        pages = [pdf[i].get_textpage().get_text_bounded() for i in range(len(pdf))]
    # pypdfium2 returns Windows line endings, and marks a word split across lines with U+FFFE.
    return _checked([p.replace("\r\n", "\n").replace("\ufffe", "-") for p in pages])


@cache
def _docling_converter():
    # Imported here because Docling and its models take seconds to load.
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    # OCR is off: it is slow, and every CUAD contract we checked has a text layer.
    options = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
    )
    converter.initialize_pipeline(InputFormat.PDF)
    return converter


def parse_with_docling(path: Path) -> ParsedDocument:
    document = _docling_converter().convert(path).document
    pages = [
        # No escaping: "\_" or "&amp;" would stop quotes matching the contract's own words.
        document.export_to_markdown(
            page_no=number, escape_html=False, escape_underscores=False, image_placeholder=""
        )
        for number in sorted(document.pages)
    ]
    return _checked(pages)


PARSERS: dict[str, Callable[[Path], ParsedDocument]] = {
    "pypdfium2": parse_with_pypdfium2,
    "docling": parse_with_docling,
}
DEFAULT_PARSER = "pypdfium2"
