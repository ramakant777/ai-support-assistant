"""Cloud adapters against fakes, plus knowledge search and logging."""

import json
import logging
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.knowledge import Article, KnowledgeBase
from app.logs import JsonFormatter
from app.models import Message
from app.responders import NO_ANSWER, GeminiResponder
from app.service import quality_flags
from app.storage import FirestoreStore, SessionNotFound

ARTICLE = Article("store: Refunds", "Refunds take 5 days.")


class FakeFirestore:
    """The few Firestore calls the store uses, over a dict of path to data."""

    def __init__(self, path=(), data=None):
        self.path, self.data = path, {} if data is None else data
        self.max = None

    def _at(self, *path):
        return FakeFirestore((*self.path, *path), self.data)

    def collection(self, name):
        return self._at(name)

    def document(self, name=None):
        return self._at(name or f"auto{len(self.data)}")

    def set(self, value):
        self.data[self.path] = value

    def get(self):
        return SimpleNamespace(exists=self.path in self.data)

    def batch(self):
        return SimpleNamespace(set=lambda ref, value: ref.set(value), commit=lambda: None)

    def order_by(self, field, direction):
        assert (field, direction) == ("created_at", "DESCENDING")
        return self

    def limit(self, count):
        self.max = count
        return self

    def stream(self):
        found = [v for k, v in self.data.items() if k[:-1] == self.path]
        found.sort(key=lambda v: v["created_at"], reverse=True)
        return [SimpleNamespace(to_dict=lambda v=v: v) for v in found[: self.max]]

    def recursive_delete(self, ref):
        for key in [k for k in self.data if k[: len(ref.path)] == ref.path]:
            del self.data[key]


def test_firestore_round_trip_keeps_the_newest_messages_in_order():
    store = FirestoreStore(FakeFirestore())
    session = store.create()
    sent = [Message(role="user", text=str(n)) for n in range(3)]
    for number, message in enumerate(sent):
        message.created_at = message.created_at.replace(year=2000 + number)
    store.append(session, sent)
    assert store.messages(session, 2) == sent[1:]


def test_firestore_delete_removes_the_messages_too():
    client = FakeFirestore()
    store = FirestoreStore(client)
    session = store.create()
    store.append(session, [Message(role="user", text="hi")])
    store.delete(session)
    assert client.data == {}
    with pytest.raises(SessionNotFound):
        store.messages(session, 5)


def test_gemini_gets_history_question_and_articles():
    requests = []

    def generate_content(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(text="Five days.")

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    history = [Message(role="user", text="Hi"), Message(role="assistant", text="Hello")]
    answer = GeminiResponder(client, "some-model").answer("Refund time?", history, [ARTICLE])
    assert answer == "Five days."
    request = requests[0]
    assert request["model"] == "some-model"
    turns = [(content.role, content.parts[0].text) for content in request["contents"]]
    assert turns == [("user", "Hi"), ("model", "Hello"), ("user", "Refund time?")]
    assert ARTICLE.text in request["config"].system_instruction


def test_search_ranks_rare_words_higher():
    base = KnowledgeBase([Article("a", "order order"), Article("b", "order refund")])
    assert [a.source for a in base.search("refund order")] == ["b", "a"]
    assert base.search("the of") == []


def test_quality_flags():
    assert quality_flags("Five days.", [ARTICLE], 10) == []
    assert quality_flags(NO_ANSWER, [ARTICLE], 10) == ["unanswered_despite_articles"]
    assert quality_flags("Hm.", [], 9000) == ["no_articles_found", "slow"]


def test_logs_are_json_with_fields():
    record = logging.LogRecord("app", logging.WARNING, "", 0, "answered", None, None)
    record.fields = {"latency_ms": 12}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["severity"] == "WARNING"
    assert entry["latency_ms"] == 12


def test_gcp_backend_requires_a_project(monkeypatch):
    monkeypatch.setenv("BACKEND", "gcp")
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    with pytest.raises(ValueError):
        Settings.from_env()
