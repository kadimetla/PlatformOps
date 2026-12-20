"""SPIKE ONLY -- fake-model dev server for the assistant-ui spike. Not product code."""
import uvicorn
from fastapi import Response
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from gateway.browser_runtime_actor import (
    InMemoryBrowserRuntimeActorStore, StoredBrowserRuntimeActorResolver, browser_runtime_actor,
)
from gateway.browser_sessions import (
    BrowserSessionAuthenticator, BrowserSessionIssuer, BrowserSessionSigningKey,
    InMemoryBrowserSessionRepository, StaticBrowserSessionSigningKeyProvider,
)
from transports.http import create_app

ORIGIN = "http://localhost:5173"
repo = InMemoryBrowserSessionRepository(csrf_hmac_key=b"spike-csrf-key")
keys = StaticBrowserSessionSigningKeyProvider(
    BrowserSessionSigningKey(key_id="spike", secret=b"spike-signing-key-that-is-at-least-32-bytes"))
issuer = BrowserSessionIssuer(repository=repo, signing_keys=keys, csrf_hmac_key=b"spike-csrf-key")
auth = BrowserSessionAuthenticator(repository=repo, signing_keys=keys, expected_origin=ORIGIN)
resolver = StoredBrowserRuntimeActorResolver(InMemoryBrowserRuntimeActorStore(
    (browser_runtime_actor(subject="alice", email="alice@example.com"),)))

clarify = lambda: AIMessage(content="", tool_calls=[
    {"name": "select_intent", "args": {"clarifying_question": "which app?"}, "id": "1"}])
app = create_app(model=FakeMessagesListChatModel(responses=[clarify() for _ in range(50)]),
                 authenticator=auth, actor_resolver=resolver)

@app.get("/spike/login")
def spike_login(response: Response):
    issued = issuer.issue(subject="alice")
    response.headers["set-cookie"] = issued.set_cookie.as_header()
    return {"csrf_proof": issued.csrf_proof}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
