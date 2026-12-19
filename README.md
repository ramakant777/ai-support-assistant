# AI Support Assistant

A chatbot backend that answers customer questions from a knowledge base, remembers each conversation,
and logs signals for finding weak answers.

Built with Python, FastAPI, Gemini, Firestore, Docker and Cloud Run.

```mermaid
flowchart LR
    U[Client] --> A[FastAPI on Cloud Run]
    A -->|find articles| K[Knowledge base]
    A <-->|chat history| F[(Firestore)]
    A -->|question, history, articles| G[Gemini]
    A -->|structured logs| L[Cloud Logging]
```

## Try it locally

No cloud account is needed. Local mode keeps chats in memory and replies with the best matching
article instead of calling Gemini.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --port 8080
```

Then open <http://localhost:8080/docs>, create a session, and ask "How do refunds work?". The reply
looks like this:

```json
{
  "text": "You can request a refund within 30 days of delivery. ...",
  "sources": ["store: Refunds"],
  "quality_flags": []
}
```

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/sessions` | Start a conversation |
| POST | `/v1/sessions/{id}/messages` | Ask a question |
| GET | `/v1/sessions/{id}/messages` | Read the conversation |
| DELETE | `/v1/sessions/{id}` | Delete the conversation |
| GET | `/health` | Health check |

## How it works

1. Each `##` section of the Markdown files in `knowledge/` is an article. A keyword search finds the
   best three for a question. A follow-up with no match reuses the previous question.
2. Gemini gets those articles and the last 20 messages, and is told to answer only from them.
3. A question and its answer are saved together. If the model fails, nothing is saved and the API
   returns 503, so the client can safely retry.
4. Every answer is logged as JSON with its latency, the articles used and quality flags:
   `no_articles_found`, `unanswered_despite_articles` and `slow`. Message text is not logged.

To use your own content, replace the files in `knowledge/`.

## Run it on Google Cloud

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com aiplatform.googleapis.com \
  firestore.googleapis.com
gcloud firestore databases create --location=asia-south1
gcloud run deploy support-assistant --source . --no-allow-unauthenticated \
  --set-env-vars BACKEND=gcp,GOOGLE_CLOUD_PROJECT=YOUR_PROJECT
```

The Cloud Run service account needs the Vertex AI User and Cloud Datastore User roles.

| Variable | Default |
|---|---|
| `BACKEND` | `local` (or `gcp`) |
| `GOOGLE_CLOUD_PROJECT` | required for `gcp` |
| `GEMINI_MODEL` | `gemini-3.8-flash` |
| `GEMINI_LOCATION` | `global` |
| `KNOWLEDGE_DIR` | `knowledge` |

GitHub Actions tests every push and builds and starts the container. It also deploys pushes to `main`
once these repository variables are set: `GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`,
`GCP_DEPLOY_SERVICE_ACCOUNT` and, optionally, `GCP_REGION`.

## Limits

- There are no user accounts: anyone who can call the service and knows a session ID can read that
  chat. Keep the service private or add sign-in before real use.
- Keyword search suits a small knowledge base; a larger one would need embeddings.
- The cloud adapters are tested against fakes, not a live project.
- The sample shop data is made up.
