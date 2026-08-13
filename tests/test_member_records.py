from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any


SCRIPT_PATH = (
    Path(__file__).parents[1]
    / "skills"
    / "manage-qiuzhao-miaoda-records"
    / "scripts"
    / "member_records.py"
)
SPEC = importlib.util.spec_from_file_location("member_records", SCRIPT_PATH)
assert SPEC and SPEC.loader
member_records = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(member_records)


class FakeClient:
    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []

    def query_candidates(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "11111111-1111-4111-8111-111111111111",
                "company": "示例公司",
            }
        ]

    def upsert_pending(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.payloads.append(payload)
        return {
            "id": "22222222-2222-4222-8222-222222222222",
            "created": len(self.payloads) == 1,
            "updated": len(self.payloads) > 1,
            "preservedStatus": False,
        }


def make_connector_root(parent: Path) -> Path:
    root = parent / "connector"
    (root / "qiuzhao_bridge").mkdir(parents=True)
    (root / "config").mkdir()
    (root / "qiuzhao_bridge" / "workbench.py").write_text("", encoding="utf-8")
    (root / "config" / "qiuzhao-bridge.json").write_text("{}", encoding="utf-8")
    return root


class MemberRecordsTests(unittest.TestCase):
    def test_finds_connector_in_parent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = make_connector_root(Path(directory))
            nested = root / "workspace" / "task"
            nested.mkdir(parents=True)
            self.assertEqual(member_records.find_connector_root(None, nested), root)

    def test_rejects_missing_connector(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(FileNotFoundError, "未找到"):
                member_records.find_connector_root(None, Path(directory))

    def test_validates_and_sanitizes_legal_payload(self) -> None:
        payload = member_records.validate_pending_payload(
            {
                "sourceKey": "codex:jd:abc123",
                "projectTitle": "示例公司 · 机器人算法工程师",
                "source": "JD页面",
                "suggestedAction": "人工判断",
                "originalUrl": "https://example.com/jobs/123",
                "rawPayload": {
                    "attachments": [
                        {
                            "filename": "folder\\jd.png",
                            "size_bytes": 123,
                            "sha256": "a" * 64,
                        }
                    ]
                },
            }
        )
        self.assertEqual(
            payload["rawPayload"]["attachments"][0]["filename"], "jd.png"
        )

    def test_rejects_unknown_or_cross_user_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "不允许的字段"):
            member_records.validate_pending_payload(
                {"sourceKey": "codex:jd:abc123", "ownerProfile": "someone-else"}
            )

    def test_queries_and_idempotently_submits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = make_connector_root(Path(directory))
            payload_path = root / "payload.json"
            payload_path.write_text(
                json.dumps(
                    {
                        "sourceKey": "codex:jd:abc123",
                        "projectTitle": "示例岗位",
                        "suggestedAction": "人工判断",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            client = FakeClient()
            factory = lambda _root: client
            query_output = io.StringIO()
            self.assertEqual(
                member_records.run(
                    ["--connector-root", str(root), "query-candidates"],
                    client_factory=factory,
                    stdout=query_output,
                    stderr=io.StringIO(),
                ),
                0,
            )
            self.assertEqual(
                json.loads(query_output.getvalue())["items"][0]["company"],
                "示例公司",
            )
            results = []
            for _ in range(2):
                output = io.StringIO()
                self.assertEqual(
                    member_records.run(
                        [
                            "--connector-root",
                            str(root),
                            "upsert-pending",
                            "--input",
                            str(payload_path),
                        ],
                        client_factory=factory,
                        stdout=output,
                        stderr=io.StringIO(),
                    ),
                    0,
                )
                results.append(json.loads(output.getvalue()))
            self.assertTrue(results[0]["created"])
            self.assertTrue(results[1]["updated"])
            self.assertEqual(
                client.payloads[0]["sourceKey"], client.payloads[1]["sourceKey"]
            )

    def test_reports_authentication_failure_without_echoing_credentials(self) -> None:
        class FailingClient(FakeClient):
            def query_candidates(self) -> list[dict[str, Any]]:
                raise RuntimeError("妙搭接口返回 401：个人凭据无效或已撤销")

        with tempfile.TemporaryDirectory() as directory:
            root = make_connector_root(Path(directory))
            error = io.StringIO()
            code = member_records.run(
                ["--connector-root", str(root), "query-candidates"],
                client_factory=lambda _root: FailingClient(),
                stdout=io.StringIO(),
                stderr=error,
            )
            self.assertEqual(code, 2)
            self.assertIn("401", error.getvalue())
            self.assertNotIn("Authorization", error.getvalue())


if __name__ == "__main__":
    unittest.main()
