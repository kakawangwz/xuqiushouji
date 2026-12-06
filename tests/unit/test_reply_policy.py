from roster_agent.application.services.reply_policy import ReplyMode, ReplyPolicy


def test_listen_intent_always_suppresses() -> None:
    policy = ReplyPolicy()
    assert policy.resolve("COLLECTING", frozenset({"LISTEN"})) is ReplyMode.NONE
    assert policy.resolve("LISTENING", frozenset({"LISTEN", "REPORT"})) is ReplyMode.NONE


def test_listening_suppresses_except_report_or_resume() -> None:
    policy = ReplyPolicy()
    assert policy.resolve("LISTENING", frozenset({"ADD_REQUIREMENT"})) is ReplyMode.NONE
    assert policy.resolve("PAUSED", frozenset({"OFF_TOPIC"})) is ReplyMode.NONE
    assert policy.resolve("LISTENING", frozenset({"REPORT"})) is ReplyMode.SUBSTANTIVE_LLM
    assert policy.resolve("LISTENING", frozenset({"RESUME"})) is ReplyMode.SUBSTANTIVE_LLM


def test_privacy_stays_deterministic() -> None:
    assert ReplyPolicy().resolve("COLLECTING", frozenset({"SENSITIVE_PRIVACY"})) is ReplyMode.SAFETY_FIXED


def test_question_and_redirect_modes() -> None:
    policy = ReplyPolicy()
    assert policy.resolve("COLLECTING", frozenset({"ASK_QUESTION"})) is ReplyMode.ASK_QUESTION_LLM
    assert policy.resolve("COLLECTING", frozenset({"OFF_TOPIC"})) is ReplyMode.REDIRECT_LLM
    assert policy.resolve("COLLECTING", frozenset({"OUT_OF_SCOPE"})) is ReplyMode.REDIRECT_LLM


def test_substantive_default() -> None:
    assert ReplyPolicy().resolve("COLLECTING", frozenset({"ADD_REQUIREMENT"})) is ReplyMode.SUBSTANTIVE_LLM


def test_redirect_escalation_threshold() -> None:
    assert ReplyPolicy.escalate_redirect(1) is False
    assert ReplyPolicy.escalate_redirect(2) is True
    assert ReplyPolicy.escalate_redirect(3) is True


def test_closed_session_suppresses_reply() -> None:
    assert ReplyPolicy().resolve("CLOSED", frozenset({"ADD_REQUIREMENT"})) is ReplyMode.NONE


def test_listening_privacy_is_suppressed_and_never_calls_reply_llm() -> None:
    policy = ReplyPolicy()
    assert policy.resolve("LISTENING", frozenset({"SENSITIVE_PRIVACY"})) is ReplyMode.NONE
    assert policy.resolve("LISTENING", frozenset({"SENSITIVE_PRIVACY", "REPORT"})) is ReplyMode.NONE
