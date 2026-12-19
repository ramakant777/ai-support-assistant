import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.knowledge import KnowledgeBase
from app.main import create_app
from app.responders import NO_ANSWER, LocalResponder
from app.service import HISTORY_LIMIT, ChatService
from app.storage import MemoryStore


class SpyResponder:
    """Records what it was asked, and returns or raises the configured result."""

    def __init__(self, result="Sure."):
        self.result = result
        self.calls = []

    def answer(self, question, history, articles):
        self.calls.append((question, history, articles))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make_client(responder):
    knowledge = KnowledgeBase.from_directory(Settings().knowledge_dir)
    return TestClient(create_app(ChatService(MemoryStore(), responder, knowledge)))


@pytest.fixture
def client():
    return make_client(LocalResponder())


def start(client):
    return f"/v1/sessions/{client.post('/v1/sessions').json()['session_id']}"


def ask(client, session, text):
    return client.post(f"{session}/messages", json={"text": text})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_answer_uses_the_right_article(client):
    reply = ask(client, start(client), "How do refunds work?").json()
    assert "30 days" in reply["text"]
    assert reply["sources"] == ["store: Refunds"]
    assert reply["quality_flags"] == []


def test_unknown_question_is_flagged(client):
    reply = ask(client, start(client), "Tell me about quantum physics").json()
    assert reply == {
        "text": NO_ANSWER,
        "sources": [],
        "quality_flags": ["no_articles_found"],
    }


def test_history_is_saved_in_order(client):
    session = start(client)
    ask(client, session, "How do refunds work?")
    messages = client.get(f"{session}/messages").json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["text"] == "How do refunds work?"


def test_earlier_messages_are_sent_as_context():
    responder = SpyResponder()
    client = make_client(responder)
    session = start(client)
    ask(client, session, "How do refunds work?")
    ask(client, session, "And then?")
    _, history, articles = responder.calls[1]
    assert [m.text for m in history] == ["How do refunds work?", "Sure."]
    assert articles[0].source == "store: Refunds"


def test_context_is_limited():
    responder = SpyResponder()
    client = make_client(responder)
    session = start(client)
    for _ in range(HISTORY_LIMIT):
        ask(client, session, "shipping")
    assert len(responder.calls[-1][1]) == HISTORY_LIMIT


def test_sessions_are_separate(client):
    first, second = start(client), start(client)
    ask(client, first, "shipping")
    assert client.get(f"{second}/messages").json() == []


@pytest.mark.parametrize("result", [RuntimeError("model down"), "", "  "])
def test_failed_answer_is_503_and_not_saved(result):
    client = make_client(SpyResponder(result))
    session = start(client)
    assert ask(client, session, "shipping").status_code == 503
    assert client.get(f"{session}/messages").json() == []


def test_deleted_session_is_gone(client):
    session = start(client)
    assert client.delete(session).status_code == 204
    assert client.get(f"{session}/messages").status_code == 404
    assert client.delete(session).status_code == 404


def test_unknown_session_is_404(client):
    assert ask(client, "/v1/sessions/missing", "hello").status_code == 404


@pytest.mark.parametrize("text", ["", "   ", "x" * 4001])
def test_invalid_question_is_rejected(client, text):
    assert ask(client, start(client), text).status_code == 422
