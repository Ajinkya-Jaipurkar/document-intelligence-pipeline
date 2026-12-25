import pypdfium2
import pytest

from contract_pipeline.parsing import (
    DEFAULT_PARSER,
    PARSERS,
    NoTextError,
    ParsedDocument,
    parse_with_pypdfium2,
)
from evaluation.compare_parsers import letters_and_digits
from evaluation.download import CUAD
from evaluation.labels import load_contracts

PDF_WITH_TEXT = b"""%PDF-1.4
1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj
2 0 obj <</Type/Pages/Kids[3 0 R]/Count 1>> endobj
3 0 obj <</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R
/Resources<</Font<</F1 5 0 R>>>>>> endobj
4 0 obj <</Length 58>> stream
BT /F1 12 Tf 20 100 Td (Governed by Nevada law.) Tj ET    
endstream endobj
5 0 obj <</Type/Font/Subtype/Type1/BaseFont/Helvetica>> endobj
trailer <</Root 1 0 R/Size 6>>
%%EOF
"""


def test_reads_text_from_a_pdf(tmp_path):
    path = tmp_path / "contract.pdf"
    path.write_bytes(PDF_WITH_TEXT)
    assert parse_with_pypdfium2(path).pages == ("Governed by Nevada law.",)


def test_pdf_without_text_is_rejected(tmp_path):
    path = tmp_path / "scan.pdf"
    pdf = pypdfium2.PdfDocument.new()
    pdf.new_page(300, 200)
    pdf.save(path)
    with pytest.raises(NoTextError):
        parse_with_pypdfium2(path)


def test_text_joins_pages():
    assert ParsedDocument(("one", "two")).text == "one\ntwo"


def test_letters_and_digits_ignores_layout():
    assert letters_and_digits("The \u201cCompany\u201d\n shall-not_") == "thecompanyshallnot"


@pytest.mark.data
@pytest.mark.skipif(not CUAD.exists(), reason="CUAD not downloaded")
@pytest.mark.parametrize("parser", list(PARSERS))
def test_parsers_on_a_real_contract(parser):
    if parser == "docling":
        pytest.importorskip("docling", reason="needs the docling extra")
    contract = next(c for c in load_contracts() if c.id.startswith("KNOWLABS,INC_08_15_2005"))
    document = PARSERS[parser](CUAD / contract.pdf)
    assert len(document.pages) == 3
    assert "visualantincorporated" in letters_and_digits(document.pages[0])


def test_default_parser_exists():
    assert DEFAULT_PARSER in PARSERS
