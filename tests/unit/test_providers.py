"""The provider is chosen from whichever key the judges set, and each provider gets only the parameters it accepts.

The real OpenAI and Anthropic SDKs talk to mock HTTP transports, so the requests checked here are the ones the SDKs
would put on the wire. No network, no key."""

from __future__ import annotations

import json

import anthropic
import httpx2 as httpx  # the HTTP library both SDKs are built on
import pytest
from openai import OpenAI

from reviewer.llm import (PROVIDERS, AnthropicClient, LLMConfig, OpenAICompatibleClient, choose_models, client_for,
                          listed_price)
from reviewer.telemetry import role_prices

OK_JSON = '{"ok": true}'


# ---------------------------------------------------------------- choosing the provider


@pytest.mark.parametrize(("keys", "provider"), [
    ({"OPENAI_API_KEY": "k"}, "openai"),
    ({"ANTHROPIC_API_KEY": "k"}, "anthropic"),
    ({"GEMINI_API_KEY": "k"}, "gemini"),
    ({"GOOGLE_API_KEY": "k"}, "gemini"),
    ({"NEURALWATT_API_KEY": "k"}, "neuralwatt"),
    ({"GEMINI_API_KEY": "k", "ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k"}, "openai"),  # detection order
    ({"GEMINI_API_KEY": "k", "ANTHROPIC_API_KEY": "k"}, "anthropic"),
])
def test_the_provider_follows_the_key_that_is_set(monkeypatch, keys, provider):
    for k, v in keys.items():
        monkeypatch.setenv(k, v)
    cfg = LLMConfig.from_env("main")
    p = PROVIDERS[provider]
    assert (cfg.provider, cfg.api, cfg.model, cfg.base_url) == (provider, p.api, p.models[0], p.base_url)
    assert cfg.discover and cfg.candidates == p.models[1:]


def test_no_key_means_no_model():
    assert LLMConfig.from_env("main") is None and LLMConfig.from_env("vision") is None


