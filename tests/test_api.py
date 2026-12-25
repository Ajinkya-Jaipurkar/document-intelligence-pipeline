import pytest
from fastapi.testclient import TestClient

from contract_pipeline import api
from contract_pipeline.providers import ProviderError
from contract_pipeline.schema import ContractData
from contract_pipeline.storage import Store
from tests.test_extraction import GOOD, INVENTED, FakeProvider
from tests.test_validation import TEXT


def make_pdf(text: str) -> bytes:
    """The smallest PDF with one page of text."""
    lines = "".join(
        f"({line}) Tj T* " for line in text.replace("(", "").replace(")", "").split("\n")
    )
    stream = f"BT /F1 8 Tf 10 TL 20 700 Td {lines}ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    trailer = b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % len(pdf)
    return pdf + b"xref\n0 6\n0000000000 65535 f \n" + table + trailer


def upload(client, content, name="contract.pdf"):
    return client.post("/extract", files={"file": (name, content, "application/pdf")})


@pytest.fixture
def start(tmp_path, monkeypatch):
    monkeypatch.delenv("PHOENIX_ENDPOINT", raising=False)

    def client(provider):
        return TestClient(api.create_app(provider, tmp_path / "api.duckdb"))

    return client


def test_upload_returns_checked_json_and_stores_it(start, tmp_path):
    with start(FakeProvider(INVENTED, GOOD)) as client:
        response = upload(client, make_pdf(TEXT))
    body = response.json()
    assert response.status_code == 200
    assert body["data"]["governing_law"] == {
        "value": "Nevada",
        "quotes": ["laws of the State of Nevada"],
    }
    assert body["data"]["effective_date"] == {"value": None, "quotes": []}
    assert (body["attempts"], body["problems"]) == (2, [])

    store = Store(tmp_path / "api.duckdb")
    saved = store._rows("SELECT contract_id, error FROM extractions")
    store.close()
    assert saved == [{"contract_id": body["id"], "error": None}]


@pytest.mark.parametrize(
    ("content", "status", "message"),
    [
        (b"just text", 415, "Upload a PDF"),
        (b"", 415, "Upload a PDF"),
        (b"%PDF-1.4 broken", 422, "damaged"),
        (make_pdf(""), 422, "No text found"),
    ],
)
def test_bad_uploads_are_refused_before_the_llm_is_called(start, content, status, message):
    provider = FakeProvider()
    with start(provider) as client:
        response = upload(client, content)
    assert response.status_code == status
    assert message in response.json()["detail"]
    assert provider.prompts == []


def test_files_that_are_too_large_are_refused(start, monkeypatch):
    monkeypatch.setattr(api, "MAX_BYTES", 100)
    with start(FakeProvider()) as client:
        assert upload(client, make_pdf(TEXT)).status_code == 413


def test_contracts_that_are_too_long_are_refused(start, monkeypatch):
    monkeypatch.setattr(api, "MAX_CHARACTERS", 100)
    with start(FakeProvider()) as client:
        assert upload(client, make_pdf(TEXT)).status_code == 413


def test_no_valid_answer_from_the_llm(start):
    with start(FakeProvider("no", "no", "no")) as client:
        assert upload(client, make_pdf(TEXT)).status_code == 502


def test_llm_service_errors_do_not_leak_details(start):
    class Broken(FakeProvider):
        def complete(self, prompt, schema):
            raise ProviderError("secret detail")

    with start(Broken()) as client:
        response = upload(client, make_pdf(TEXT))
    assert response.status_code == 503
    assert "secret" not in response.text


def test_health(start):
    with start(FakeProvider()) as client:
        assert client.get("/health").json() == {"status": "ok", "model": "fake"}


def test_the_upload_page_covers_every_field(start):
    with start(FakeProvider()) as client:
        page = client.get("/").text
    assert 'type="file"' in page
    assert all(f"{field}:" in page for field in ContractData.model_fields)
