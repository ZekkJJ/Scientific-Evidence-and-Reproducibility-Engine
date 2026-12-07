"""Swapping the default provider for another OpenAI-compatible endpoint must not break on parameters that endpoint
refuses. The real OpenAI SDK talks to a mock HTTP transport that answers like the strict endpoints do (HTTP 400
with an OpenAI-style error body), so the SDK's own BadRequestError path is exercised. No network, no key."""

from __future__ import annotations

import json

import httpx2 as httpx  # the HTTP library the openai SDK is built on
import pytest
from openai import OpenAI

from reviewer.llm import NO_REASONING, PROVIDERS, LLMConfig, OpenAICompatibleClient

OK_JSON = '{"ok": true}'


def reply(content: str | None = OK_JSON, finish: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={
        "id": "c1", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


def refuse(message: str, param: str | None = None, code: str | None = "unsupported_parameter") -> httpx.Response:
    return httpx.Response(400, json={"error": {"message": message, "type": "invalid_request_error", "param": param, "code": code}})


class Endpoint:
    """A strict endpoint: `rules` map a request field to the 400 it answers when that field is present."""

    def __init__(self, rules: dict[str, httpx.Response], answer=None):
        self.rules = rules
        self.answer = answer or (lambda body: reply())
        self.bodies: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        for field, response in self.rules.items():
            if field in body and (not callable(response) or response(body) is not None):
                return response(body) if callable(response) else response
        return self.answer(body)


def client_for(endpoint: Endpoint, **cfg) -> OpenAICompatibleClient:
    config = LLMConfig(role="main", base_url="https://api.example.test/v1", model=cfg.pop("model", "some-model"),
                       api_key="test-not-a-key", **cfg)
    client = OpenAICompatibleClient(config)
    client._client = OpenAI(base_url=config.base_url, api_key="test-not-a-key", max_retries=0,
                            http_client=httpx.Client(transport=httpx.MockTransport(endpoint)))
    return client


def test_refused_reasoning_effort_is_dropped_and_remembered():
    ep = Endpoint({"reasoning_effort": refuse("Unrecognized request argument supplied: reasoning_effort", code=None)})
    c = client_for(ep, reasoning_effort="low")
    assert c.complete("s", "u", purpose="compile") == OK_JSON
    assert c.complete("s", "u", purpose="adjudicate") == OK_JSON
    assert ["reasoning_effort" in b for b in ep.bodies] == [True, False, False]  # learned once, not re-sent
    assert c.adaptations == ["reasoning_effort refused; no longer sent"]
    assert [(r.purpose, r.ok) for r in c.records] == [("compile", False), ("compile:adapted", True), ("adjudicate", True)]


def test_openai_reasoning_model_rules_max_completion_tokens_and_default_temperature():
    ep = Endpoint({
        "max_tokens": refuse("Unsupported parameter: 'max_tokens' is not supported with this model. "
                             "Use 'max_completion_tokens' instead.", param="max_tokens"),
        "temperature": refuse("Unsupported value: 'temperature' does not support 0.0 with this model. "
                              "Only the default (1) value is supported.", param="temperature", code="unsupported_value"),
    })
    c = client_for(ep, max_tokens=16000)
    assert c.complete("s", "u", purpose="compile") == OK_JSON
    last = ep.bodies[-1]
    assert last.get("max_completion_tokens") == 16000 and "max_tokens" not in last and "temperature" not in last
    assert len(c.adaptations) == 2


def test_refused_response_format_falls_back_to_prompt_only_json():
    ep = Endpoint({"response_format": refuse("response_format of type 'json_object' is not supported by this model",
                                             param="response_format")})
    c = client_for(ep)
    assert c.complete("s", "u", purpose="link") == OK_JSON and "response_format" not in ep.bodies[-1]


def test_max_tokens_above_the_endpoint_limit_is_lowered_to_it():
    def too_big(body):
        return (refuse(f"max_tokens is too large: {body['max_tokens']}. This model supports at most 8192 completion tokens.",
                       param="max_tokens", code=None) if body["max_tokens"] > 8192 else None)
    ep = Endpoint({"max_tokens": too_big})
    c = client_for(ep, max_tokens=32000)
    assert c.complete("s", "u", purpose="compile") == OK_JSON and ep.bodies[-1]["max_tokens"] == 8192


def test_a_limit_stated_as_less_than_or_equal_to_is_understood():
    def too_big(body):
        return (refuse(f"max_tokens must be less than or equal to 65536, got {body['max_tokens']}", param="max_tokens", code=None)
                if body["max_tokens"] > 65536 else None)
    ep = Endpoint({"max_tokens": too_big})
    c = client_for(ep, max_tokens=131072)
    assert c.complete("s", "u", purpose="compile") == OK_JSON and ep.bodies[-1]["max_tokens"] == 65536


def test_refused_none_effort_on_truncation_retry_uses_low_instead():
    def answer(body):
        return reply(None, "length") if body.get("reasoning_effort") == "high" else reply()
    none_refused = lambda body: (refuse("Unsupported value: 'reasoning_effort' does not support 'none' with this model.",  # noqa: E731
                                        param="reasoning_effort", code="unsupported_value")
                                 if body["reasoning_effort"] == NO_REASONING else None)
    ep = Endpoint({"reasoning_effort": none_refused}, answer=answer)
    c = client_for(ep, reasoning_effort="high")
    assert c.complete("s", "u", purpose="compile") == OK_JSON
    assert [b.get("reasoning_effort") for b in ep.bodies] == ["high", NO_REASONING, "low"]


def test_unrelated_errors_are_raised_unchanged():
    from openai import BadRequestError

    ep = Endpoint({"messages": refuse("This model's maximum context length is 128000 tokens.", param="messages",
                                      code="context_length_exceeded")})
    c = client_for(ep, reasoning_effort="low")
    with pytest.raises(BadRequestError):
        c.complete("s", "u", purpose="compile")
    assert len(ep.bodies) == 1 and c.adaptations == []


def test_provider_extras_need_the_provider_endpoint(monkeypatch):
    nw = PROVIDERS["neuralwatt"]
    monkeypatch.setenv("SOME_KEY", "test-not-a-key")
    monkeypatch.setenv("REVIEWER_LLM_API_KEY_ENV", "SOME_KEY")
    monkeypatch.setenv("REVIEWER_LLM_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("REVIEWER_LLM_MODEL", nw.models[0])  # same model name, unknown endpoint: standard parameters only
    cfg = LLMConfig.from_env("main")
    assert (cfg.provider, cfg.reasoning_effort, cfg.max_tokens) == ("custom", None, 16000)
    monkeypatch.setenv("REVIEWER_LLM_BASE_URL", nw.base_url + "/")  # the known endpoint (trailing slash)
    cfg = LLMConfig.from_env("main")
    assert (cfg.provider, cfg.reasoning_effort, cfg.max_tokens) == ("neuralwatt", nw.effort, nw.max_tokens)
    monkeypatch.setenv("REVIEWER_LLM_REASONING_EFFORT", "high")  # an explicit setting always wins, for every call kind
    cfg = LLMConfig.from_env("main")
    assert cfg.reasoning_effort == "high" and cfg.effort_for("compile") == "high"


def test_a_call_kind_whose_reasoning_overran_skips_reasoning_on_its_retries():
    def answer(body):
        return reply(None, "length") if body.get("reasoning_effort") == "low" else reply()
    ep = Endpoint({}, answer=answer)
    c = client_for(ep, reasoning_effort="low")
    c.complete("s", "u", purpose="recheck")          # overruns, then answers without reasoning
    c.complete("s", "u", purpose="recheck:retry")    # a JSON retry of the same call: straight to no reasoning
    c.complete("s", "u", purpose="adjudicate")       # another kind of call still reasons first
    assert [b.get("reasoning_effort") for b in ep.bodies] == ["low", NO_REASONING, NO_REASONING, "low", NO_REASONING]
    assert [r.purpose for r in c.records][:3] == ["recheck", "recheck:no-reasoning", "recheck:retry:no-reasoning"]


def test_a_json_reply_cut_off_mid_object_retries_without_reasoning_at_once():
    def answer(body):
        return reply('{"tests": [{"test_id": "T001", "op', "length") if body.get("reasoning_effort") == "low" else reply()
    ep = Endpoint({}, answer=answer)
    c = client_for(ep, reasoning_effort="low")
    assert c.complete("s", "u", purpose="compile") == OK_JSON
    assert [b.get("reasoning_effort") for b in ep.bodies] == ["low", NO_REASONING]
    assert [(r.purpose, r.ok) for r in c.records] == [("compile", False), ("compile:no-reasoning", True)]
    assert "cut off" in c.records[0].error
    c.complete("s", "u", purpose="compile:retry")  # the kind is remembered: no second paid overrun
    assert ep.bodies[-1].get("reasoning_effort") == NO_REASONING