def test_reviewer_llm_provider_forces_one_of_several_keys(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    monkeypatch.setenv("REVIEWER_LLM_PROVIDER", "Gemini")
    cfg = LLMConfig.from_env("main")
    assert (cfg.provider, cfg.api_key) == ("gemini", "gemini-key")
    monkeypatch.setenv("REVIEWER_LLM_PROVIDER", "mystery")
    with pytest.raises(ValueError, match="openai"):
        LLMConfig.from_env("main")


@pytest.mark.parametrize(("key", "provider"), [
    ("sk-ant-api03-test", "anthropic"), ("AIzaSyTest", "gemini"), ("AQ.Ab8Test", "gemini"), ("sk-proj-test", "openai")])
def test_a_bare_key_is_matched_to_its_provider_by_format(monkeypatch, key, provider):
    monkeypatch.setenv("REVIEWER_LLM_API_KEY", key)
    cfg = LLMConfig.from_env("main")
    assert (cfg.provider, cfg.api_key) == (provider, key)


def test_any_other_compatible_endpoint_needs_url_model_and_key(monkeypatch):
    monkeypatch.setenv("REVIEWER_LLM_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("REVIEWER_LLM_API_KEY", "test-not-a-key")
    assert LLMConfig.from_env("main") is None  # no model named: nothing to guess
    monkeypatch.setenv("REVIEWER_LLM_MODEL", "local-model")
    cfg = LLMConfig.from_env("main")
    assert (cfg.provider, cfg.model, cfg.discover, cfg.send_temperature, cfg.json_mode) == ("custom", "local-model", False, True, True)


def test_vision_uses_the_main_model_and_cheap_is_only_used_when_set(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    vision = LLMConfig.from_env("vision")
    assert (vision.role, vision.provider, vision.model) == ("vision", "anthropic", PROVIDERS["anthropic"].models[0])
    assert vision.max_tokens <= 16000 and LLMConfig.from_env("cheap") is None


def test_claim_extraction_and_the_recheck_reason_more_than_the_other_calls(monkeypatch):
    for name in ("openai", "anthropic", "gemini"):
        monkeypatch.setenv("REVIEWER_LLM_PROVIDER", name)
        monkeypatch.setenv(PROVIDERS[name].key_envs[0], "k")
        cfg = LLMConfig.from_env("main")
        assert cfg.effort_for("compile") == cfg.effort_for("recheck:retry") == "medium"
        assert cfg.effort_for("adjudicate") == cfg.effort_for("link:paper:entailment") == "low"
    monkeypatch.setenv("REVIEWER_LLM_DISCOVER", "0")
    assert LLMConfig.from_env("main").discover is False


# ---------------------------------------------------------------- choosing the model


def test_choose_models_prefers_known_models_then_the_newest_of_the_family():
    preferred = ("gpt-6.2-sol", "gpt-6.1-terra")
    fam = PROVIDERS["openai"].families
    assert choose_models(preferred, fam, None) == list(preferred)  # listing failed: preference order
    listed = ["gpt-6.1-terra", "gpt-6.4-sol", "gpt-6.10-sol", "gpt-6-sol", "whisper-9"]
    assert choose_models(preferred, fam, listed) == ["gpt-6.1-terra", "gpt-6.10-sol", "gpt-6.4-sol", "gpt-6-sol", "gpt-6.2-sol"]
    gem = PROVIDERS["gemini"]
    assert choose_models(gem.models, gem.families, ["models/gemini-4.1-hydrogen", "models/gemini-3.8-flash"])[:2] == \
        ["gemini-3.8-flash", "gemini-4.1-hydrogen"]


def test_every_default_model_has_a_listed_price():
    for p in PROVIDERS.values():
        for m in p.models:
            if m in p.prices:
                assert listed_price(m) == p.prices[m] and role_prices("main", m) == p.prices[m]
    for name in ("openai", "anthropic", "gemini", "neuralwatt"):
        assert listed_price(PROVIDERS[name].models[0]) is not None
    assert listed_price("models/gemini-4-hydrogen") == PROVIDERS["gemini"].prices["gemini-4-hydrogen"]
    assert listed_price("unknown-model") is None


# ---------------------------------------------------------------- Chat Completions providers (OpenAI, Gemini)


def completion(content: str | None = OK_JSON, finish: str = "stop", model: str = "m") -> httpx.Response:
    return httpx.Response(200, json={
        "id": "c1", "object": "chat.completion", "created": 0, "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}})


class ChatServer:
    """Answers GET /models with `listed` and POST /chat/completions with `answer(body)`; keeps every request body."""

    def __init__(self, listed: list[str] | None, answer=None):
        self.listed, self.answer = listed, answer or (lambda body: completion(model=body["model"]))
        self.bodies: list[dict] = []
        self.listings = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/models"):
            self.listings += 1
            if self.listed is None:
                return httpx.Response(403, json={"error": {"message": "listing not allowed", "type": "permission_error"}})
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": m, "object": "model", "created": 0, "owned_by": "x"} for m in self.listed]})
        body = json.loads(request.content)
        self.bodies.append(body)
        return self.answer(body)


def chat_client(monkeypatch, provider: str, server: ChatServer) -> OpenAICompatibleClient:
    monkeypatch.setenv(PROVIDERS[provider].key_envs[0], "test-not-a-key")
    cfg = LLMConfig.from_env("main")
    client = client_for(cfg)
    assert isinstance(client, OpenAICompatibleClient)
    client._client = OpenAI(base_url=cfg.base_url, api_key="test-not-a-key", max_retries=0,
                            http_client=httpx.Client(transport=httpx.MockTransport(server)))
    return client


def test_openai_requests_use_reasoning_model_parameters(monkeypatch):
    server = ChatServer(["gpt-6.2-sol", "gpt-6.1-terra"])
    c = chat_client(monkeypatch, "openai", server)
    assert c.complete("sys", "user", purpose="compile") == OK_JSON
    c.complete("sys", "user", purpose="adjudicate", images=[b"\x89PNG"])
    first, second = server.bodies
    assert first["model"] == "gpt-6.2-sol" and first["max_completion_tokens"] == PROVIDERS["openai"].max_tokens
    assert "max_tokens" not in first and "temperature" not in first and first["response_format"] == {"type": "json_object"}
    assert (first["reasoning_effort"], second["reasoning_effort"]) == ("medium", "low")
    assert second["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "tools" not in first and server.listings == 1 and c.adaptations == []
    assert [(r.model, r.ok) for r in c.records] == [("gpt-6.2-sol", True), ("gpt-6.2-sol", True)]


def test_gemini_requests_omit_json_mode_and_temperature_and_fall_back_to_minimal_effort(monkeypatch):
    def answer(body):  # the medium-effort attempt spends the whole budget thinking
        return completion(None, "length") if body.get("reasoning_effort") == "medium" else completion()
    server = ChatServer(["models/gemini-4-hydrogen", "models/gemini-3.8-flash"], answer)
    c = chat_client(monkeypatch, "gemini", server)
    assert c.complete("sys", "user", purpose="compile") == OK_JSON
    assert [b["reasoning_effort"] for b in server.bodies] == ["medium", "minimal"]
    for b in server.bodies:
        assert b["model"] == "gemini-4-hydrogen" and "response_format" not in b and "temperature" not in b
        assert b["max_tokens"] == PROVIDERS["gemini"].max_tokens and "max_completion_tokens" not in b
    c.complete("sys", "user", purpose="compile:retry")  # the same call kind now skips the expensive attempt
    assert server.bodies[-1]["reasoning_effort"] == "minimal"


def test_after_two_papers_overran_a_call_type_the_rest_of_the_run_skips_the_expensive_attempt(monkeypatch):
    def answer(body):
        return completion(None, "length") if body.get("reasoning_effort") == "medium" else completion()
    server = ChatServer(["models/gemini-4-hydrogen"], answer)
    for _ in range(2):  # two papers, each paying for one overrun
        chat_client(monkeypatch, "gemini", server).complete("s", "u", purpose="compile")
    assert [b["reasoning_effort"] for b in server.bodies] == ["medium", "minimal", "medium", "minimal"]
    third = chat_client(monkeypatch, "gemini", server)
    third.complete("s", "u", purpose="compile")
    third.complete("s", "u", purpose="recheck")  # another call type keeps its reasoning
    assert [b["reasoning_effort"] for b in server.bodies[4:]] == ["minimal", "medium", "minimal"]


def test_neuralwatt_rechecks_without_reasoning_from_the_start(monkeypatch):
    server = ChatServer(["deepseek-v4.1-flash"])
    c = chat_client(monkeypatch, "neuralwatt", server)
    c.complete("s", "u", purpose="recheck")
    c.complete("s", "u", purpose="compile")
    assert [b["reasoning_effort"] for b in server.bodies] == ["none", "low"]


def test_a_model_the_key_cannot_use_falls_back_and_the_whole_run_remembers(monkeypatch):
    def answer(body):
        if body["model"] == "gpt-6.2-sol":
            return httpx.Response(404, json={"error": {"message": "The model `gpt-6.2-sol` does not exist or you do not "
                                                                  "have access to it.", "type": "invalid_request_error",
                                                       "code": "model_not_found"}})
        return completion(model=body["model"])
    server = ChatServer(None, answer)  # listing refused: the preference order is tried
    c = chat_client(monkeypatch, "openai", server)
    assert c.complete("sys", "user", purpose="compile") == OK_JSON
    assert [b["model"] for b in server.bodies] == ["gpt-6.2-sol", "gpt-6.1-terra"]
    assert any("switched to gpt-6.1-terra" in a for a in c.adaptations)
    assert [(r.model, r.ok) for r in c.records] == [("gpt-6.2-sol", False), ("gpt-6.1-terra", True)]
    other = chat_client(monkeypatch, "openai", server)  # another paper's client in the same run
    other.complete("sys", "user", purpose="adjudicate")
    assert server.bodies[-1]["model"] == "gpt-6.1-terra"


def test_a_newer_release_of_the_family_is_used_when_the_preferred_models_are_gone(monkeypatch):
    server = ChatServer(["gpt-7-sol", "gpt-7.1-sol", "text-embedding-9"])
    c = chat_client(monkeypatch, "openai", server)
    c.complete("sys", "user", purpose="compile")
    assert server.bodies[0]["model"] == "gpt-7.1-sol" and c.model == "gpt-7.1-sol"


def test_an_unrelated_404_is_not_mistaken_for_a_missing_model(monkeypatch):
    from openai import NotFoundError

    server = ChatServer([], lambda body: httpx.Response(404, json={"error": {"message": "Not found", "type": "x"}}))
    c = chat_client(monkeypatch, "neuralwatt", server)  # one model only: nothing to fall back to
    with pytest.raises(NotFoundError):
        c.complete("sys", "user", purpose="compile")
    assert len(server.bodies) == 1


# ---------------------------------------------------------------- Anthropic (native Messages API, streamed)


def sse(text: str, stop: str = "end_turn", usage: dict | None = None) -> httpx.Response:
    u = {"input_tokens": 50, "cache_creation_input_tokens": 30, "cache_read_input_tokens": 20, "output_tokens": 1}
    u.update(usage or {})
    events = [
        ("message_start", {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": u}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                           "usage": {"output_tokens": 40}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    body = "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events)
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())


class MessagesServer:
    def __init__(self, listed: list[str], answer=None):
        self.listed, self.answer = listed, answer or (lambda body: sse(OK_JSON))
        self.bodies: list[dict] = []
        self.headers: list[httpx.Headers] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [
                {"id": m, "type": "model", "display_name": m, "created_at": "2026-01-01T00:00:00Z"} for m in self.listed],
                "has_more": False, "first_id": None, "last_id": None})
        self.bodies.append(json.loads(request.content))
        self.headers.append(request.headers)
        return self.answer(self.bodies[-1])


def anthropic_client(monkeypatch, server: MessagesServer) -> AnthropicClient:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-key")
    cfg = LLMConfig.from_env("main")
    client = client_for(cfg)
    assert isinstance(client, AnthropicClient)
    client._client = anthropic.Anthropic(api_key="test-not-a-key", max_retries=0,
                                         http_client=anthropic.DefaultHttpxClient(transport=httpx.MockTransport(server)))
    return client


def test_anthropic_requests_stream_with_effort_and_a_cached_system_prompt(monkeypatch):
    server = MessagesServer(["claude-sonnet-5-5", "claude-haiku-5-5"])
    c = anthropic_client(monkeypatch, server)
    assert c.complete("instructions", "paper text", purpose="compile") == OK_JSON
    c.complete("instructions", "page", purpose="vision", images=[b"\x89PNG"])
    first, second = server.bodies
    assert first["model"] == "claude-sonnet-5-5" and first["stream"] is True
    assert first["max_tokens"] == PROVIDERS["anthropic"].max_tokens
    assert first["system"] == [{"type": "text", "text": "instructions", "cache_control": {"type": "ephemeral"}}]
    assert (first["output_config"], second["output_config"]) == ({"effort": "medium"}, {"effort": "low"})
    for b in server.bodies:
        assert not {"temperature", "top_p", "top_k", "tools", "thinking"} & set(b)
    assert second["messages"][0]["content"][0]["type"] == "image"
    h = server.headers[0]  # the SDK sends the key as x-api-key or as a bearer token, depending on its version
    assert "test-not-a-key" in h.get("x-api-key", "") + h.get("authorization", "")
    rec = c.records[0]
    assert (rec.model, rec.ok, rec.prompt_tokens, rec.completion_tokens) == ("claude-sonnet-5-5", True, 100, 40)


def test_anthropic_reply_cut_off_at_max_tokens_is_retried_at_low_effort(monkeypatch):
    def answer(body):
        return sse('{"claims": [', stop="max_tokens") if body["output_config"]["effort"] == "medium" else sse(OK_JSON)
    server = MessagesServer(["claude-sonnet-5-5"], answer)
    c = anthropic_client(monkeypatch, server)
    assert c.complete("s", "u", purpose="recheck") == OK_JSON
    assert [b["output_config"]["effort"] for b in server.bodies] == ["medium", "low"]
    assert [(r.purpose, r.ok) for r in c.records] == [("recheck", False), ("recheck:no-reasoning", True)]


def test_anthropic_refusal_is_an_error_not_an_empty_answer(monkeypatch):
    server = MessagesServer(["claude-sonnet-5-5"], lambda body: sse("", stop="refusal"))
    c = anthropic_client(monkeypatch, server)
    with pytest.raises(RuntimeError, match="refusal"):
        c.complete("s", "u", purpose="adjudicate")


# ---------------------------------------------------------------- rate limits


def _fast_rate_limits(monkeypatch, wait_s: float = 30.0):
    from reviewer import llm as llm_mod

    monkeypatch.setattr(llm_mod, "RATE_LIMIT_BASE_S", 0.01)
    monkeypatch.setattr(llm_mod, "RATE_LIMIT_MAX_S", 0.02)
    monkeypatch.setattr(llm_mod, "RATE_LIMIT_WAIT_S", wait_s)
    return llm_mod


def test_a_rate_limited_call_waits_and_retries_instead_of_failing(monkeypatch):
    _fast_rate_limits(monkeypatch)
    replies = [httpx.Response(429, json={}), httpx.Response(503, json={"error": {"message": "model overloaded"}})]
    server = ChatServer(["gpt-6.2-sol"], lambda body: replies.pop(0) if replies else completion(model=body["model"]))
    c = chat_client(monkeypatch, "openai", server)
    assert c.complete("sys", "user", purpose="compile") == OK_JSON
    assert [r.ok for r in c.records] == [False, False, True]
    assert all("rate limited" in r.error for r in c.records[:2]) and c.adaptations == []


def test_a_call_gives_up_after_the_rate_limit_budget(monkeypatch):
    _fast_rate_limits(monkeypatch, wait_s=0.1)
    server = ChatServer(["gpt-6.2-sol"], lambda body: httpx.Response(429, json={}))
    c = chat_client(monkeypatch, "openai", server)
    with pytest.raises(Exception) as err:
        c.complete("sys", "user", purpose="adjudicate")
    assert "429" in str(err.value) and len(server.bodies) >= 2


def test_rate_limits_pause_every_call_to_the_provider_with_growing_waits(monkeypatch):
    llm_mod = _fast_rate_limits(monkeypatch)
    monkeypatch.setattr(llm_mod, "RATE_LIMIT_BASE_S", 10.0)
    monkeypatch.setattr(llm_mod, "RATE_LIMIT_MAX_S", 60.0)
    waits = [llm_mod._note_rate_limit("gemini", None) for _ in range(5)]
    assert waits == [10.0, 20.0, 40.0, 60.0, 60.0]
    assert llm_mod._note_rate_limit("gemini", 7.0) == 7.0  # the server's Retry-After wins
    assert llm_mod._COOLDOWN["gemini"] > llm_mod.time.monotonic() + 50  # shared: every thread waits it out
    assert "openai" not in llm_mod._COOLDOWN  # other providers are not paused


def test_anthropic_caches_a_declared_paper_text_once_and_prices_reads_low(monkeypatch):
    from reviewer.llm import share_prefix
    from reviewer.telemetry import Telemetry

    paper = "PAPER P\n" + "page text " * 600  # the opening every round of one paper repeats
    share_prefix(paper)
    server = MessagesServer(["claude-sonnet-5-5"], lambda body: sse(OK_JSON, usage={
        "input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 1000}))
    c = anthropic_client(monkeypatch, server)
    c.complete("instructions", paper, purpose="compile")
    c.complete("instructions", paper + "\n\nCOVERAGE: bind these values", purpose="coverage")
    c.complete("instructions", "an unrelated prompt", purpose="adjudicate")
    first, second, third = (b["messages"][0]["content"] for b in server.bodies)
    # the compile call runs at a higher effort than the rounds that follow it, and an effort change empties the
    # messages cache: a cache write there would be read by nothing, so only the follow-ups mark the paper text
    efforts = [b.get("output_config", {}).get("effort") for b in server.bodies]
    assert efforts[0] != efforts[1]
    assert first == [{"type": "text", "text": paper}]
    assert second == [{"type": "text", "text": paper, "cache_control": {"type": "ephemeral"}},
                      {"type": "text", "text": "\n\nCOVERAGE: bind these values"}]
    assert third == [{"type": "text", "text": "an unrelated prompt"}]
    rec = c.records[1]
    assert (rec.prompt_tokens, rec.cache_read_tokens, rec.cache_write_tokens) == (1010, 1000, 0)
    # priced: 10 fresh tokens in full, 1000 read at 0.05x (Sonnet 5.5), 40 output tokens
    tel = Telemetry()
    tel.add_calls("p", [{**vars(rec), "prompt_tokens": 1_000_000 + 10, "cache_read_tokens": 1_000_000,
                         "completion_tokens": 0}])
    for k in ("REVIEWER_LLM_PRICE_INPUT_PER_MTOK", "REVIEWER_LLM_PRICE_OUTPUT_PER_MTOK"):
        monkeypatch.delenv(k, raising=False)
    usd = tel.report({"main": None}, {})["estimated_usd"]
    assert usd == pytest.approx((10 + 1_000_000 * 0.05) * 2.0 / 1e6)


def test_a_cache_write_costs_a_quarter_more_and_unreported_cache_is_priced_in_full():
    from reviewer.llm import prompt_cost

    assert prompt_cost(1_000_000, 0, 1_000_000, 2.0, "claude-sonnet-5-5") == pytest.approx(2.5)
    assert prompt_cost(1_000_000, 1_000_000, 0, 2.0, "claude-haiku-5-5") == pytest.approx(0.2)
    assert prompt_cost(1_000_000, 0, 0, 2.0, "gpt-6.2-sol") == pytest.approx(2.0)


def test_a_refused_reply_is_still_recorded_with_the_tokens_it_was_billed(monkeypatch):
    server = MessagesServer(["claude-sonnet-5-5"], lambda body: sse("", stop="refusal"))
    c = anthropic_client(monkeypatch, server)
    with pytest.raises(RuntimeError, match="declined"):
        c.complete("instructions", "a paper", purpose="compile")
    rec = c.records[-1]
    assert not rec.ok and (rec.prompt_tokens, rec.completion_tokens, rec.cache_read_tokens, rec.cache_write_tokens) == (100, 40, 20, 30)
