import os

os.environ.setdefault("SUPABASE_URL", "https://x.supabase.co")
os.environ.setdefault("SUPABASE_PUBLISHABLE_KEY", "x")

from fastapi.testclient import TestClient

import app_supabase as a


def setup(monkeypatch, chunks=None, fail=None):
    saved = {}
    ctx = {"s": None, "cid": "c1", "conv": {"title": "Nova conversa"}, "text": "O que é CDB?", "key": "assistant:k",
           "answered": None, "hist": [{"role": "user", "content": "O que é CDB?"}], "first_turn": True}
    monkeypatch.setattr(a, "_chat_prepare", lambda cid, b, request: dict(ctx))
    monkeypatch.setattr(a, "_chat_save", lambda c, answer: saved.setdefault("msg", {"role": "assistant", "content": answer}))
    monkeypatch.setattr(a.finbot, "ready", lambda: True)
    monkeypatch.setattr(a.finbot, "cache_get", lambda t: None)

    def gen(msgs):
        assert msgs[0]["role"] == "system" and "FORA DO TEMA" in msgs[0]["content"]
        if fail:
            raise RuntimeError(fail)
        yield from chunks
    monkeypatch.setattr(a.finbot, "stream", gen)
    return saved


def test_stream_envia_pedacos_e_salva(monkeypatch):
    saved = setup(monkeypatch, chunks=["CDB é ", "um título ", "de banco."])
    r = TestClient(a.app).post("/api/ai/conversations/c1/stream", json={"content": "O que é CDB?", "request_key": "k1234567"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert r.text.count("event: t") == 3 and "event: done" in r.text
    assert saved["msg"]["content"] == "CDB é um título de banco."


def test_stream_erro_antes_da_resposta_vira_http(monkeypatch):
    setup(monkeypatch, fail="A IA atingiu o limite de uso por agora.")
    r = TestClient(a.app).post("/api/ai/conversations/c1/stream", json={"content": "O que é CDB?", "request_key": "k1234567"})
    assert r.status_code == 502 and "limite" in r.json()["detail"]
