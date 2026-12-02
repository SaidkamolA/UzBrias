"""The inspector agent runs on a local model only (OpenAI-compatible server: Ollama, LM Studio, vLLM)."""
import pytest

from app import agent


@pytest.mark.parametrize("url,ok", [
    ("http://localhost:11434/v1", True), ("http://127.0.0.1:1234/v1", True), ("http://192.168.1.20:11434/v1", True),
    ("http://10.0.0.5:8000/v1", True), ("http://100.101.1.2:11434/v1", True), ("http://server.local:11434/v1", True),
    ("https://8.8.8.8/v1", False)])
def test_only_local_network(url, ok):
    assert agent._is_local(url) == ok


def test_remote_url_is_refused(monkeypatch):
    monkeypatch.setenv("BIDRIG_LLM_URL", "https://8.8.8.8/v1")
    monkeypatch.delenv("BIDRIG_LLM_ALLOW_REMOTE", raising=False)
    with pytest.raises(agent.AgentConfigError, match="не локальная сеть"):
        agent.ensure_ready()


def test_thinking_is_hidden():
    h = agent._HideThinking()
    out = "".join(h.feed(x) for x in ["Ja", "vob <thi", "nk>secret</th", "ink> tayyor"])
    assert out == "Javob  tayyor"


def test_tool_loop(monkeypatch, tmp_path):
    """The model asks for get_lot, gets the table rows back, then answers."""
    from bidrig import synthetic
    synthetic.build(tmp_path)                       # the lot and bid tables the agent reads (CI has no artifacts)
    monkeypatch.setenv("BIDRIG_REAL_DATA", str(tmp_path))
    agent.store.cache_clear()
    seen = []

    def fake_turn(history):
        seen.append([m["role"] for m in history])
        if len(seen) == 1:
            yield {"final": "", "finish": "tool_calls", "usage": {"prompt_tokens": 10, "completion_tokens": 2},
                   "tool_calls": [{"id": "c1", "name": "get_lot", "args": '{"tender_id": "SYN-001335"}'}]}
        else:
            assert history[-1]["role"] == "tool" and "917665995" in history[-1]["content"]
            yield {"text": "Golib 917665995."}
            yield {"final": "Golib 917665995.", "finish": "stop", "usage": {}, "tool_calls": []}

    monkeypatch.setattr(agent, "ensure_ready", lambda: None)
    monkeypatch.setattr(agent, "_stream_turn", fake_turn)
    monkeypatch.setenv("BIDRIG_LLM_MODEL", "test-model")
    res = agent.chat([{"role": "user", "content": "SYN-001335 kim yutgan?"}])
    assert res["answer"] == "Golib 917665995." and res["tool_calls"][0]["name"] == "get_lot"
    assert seen[0][0] == "system" and seen[1][-2:] == ["assistant", "tool"]
    agent.store.cache_clear()
