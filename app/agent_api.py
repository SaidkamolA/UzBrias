"""FastAPI-роутер LLM-агента инспектора: ``POST /agent/chat`` и потоковый ``POST /agent/chat/stream`` (SSE)."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import agent

router = APIRouter(prefix="/agent", tags=["Агент инспектора"])


class Message(BaseModel):
    role: Literal["user", "assistant"] = Field(description="Автор сообщения")
    content: str = Field(description="Текст сообщения")


class ChatRequest(BaseModel):
    messages: list[Message] = Field(
        min_length=1, description="История диалога; последнее сообщение — от пользователя",
        json_schema_extra={"example": [{"role": "user", "content": "Кто участвовал в MC-293439 и кто выиграл?"}]},
    )


class ToolCall(BaseModel):
    name: str = Field(description="Инструмент")
    input: dict[str, Any] = Field(description="Аргументы вызова")
    summary: str = Field(description="Краткий итог выполнения")


class ChatResponse(BaseModel):
    answer: str = Field(description="Ответ агента (markdown)")
    tool_calls: list[ToolCall] = Field(default_factory=list, description="Вызванные инструменты")
    sources: list[str] = Field(default_factory=list, description="Ссылки на протоколы и карточки лотов")
    model: str | None = Field(None, description="Модель Claude")
    usage: dict[str, int] | None = Field(None, description="Токены (включая кэш)")


def _prepare(req: ChatRequest) -> list[dict]:
    if req.messages[-1].role != "user":
        raise HTTPException(422, "Последнее сообщение должно быть от пользователя (role=user)")
    try:
        agent.ensure_ready()
    except agent.AgentConfigError as e:
        raise HTTPException(503, str(e)) from e
    return [m.model_dump() for m in req.messages]


def _api_error(e: Exception) -> HTTPException:
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        return HTTPException(500, f"{type(e).__name__}: {e}")
    if isinstance(e, anthropic.AuthenticationError):
        return HTTPException(503, "Ключ ANTHROPIC_API_KEY отклонён API")
    if isinstance(e, anthropic.RateLimitError):
        return HTTPException(429, "Превышен лимит запросов к Claude API, повторите позже")
    if isinstance(e, anthropic.APIStatusError):
        return HTTPException(502, f"Ошибка Claude API ({e.status_code}): {e.message}")
    if isinstance(e, anthropic.APIConnectionError):
        return HTTPException(502, "Нет соединения с Claude API")
    return HTTPException(500, f"{type(e).__name__}: {e}")


@router.post("/chat", response_model=ChatResponse, summary="Вопрос агенту инспектора",
             description="Агент отвечает по реальным закупкам (Shaffof Qurilish), вызывая инструменты над таблицами "
                         "`Uzbek_BRIAS_Data`. Каждое число подтверждается ссылкой на протокол/карточку лота. "
                         "Без `ANTHROPIC_API_KEY` возвращает 503 с пояснением.")
def chat(req: ChatRequest):
    messages = _prepare(req)
    try:
        return agent.chat(messages)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise _api_error(e) from e


@router.post("/chat/stream", summary="Вопрос агенту (поток SSE)",
             description="Server-Sent Events: `text` — фрагменты ответа, `tool_call` — выполненный инструмент, "
                         "`done` — итог в формате /agent/chat, `error` — ошибка.")
def chat_stream(req: ChatRequest):
    messages = _prepare(req)

    def events():
        try:
            for ev in agent.chat_stream(messages):
                kind = ev.pop("type")
                yield f"event: {kind}\ndata: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
        except Exception as e:  # noqa: BLE001
            err = _api_error(e) if not isinstance(e, ValueError) else HTTPException(422, str(e))
            yield f"event: error\ndata: {json.dumps({'status': err.status_code, 'detail': err.detail}, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/tools", summary="Описание инструментов агента")
def tools():
    return {"model": agent.model_name(), "tools": agent.TOOLS}
