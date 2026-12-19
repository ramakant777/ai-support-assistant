"""HTTP API."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import logs
from app.config import Settings
from app.knowledge import KnowledgeBase
from app.models import Message, Question, Reply, Session
from app.responders import GeminiResponder, LocalResponder
from app.service import AnswerUnavailable, ChatService
from app.storage import FirestoreStore, MemoryStore, SessionNotFound


def build(settings: Settings) -> ChatService:
    knowledge = KnowledgeBase.from_directory(settings.knowledge_dir)
    if settings.backend == "local":
        return ChatService(MemoryStore(), LocalResponder(), knowledge)

    from google import genai
    from google.cloud import firestore

    gemini = genai.Client(vertexai=True, project=settings.project, location=settings.location)
    return ChatService(
        FirestoreStore(firestore.Client(project=settings.project)),
        GeminiResponder(gemini, settings.model),
        knowledge,
    )


def create_app(service: ChatService) -> FastAPI:
    app = FastAPI(title="AI Support Assistant", version="1.0.0")

    @app.exception_handler(SessionNotFound)
    def session_not_found(request: Request, error: SessionNotFound) -> JSONResponse:
        return JSONResponse({"detail": "Session not found"}, 404)

    @app.exception_handler(AnswerUnavailable)
    def answer_unavailable(request: Request, error: AnswerUnavailable) -> JSONResponse:
        return JSONResponse({"detail": "No answer right now, please try again"}, 503)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/sessions", status_code=201)
    def create_session() -> Session:
        return Session(session_id=service.store.create())

    @app.post("/v1/sessions/{session_id}/messages")
    def ask(session_id: str, question: Question) -> Reply:
        return service.ask(session_id, question.text)

    @app.get("/v1/sessions/{session_id}/messages")
    def history(session_id: str) -> list[Message]:
        return service.store.messages(session_id, limit=200)

    @app.delete("/v1/sessions/{session_id}", status_code=204)
    def delete_session(session_id: str) -> None:
        service.store.delete(session_id)

    return app


logs.configure()
app = create_app(build(Settings.from_env()))
