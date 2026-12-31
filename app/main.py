"""Delivery Assistant API. Week 2 meeting notes plus W3–W7 project-scoped routes."""
from pathlib import Path
from typing import Any
from uuid import uuid4
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from app.logutil import install as install_log_redaction
from app.observability import begin_request, finish_request
from app.schemas import AnalyzeMeetingResponse, MeetingNotesRequest
from app.services.llm import (
    InvalidModelOutputError, LLMService, UpstreamRateLimitError,
    UpstreamServerError, UpstreamTimeoutError, UpstreamUnavailableError,
)
import logging

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
install_log_redaction()
log = logging.getLogger("delivery")

app = FastAPI(title="AI Delivery Assistant", version="0.7")
_llm: LLMService | None = None

from app.routes.auth import router as auth_router  # Week 7: login + bearer tokens
app.include_router(auth_router)
from app.routes.ops import router as ops_router  # Week 7: health and metrics
app.include_router(ops_router)
from app.routes.search import router as search_router  # Week 3: POST /search
app.include_router(search_router)
from app.routes.ask import router as ask_router  # Week 4: POST /ask (cited answer)
app.include_router(ask_router)
from app.routes.agent import router as agent_router  # Week 5: Jira Analysis Agent (F02)
app.include_router(agent_router)
from app.routes.reports import router as reports_router  # Week 6: weekly report + approval (F03/F04)
app.include_router(reports_router)

@app.middleware("http")
async def observe_requests(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or uuid4().hex[:12]
    ctx = begin_request(request_id, request.method, request.url.path)
    response = await call_next(request)
    rec = finish_request(
        ctx, response.status_code,
        getattr(request.state, "user_id", None),
        getattr(request.state, "project", None),
    )
    response.headers["X-Request-Id"] = request_id
    log.info("request id=%s method=%s path=%s status=%s ms=%s user=%s project=%s tokens=%s/%s cost=%s",
             rec["request_id"], rec["method"], rec["path"], rec["status"], rec["latency_ms"],
             rec["user_id"], rec["project"], rec["prompt_tokens"], rec["completion_tokens"],
             rec["estimated_cost_usd"])
    return response

class _LazyLLM:
    """Defer LLM client creation until a valid request is handled."""
    def analyze_meeting(self, meeting_text: str) -> AnalyzeMeetingResponse:
        global _llm
        if _llm is None:
            _llm = LLMService()
        return _llm.analyze_meeting(meeting_text)

def get_llm_service() -> Any:
    return _LazyLLM()

@app.post("/analyze-meeting", response_model=AnalyzeMeetingResponse)
def analyze_meeting(
    body: MeetingNotesRequest,
    llm: Any = Depends(get_llm_service),
) -> AnalyzeMeetingResponse:
    try:
        return llm.analyze_meeting(body.meeting_text)
    except UpstreamTimeoutError as exc:
        raise HTTPException(status_code=504, detail="upstream timeout") from exc
    except UpstreamRateLimitError as exc:
        raise HTTPException(status_code=429, detail="upstream rate limited") from exc
    except UpstreamUnavailableError as exc:
        raise HTTPException(status_code=503, detail="upstream model overloaded") from exc
    except UpstreamServerError as exc:
        raise HTTPException(status_code=502, detail="upstream server error") from exc
    except InvalidModelOutputError as exc:
        raise HTTPException(status_code=502, detail="invalid model output") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="LLM settings missing; check .env") from exc
