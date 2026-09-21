"""集成测试 —— 覆盖上传、总结、笔记 CRUD、提供商管理"""

import json
import time

import pytest
import requests


# ═══════════════════════════════════════════════════════════
# 上传端点
# ═══════════════════════════════════════════════════════════

class TestUpload:
    def test_upload_txt_success(self, api, sample_txt):
        with open(sample_txt, "rb") as f:
            resp = requests.post(f"{api}/upload", files={"file": ("test.txt", f)})
        assert resp.status_code == 200
        data = resp.json()
        assert "text" in data
        assert len(data["text"]) > 0

    def test_upload_bad_extension(self, api, tmp_path):
        exe = tmp_path / "bad.exe"
        exe.write_bytes(b"fake")
        with open(exe, "rb") as f:
            resp = requests.post(f"{api}/upload", files={"file": ("bad.exe", f)})
        assert resp.status_code == 400

    def test_upload_empty_file(self, api, tmp_path):
        empty = tmp_path / "empty.txt"
        empty.write_text("", encoding="utf-8")
        with open(empty, "rb") as f:
            resp = requests.post(f"{api}/upload", files={"file": ("empty.txt", f)})
        assert resp.status_code == 400

    def test_upload_too_large(self, api, tmp_path):
        big = tmp_path / "big.txt"
        # 写入 51 MB（超过 50 MB 限制）
        big.write_bytes(b"x" * (51 * 1024 * 1024))
        with open(big, "rb") as f:
            resp = requests.post(f"{api}/upload", files={"file": ("big.txt", f)})
        assert resp.status_code == 413


# ═══════════════════════════════════════════════════════════
# AI 总结端点（不需要真实 API key，测试错误路径）
# ═══════════════════════════════════════════════════════════

class TestSummarize:
    def test_summarize_short_text_no_provider(self, api):
        """短文本、无提供商 → 应返回提示信息"""
        resp = requests.post(
            f"{api}/summarize",
            json={"text": "短", "provider_id": None},
        )
        assert resp.status_code == 200
        data = resp.json()
        # 未配置 AI 时应返回提示
        assert "summary" in data

    def test_summarize_empty_text(self, api):
        resp = requests.post(
            f"{api}/summarize",
            json={"text": "", "provider_id": None},
        )
        assert resp.status_code == 200

    def test_summarize_with_nonexistent_provider(self, api):
        """不存在的提供商 → 返回错误"""
        resp = requests.post(
            f"{api}/summarize",
            json={"text": "测试内容" * 50, "provider_id": "nonexistent"},
        )
        assert resp.status_code == 500


# ═══════════════════════════════════════════════════════════
# 笔记 CRUD
# ═══════════════════════════════════════════════════════════

