"""Static UI contract for the simplified resume assistant entry points."""

from pathlib import Path


def test_resume_assistant_has_only_two_top_level_entries():
    template = Path("app/templates/_personal_resume_assistant.html").read_text(encoding="utf-8")
    buttons = [line for line in template.splitlines() if "data-assistant-mode=" in line]
    assert len(buttons) == 2
    assert "模拟面试" in buttons[0]
    assert "简历分析" in buttons[1]
    assert "练一练" not in template
    assert "简历优化" not in template


def test_resume_assistant_defaults_to_mock_mode():
    script = Path("app/static/js/personal_resume_assistant.js").read_text(encoding="utf-8")
    assert "let mode = 'mock'" in script
    assert "switchMode(mode);" in script
    assert "resume-audit-sample" in script
    assert "[示范改进（仅作参考）]" in script
    assert "addMockPending('正在分析回答…')" in script
    assert "scrollMockToBottom" in script
    assert "event.stage !== 'analyzing'" in script
    assert "当前没有足够的可验证技术证据" in script
    assert "loadMockHistory" in script
