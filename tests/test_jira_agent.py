"""Agent API tests with a fake chat-completions client. No network."""
from types import SimpleNamespace
from datetime import date
import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.routes.agent import get_agent
from app.services.jira_agent import JiraAgent
from app.services.jira_tools import JiraTools
from app.services.llm import UpstreamRateLimitError

class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []

class FakeCompletions:
    def __init__(self, queue):
        self.queue = list(queue)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.queue:
            raise AssertionError("unexpected LLM call")
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(choices=[SimpleNamespace(message=item)])

class FakeChat:
    def __init__(self, completions: FakeCompletions):
        self.completions = completions

class FakeLLMClient:
    def __init__(self, queue):
        self.chat = FakeChat(FakeCompletions(queue))

def _tool_call(name: str, args: dict, call_id: str = "call_1"):
    fn = SimpleNamespace(name=name, arguments=json.dumps(args))
    return SimpleNamespace(id=call_id, type="function", function=fn)

def _agent_client(queue):
    agent = JiraAgent(client=FakeLLMClient(queue), model="test-model")
    app.dependency_overrides[get_agent] = lambda: agent
    return TestClient(app), agent

@pytest.fixture(autouse=True)
def _reset():
    yield
    app.dependency_overrides.clear()

def test_agent_run_selects_get_project_info():
    queue = [
        FakeMessage(tool_calls=[_tool_call("get_project_info", {"project_key": "ALPHA"})]),
        FakeMessage(content="ALPHA has 10 issues."),
    ]
    client, _ = _agent_client(queue)
    r = client.post(
        "/agent/run",
        json={"request": "Use get_project_info on Project ALPHA with {'project_key': 'ALPHA'}"},
        headers={"X-Allowed-Project": "ALPHA"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["traces"][0]["tool"] == "get_project_info"
    assert body["traces"][0]["args"] == {"project_key": "ALPHA"}
    assert body["traces"][0]["ok"] is True
    assert body["tool_result"]["issue_count"] == 10

def test_agent_run_unauthorized_tool_is_blocked():
    queue = [
        FakeMessage(tool_calls=[_tool_call("get_sprint_issues", {"project_key": "BETA", "sprint_id": 12})]),
        FakeMessage(content="Access was denied for BETA."),
    ]
    client, _ = _agent_client(queue)
    r = client.post(
        "/agent/run",
        json={"request": "Use get_sprint_issues on Project BETA with {'project_key': 'BETA', 'sprint_id': 12}"},
        headers={"X-Allowed-Project": "ALPHA"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "denied"
    assert body["traces"][0]["ok"] is False
    assert body["traces"][0]["status_code"] == 403
    assert body["tool_result"] is None
    assert "BETA-101" not in json.dumps(body)

def test_agent_run_missing_header_403_before_llm():
    client, agent = _agent_client([FakeMessage(content="should not run")])
    r = client.post("/agent/run", json={"request": "Use get_project_info on Project ALPHA"})
    assert r.status_code == 403
    # Lazy agent should not have been asked to call the model; override still set but create unused.
    assert agent.client.chat.completions.calls == []

def test_analyze_sprint_overdue_and_blocked():
    # summarize=False avoids a second LLM call after the forced tool path.
    agent = JiraAgent(client=FakeLLMClient([]), model="test-model")
    app.dependency_overrides[get_agent] = lambda: agent
    client = TestClient(app)
    r = client.post(
        "/analyze-sprint",
        json={"project_key": "ALPHA", "sprint_id": 12, "as_of": "2026-12-01", "summarize": False},
        headers={"X-Allowed-Project": "ALPHA"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["traces"][0]["tool"] == "get_sprint_issues"
    assert body["health"]["issue_count"] == 10
    assert [x["issue_key"] for x in body["health"]["overdue"]] == [
        "ALPHA-102", "ALPHA-103", "ALPHA-105", "ALPHA-107",
    ]
    assert [x["issue_key"] for x in body["health"]["blocked"]] == ["ALPHA-103", "ALPHA-107"]
    # Statuses match the source fixture.
    assert body["health"]["blocked"][0]["status"] == "Blocked"
    assert body["health"]["blocked"][0]["blocker"] == "Awaiting API contract"

def test_analyze_sprint_cross_project_refused_before_tool():
    agent = JiraAgent(client=FakeLLMClient([FakeMessage(content="no")]), model="test-model")
    app.dependency_overrides[get_agent] = lambda: agent
    client = TestClient(app)
    r = client.post(
        "/analyze-sprint",
        json={"project_key": "BETA", "sprint_id": 12, "summarize": False},
        headers={"X-Allowed-Project": "ALPHA"},
    )
    assert r.status_code == 403
    assert agent.client.chat.completions.calls == []

def test_analyze_sprint_with_summary_uses_evidence_only():
    queue = [FakeMessage(content="Overdue: ALPHA-102 (Binh). Blocked: ALPHA-103 (Chi).")]
    client, _ = _agent_client(queue)
    r = client.post(
        "/analyze-sprint",
        json={"project_key": "ALPHA", "sprint_id": 12, "as_of": "2026-12-01", "summarize": True},
        headers={"X-Allowed-Project": "ALPHA"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "ALPHA-102" in body["summary"] or "Overdue" in body["summary"]
    assert body["traces"][0]["tool"] == "get_sprint_issues"

def test_agent_run_maps_rate_limit():
    client, _ = _agent_client([UpstreamRateLimitError("upstream rate limited")])
    # UpstreamRateLimitError is raised from _complete only for OpenAI RateLimitError.
    # Inject via a custom agent that raises on run.
    class Boom:
        def run(self, *a, **k):
            raise UpstreamRateLimitError("upstream rate limited")
        def analyze_sprint(self, *a, **k):
            raise UpstreamRateLimitError("upstream rate limited")
    app.dependency_overrides[get_agent] = lambda: Boom()
    r = client.post(
        "/agent/run", json={"request": "hello"}, headers={"X-Allowed-Project": "ALPHA"},
    )
    assert r.status_code == 429

def test_direct_analyze_sprint_python_path():
    agent = JiraAgent(client=FakeLLMClient([]), model="test-model")
    with JiraTools(allowed_project="GAMMA") as tools:
        result = agent.analyze_sprint("GAMMA", 12, tools, as_of=date(2026, 12, 1), summarize=False)
    assert result.status == "ok"
    assert [x.issue_key for x in result.health.blocked] == ["GAMMA-103", "GAMMA-107"]
