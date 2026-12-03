"""Чат инспектора на локальной модели: фейковый OpenAI-совместимый сервер (httpx.MockTransport), OFFLINE,
шаблонный режим при недоступной модели, классификатор намерений, get_stats, автопроверка фактов."""
import json
from pathlib import Path

import httpx
import pandas as pd
import pytest

from app import agent, agent_tools, grounding, intents, llm
from bidrig import uzbrias

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    out = tmp_path_factory.mktemp("art")
    uzbrias.build(out, root=FIX / "shaffof", registers=tmp_path_factory.mktemp("reg"))
    return out


@pytest.fixture
def env(monkeypatch, art):
    monkeypatch.setenv("BIDRIG_ARTIFACTS", str(art))
    monkeypatch.setenv("BIDRIG_DATA", str(FIX / "shaffof"))
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("BIDRIG_LLM_MODEL", "qwen3:8b")
    monkeypatch.setenv("BIDRIG_LLM_BACKEND", "local")
    monkeypatch.setenv("BIDRIG_OFFLINE", "1")
    monkeypatch.setenv("BIDRIG_GROUNDING", "1")
    monkeypatch.setenv("BIDRIG_LLM_WARMUP", "0")
    monkeypatch.delenv("UZBRIAS_PUBLIC_DEMO", raising=False)
    from app import data
    data._CACHE.clear()
    yield
    llm.set_transport(None)
    data._CACHE.clear()


