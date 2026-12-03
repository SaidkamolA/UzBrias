"""Справочник чата: проверки, статьи закона, процедуры — без языковой модели."""
import pytest

from bidrig import rules
from app import agent_tools, knowledge
from app.intents import templates


def test_every_check_has_a_card():
    for cid in rules.CHECKS:
        c = knowledge.check_card(cid)
        assert c["law"] == rules.CHECKS[cid].law
        for lang in ("ru", "uz"):
            assert c["threshold"][lang] and c["why"][lang] and c["verify"][lang]


@pytest.mark.parametrize("q,first", [
    ("Что такое проверка A3?", "A3"), ("c1 nima?", "C1"), ("Что значит C9?", "ml"),
    ("Сколько дней даётся на подачу заявок, какой способ закупки?", "methods"),
    ("Какие законы в основе проверок?", "laws"), ("Субподряд проигравшего — это риск?", "C4"),
])
def test_search(q, first):
    assert knowledge.search(q)[0]["id"] == first


def test_thresholds_follow_rules():
    assert str(rules.MIN_WORKING_DAYS["tender"]) in knowledge.check_card("A3")["threshold"]["ru"]
    assert f"{rules.C7_MINUTES} минут" in knowledge.check_card("C7")["threshold"]["ru"]


def test_tool_registered():
    assert "get_knowledge" in {t["name"] for t in agent_tools.TOOLS}
    res = agent_tools.run_tool("get_knowledge", {"query": "", "check_id": "b3"})
    assert res["cards"][0]["id"] == "B3" and res["sources"] == ["/how"]


@pytest.mark.parametrize("q,lang", [
    ("Что такое проверка A3 и какая статья?", "ru"), ("Qanday xarid usullari bor?", "uz"),
    ("B4 belgisi qaysi qonun moddasiga asoslangan?", "uz"),
    ("Сколько рабочих дней даётся на подачу заявок на конкурсе?", "ru"),
])
def test_template_answers_law_questions(q, lang):
    r = templates.answer(q)
    assert r["intent"] == "law" and r["lang"] == lang
    assert "lex.uz" in r["answer"] and r["tool_calls"][0]["name"] == "get_knowledge"


def test_llm_mode_answers_law_from_knowledge(monkeypatch):
    """Вопрос о законе не уходит в локальную модель: ответ из справочника, даже в режиме local."""
    from app import agent, llm

    class Cfg:
        backend = "local"

    def boom(*a, **k):
        raise AssertionError("модель не должна вызываться")
    monkeypatch.setattr(llm, "config", lambda: Cfg())
    monkeypatch.setattr(llm, "complete", boom)
    r = agent.chat([{"role": "user", "content": "Qanday xarid usullari bor?"}])
    assert r["mode"] == "templates" and r["intent"] == "law" and "lex.uz" in r["answer"]
