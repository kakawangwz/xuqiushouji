from roster_agent.infrastructure.privacy.dlp import DLPGuard
from roster_agent.infrastructure.privacy.reply_scanner import DLPReplyTextScanner


def test_safe_reply_is_returned_unchanged() -> None:
    scanner = DLPReplyTextScanner(DLPGuard())

    result = scanner.scan("请补充夜班人数与班次安排。")

    assert result.status == "SAFE"
    assert result.text == "请补充夜班人数与班次安排。"


def test_redactable_reply_is_redacted() -> None:
    scanner = DLPReplyTextScanner(DLPGuard())

    result = scanner.scan("联系电话 13800138000，请补充夜班人数。")

    assert result.status == "REDACTED"
    assert "13800138000" not in result.text
    assert "[手机号]" in result.text


def test_prohibited_reply_is_blocked() -> None:
    scanner = DLPReplyTextScanner(DLPGuard())

    result = scanner.scan("诊断：高血压，建议继续治疗。")

    assert result.status == "BLOCKED"
    assert result.text == ""
