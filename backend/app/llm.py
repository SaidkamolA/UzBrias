"""Клиент локальной языковой модели: Ollama (или другой OpenAI-совместимый сервер) на ПК команды.

Облачных API нет. Модель работает на домашнем ПК и доступна ноутбуку через Tailscale (100.x.x.x).
Все настройки — переменные окружения (или файл backend/.env, он в .gitignore; образец — backend/.env.example):

  LOCAL_LLM_BASE_URL      адрес сервера, по умолчанию http://127.0.0.1:11434/v1 (Ollama)
  BIDRIG_LLM_MODEL        модель, по умолчанию qwen3:8b; если её нет на сервере — берётся первая из списка
  LOCAL_LLM_API_KEY       ключ, если сервер его требует (Ollama не требует)
  BIDRIG_LLM_TEMPERATURE  0.1
  LOCAL_LLM_TIMEOUT       180 (секунд на один ответ модели)
  LOCAL_LLM_MAX_TOKENS    2048
  BIDRIG_LLM_THINK        0 — добавлять /no_think (Qwen3 отвечает быстрее); 1 — разрешить рассуждения
  BIDRIG_LLM_BACKEND      local (по умолчанию) или templates (без модели)
  BIDRIG_OFFLINE          1 — адрес модели должен быть внутренним (localhost, частные сети, Tailscale 100.64.0.0/10)
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator
from urllib.parse import urlparse

import httpx

ROOT = Path(__file__).resolve().parents[2]
log = logging.getLogger("uzbrias.llm")

DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "qwen3:8b"


class AgentConfigError(RuntimeError):
    """Модель нельзя вызывать: адрес вне внутренней сети при BIDRIG_OFFLINE=1."""


class LLMUnavailable(RuntimeError):
    """Модель недоступна (нет связи, таймаут, ошибка 5xx) — чат переходит в шаблонный режим."""


class LLMError(RuntimeError):
    """Сервер модели ответил ошибкой запроса (4xx)."""


# --------------------------------------------------------------------------------------- настройки

def load_dotenv(path: Path | None = None) -> None:
    """KEY=VALUE из .env; уже заданные переменные окружения не перезаписываются."""
    if path is None:
        # backend/.env; старое место (корень репозитория) тоже читается
        path = next((p for p in (ROOT / "backend" / ".env", ROOT / ".env") if p.exists()), ROOT / "backend" / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_dotenv()


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Config:
    base_url: str
    model: str
    api_key: str | None
    temperature: float
    timeout: float
    max_tokens: int
    think: bool
    backend: str
    offline: bool

    @property
    def public_url(self) -> str:
        """Адрес без ключа и логина — для статуса и логов."""
        u = urlparse(self.base_url)
        host = u.hostname or ""
        return f"{u.scheme}://{host}{f':{u.port}' if u.port else ''}{u.path}"


def config() -> Config:
    backend = os.environ.get("BIDRIG_LLM_BACKEND", "local").strip().lower()
    return Config(
        base_url=os.environ.get("LOCAL_LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
        model=os.environ.get("BIDRIG_LLM_MODEL", DEFAULT_MODEL).strip(),
        api_key=os.environ.get("LOCAL_LLM_API_KEY") or None,
        temperature=float(os.environ.get("BIDRIG_LLM_TEMPERATURE", "0.1")),
        timeout=float(os.environ.get("LOCAL_LLM_TIMEOUT", "180")),
        max_tokens=int(os.environ.get("LOCAL_LLM_MAX_TOKENS", "2048")),
        think=_flag("BIDRIG_LLM_THINK", "0"),
        backend=backend if backend in ("local", "templates") else "local",
        offline=_flag("BIDRIG_OFFLINE", "1"),
    )


# --------------------------------------------------------------------------------------- защита: только внутренняя сеть

INTERNAL_NETS = [ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10",  # 100.64/10 — Tailscale
    "::1/128", "fc00::/7")]


def is_internal_ip(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr.split("%")[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in net for net in INTERNAL_NETS if net.version == ip.version)


def resolve_host(host: str) -> list[str]:
    try:
        return sorted({i[4][0] for i in socket.getaddrinfo(host, None)})
    except OSError:
        return []


def is_internal_url(url: str) -> bool:
    """Все адреса, в которые резолвится хост, внутренние (localhost, частные сети, Tailscale)."""
    host = urlparse(url).hostname or ""
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return is_internal_ip(str(ipaddress.ip_address(host)))
    except ValueError:
        pass
    addrs = resolve_host(host)
    return bool(addrs) and all(is_internal_ip(a) for a in addrs)


def check_offline(cfg: Config | None = None) -> None:
    """BIDRIG_OFFLINE=1: адрес модели должен быть внутренним, иначе запрос не отправляется."""
    cfg = cfg or config()
    if cfg.offline and not is_internal_url(cfg.base_url):
        raise AgentConfigError(
            f"Адрес модели {cfg.public_url} не во внутренней сети. При BIDRIG_OFFLINE=1 разрешены только localhost, "
            "частные сети и Tailscale (100.64.0.0/10): данные закупок не уходят в интернет-сервисы.")


# --------------------------------------------------------------------------------------- HTTP

_transport: httpx.BaseTransport | None = None   # тесты подставляют httpx.MockTransport


def set_transport(transport: httpx.BaseTransport | None) -> None:
    global _transport
    _transport = transport
    _MODEL_CACHE.clear()
    _STATUS_CACHE.clear()


def _client(timeout: float) -> httpx.Client:
    cfg = config()
    headers = {"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {}
    # trust_env=False: системный прокси не используется, запрос идёт напрямую на ПК команды
    return httpx.Client(trust_env=False, timeout=httpx.Timeout(timeout, connect=min(timeout, 10)),
                        headers=headers, transport=_transport)


def _unavailable(e: Exception, cfg: Config) -> LLMUnavailable:
    if isinstance(e, httpx.TimeoutException):
        return LLMUnavailable(f"Модель не ответила за {cfg.timeout:.0f} с ({cfg.public_url})")
    return LLMUnavailable(f"Нет связи с моделью {cfg.public_url}: {type(e).__name__}")


def list_models(timeout: float = 3.0) -> list[str]:
    """GET /v1/models — список моделей на сервере."""
    cfg = config()
    check_offline(cfg)
    try:
        with _client(timeout) as c:
            r = c.get(f"{cfg.base_url}/models")
    except httpx.HTTPError as e:
        raise _unavailable(e, cfg) from e
    if r.status_code >= 500:
        raise LLMUnavailable(f"Сервер модели ответил {r.status_code}")
    if r.status_code >= 400:
        raise LLMError(f"Сервер модели ответил {r.status_code}: {r.text[:200]}")
    return [m.get("id") for m in r.json().get("data", []) if m.get("id")]


_MODEL_CACHE: dict[str, str] = {}


def resolve_model() -> str:
    """Модель из BIDRIG_LLM_MODEL; если её нет на сервере — первая из списка (с записью в лог)."""
    cfg = config()
    key = f"{cfg.base_url}|{cfg.model}"
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    try:
        ids = [m for m in list_models() if "embed" not in m.lower()]
    except (LLMUnavailable, LLMError):
        return cfg.model          # не кэшируем: сервер мог ещё не запуститься
    model = cfg.model
    if ids and cfg.model not in ids:
        model = ids[0]
        log.warning("Модели %s нет на сервере %s, беру %s", cfg.model, cfg.public_url, model)
    _MODEL_CACHE[key] = model
    return model


# --------------------------------------------------------------------------------------- разбор ответа

THINK_RE = re.compile(r"<think>.*?(</think>|$)", re.S | re.I)
TOOL_CALL_RE = re.compile(r"<tool_call>\s*(.*?)\s*(</tool_call>|$)", re.S | re.I)


def strip_think(text: str | None) -> str:
    """Убирает рассуждения <think>…</think> (Qwen3, DeepSeek-R1)."""
    return THINK_RE.sub("", text or "").strip()


def _json_loose(s: str) -> dict | None:
    s = s.strip().strip("`").removeprefix("json").strip()
    try:
        v = json.loads(s)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, re.S)
        if not m:
            return None
        try:
            v = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return v if isinstance(v, dict) else None


def parse_text_tool_calls(text: str) -> tuple[str, list[dict]]:
    """Вызовы, которые модель написала текстом: <tool_call>{"name": …, "arguments": …}</tool_call>."""
    calls = []
    for m in TOOL_CALL_RE.finditer(text):
        obj = _json_loose(m.group(1))
        if obj and obj.get("name"):
            args = obj.get("arguments", obj.get("parameters", {}))
            if isinstance(args, str):
                args = _json_loose(args) or {}
            calls.append({"id": f"call_{uuid.uuid4().hex[:8]}", "name": str(obj["name"]), "arguments": args})
    return TOOL_CALL_RE.sub("", text).strip(), calls


def _parse_args(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    v = _json_loose(str(raw))
    return v if v is not None else {"_raw": str(raw)[:200]}


# --------------------------------------------------------------------------------------- вызов модели

def complete(messages: list[dict], tools: list[dict] | None = None, max_tokens: int | None = None) -> dict:
    """Один ответ модели (без потока). Возвращает {content, tool_calls, usage, finish, model, elapsed_ms}.

    LLMUnavailable — нет связи, таймаут или 5xx; AgentConfigError — адрес не внутренний.
    """
    cfg = config()
    check_offline(cfg)
    model = resolve_model()
    payload: dict = {"model": model, "messages": messages, "stream": False, "temperature": cfg.temperature,
                     "max_tokens": max_tokens or cfg.max_tokens}
    if not cfg.think:
        # Ollama (OpenAI-совместимый API) отключает рассуждения Qwen3 только так; /no_think в промпте — для других
        # серверов. Проверено на Ollama 0.40: ответ «да» за 1,3 с вместо ~50 с с рассуждениями.
        payload["reasoning_effort"] = "none"
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    t0 = time.perf_counter()
    try:
        with _client(cfg.timeout) as c:
            r = c.post(f"{cfg.base_url}/chat/completions", json=payload)
    except httpx.HTTPError as e:
        raise _unavailable(e, cfg) from e
    if r.status_code >= 500:
        raise LLMUnavailable(f"Сервер модели ответил {r.status_code}")
    if r.status_code >= 400:
        raise LLMError(f"Сервер модели ответил {r.status_code}: {r.text[:300]}")
    try:
        data = r.json()
        choice = (data.get("choices") or [{}])[0]
    except ValueError as e:
        raise LLMUnavailable("Сервер модели вернул не JSON") from e
    msg = choice.get("message") or {}
    text = strip_think(msg.get("content"))
    calls = [{"id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
              "name": (tc.get("function") or {}).get("name", ""),
              "arguments": _parse_args((tc.get("function") or {}).get("arguments"))}
             for tc in msg.get("tool_calls") or [] if (tc.get("function") or {}).get("name")]
    if not calls and "<tool_call>" in text.lower():
        text, calls = parse_text_tool_calls(text)
    return {"content": text, "tool_calls": calls, "usage": data.get("usage") or {},
            "finish": choice.get("finish_reason"), "model": data.get("model") or model,
            "elapsed_ms": int((time.perf_counter() - t0) * 1000)}


STREAM = _flag("BIDRIG_LLM_STREAM", "1")   # 0 — чат ждёт ответ модели целиком, как раньше
_TAGS = ("<think", "<tool_call")


def complete_stream(messages: list[dict], tools: list[dict] | None = None,
                    max_tokens: int | None = None) -> Iterator[tuple[str, object]]:
    """То же, что `complete`, но потоком: ("delta", кусок текста)… затем ("result", dict как у complete).

    Куски отдаются, только пока ответ похож на обычный текст: рассуждения <think> и вызовы инструментов
    (поле tool_calls или текст <tool_call>) наружу не идут. Итог в "result" разобран так же, как в complete.
    Если сервер ответил не потоком, а обычным JSON, он разбирается как ответ complete.
    """
    cfg = config()
    check_offline(cfg)
    model = resolve_model()
    payload: dict = {"model": model, "messages": messages, "stream": True, "temperature": cfg.temperature,
                     "max_tokens": max_tokens or cfg.max_tokens, "stream_options": {"include_usage": True}}
    if not cfg.think:
        payload["reasoning_effort"] = "none"
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    t0 = time.perf_counter()
    raw = ""                       # весь текст ответа как есть
    shown = 0                      # сколько символов raw уже отдано наружу
    visible = True                 # False — пошли рассуждения или вызов инструмента: больше не показываем
    calls: dict[int, dict] = {}    # tool_calls по индексу: аргументы приходят кусками
    usage: dict = {}
    finish = None
    model_out = model
    try:
        with _client(cfg.timeout) as c, c.stream("POST", f"{cfg.base_url}/chat/completions", json=payload) as r:
            if r.status_code >= 500:
                raise LLMUnavailable(f"Сервер модели ответил {r.status_code}")
            if r.status_code >= 400:
                r.read()
                raise LLMError(f"Сервер модели ответил {r.status_code}: {r.text[:300]}")
            if "text/event-stream" not in r.headers.get("content-type", ""):
                r.read()
                try:
                    data = r.json()
                except ValueError as e:
                    raise LLMUnavailable("Сервер модели вернул не JSON") from e
                choice = (data.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                raw = msg.get("content") or ""
                for i, tc in enumerate(msg.get("tool_calls") or []):
                    fn = tc.get("function") or {}
                    calls[i] = {"id": tc.get("id"), "name": fn.get("name") or "", "args": fn.get("arguments") or ""}
                usage = data.get("usage") or {}
                finish = choice.get("finish_reason")
                model_out = data.get("model") or model
            else:
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        data = json.loads(chunk)
                    except ValueError:
                        continue
                    if data.get("usage"):
                        usage = data["usage"]
                    model_out = data.get("model") or model_out
                    for choice in data.get("choices") or []:
                        finish = choice.get("finish_reason") or finish
                        delta = choice.get("delta") or {}
                        for tc in delta.get("tool_calls") or []:
                            visible = False
                            slot = calls.setdefault(tc.get("index", len(calls)), {"id": None, "name": "", "args": ""})
                            fn = tc.get("function") or {}
                            slot["id"] = tc.get("id") or slot["id"]
                            slot["name"] += fn.get("name") or ""
                            a = fn.get("arguments")
                            slot["args"] += a if isinstance(a, str) else (json.dumps(a, ensure_ascii=False) if a else "")
                        piece = delta.get("content") or ""
                        if not piece:
                            continue
                        raw += piece
                        if not visible:
                            continue
                        head = raw.lstrip().lower()
                        if any(head.startswith(t) for t in _TAGS) or "<tool_call" in raw.lower():
                            visible = False
                            continue
                        if any(t.startswith(head) for t in _TAGS):
                            continue      # пока только «<», «<th»…: ждём, тег это или текст
                        yield "delta", raw[shown:]
                        shown = len(raw)
    except httpx.HTTPError as e:
        raise _unavailable(e, cfg) from e
    text = strip_think(raw)
    out_calls = [{"id": s["id"] or f"call_{uuid.uuid4().hex[:8]}", "name": s["name"], "arguments": _parse_args(s["args"])}
                 for _, s in sorted(calls.items()) if s["name"]]
    if not out_calls and "<tool_call>" in text.lower():
        text, out_calls = parse_text_tool_calls(text)
    yield "result", {"content": text, "tool_calls": out_calls, "usage": usage, "finish": finish, "model": model_out,
                     "elapsed_ms": int((time.perf_counter() - t0) * 1000), "streamed": shown > 0}


def system_suffix() -> str:
    """Qwen3: /no_think в системном промпте отключает рассуждения (ответ быстрее)."""
    return "" if config().think else "\n/no_think"


# --------------------------------------------------------------------------------------- статус и прогрев

_STATUS_CACHE: dict[tuple, tuple[float, dict]] = {}
STATUS_TTL = float(os.environ.get("BIDRIG_LLM_STATUS_TTL", "15"))


def server_status() -> dict:
    """Доступна ли модель: GET /v1/models с таймаутом 3 с. Ключ и логин в адрес не попадают.
    Ответ кэшируется на STATUS_TTL секунд: веб-интерфейс опрашивает статус постоянно, а недоступный
    сервер модели держал каждый запрос до 3 с."""
    cfg = config()
    key = (cfg.backend, cfg.base_url, cfg.model, cfg.offline)
    hit = _STATUS_CACHE.get(key)
    if hit and time.monotonic() - hit[0] < STATUS_TTL:
        return dict(hit[1])
    out = _server_status(cfg)
    _STATUS_CACHE[key] = (time.monotonic(), out)
    return dict(out)


def _server_status(cfg: Config) -> dict:
    out = {"backend": cfg.backend, "base_url": cfg.public_url, "model": cfg.model, "offline": cfg.offline,
           "available": False, "models": [], "latency_ms": None, "error": None}
    if cfg.backend == "templates":
        return out
    t0 = time.perf_counter()
    try:
        ids = list_models(timeout=3.0)
    except (AgentConfigError, LLMUnavailable, LLMError) as e:
        out["error"] = str(e)
        return out
    out["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    out["available"] = True
    out["models"] = ids
    out["model_present"] = cfg.model in ids
    out["model"] = resolve_model()
    return out


def warmup_async() -> threading.Thread | None:
    """Короткий запрос в фоне при старте бэкенда: модель загружается в память до первого вопроса."""
    if config().backend == "templates" or os.environ.get("BIDRIG_LLM_WARMUP", "1") == "0":
        return None

    def run():
        try:
            t0 = time.perf_counter()
            complete([{"role": "system", "content": "Ответь одним словом." + system_suffix()},
                      {"role": "user", "content": "Готов?"}], max_tokens=8)
            log.info("Модель прогрета за %.1f с", time.perf_counter() - t0)
        except Exception as e:  # noqa: BLE001 — прогрев не должен мешать запуску
            log.info("Прогрев модели пропущен: %s", e)

    th = threading.Thread(target=run, name="llm-warmup", daemon=True)
    th.start()
    return th
