from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Protocol, TextIO
from urllib.parse import urlsplit
from uuid import UUID


SOURCE_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9:._/-]{0,219}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
SUGGESTED_ACTIONS = {
    "", "新建岗位", "更新阶段", "关联资料", "创建日程", "创建待办", "忽略", "人工判断"
}
SUGGESTED_STAGES = {"", "已投递", "测评", "笔试", "面试", "Offer", "拒绝", "不适用"}
SUGGESTED_CATEGORIES = {
    "", "技术面试", "综合面试", "HR面试", "开放日", "签约沟通",
    "测评", "笔试", "宣讲会", "网申截止", "其他",
}
SUGGESTED_ROUNDS = {"", "第1轮", "第2轮", "第3轮", "第4轮及以上", "不适用"}
SUGGESTED_FORMATS = {"", "线上", "线下", "待确认"}
TOP_LEVEL_FIELDS = {
    "sourceKey", "projectTitle", "source", "receivedAt", "summary",
    "hasAttachment", "suggestedAction", "suggestedStage", "suggestedCategory",
    "suggestedRound", "suggestedTime", "suggestedFormat", "relevance",
    "confidence", "classificationReason", "originalUrl", "rawPayload",
    "matchedApplicationId",
}
RAW_FIELDS = {
    "localInboxId", "evidenceTitles", "attachments", "recognitionStatus",
    "classifierVersion",
}
ATTACHMENT_FIELDS = {"filename", "status", "size_bytes", "sha256"}


class ConnectorClient(Protocol):
    def query_candidates(self) -> list[dict[str, Any]]: ...

    def upsert_pending(self, payload: dict[str, Any]) -> dict[str, Any]: ...


def _require_text(value: Any, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str) or not minimum <= len(value) <= maximum:
        raise ValueError(f"{field} 必须是 {minimum} 到 {maximum} 个字符的字符串")
    return value


def _optional_text(payload: dict[str, Any], field: str, minimum: int, maximum: int) -> None:
    if field in payload:
        _require_text(payload[field], field, minimum, maximum)


def _optional_number(
    payload: dict[str, Any], field: str, minimum: float, maximum: float
) -> None:
    if field not in payload or payload[field] is None:
        return
    value = payload[field]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} 必须是数值或 null")
    if not minimum <= value <= maximum:
        raise ValueError(f"{field} 超出允许范围")


