"""Conversation workflow, independent of HTTP and of any cloud service."""

import logging
import time

from app.knowledge import Article, KnowledgeBase
from app.models import Message, Reply
from app.responders import NO_ANSWER, Responder
from app.storage import Store

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 20  # Messages sent to the model: the last ten question and answer pairs.


class AnswerUnavailable(Exception):
    pass


class ChatService:
    def __init__(self, store: Store, responder: Responder, knowledge: KnowledgeBase) -> None:
        self.store = store
        self._responder = responder
        self._knowledge = knowledge

    def ask(self, session_id: str, question: str) -> Reply:
        history = self.store.messages(session_id, HISTORY_LIMIT)
        articles = self._find_articles(question, history)
        asked = Message(role="user", text=question)
        started = time.perf_counter()
        try:
            text = self._responder.answer(question, history, articles).strip()
        except Exception as error:
            logger.exception("answer_failed", extra={"fields": {"session_id": session_id}})
            raise AnswerUnavailable from error
        latency_ms = round((time.perf_counter() - started) * 1000)
        if not text:
            logger.error("answer_empty", extra={"fields": {"session_id": session_id}})
            raise AnswerUnavailable

        sources = [] if text == NO_ANSWER else [article.source for article in articles]
        flags = quality_flags(text, articles, latency_ms)
        self.store.append(
            session_id, [asked, Message(role="assistant", text=text, sources=sources)]
        )
        # Log sizes and flags rather than message text, which can hold personal data.
        fields = {
            "session_id": session_id,
            "latency_ms": latency_ms,
            "history_messages": len(history),
            "articles": [article.source for article in articles],
            "answer_chars": len(text),
            "quality_flags": flags,
        }
        logger.log(logging.WARNING if flags else logging.INFO, "answered", extra={"fields": fields})
        return Reply(text=text, sources=sources, quality_flags=flags)

    def _find_articles(self, question: str, history: list[Message]) -> list[Article]:
        found = self._knowledge.search(question)
        if found:
            return found
        # A follow-up such as "how long does that take?" may only match with the last question.
        previous = [message.text for message in history if message.role == "user"]
        return self._knowledge.search(previous[-1]) if previous else []


def quality_flags(text: str, articles: list[Article], latency_ms: int) -> list[str]:
    """Signals for finding weak answers in the logs."""
    flags = []
    if not articles:
        flags.append("no_articles_found")
    elif text == NO_ANSWER:
        flags.append("unanswered_despite_articles")
    if latency_ms > 5000:
        flags.append("slow")
    return flags
