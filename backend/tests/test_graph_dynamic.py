import asyncio

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from sdlc.application.config import parse_pipeline_config
from sdlc.application.graph import build_graph
from sdlc.application.handlers import SkillLibrary, StepContext, StepRegistry, StepResult
from sdlc.application.run_manager import RunManager


class EchoTool:
    def __init__(self, value):
        self.value = value


class FakeSkills(SkillLibrary):
    def __init__(self, text="SKILL"):
        self.text = text

    def load(self, name):
        return f"[{name}] {self.text}"


def base_data(nodes, edges, tools=None, entry="start", runtime=None):
    return {
        "entry": entry,
        "meta": {"name": "T", "tagline": "t"},
        "layout": {"width": 100, "height": 100, "center_y": 50, "margin_x": 10, "col_gap": 20, "row_gap": 20},
        "runtime": runtime or {"max_grill_rounds": 2, "test_command": "echo ok", "agent_timeout": 5},
        "tools": tools or {},
        "nodes": nodes,
        "edges": edges,
    }


def node(id, handler, tools=None, params=None):
    return {"id": id, "handler": handler, "tools": tools or [], "params": params or {}}


async def test_fanout_join_conditional_and_interrupt_resume():
    registry = StepRegistry()

    async def split(ctx):
        return StepResult(data={"split": True}, outcome="pass")

    async def branch(ctx):
        ctx.emit("branch", f"branch {ctx.node.id}", {})
        return StepResult(data={ctx.node.id: True}, outcome="pass")

    async def join(ctx):
        assert ctx.outcomes["a"] == "pass" and ctx.outcomes["b"] == "pass"
        return StepResult(data={"joined": sorted([k for k in ctx.data if k in ("a", "b")])}, outcome="pass")

    async def human(ctx):
        answer = __import__("langgraph.types", fromlist=["interrupt"]).interrupt({"nodeId": ctx.node.id, "title": "ask"})
        return StepResult(data={"answer": answer}, outcome="pass")

    for name, fn in {"split": split, "branch": branch, "join": join, "human": human}.items():
        registry.register(name, fn)

    config = parse_pipeline_config(
        base_data(
            [
                node("start", "split"),
                node("a", "branch"),
                node("b", "branch"),
                node("join", "join"),
                node("human", "human"),
            ],
            [
                {"id": "s-a", "from": "start", "to": "a"},
                {"id": "s-b", "from": "start", "to": "b"},
                {"id": "a-j", "from": "a", "to": "join"},
                {"id": "b-j", "from": "b", "to": "join"},
                {"id": "j-h", "from": "join", "to": "human"},
            ],
        )
    )
    manager = RunManager(config)
    manager.create_run("r1")
    graph = build_graph(config, registry, {}, FakeSkills(), manager, checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "r1"}}

    first = await graph.ainvoke({"data": {"run_id": "r1"}, "outcomes": {}}, cfg)
    assert "__interrupt__" in first
    assert first["data"]["split"] is True
    assert first["data"]["joined"] == ["a", "b"]
    assert first["data"]["a"] is True and first["data"]["b"] is True
    popup = first["__interrupt__"][-1].value
    manager.node_wait("r1", config.get_node(popup["nodeId"]), popup)
    assert manager.snapshot("r1")["waiting"]["nodeId"] == "human"

    manager.begin_resume("r1")
    second = await graph.ainvoke(Command(resume={"text": "hello"}), cfg)
    assert second["data"]["answer"] == {"text": "hello"}
    assert manager.snapshot("r1")["nodes"]["human"]["status"] == "done"

    events = [e for e in manager.snapshot("r1")["events"]]
    kinds = [e["kind"] for e in events]
    assert "start" in kinds and "complete" in kinds
    assert any(e.get("nodeId") == "human" for e in events)


async def test_conditional_routing_and_rework_loop_with_iteration():
    registry = StepRegistry()

    async def work(ctx):
        count = ctx.data.get("count", 0) + 1
        return StepResult(data={"count": count}, outcome="fail" if count == 1 else "pass")

    async def done(ctx):
        return StepResult(data={"done": True}, outcome="pass")

    registry.register("work", work)
    registry.register("done", done)
    config = parse_pipeline_config(
        base_data(
            [node("work", "work"), node("done", "done")],
            [
                {"id": "w-d", "from": "work", "to": "done", "when": "pass"},
                {"id": "w-loop", "from": "work", "to": "work", "when": "fail", "kind": "rework"},
            ],
            entry="work",
        )
    )
    manager = RunManager(config)
    manager.create_run("r1")
    graph = build_graph(config, registry, {}, FakeSkills(), manager, checkpointer=MemorySaver())
    result = await graph.ainvoke({"data": {"run_id": "r1"}, "outcomes": {}}, {"configurable": {"thread_id": "r1"}})
    assert result["data"]["done"] is True
    assert result["data"]["count"] == 2
    snap = manager.snapshot("r1")
    assert snap["iteration"] == 1
    assert snap["nodes"]["work"]["visits"] == 2


async def test_tool_swap_and_new_node_with_own_tool_without_builder_changes():
    registry = StepRegistry()

    async def echo(ctx):
        tool = ctx.by_kind("echo")
        return StepResult(data={"echo": tool.value}, outcome="pass")

    registry.register("echo", echo)

    def make_config(alias):
        return parse_pipeline_config(
            base_data(
                [node("start", "echo", tools=[alias])],
                [],
                tools={alias: {"kind": "echo", "provider": "fake"}},
            )
        )

    for alias, value in [("one", "A"), ("two", "B")]:
        config = make_config(alias)
        manager = RunManager(config)
        manager.create_run("r1")
        graph = build_graph(config, registry, {alias: EchoTool(value)}, FakeSkills(), manager, checkpointer=MemorySaver())
        result = await graph.ainvoke({"data": {"run_id": "r1"}, "outcomes": {}}, {"configurable": {"thread_id": "r1"}})
        assert result["data"]["echo"] == value

    # New node with its own tool alias compiles and runs without editing build_graph.
    registry.register("echo", echo)
    config = parse_pipeline_config(
        base_data(
            [node("first", "echo", tools=["old"]), node("second", "echo", tools=["new"], params={"k": 1})],
            [{"id": "f-s", "from": "first", "to": "second"}],
            tools={"old": {"kind": "echo", "provider": "fake"}, "new": {"kind": "echo", "provider": "fake2"}},
            entry="first",
        )
    )
    manager = RunManager(config)
    manager.create_run("r1")
    graph = build_graph(
        config,
        registry,
        {"old": EchoTool("old"), "new": EchoTool("new")},
        FakeSkills(),
        manager,
        checkpointer=MemorySaver(),
    )
    result = await graph.ainvoke({"data": {"run_id": "r1"}, "outcomes": {}}, {"configurable": {"thread_id": "r1"}})
    assert result["data"]["echo"] == "new"
    assert manager.snapshot("r1")["nodes"]["second"]["status"] == "done"
