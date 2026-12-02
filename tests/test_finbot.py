import json

import httpx
import pytest

import finbot


def sse(*parts, done=True):
    body = "".join("data: " + json.dumps({"choices": [{"delta": {"content": p}}]}) + "\n\n" for p in parts)
    return body + ("data: [DONE]\n\n" if done else "")


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER_URL", "https://ia.test/v1/chat/completions")
    monkeypatch.setenv("AI_API_KEY", "teste")
    monkeypatch.setenv("AI_MODEL", "rapido,reserva")
    monkeypatch.setattr(finbot.time, "sleep", lambda s: None)
    calls = []

    def use(handler):
        def h(req):
            calls.append(json.loads(req.content))
            return handler(req, calls[-1])
        monkeypatch.setattr(finbot, "_client", httpx.Client(transport=httpx.MockTransport(h)))
        return calls
    return use


def test_stream_entrega_os_pedacos_na_ordem(provider):
    calls = provider(lambda req, p: httpx.Response(200, text=sse("Reserva ", "de ", "emergÃªncia."), headers={"content-type": "text/event-stream"}))
    assert "".join(finbot.stream([{"role": "user", "content": "oi"}])) == "Reserva de emergÃªncia."
    assert calls[0]["stream"] is True and calls[0]["model"] == "rapido" and calls[0]["max_tokens"] >= 1500


def test_troca_de_modelo_quando_o_primeiro_falha(provider):
    calls = provider(lambda req, p: httpx.Response(503, text="alta demanda") if p["model"] == "rapido"
                     else httpx.Response(200, text=sse("ok, resposta"), headers={"content-type": "text/event-stream"}))
    assert "".join(finbot.stream([{"role": "user", "content": "oi"}])) == "ok, resposta"
    assert [c["model"] for c in calls] == ["rapido", "reserva"]


def test_tira_o_ajuste_de_raciocinio_se_o_provedor_recusar(provider):
    calls = provider(lambda req, p: httpx.Response(400, text="Unknown field reasoning_effort") if "reasoning_effort" in p
                     else httpx.Response(200, text=sse("certo"), headers={"content-type": "text/event-stream"}))
    assert "".join(finbot.stream([{"role": "user", "content": "oi"}])) == "certo"
    assert "reasoning_effort" not in calls[-1]


def test_erro_amigavel_quando_nada_responde(provider):
    provider(lambda req, p: httpx.Response(429, text="limite"))
    with pytest.raises(RuntimeError, match="limite"):
        "".join(finbot.stream([{"role": "user", "content": "oi"}]))


def test_cache_responde_pergunta_repetida():
    finbot.cache_put("O que Ã© Tesouro Direto?", "Tesouro Direto Ã© um programa do governo para investir em tÃ­tulos pÃºblicos.")
    assert finbot.cache_get("o que e tesouro direto") .startswith("Tesouro Direto")


def test_prompt_restringe_a_financas():
    p = finbot.SYSTEM_PROMPT
    assert "FORA DO TEMA" in p and "sÃ³ ajuda com finanÃ§as" in p
