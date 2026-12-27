from uuid import uuid4
import pytest
from app.agents.catalogue.models import AgentDefinition
from app.agents.execution.engine import AgentExecutionContext
from app.agents.runtime.invoker import AgentInvocationError, LLMJsonAgentInvoker
from app.ai.gateway import AIResponse
from app.ai.model_profiles import ModelProfileSet

class FakeGateway:
    def __init__(self, content='{"quality":"pass"}'):
        self.content = content
        self.calls = []
    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return AIResponse(content=self.content, model="mock/model",
                          prompt_tokens=12, completion_tokens=7, total_tokens=19,
                          provider_request_id="mock-request")

@pytest.fixture
def agent():
    return AgentDefinition.model_validate({
        "schema_version": "1.0", "kind": "agent",
        "id": "reqstudio.agent.requirements.clarity", "name": "Clarity Agent",
        "version": "1.0.0", "status": "published", "publisher": "reqstudio",
        "capabilities": ["clarity"], "input_schema_ref": "reqstudio.schema.requirement",
        "output_schema_ref": "reqstudio.schema.findings",
        "instructions": {"asset": "instructions.md", "version": "1.0.0"},
        "model_requirements": {"model_profile": "test"},
        "resource_limits": {"timeout_seconds": 15, "max_output_tokens": 800},
    })

@pytest.fixture
def profiles():
    return ModelProfileSet.model_validate({
        "schema_version": "1.0", "default_profile": "test",
        "profiles": {"test": {"model": "mock/model", "api_key_env": "MOCK_API_KEY",
                              "timeout_seconds": 60, "max_output_tokens": 4000,
                              "temperature": 0}},
    })

def make_context():
    return AgentExecutionContext(
        run_id=uuid4(), organization_id=uuid4(), project_id=uuid4(),
        requested_by_subject="test-user",
        instruction_assets={("reqstudio.agent.requirements.clarity", "1.0.0"): "Assess clarity."},
    )

def test_invoker_uses_instruction_snapshot_and_returns_json(agent, profiles):
    gateway = FakeGateway()
    result = LLMJsonAgentInvoker(profiles, gateway).invoke(
        agent, {"requirement": "shall respond"}, make_context())
    assert result == {"quality": "pass"}
    call = gateway.calls[0]
    assert "Assess clarity." in call["system_prompt"]
    assert call["timeout_seconds"] == 15
    assert call["max_output_tokens"] == 800
    assert call["user_payload"]["output_schema_ref"] == "reqstudio.schema.findings"

@pytest.mark.parametrize("content", ["not-json", "[]", "null", '"text"'])
def test_invoker_rejects_non_object_or_invalid_json(agent, profiles, content):
    with pytest.raises(AgentInvocationError):
        LLMJsonAgentInvoker(profiles, FakeGateway(content)).invoke(
            agent, {"requirement": "x"}, make_context())

def test_invoker_requires_instruction_snapshot(agent, profiles):
    empty = AgentExecutionContext(uuid4(), uuid4(), uuid4(), "test-user")
    with pytest.raises(AgentInvocationError, match="Instruction snapshot is missing"):
        LLMJsonAgentInvoker(profiles, FakeGateway()).invoke(agent, {}, empty)

def test_invoker_rejects_unknown_profile(agent, profiles):
    changed = agent.model_copy(update={"model_requirements": {"model_profile": "missing"}})
    with pytest.raises(AgentInvocationError, match="Unknown AI model profile"):
        LLMJsonAgentInvoker(profiles, FakeGateway()).invoke(changed, {}, make_context())