def _reject_unknown(payload: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ValueError(f"{label} 包含不允许的字段：{'、'.join(unknown)}")


def _validate_raw_payload(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("rawPayload 必须是对象")
    _reject_unknown(raw, RAW_FIELDS, "rawPayload")
    normalized = dict(raw)
    _optional_text(normalized, "localInboxId", 1, 128)
    _optional_text(normalized, "recognitionStatus", 0, 128)
    _optional_text(normalized, "classifierVersion", 0, 128)

    if "evidenceTitles" in normalized:
        titles = normalized["evidenceTitles"]
        if not isinstance(titles, list) or len(titles) > 20:
            raise ValueError("evidenceTitles 必须是最多 20 项的数组")
        for index, title in enumerate(titles):
            _require_text(title, f"evidenceTitles[{index}]", 1, 500)

    if "attachments" in normalized:
        attachments = normalized["attachments"]
        if not isinstance(attachments, list) or len(attachments) > 10:
            raise ValueError("attachments 必须是最多 10 项的数组")
        safe_attachments: list[dict[str, Any]] = []
        for index, attachment in enumerate(attachments):
            if not isinstance(attachment, dict):
                raise ValueError(f"attachments[{index}] 必须是对象")
            _reject_unknown(attachment, ATTACHMENT_FIELDS, f"attachments[{index}]")
            safe = dict(attachment)
            filename = _require_text(
                safe.get("filename"), f"attachments[{index}].filename", 1, 500
            )
            safe["filename"] = filename.replace("\\", "/").split("/")[-1]
            if not safe["filename"]:
                raise ValueError(f"attachments[{index}].filename 无效")
            _optional_text(safe, "status", 0, 64)
            if "size_bytes" in safe:
                size = safe["size_bytes"]
                if (
                    isinstance(size, bool)
                    or not isinstance(size, int)
                    or not 0 <= size <= 1_000_000_000
                ):
                    raise ValueError(f"attachments[{index}].size_bytes 无效")
            if "sha256" in safe and (
                not isinstance(safe["sha256"], str)
                or not SHA256_PATTERN.fullmatch(safe["sha256"])
            ):
                raise ValueError(f"attachments[{index}].sha256 无效")
            safe_attachments.append(safe)
        normalized["attachments"] = safe_attachments
    return normalized


def validate_pending_payload(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("待确认载荷必须是 JSON 对象")
    _reject_unknown(value, TOP_LEVEL_FIELDS, "待确认载荷")
    payload = dict(value)
    source_key = _require_text(payload.get("sourceKey"), "sourceKey", 1, 220)
    if not SOURCE_KEY_PATTERN.fullmatch(source_key):
        raise ValueError("sourceKey 必须是稳定的小写 ASCII 键")

    _optional_text(payload, "projectTitle", 1, 300)
    _optional_text(payload, "source", 1, 64)
    _optional_text(payload, "summary", 0, 20_000)
    _optional_text(payload, "classificationReason", 0, 2_000)
    _optional_number(payload, "receivedAt", 0, 4_102_444_800_000)
    _optional_number(payload, "suggestedTime", 0, 4_102_444_800_000)
    _optional_number(payload, "relevance", 0, 1)
    _optional_number(payload, "confidence", 0, 1)

    if "hasAttachment" in payload and not isinstance(payload["hasAttachment"], bool):
        raise ValueError("hasAttachment 必须是布尔值")
    enums = {
        "suggestedAction": SUGGESTED_ACTIONS,
        "suggestedStage": SUGGESTED_STAGES,
        "suggestedCategory": SUGGESTED_CATEGORIES,
        "suggestedRound": SUGGESTED_ROUNDS,
        "suggestedFormat": SUGGESTED_FORMATS,
    }
    for field, allowed in enums.items():
        if field in payload and payload[field] not in allowed:
            raise ValueError(f"{field} 不在允许枚举中")

    if "originalUrl" in payload:
        url = _require_text(payload["originalUrl"], "originalUrl", 1, 2_000)
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("originalUrl 必须是真实的 http/https URL")
    if payload.get("matchedApplicationId") is not None:
        application_id = _require_text(
            payload["matchedApplicationId"], "matchedApplicationId", 1, 64
        )
        try:
            UUID(application_id)
        except ValueError as exc:
            raise ValueError("matchedApplicationId 必须是 UUID 或 null") from exc
    if "rawPayload" in payload:
        payload["rawPayload"] = _validate_raw_payload(payload["rawPayload"])
    return payload


def find_connector_root(explicit: str | Path | None, cwd: Path | None = None) -> Path:
    start = Path(explicit).expanduser() if explicit else (cwd or Path.cwd())
    start = start.resolve()
    for candidate in [start, *start.parents]:
        if (candidate / "qiuzhao_bridge" / "workbench.py").is_file() and (
            candidate / "config" / "qiuzhao-bridge.json"
        ).is_file():
            return candidate
    if explicit:
        raise FileNotFoundError("指定目录不是已配置的秋招个人连接器")
    raise FileNotFoundError("当前目录及父目录中未找到已配置的秋招个人连接器")


def load_connector_client(root: Path) -> ConnectorClient:
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    from qiuzhao_bridge.config import load_config
    from qiuzhao_bridge.workbench import WorkbenchClient

    config = load_config(root / "config" / "qiuzhao-bridge.json")
    workbench = config.get("workbench")
    if not isinstance(workbench, dict) or not workbench.get("enabled"):
        raise ValueError("个人连接器尚未启用工作台写入")
    return WorkbenchClient(root, workbench)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="秋招工作台个人待确认辅助工具")
    parser.add_argument("--connector-root", help="已配置的秋招个人连接器目录")
    subparsers = parser.add_subparsers(dest="command", required=True)
    query = subparsers.add_parser("query-candidates", help="查询当前用户投递候选")
    query.add_argument("--limit", type=int, default=100)
    upsert = subparsers.add_parser("upsert-pending", help="幂等写入当前用户待确认收件箱")
    upsert.add_argument("--input", required=True, help="UTF-8 JSON 载荷文件")
    return parser


def run(
    argv: list[str] | None = None,
    *,
    client_factory: Callable[[Path], ConnectorClient] = load_connector_client,
    stdout: TextIO = sys.stdout,
    stderr: TextIO = sys.stderr,
) -> int:
    try:
        args = build_parser().parse_args(argv)
        root = find_connector_root(args.connector_root)
        client = client_factory(root)
        if args.command == "query-candidates":
            if not 1 <= args.limit <= 200:
                raise ValueError("limit 必须在 1 到 200 之间")
            result: dict[str, Any] = {
                "status": "ok",
                "items": client.query_candidates()[: args.limit],
            }
        else:
            input_path = Path(args.input).expanduser().resolve()
            payload = validate_pending_payload(
                json.loads(input_path.read_text(encoding="utf-8"))
            )
            response = client.upsert_pending(payload)
            result = {
                "status": "ok",
                "id": str(response.get("id") or ""),
                "created": bool(response.get("created")),
                "updated": bool(response.get("updated")),
                "preservedStatus": bool(response.get("preservedStatus")),
            }
            if not result["id"]:
                raise RuntimeError("待确认接口未返回记录 ID")
        stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
        return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError, RuntimeError) as exc:
        stderr.write(
            json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False)
            + "\n"
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(run())
