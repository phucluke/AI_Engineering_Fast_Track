"""Jira Analysis Agent (Week 5 / F02).

Think -> act -> observe over three read-only tools. Overdue and blockers are
computed in Python from tool results; the model only picks tools and summarizes.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any
import json, logging
from openai import (
    APIStatusError, APITimeoutError, InternalServerError, OpenAI, RateLimitError,
)
from app.openai_settings import resolve_openai
from app.observability import record_openai_usage
from app.services.jira_tools import (
    JiraAccessDenied, JiraArgError, JiraNotFound, JiraTools, JiraUpstreamError, TOOL_NAMES, ToolTrace,
)
from app.services.llm import (
    InvalidModelOutputError, UpstreamRateLimitError, UpstreamServerError,
    UpstreamTimeoutError, UpstreamUnavailableError,
)
from app.services.sprint_health import SprintHealth, analyze_sprint

log = logging.getLogger(__name__)
PROMPT_VERSION = "w5-v2"
MAX_TURNS = 4

SYSTEM_PROMPT = """You are a read-only Jira analysis agent.

You have exactly three tools:
- get_project_info(project_key)
- get_sprint_issues(project_key, sprint_id)
- get_issue_details(issue_key)

Rules:
1. Always call a tool before answering. Match the tool name the user asks for when they name one.
2. Fill arguments exactly from the request (project keys UPPERCASE like ALPHA; sprint_id integer; issue keys like ALPHA-101 / GAMMA-103).
3. Never invent issue keys, statuses, due dates, or blockers. Only use tool results.
4. There are no write tools. Do not claim you created, updated, or sent a Jira issue.
5. Never say "access denied" unless a tool result JSON contains that error. Do not refuse before calling a tool.
6. When asked about sprint health / overdue / blockers, call get_sprint_issues first. Do not compute overdue yourself; Python will classify the returned issues.
7. Keep the final answer short and grounded in tool evidence."""

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_project_info",
            "description": "Return project_key and issue_count for one project.",
            "parameters": {
                "type": "object",
                "properties": {"project_key": {"type": "string", "description": "Project key, e.g. ALPHA"}},
                "required": ["project_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_sprint_issues",
            "description": "List issues in a project sprint (read-only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_key": {"type": "string"},
                    "sprint_id": {"type": "integer"},
                },
                "required": ["project_key", "sprint_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_issue_details",
            "description": "Return one issue record by issue_key.",
            "parameters": {
                "type": "object",
                "properties": {"issue_key": {"type": "string", "description": "e.g. GAMMA-103"}},
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
]

@dataclass
class AgentResult:
    status: str  # ok | denied | error | no_tool
    summary: str
    traces: list[ToolTrace] = field(default_factory=list)
    tool_result: Any = None
    health: SprintHealth | None = None
    prompt_version: str = PROMPT_VERSION

    def first_tool(self) -> ToolTrace | None:
        return self.traces[0] if self.traces else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "summary": self.summary,
            "prompt_version": self.prompt_version,
            "traces": [asdict(t) for t in self.traces],
            "tool_result": self.tool_result,
            "health": self.health.to_dict() if self.health else None,
        }

def _parse_args(raw: str | dict | None) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    return json.loads(raw or "{}")

def _normalize_tool_args(name: str, args: dict[str, Any]) -> dict[str, Any]:
    out = dict(args)
    if "project_key" in out and out["project_key"] is not None:
        out["project_key"] = str(out["project_key"]).strip().upper()
    if "issue_key" in out and out["issue_key"] is not None:
        out["issue_key"] = str(out["issue_key"]).strip().upper()
    if "sprint_id" in out and out["sprint_id"] is not None:
        out["sprint_id"] = int(out["sprint_id"])
    if name not in TOOL_NAMES:
        raise ValueError(f"unknown tool: {name}")
    return out

class JiraAgent:
    def __init__(self, client: OpenAI | None = None, model: str | None = None, max_turns: int = MAX_TURNS):
        if client is None:
            s = resolve_openai()
            client = OpenAI(
                api_key=s["api_key"], base_url=s["base_url"], default_headers=s["default_headers"] or None,
                timeout=s["timeout"], max_retries=s["max_retries"],
            )
            self.model = model or s["model"]
        else:
            if not model:
                raise ValueError("model is required when client is injected")
            self.model = model
        self.client = client
        self.max_turns = max_turns

    def run(self, request: str, tools: JiraTools, as_of: date | None = None) -> AgentResult:
        """Run the agent loop for a free-form request. Records every tool call."""
        system = (
            f"{SYSTEM_PROMPT}\n\n"
            f"Authorized project for this session: {tools.allowed_project}. "
            "Still call the tool the user named; the tool layer enforces access."
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": request},
        ]
        last_payload: Any = None
        denied = False
        for turn in range(self.max_turns):
            # First turn must call a tool (models sometimes invent "access denied" with tool_choice=auto).
            tool_choice = "required" if not tools.traces else "auto"
            msg = self._complete(messages, allow_tools=True, tool_choice=tool_choice)
            tool_calls = msg.get("tool_calls") or []
            content = (msg.get("content") or "").strip()
            if not tool_calls:
                status = "denied" if denied else ("ok" if tools.traces else "no_tool")
                health = self._maybe_health(tools, last_payload, as_of)
                return AgentResult(
                    status=status, summary=content or ("Access denied." if denied else "No tool was called."),
                    traces=list(tools.traces), tool_result=last_payload, health=health,
                )
            # Assistant message with tool_calls must be appended before tool results.
            messages.append({"role": "assistant", "content": content or None, "tool_calls": tool_calls})
            for call in tool_calls:
                name = call["function"]["name"]
                call_id = call["id"]
                try:
                    parsed = _parse_args(call["function"].get("arguments"))
                    last_payload = tools.call(name, parsed if isinstance(parsed, dict) else {})
                    body = json.dumps(last_payload, ensure_ascii=False, default=str)
                except JiraAccessDenied:
                    denied = True
                    last_payload = None
                    body = json.dumps({"error": "access denied"})
                except JiraNotFound:
                    last_payload = None
                    body = json.dumps({"error": "not found"})
                except (JiraArgError, JiraUpstreamError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                    last_payload = None
                    body = json.dumps({"error": str(exc)})
                messages.append({"role": "tool", "tool_call_id": call_id, "content": body})
            if denied:
                # Stop after a denied tool call; do not let the model keep probing.
                return AgentResult(
                    status="denied", summary="Access denied.",
                    traces=list(tools.traces), tool_result=None, health=None,
                )
            # After the first successful tool round, ask for a short grounded summary (no more tools).
            if turn == 0 and last_payload is not None:
                messages.append({
                    "role": "user",
                    "content": "Summarize the tool result briefly. Do not call more tools.",
                })
                msg = self._complete(messages, allow_tools=False)
                summary = (msg.get("content") or "").strip() or "Done."
                health = self._maybe_health(tools, last_payload, as_of)
                return AgentResult(
                    status="ok", summary=summary,
                    traces=list(tools.traces), tool_result=last_payload, health=health,
                )
        health = self._maybe_health(tools, last_payload, as_of)
        return AgentResult(
            status="denied" if denied else "ok",
            summary="Stopped after max tool turns.",
            traces=list(tools.traces), tool_result=last_payload, health=health,
        )

    def analyze_sprint(
        self, project_key: str, sprint_id: int, tools: JiraTools, as_of: date | None = None,
        summarize: bool = True,
    ) -> AgentResult:
        """F02 path: force get_sprint_issues, classify in Python, optionally summarize."""
        project_key = project_key.strip().upper()
        as_of = as_of or date.today()
        try:
            issues = tools.get_sprint_issues(project_key, sprint_id)
        except JiraAccessDenied:
            return AgentResult(status="denied", summary="Access denied.", traces=list(tools.traces))
        except JiraNotFound:
            return AgentResult(status="error", summary="Project or sprint not found.", traces=list(tools.traces))
        health = analyze_sprint(issues, project_key, sprint_id, as_of)
        if not summarize:
            return AgentResult(
                status="ok",
                summary=f"{len(health.overdue)} overdue, {len(health.blocked)} blocked (as of {health.as_of}).",
                traces=list(tools.traces), tool_result=issues, health=health,
            )
        evidence = {
            "as_of": health.as_of,
            "issue_count": health.issue_count,
            "overdue": [asdict(x) for x in health.overdue],
            "blocked": [asdict(x) for x in health.blocked],
        }
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": (
                f"Summarize sprint health for {project_key} sprint {sprint_id}. "
                "Use ONLY this evidence JSON. List overdue and blocked issue keys with owners. "
                f"Evidence:\n{json.dumps(evidence, ensure_ascii=False)}"
            )},
        ]
        msg = self._complete(messages, allow_tools=False)
        summary = (msg.get("content") or "").strip() or (
            f"{len(health.overdue)} overdue, {len(health.blocked)} blocked."
        )
        return AgentResult(
            status="ok", summary=summary, traces=list(tools.traces), tool_result=issues, health=health,
        )

    def _maybe_health(self, tools: JiraTools, payload: Any, as_of: date | None) -> SprintHealth | None:
        if not isinstance(payload, list) or not payload:
            return None
        # Only build health when the last successful tool was get_sprint_issues.
        last_ok = next((t for t in reversed(tools.traces) if t.ok), None)
        if last_ok is None or last_ok.tool != "get_sprint_issues":
            return None
        project_key = str(last_ok.args.get("project_key", ""))
        sprint_id = int(last_ok.args.get("sprint_id", 0))
        return analyze_sprint(payload, project_key, sprint_id, as_of)

    def _complete(
        self, messages: list[dict[str, Any]], allow_tools: bool = True, tool_choice: str = "auto",
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "messages": messages,
        }
        if allow_tools:
            kwargs["tools"] = TOOL_SCHEMAS
            kwargs["tool_choice"] = tool_choice
        try:
            resp = self.client.chat.completions.create(**kwargs)
            record_openai_usage(resp)
            choice = resp.choices[0].message
            tool_calls = []
            for tc in choice.tool_calls or []:
                tool_calls.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                })
            return {"role": "assistant", "content": choice.content, "tool_calls": tool_calls}
        except (APITimeoutError, TimeoutError) as exc:
            raise UpstreamTimeoutError("upstream timeout") from exc
        except RateLimitError as exc:
            raise UpstreamRateLimitError("upstream rate limited") from exc
        except InternalServerError as exc:
            if exc.status_code == 503:
                raise UpstreamUnavailableError("upstream model overloaded") from exc
            raise UpstreamServerError("upstream server error") from exc
        except APIStatusError as exc:
            if exc.status_code == 429:
                raise UpstreamRateLimitError("upstream rate limited") from exc
            raise UpstreamServerError("upstream rejected request") from exc
        except Exception as exc:
            raise InvalidModelOutputError(str(exc)) from exc
