"""LLM access for every agent, through any OpenAI-compatible endpoint.

The assignment allows only free LLMs, so the default is a local Ollama server
(http://localhost:11434/v1). Groq, Gemini and Together.ai expose the same API, so
switching provider is a change of LLM_BASE_URL / model names in backend/.env.

* `structured()` returns a validated Pydantic object. It asks for JSON-schema
  structured output; models that only support JSON mode get the schema in the
  prompt instead. Invalid JSON is retried once with the validation error.
* `chat()` is the tool-calling call used by the Tool and ReAct agents.
* Token usage is accumulated per request (a context variable) for the evaluation.
"""

from __future__ import annotations

import contextvars
import json
import threading
from dataclasses import dataclass, field
from typing import Any, TypeVar

import openai
from pydantic import BaseModel, ValidationError

from . import config

T = TypeVar("T", bound=BaseModel)

_client: openai.OpenAI | None = None
_client_lock = threading.Lock()
# Models found not to accept response_format=json_schema fall back to JSON mode.
_json_mode_only: set[str] = set()


class LLMError(RuntimeError):
    """The model returned output that could not be used (e.g. invalid JSON twice)."""


def client() -> openai.OpenAI:
    global _client
    with _client_lock:
        if _client is None:
            if not config.LLM_API_KEY:
                raise LLMError("No LLM API key configured for a hosted endpoint. Set LLM_API_KEY in backend/.env.")
            # Hosted free tiers rate-limit; the SDK backs off and retries 429s.
            _client = openai.OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL, max_retries=4, timeout=config.LLM_TIMEOUT_S)
        return _client


# --------------------------------------------------------------- usage
@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    by_agent: dict[str, int] = field(default_factory=dict)
    models: set[str] = field(default_factory=set)

    def add(self, agent: str, usage: Any, model: str) -> None:
        self.calls += 1
        self.input_tokens += getattr(usage, "prompt_tokens", 0) or 0
        self.output_tokens += getattr(usage, "completion_tokens", 0) or 0
        self.by_agent[agent] = self.by_agent.get(agent, 0) + 1
        self.models.add(model)

    def as_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": 0.0,  # free: local model or free tier
            "by_agent": dict(self.by_agent),
            "models": sorted(self.models),
        }


_usage: contextvars.ContextVar[Usage | None] = contextvars.ContextVar("askagent_usage", default=None)


def start_usage() -> Usage:
    u = Usage()
    _usage.set(u)
    return u


def bind_usage(u: Usage) -> None:
    """Make `u` the current request's counter (used when a generator resumes in a new context)."""
    _usage.set(u)


def _record(agent: str, response: Any, model: str) -> None:
    u = _usage.get()
    if u is not None and getattr(response, "usage", None) is not None:
        u.add(agent, response.usage, model)


# --------------------------------------------------------------- tool calling
@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class Reply:
    text: str
    tool_calls: list[ToolCall]
    message: dict[str, Any]  # assistant message to append to the conversation


def tool_spec(schema: dict[str, Any]) -> dict[str, Any]:
    """Our tool schema {name, description, input_schema} -> OpenAI function tool."""
    return {
        "type": "function",
        "function": {"name": schema["name"], "description": schema["description"], "parameters": schema["input_schema"]},
    }


def chat(
    *,
    agent: str,
    system: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    max_tokens: int = 2000,
    model: str | None = None,
) -> Reply:
    model = model or config.MODEL
    kwargs: dict[str, Any] = dict(
        model=model,
        messages=[{"role": "system", "content": system}, *messages],
        max_tokens=max_tokens,
        temperature=0,
    )
    if tools:
        kwargs["tools"] = [tool_spec(t) for t in tools]
        kwargs["tool_choice"] = "auto"
        kwargs["parallel_tool_calls"] = True
    response = client().chat.completions.create(**kwargs)
    _record(agent, response, model)
    msg = response.choices[0].message
    calls = []
    for tc in msg.tool_calls or []:
        try:
            args = json.loads(tc.function.arguments or "{}")
        except json.JSONDecodeError:
            args = {"_invalid_json": tc.function.arguments}
        calls.append(ToolCall(id=tc.id, name=tc.function.name, args=args))
    assistant: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
    if msg.tool_calls:
        assistant["tool_calls"] = [
            {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in msg.tool_calls
        ]
    return Reply(text=(msg.content or "").strip(), tool_calls=calls, message=assistant)


def tool_message(call_id: str, content: str) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": call_id, "content": content}


# --------------------------------------------------------------- structured output
def _strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema -> closed schema with every field required; numeric bounds are
    dropped from what is sent (Pydantic still enforces them when parsing)."""
    unsupported = {"title", "default", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"}

    def fix(node: Any) -> Any:
        if isinstance(node, dict):
            node = {k: fix(v) for k, v in node.items() if k not in unsupported}
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"].keys())
            return node
        if isinstance(node, list):
            return [fix(v) for v in node]
        return node

    return fix(model.model_json_schema())


def _complete_json(agent: str, model: str, system: str, user: str, schema: type[BaseModel], max_tokens: int) -> str:
    js = _strict_schema(schema)
    if model not in _json_mode_only:
        try:
            response = client().chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": js, "strict": True}},
                max_tokens=max_tokens,
                temperature=0,
            )
            _record(agent, response, model)
            return response.choices[0].message.content or ""
        except openai.BadRequestError as exc:
            # Model does not support json_schema (or rejected it): remember and use JSON mode.
            if "json_schema" not in str(exc) and "response_format" not in str(exc):
                raise
            _json_mode_only.add(model)
    instructions = (
        f"{system}\n\nRespond with a single JSON object, no prose, matching this JSON schema:\n{json.dumps(js)}"
    )
    response = client().chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": instructions}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
        max_tokens=max_tokens,
        temperature=0,
    )
    _record(agent, response, model)
    return response.choices[0].message.content or ""


def structured(
    *,
    agent: str,
    system: str,
    user: str,
    schema: type[T],
    max_tokens: int = 1500,
    model: str | None = None,
) -> T:
    model = model or config.MODEL
    text = _complete_json(agent, model, system, user, schema, max_tokens)
    try:
        return schema.model_validate_json(text)
    except ValidationError as first:
        retry_user = f"{user}\n\nYour previous reply was not valid ({first.errors()[0]['msg']}). Reply again with valid JSON only."
        text = _complete_json(agent, model, system, retry_user, schema, max_tokens)
        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            raise LLMError(f"{agent}: model returned invalid JSON twice: {exc.errors()[0]['msg']}") from exc