def _server(replies: list[dict], seen: list[dict]):
    """Фейковый Ollama: /models и /chat/completions с заранее заданными ответами по очереди."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "qwen3:8b"}]})
        body = json.loads(request.content)
        seen.append(body)
        msg = replies[min(len(seen) - 1, len(replies) - 1)]
        return httpx.Response(200, json={"model": "qwen3:8b", "choices": [{"message": msg, "finish_reason": "stop"}],
                                         "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
    return httpx.MockTransport(handler)


def _start_price(tid: str) -> int:
    return int(agent_tools.store().tender(tid)["starting_price_uzs"])


def _fmt(x: int) -> str:
    return f"{x:,}".replace(",", " ")


def test_text_tool_call_think_and_grounding(env):
    seen: list[dict] = []
    first = {"role": "assistant", "content": "<think>надо найти лот</think>\n"
             '<tool_call>{"name": "get_lot", "arguments": {"tender_id": "T-5"}}</tool_call>'}
    price = _start_price("T-5")
    second = {"role": "assistant", "content": f"<think>считаю</think>Стартовая цена лота T-5 — {_fmt(price)} сум, "
                                              "а скидка составила 12 345 678 сум."}
    llm.set_transport(_server([first, second], seen))
    res = agent.chat([{"role": "user", "content": "Какая стартовая цена у лота T-5?"}])
    assert res["mode"] == "llm"
    assert [c["name"] for c in res["tool_calls"]] == ["get_lot"]
    assert "<think>" not in res["answer"] and "надо найти" not in res["answer"] and "считаю" not in res["answer"]
    assert "12 345 678" in res["unverified"]
    assert not any(str(price) in u.replace(" ", "") for u in res["unverified"])
    assert "Автопроверка" in res["answer"]
    tool_msg = seen[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and "T-5" in tool_msg["content"]
    assert seen[0]["tools"][0]["type"] == "function" and seen[0]["tool_choice"] == "auto"
    assert seen[0]["stream"] is False


def test_structured_tool_calls(env):
    seen: list[dict] = []
    first = {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "get_risk", "arguments": '{"tender_id": "T-5"}'}}]}
    second = {"role": "assistant", "content": "Лот T-5: сработали признаки A1, C7 и D5."}
    llm.set_transport(_server([first, second], seen))
    events = list(agent.chat_stream([{"role": "user", "content": "Почему лот T-5 в очереди?"}]))
    kinds = [e["type"] for e in events]
    assert "status" in kinds and kinds[-1] == "done"
    done = events[-1]
    assert done["mode"] == "llm" and done["tool_calls"][0]["name"] == "get_risk" and done["unverified"] == []
    assert any(e["type"] == "status" and "T-5" in e["text"] for e in events)
    assert seen[1]["messages"][-2]["tool_calls"][0]["function"]["name"] == "get_risk"


@pytest.mark.parametrize("url,ok", [
    ("http://127.0.0.1:11434/v1", True), ("http://192.168.1.5:11434/v1", True),
    ("http://100.101.102.103:11434/v1", True), ("http://localhost:11434/v1", True),
    ("http://10.0.0.5:8000/v1", True), ("http://[fd00::1]:11434/v1", True),
    ("https://8.8.8.8/v1", False), ("http://100.128.0.1:11434/v1", False)])
def test_offline_allows_only_internal(url, ok):
    assert llm.is_internal_url(url) == ok


def test_offline_blocks_external(env, monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "https://8.8.8.8/v1")
    sent: list = []
    llm.set_transport(httpx.MockTransport(lambda r: sent.append(r) or httpx.Response(200, json={})))
    with pytest.raises(llm.AgentConfigError):
        llm.complete([{"role": "user", "content": "x"}])
    assert sent == []                                   # запрос не отправлен
    res = agent.chat([{"role": "user", "content": "Кто участвовал в T-5 и кто выиграл?"}])
    assert res["mode"] == "templates"                   # чат всё равно отвечает


@pytest.mark.parametrize("exc", [httpx.ConnectError("нет связи"), httpx.ReadTimeout("долго")])
def test_unavailable_model_gives_template_answer(env, exc):
    def handler(request):
        raise exc
    llm.set_transport(httpx.MockTransport(handler))
    res = agent.chat([{"role": "user", "content": "Кто участвовал в T-5 и кто выиграл?"}])
    assert res["mode"] == "templates" and res["fallback_reason"]
    assert "T-5" in res["answer"] and res["tool_calls"][0]["name"] == "get_lot"


def test_server_error_gives_template_answer(env):
    llm.set_transport(httpx.MockTransport(lambda r: httpx.Response(503, text="busy")))
    res = agent.chat([{"role": "user", "content": "T-5 lotida kim qatnashgan va kim yutgan?"}])
    assert res["mode"] == "templates" and "Model mavjud emas" in res["answer"]


def test_templates_backend_does_not_call_model(env, monkeypatch):
    monkeypatch.setenv("BIDRIG_LLM_BACKEND", "templates")
    llm.set_transport(httpx.MockTransport(lambda r: pytest.fail("модель не должна вызываться")))
    res = agent.chat([{"role": "user", "content": "Какая завтра погода?"}])
    assert res["mode"] == "templates" and res["intent"] == "unknown" and "Например" in res["answer"]


@pytest.mark.parametrize("text,intent", [
    ("Почему лот SYN-000123 в очереди?", "explain_lot"),
    ("MC-312345 loti nima uchun navbatda?", "explain_lot"),
    ("Кто участвовал в SYN-000321 и кто выиграл?", "lot_participants"),
    ("SYN-000777 lotida kim g‘olib?", "lot_participants"),
    ("Расскажи о компании 912345678", "company_profile"),
    ("912345678 firmasi yana qayerda qatnashgan?", "company_profile"),
    ("Где вместе участвовали 912345678 и 987654321?", "company_pairs"),
    ("912345678 va 987654321 qayerda birga qatnashgan?", "company_pairs"),
    ("Самые частые пары у заказчика Yashil Vodiy", "top_pairs_customer"),
    ("Yashil Vodiy buyurtmachisida eng ko‘p birga qatnashgan juftlar", "top_pairs_customer"),
    ("Покажи срочные лоты в Самаркандской области", "search_lots"),
    ("Samarqand viloyatida shoshilinch lotlarni ko‘rsat", "search_lots"),
    ("Сколько лотов с 2 участниками по регионам за 2026 год?", "stats"),
    ("2026 yilda viloyatlar bo‘yicha 2 ishtirokchili lotlar soni", "stats"),
    ("Какие модели использует UzBrias и насколько они точны?", "methodology"),
    ("UzBrias qaysi modellardan foydalanadi va ular qanchalik aniq?", "methodology"),
    ("Как приготовить плов?", "unknown"),
    ("Ertaga ob-havo qanday?", "unknown"),
])
def test_intent_classifier(text, intent):
    assert intents.classify(text)[0] == intent


def test_extract_params():
    p = intents.extract("Сколько лотов с 2 участниками в Самаркандской области за 2026 год, лот syn-000748?")
    assert p["lots"] == ["SYN-000748"] and p["bidders"] == 2 and p["region"] == "Самарканд"
    assert p["date_from"] == p["date_to"] == "2026" and p["lang"] == "ru"
    assert intents.lang_of("SYN-000748 lotida kim g‘olib?") == "uz"


def test_get_stats_count_by_region_matches_pandas(env):
    res = agent_tools.get_stats("count", "region")
    got = {r["group"]: r["value"] for r in res["rows"]}
    t = agent_tools.store().tenders
    want = t["region"].fillna("нет данных").value_counts().to_dict()
    assert got == want and res["n_lots"] == len(t)
    two = agent_tools.get_stats("count", None, {"max_bidders": 2})
    assert two["rows"][0]["value"] == int((pd.to_numeric(t["n_bidders"], errors="coerce") <= 2).sum())
    with pytest.raises(agent_tools.ToolError):
        agent_tools.get_stats("drop table", None)


def test_tools_on_current_scale(env):
    lot = agent_tools.get_lot("T-5")
    sc = lot["score"]
    assert lot["found"] and sc["score_1_before_signing"] == 20 and sc["score_2_after_signing"] == 45
    assert {f["id"] for f in sc["fired"]} >= {"A1", "C7", "D5", "B3", "B5"}
    assert sc["coverage"].startswith("посчитано") and sc["ml"]["id"] == "C9"
    m = agent_tools.get_methodology()
    assert len(m["checks"]) == 18 and [lv["min_score"] for lv in m["levels"]] == [60, 40, 20, 0]


def test_grounding_rules():
    src = [{"start": 7_790_000, "win": 7_400_000, "inn": "912345678", "lot": "SYN-000748"}]
    ok = "Лот SYN-000748: 7 790 000 сум, победитель 912345678, экономия 390 000 сум, в 2026 году."
    assert grounding.check(ok, src) == []
    bad = "Лот SYN-000999 и 1 234 567 сум, ИНН 987654321."
    assert grounding.check(bad, src) == ["SYN-000999", "1 234 567", "987654321"]


def test_logs_have_no_tool_payload(env, caplog):
    caplog.set_level("INFO", logger="uzbrias.agent")
    agent_tools.run_tool("get_lot", {"tender_id": "T-5"})
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "tool=get_lot" in text and "300000001" not in text


def test_status_endpoint(env):
    llm.set_transport(_server([{"role": "assistant", "content": "да"}], []))
    from fastapi.testclient import TestClient

    from app.api import app
    s = TestClient(app).get("/agent/status").json()
    assert s["available"] is True and s["mode"] == "local" and s["model"] == "qwen3:8b"
    assert s["offline"] is True and s["grounding"] is True and s["classifier_loaded"] is True
