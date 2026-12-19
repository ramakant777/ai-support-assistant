"""Conversation storage: in memory, or in Firestore."""

from threading import Lock
from typing import Any, Protocol
from uuid import uuid4

from app.models import Message


class SessionNotFound(Exception):
    pass


class Store(Protocol):
    def create(self) -> str: ...
    def messages(self, session_id: str, limit: int) -> list[Message]: ...
    def append(self, session_id: str, messages: list[Message]) -> None: ...
    def delete(self, session_id: str) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self._sessions: dict[str, list[Message]] = {}
        self._lock = Lock()

    def create(self) -> str:
        session_id = uuid4().hex
        with self._lock:
            self._sessions[session_id] = []
        return session_id

    def messages(self, session_id: str, limit: int) -> list[Message]:
        with self._lock:
            return self._get(session_id)[-limit:]

    def append(self, session_id: str, messages: list[Message]) -> None:
        with self._lock:
            self._get(session_id).extend(messages)

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._get(session_id)
            del self._sessions[session_id]

    def _get(self, session_id: str) -> list[Message]:
        try:
            return self._sessions[session_id]
        except KeyError:
            raise SessionNotFound(session_id) from None


class FirestoreStore:
    """One document per session, with its messages in a subcollection."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def create(self) -> str:
        from google.cloud import firestore

        session_id = uuid4().hex
        self._document(session_id).set({"created_at": firestore.SERVER_TIMESTAMP})
        return session_id

    def messages(self, session_id: str, limit: int) -> list[Message]:
        from google.cloud import firestore

        self._require(session_id)
        newest_first = (
            self._document(session_id)
            .collection("messages")
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .stream()
        )
        return [Message.model_validate(doc.to_dict()) for doc in newest_first][::-1]

    def append(self, session_id: str, messages: list[Message]) -> None:
        self._require(session_id)
        collection = self._document(session_id).collection("messages")
        batch = self._client.batch()  # A question and its answer are saved together or not at all.
        for message in messages:
            batch.set(collection.document(), message.model_dump())
        batch.commit()

    def delete(self, session_id: str) -> None:
        self._require(session_id)
        self._client.recursive_delete(self._document(session_id))

    def _document(self, session_id: str) -> Any:
        return self._client.collection("sessions").document(session_id)

    def _require(self, session_id: str) -> None:
        if not self._document(session_id).get().exists:
            raise SessionNotFound(session_id)
