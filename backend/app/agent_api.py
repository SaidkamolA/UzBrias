"""FastAPI-роутер чата инспектора: `/agent/status`, `/agent/chat`, `/agent/chat/stream` (SSE), `/agent/tools`."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import agent

router = APIRouter(prefix="/agent", tags=["Чат инспектора"])


class Message(BaseModel):
    role: Literal["user", "assistant"] = Field(description="Автор сообщения")
    content: str = Field(description="Текст сообщения", max_length=4000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(
        min_length=1, description="История диалога; последнее сообщение — от пользователя",
        json_schema_extra={"example": [{"role": "user", "content": "Кто участвовал в SYN-000748 и кто выиграл?"}]},
    )


class ToolCall(BaseModel):
    name: str = Field(description="Инструмент")
    input: dict[str, Any] = Field(description="Аргументы вызова")
    summary: str = Field(description="Краткий итог выполнения")


class ChatResponse(BaseModel):
    answer: str = Field(description="Ответ (markdown)")
    tool_calls: list[ToolCall] = Field(default_factory=list, description="Вызванные инструменты")
    sources: list[str] = Field(default_factory=list, description="Ссылки на протоколы и карточки лотов")
    model: str | None = Field(None, description="Локальная модель (в шаблонном режиме — null)")
    mode: Literal["llm", "templates"] = Field(description="llm — ответила модель; templates — шаблонный режим")
    unverified: list[str] = Field(default_factory=list, description="Значения, не найденные в данных (автопроверка)")
    elapsed_ms: int = Field(description="Время ответа, мс")
    usage: dict[str, int] | None = Field(None, description="Токены")
    intent: str | None = Field(None, description="Намерение (шаблонный режим)")
    fallback_reason: str | None = Field(None, description="Почему ответ в шаблонном режиме, если модель не ответила")


def _messages(req: ChatRequest) -> list[dict]:
    if req.messages[-1].role != "user":
        raise HTTPException(422, "Последнее сообщение должно быть от пользователя (role=user)")
    return [m.model_dump() for m in req.messages]


@router.get("/status", summary="Состояние чата",
            description="Режим (local / templates), модель, адрес сервера модели без ключа, доступна ли модель "
                        "(GET /v1/models, таймаут 3 с), время ответа, OFFLINE и GROUNDING, загружен ли классификатор.")
def status():
    return agent.status()


@router.post("/chat", response_model=ChatResponse, summary="Вопрос в чат инспектора",
             description="Отвечает локальная модель (Ollama на ПК команды) с инструментами над данными UzBrias. "
                         "Если модель недоступна — шаблонный режим (`mode=templates`), без ошибки.")
def chat(req: ChatRequest):
    try:
        return agent.chat(_messages(req))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/chat/stream", summary="Вопрос в чат (поток SSE)",
             description="Server-Sent Events: `status` — что сейчас делается, `tool_call` — выполненный инструмент, "
                         "`text` — ответ, `done` — итог в формате /agent/chat, `error` — ошибка.")
def chat_stream(req: ChatRequest):
    messages = _messages(req)

    def events():
        try:
            for ev in agent.chat_stream(messages):
                kind = ev.pop("type")
                yield f"event: {kind}\ndata: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
        except Exception as e:  # noqa: BLE001 — до клиента доходит событие error, а не обрыв
            status = 422 if isinstance(e, ValueError) else 500
            detail = json.dumps({"status": status, "detail": f"{type(e).__name__}: {e}"}, ensure_ascii=False)
            yield f"event: error\ndata: {detail}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/explain-prompt/{tender_id}", summary="Готовый вопрос «Объяснить лот» для чата")
def explain_prompt(tender_id: str, lang: Literal["ru", "uz"] = "ru"):
    return {"prompt": agent.explain_prompt(tender_id, lang)}


@router.get("/tools", summary="Инструменты чата")
def tools():
    return {"tools": agent.TOOLS}
