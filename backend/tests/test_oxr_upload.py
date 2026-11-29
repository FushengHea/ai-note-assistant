"""OXR 上传契约、逐页笔记来源和错误传播。"""

import httpx
import pytest
import requests

from app.routers import upload
from app.utils import document_parser


@pytest.fixture
def oxr(monkeypatch):
    url = "http://oxr.test/v1/parse/sync"
    monkeypatch.setenv("AI_NOTE_OXR_BASE_URL", "http://oxr.test/v1")
    monkeypatch.setenv("AI_NOTE_OXR_API_KEY", "test-key")
    replies = []

    def post(endpoint, *, data, files, timeout, auth):
        assert endpoint == url
        assert auth is None
        assert data["output_formats"] == ["markdown", "json"]
        assert data["api_key"] == "test-key"
        assert files["file"][1].read().startswith(b"%PDF")
        return httpx.Response(200, json=replies.pop(0), request=httpx.Request("POST", url))

    monkeypatch.setattr(document_parser.httpx, "post", post)
    return replies


def send_pdf(api):
    return requests.post(f"{api}/upload", files={"file": ("教材.pdf", b"%PDF-fixture")}, timeout=10)


def test_saved_gateway_credentials_stay_with_configured_endpoint(tmp_path, monkeypatch):
    config = tmp_path / "oxr.env"
    config.write_text(
        "AI_NOTE_OXR_BASE_URL=https://team.test/v1\n"
        "AI_NOTE_OXR_BASIC_USERNAME=team\nAI_NOTE_OXR_BASIC_PASSWORD=private-test-value\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(document_parser, "_OXR_CONFIG", config)
    monkeypatch.delenv("AI_NOTE_OXR_BASE_URL")
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-test")
    seen = []

    def handle(request):
        seen.append(request.url.host)
        assert request.url.path == "/v1/parse/sync"
        if request.url.host == "team.test":
            expected = httpx.BasicAuth("team", "private-test-value")
            auth_request = next(expected.auth_flow(httpx.Request("POST", request.url)))
            assert request.headers["Authorization"] == auth_request.headers["Authorization"]
        else:
            assert "Authorization" not in request.headers
        assert b"private-test-value" not in request.read()
        return httpx.Response(200, json={"code": 0, "data": {"result": {"outputs": {"markdown": "ok"}}}})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(document_parser.httpx, "post", client.post)
        assert document_parser.parse_document(pdf, []).parser == "oxr"
        monkeypatch.setenv("AI_NOTE_OXR_BASE_URL", "https://other.test/v1")
        assert document_parser.parse_document(pdf, []).parser == "oxr"
    assert seen == ["team.test", "other.test"]


def test_upload_passes_oxr_pages_to_note_and_export(api, oxr, monkeypatch):
    page_blocks = [
        [{"type": "Title", "content": "速度"}, {"type": "Formula", "content": "v=s/t"}],
        [],
        [{"type": "Text", "content": "示例中的速度为每秒两米。"}],
    ]
    oxr.append({"code": 0, "data": {"result": {"outputs": {
        "markdown": "# 速度\n\n$$\nv=s/t\n$$\n\n示例中的速度为每秒两米。",
        "json": {"pages": [{"page_num": i, "blocks": blocks} for i, blocks in enumerate(page_blocks)]},
    }}}})
    response = send_pdf(api)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["parser"] == "oxr"
    assert data["sections"] == [[1, "# 速度\n\n$$\nv=s/t\n$$"], [3, "示例中的速度为每秒两米。"]]
    assert "第 2 页" in data["extraction_warnings"][0]

    def model(sources, provider_id):
        assert "v=s/t" in sources[0][1] and "第 3 页" in sources[1][1]
        return {"summary": "速度 [S1]", "knowledge_points": ["每秒两米 [S2]"],
                "highlights": [], "pitfalls": [], "model_supplements": [], "citation_ids": {"S1", "S2"}}

    monkeypatch.setattr(upload.get_summarizer(), "summarize_course", model)
    summary = requests.post(f"{api}/summarize-document", json=data, timeout=10)
    assert summary.status_code == 200, summary.text
    note = summary.json()["note_text"]
    assert "# 教材" in note and "第 3 页" in note
    exported = requests.post(f"{api}/generate-docx", json={"note_text": note}, timeout=15)
    assert exported.status_code == 200 and exported.content.startswith(b"PK")


def test_missing_page_map_uses_full_markdown_without_guessing_page(api, oxr):
    oxr.append({"code": 0, "data": {"result": {"outputs": {"markdown": "# 公开样例"}}}})
    data = send_pdf(api).json()
    assert data["sections"] == [[None, "# 公开样例"]]
    assert data["extraction_warnings"]


def test_oxr_business_error_and_local_txt_route(api, oxr):
    oxr.append({"code": 1137, "message": "文档无法解析"})
    bad = send_pdf(api)
    assert bad.status_code == 502 and "1137" in bad.json()["detail"]
    local = requests.post(f"{api}/upload", files={"file": ("test.txt", b"native extraction")}, timeout=10)
    assert local.status_code == 200 and local.json()["parser"] == "local"


def test_course_document_keeps_oxr_content_after_failed_retry(api, oxr):
    oxr.append({"code": 0, "data": {"result": {"outputs": {
        "markdown": "# 已建立索引的课程资料",
        "json": {"pages": [{"page_num": 0, "blocks": [{"type": "Title", "content": "已建立索引的课程资料"}]}]},
    }}}})
    course = requests.post(f"{api}/knowledge-bases", json={"name": "OXR 课程测试"}, timeout=10)
    course.raise_for_status()
    course_url = f"{api}/knowledge-bases/{course.json()['id']}"
    try:
        document = requests.post(f"{course_url}/documents", files={"file": ("test.pdf", b"%PDF-fixture")}, timeout=10)
        document.raise_for_status()
        document_url = f"{api}/knowledge-documents/{document.json()['id']}"
        oxr.append({"code": 1137, "message": "解析失败"})
        retry = requests.post(f"{document_url}/retry", timeout=10)
        assert retry.status_code == 400
        content = requests.get(f"{document_url}/content", timeout=10).json()
        assert content["status"] == "ready"
        assert content["content"] == "# 已建立索引的课程资料"
    finally:
        requests.delete(course_url, timeout=10).raise_for_status()
