import json

import httpx
import pytest
import respx

from app.pipeline.ai import (
    FileNameAI,
    Provider,
    grounded,
    is_free_model,
    parse_answer,
    providers_from,
)

NAME = "Constantin Enceanu Hora ca la Romanati (Backing Track) (MDX v2 Voc FT)"
DS = Provider("deepseek", "https://ds.test", "k-ds", ("deepseek-flash",))
OR = Provider("openrouter", "https://or.test/api/v1", "k-or", ("a:free", "b:free"))
OC = Provider("opencode", "https://oc.test/v1", None, ("x-free",))


def answer(artist, title):
    content = json.dumps({"artist": artist, "title": title, "confidence": 0.9})
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})


def test_free_models_only_for_openrouter_and_opencode():
    assert is_free_model("openrouter", "google/gemma-4-26b-a4b-it:free")
    assert is_free_model("openrouter", "openrouter/free")
    assert not is_free_model("openrouter", "openai/gpt-5")
    assert is_free_model("opencode", "glm-5.3-flash-free") and is_free_model("opencode", "big-pickle")
    assert not is_free_model("opencode", "glm-5.3")


def test_providers_follow_the_order_and_drop_paid_models(settings):
    s = settings.model_copy(update={
        "LLM_PROVIDER_ORDER": "opencode, deepseek,nope,opencode",
        "OPENCODE_MODELS": "glm-5.3,glm-5.3-flash-free",
    })  # fmt: skip
    ps = providers_from(s)
    assert [p.name for p in ps] == ["opencode", "deepseek"]
    assert ps[0].models == ("glm-5.3-flash-free",)


def test_a_provider_needs_to_be_enabled_and_keyed():
    assert DS.missing() is None
    assert Provider("deepseek", "u", None, ("m",)).missing() == "no API key"
    assert Provider("openrouter", "u", "k", ("a:free",), enabled=False).missing() == "disabled"
    assert OC.missing() is None  # OpenCode free models need no key


def test_answers_must_come_from_the_name():
    assert grounded("Hora ca la Romanati", NAME)
    assert not grounded("Hora din Oltenia de altadata", NAME)
    fenced = '```json\n{"artist":"Constantin Enceanu","title":"Hora ca la Romanati"}\n```'
    assert parse_answer(fenced, NAME) == (
        "Constantin Enceanu", "Hora ca la Romanati")  # fmt: skip
    assert parse_answer('{"artist":"Maria Tanase","title":"Hora ca la Romanati"}', NAME) == (
        None,
        "Hora ca la Romanati",
    )
    assert parse_answer('{"artist":null,"title":"Ciuleandra"}', NAME) is None
    assert parse_answer("nu stiu", NAME) is None


@respx.mock
async def test_deepseek_first_when_it_has_credit():
    respx.get("https://ds.test/user/balance").respond(200, json={"is_available": True})
    ds = respx.post("https://ds.test/chat/completions").mock(
        return_value=answer("Constantin Enceanu", "Hora ca la Romanati")
    )
    orr = respx.post("https://or.test/api/v1/chat/completions")
    ai = FileNameAI([DS, OR, OC])
    async with httpx.AsyncClient() as http:
        g = await ai.guess(http, NAME)
        assert (g.artist, g.title, g.provider) == ("Constantin Enceanu", "Hora ca la Romanati", "deepseek")
        body = json.loads(ds.calls[0].request.content)
        assert body["thinking"] == {"type": "disabled"} and body["response_format"] == {"type": "json_object"}
        assert (
            NAME in body["messages"][1]["content"]
            and ds.calls[0].request.headers["authorization"] == "Bearer k-ds"
        )
        assert await ai.guess(http, NAME) == g and len(ds.calls) == 1  # cached
    assert not orr.called


@respx.mock
async def test_no_credit_moves_on_to_openrouter_then_opencode():
    respx.get("https://ds.test/user/balance").respond(200, json={"is_available": False})
    ds = respx.post("https://ds.test/chat/completions")
    orr = respx.post("https://or.test/api/v1/chat/completions").respond(429, headers={"Retry-After": "120"})
    oc = respx.post("https://oc.test/v1/chat/completions").mock(
        return_value=answer("Constantin Enceanu", "Hora ca la Romanati")
    )
    ai = FileNameAI([DS, OR, OC])
    async with httpx.AsyncClient() as http:
        g = await ai.guess(http, NAME)
        assert g.provider == "opencode" and not ds.called
        assert len(orr.calls) == 1  # a 429 sets OpenRouter aside, its second model is not tried
        assert "authorization" not in oc.calls[0].request.headers  # no key, free model
        assert json.loads(orr.calls[0].request.content)["response_format"]["type"] == "json_schema"
        status = {p["provider"]: p for p in await ai.status(http)}
    assert status["deepseek"]["reason"] == "no credit" and status["openrouter"]["reason"] == "paused"
    assert status["opencode"]["usable"]


@respx.mock
async def test_payment_required_sets_a_provider_aside_and_a_bad_answer_tries_the_next_model():
    respx.get("https://ds.test/user/balance").respond(200, json={"is_available": True})
    respx.post("https://ds.test/chat/completions").respond(402)
    route = respx.post("https://or.test/api/v1/chat/completions")
    route.side_effect = [
        answer(None, "Ceva inventat de model"),
        answer("Constantin Enceanu", "Hora ca la Romanati"),
    ]
    ai = FileNameAI([DS, OR])
    async with httpx.AsyncClient() as http:
        g = await ai.guess(http, NAME)
    assert (g.provider, g.model) == ("openrouter", "b:free")


async def test_no_usable_provider():
    ai = FileNameAI([Provider("deepseek", "u", None, ("m",))])
    assert not ai.any_usable


def test_parse_route(client, auth, monkeypatch):
    from app.pipeline.ai import Guess

    async def fake(http, name):
        return (
            Guess("Constantin Enceanu", "Hora ca la Romanati", "opencode", "x-free")
            if "Enceanu" in name
            else None
        )

    monkeypatch.setattr(client.app.state.ai, "guess", fake)
    r = client.get("/api/v1/parse", params={"name": NAME}, headers=auth)
    assert r.status_code == 200 and r.json() == {
        "artist": "Constantin Enceanu", "title": "Hora ca la Romanati", "source": "ai",
        "provider": "opencode",
        "model": "x-free",
    }  # fmt: skip
    r = client.get("/api/v1/parse", params={"name": "YouTube"}, headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "PARSE_NOT_FOUND"


def test_parse_without_any_provider(client, auth):
    client.app.state.ai = FileNameAI([Provider("deepseek", "u", None, ("m",), enabled=False)])
    r = client.get("/api/v1/parse", params={"name": NAME}, headers=auth)
    assert r.status_code == 503 and r.json()["error"]["code"] == "AI_UNAVAILABLE"
    s = client.get("/api/v1/ai/status", headers=auth).json()
    assert s == [{"provider": "deepseek", "enabled": False, "has_key": False, "models": ["m"],
                  "usable": False,
                  "reason": "disabled"}]  # fmt: skip


@pytest.fixture(autouse=True)
def _no_real_calls(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)


@respx.mock
async def test_a_rate_limit_is_not_remembered_as_no_answer():
    route = respx.post("https://oc.test/v1/chat/completions")
    route.side_effect = [httpx.Response(429), answer("Constantin Enceanu", "Hora ca la Romanati")]
    ai = FileNameAI([OC])
    async with httpx.AsyncClient() as http:
        assert await ai.guess(http, NAME) is None
        ai._paused.clear()  # the pause is over
        assert (await ai.guess(http, NAME)).title == "Hora ca la Romanati"
