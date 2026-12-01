from roster_agent.application.services.source_quote import quote_excerpt


def test_returns_none_for_empty_quotes() -> None:
    assert quote_excerpt(None) is None
    assert quote_excerpt("   \n\t ") is None


def test_collapses_whitespace_and_trims() -> None:
    assert quote_excerpt("  夜班\n至少\t3 个护士  ") == "夜班 至少 3 个护士"


def test_short_quote_is_unchanged() -> None:
    assert quote_excerpt("夜班至少 3 个护士") == "夜班至少 3 个护士"


def test_exactly_limit_is_not_truncated() -> None:
    text = "护" * 120
    assert quote_excerpt(text) == text


def test_long_quote_is_truncated_with_ellipsis() -> None:
    text = "护" * 121
    result = quote_excerpt(text)
    assert result is not None
    assert result == "护" * 120 + "…"


def test_redaction_placeholder_is_preserved() -> None:
    assert quote_excerpt("患者 [患者姓名] 的情况与排班无关") == "患者 [患者姓名] 的情况与排班无关"