class TestNotesCRUD:
    @staticmethod
    def _create_note(api):
        resp = requests.post(
            f"{api}/notes",
            json={
                "title": "测试笔记",
                "content": "这是测试内容。",
                "summary": '{"summary": "测试总结"}',
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "测试笔记"
        assert data["id"] > 0
        return data["id"]

    def test_create_note(self, api):
        self._create_note(api)

    def test_read_notes(self, api):
        note_id = self._create_note(api)
        resp = requests.get(f"{api}/notes")
        assert resp.status_code == 200
        notes = resp.json()
        assert isinstance(notes, list)
        assert any(n["id"] == note_id for n in notes)

    def test_read_single_note(self, api):
        note_id = self._create_note(api)
        resp = requests.get(f"{api}/notes/{note_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == note_id

    def test_read_nonexistent_note(self, api):
        resp = requests.get(f"{api}/notes/99999")
        assert resp.status_code == 404

    def test_update_note(self, api):
        note_id = self._create_note(api)
        resp = requests.put(
            f"{api}/notes/{note_id}",
            json={"title": "更新标题", "content": "更新内容", "summary": "更新总结"},
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == "更新标题"

    def test_update_note_partial(self, api):
        """只传部分字段（如仅 summary）也应成功，其余字段保持不变"""
        note_id = self._create_note(api)
        resp = requests.put(
            f"{api}/notes/{note_id}",
            json={"summary": '{"summary": "只更新总结"}'},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "测试笔记"
        assert data["content"] == "这是测试内容。"
        assert "只更新总结" in data["summary"]

    def test_delete_note(self, api):
        note_id = self._create_note(api)
        resp = requests.delete(f"{api}/notes/{note_id}")
        assert resp.status_code == 200
        resp = requests.get(f"{api}/notes/{note_id}")
        assert resp.status_code == 404

    def test_delete_nonexistent_note(self, api):
        resp = requests.delete(f"{api}/notes/99999")
        assert resp.status_code == 404


# ═══════════════════════════════════════════════════════════
# 学科知识库
# ═══════════════════════════════════════════════════════════

class TestKnowledgeBases:
    def test_create_upload_list_and_delete(self, api, sample_txt):
        create = requests.post(
            f"{api}/knowledge-bases",
            json={"name": "测试学科", "description": "自动化测试"},
        )
        assert create.status_code == 201
        base_id = create.json()["id"]

        try:
            with open(sample_txt, "rb") as stream:
                upload = requests.post(
                    f"{api}/knowledge-bases/{base_id}/documents",
                    files={"file": ("knowledge.txt", stream)},
                )
            assert upload.status_code == 201
            assert upload.json()["filename"] == "knowledge.txt"

            listed = requests.get(f"{api}/knowledge-bases")
            assert listed.status_code == 200
            base = next(item for item in listed.json() if item["id"] == base_id)
            assert len(base["documents"]) == 1
            assert base["documents"][0]["size"] > 0
        finally:
            deleted = requests.delete(f"{api}/knowledge-bases/{base_id}")
            assert deleted.status_code == 200

    def test_missing_knowledge_base(self, api):
        resp = requests.delete(f"{api}/knowledge-bases/99999")
        assert resp.status_code == 404


# ═══════════════════════════════════════════════════════════
# AI 提供商配置
# ═══════════════════════════════════════════════════════════

class TestProviders:
    @staticmethod
    def _add_provider(api):
        resp = requests.post(
            f"{api}/providers",
            json={
                "name": "TestAI",
                "api_key": "sk-test12345678",
                "base_url": "https://api.test.example.com",
                "model": "test-model",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "TestAI"
        assert "api_key" in data
        assert "test" not in data["api_key"].lower() or "***" in data["api_key"]
        return data["id"]

    def test_list_providers(self, api):
        resp = requests.get(f"{api}/providers")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_add_provider(self, api):
        self._add_provider(api)

    def test_get_single_provider(self, api):
        pid = self._add_provider(api)
        resp = requests.get(f"{api}/providers/{pid}")
        assert resp.status_code == 200
        assert resp.json()["id"] == pid

    def test_update_provider(self, api):
        pid = self._add_provider(api)
        resp = requests.put(
            f"{api}/providers/{pid}",
            json={"name": "UpdatedAI"},
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "UpdatedAI"

    def test_activate_provider(self, api):
        pid = self._add_provider(api)
        resp = requests.put(f"{api}/providers/{pid}/activate")
        assert resp.status_code == 200
        assert resp.json()["active_provider_id"] == pid

    def test_delete_provider(self, api):
        pid = self._add_provider(api)
        resp = requests.delete(f"{api}/providers/{pid}")
        assert resp.status_code == 200

    def test_config_status(self, api):
        resp = requests.get(f"{api}/config/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "providers_count" in data
        assert "active_provider_id" in data


# ═══════════════════════════════════════════════════════════
# 根路径（托管 Web 前端）与系统端点
# ═══════════════════════════════════════════════════════════

class TestRoot:
    def test_root_serves_web_ui(self, server):
        resp = requests.get(server)
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]

    def test_health(self, api):
        resp = requests.get(f"{api}/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
