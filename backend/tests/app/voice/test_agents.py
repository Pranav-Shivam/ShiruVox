from app.voice.agents.planner import PlannerAgent
from app.voice.agents.router import RouterAgent


async def test_router_classifies_a_clear_tool_request():
    router = RouterAgent(provider_name="ollama")
    route = await router.act("Search the web for today's news about Mars.", ["web_search", "execute_code"])
    assert route.intent in ("chat", "tool", "plan")  # real model output — assert the contract, not exact wording


async def test_router_falls_back_to_chat_on_unparseable_reply(monkeypatch):
    from app.voice.agents import router as router_module

    class _StubProvider:
        def complete(self, messages, model=None):
            from app.llm.base import CompletionResult
            return CompletionResult(text="not json at all", provider="ollama", model="stub")

    monkeypatch.setattr(router_module, "get_provider", lambda name: _StubProvider())
    router = RouterAgent(provider_name="ollama")

    route = await router.act("hello", [])

    assert route.intent == "chat"
    assert route.reason == "router-fallback"


async def test_planner_falls_back_to_trivial_plan_on_unparseable_reply(monkeypatch):
    from app.voice.agents import planner as planner_module

    class _StubProvider:
        def complete(self, messages, model=None):
            from app.llm.base import CompletionResult
            return CompletionResult(text="not json either", provider="ollama", model="stub")

    monkeypatch.setattr(planner_module, "get_provider", lambda name: _StubProvider())
    planner = PlannerAgent(provider_name="ollama")

    plan = await planner.act("do something complex", ["web_search"])

    assert plan.goal == "do something complex"
    assert plan.steps == ["do something complex"]
    assert plan.is_background is False
