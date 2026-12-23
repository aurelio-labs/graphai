import pytest

from graphai import Graph, MaxStepsError, node, router


def _build_router_loop(max_steps: int, stop_after: int) -> tuple[Graph, dict]:
    """start -> llm(router) -> tool -> llm -> ... until the router picks end."""
    calls = {"router": 0, "tool": 0}

    @node(start=True)
    async def start(input: dict):
        """Start node"""
        return {"x": 0}

    @router
    async def llm(x: int):
        """Router that keeps calling the tool until stop_after"""
        calls["router"] += 1
        if calls["router"] > stop_after:
            return {"choice": "end", "x": x}
        return {"choice": "tool", "x": x}

    @node
    async def tool(x: int):
        """Tool node"""
        calls["tool"] += 1
        return {"x": x + 1}

    @node(end=True)
    async def end(x: int):
        """End node"""
        return {"x": x}

    graph = Graph(max_steps=max_steps)
    for n in (start, llm, tool, end):
        graph.add_node(n)
    graph.add_edge(start, llm)
    # add_router wires tool -> llm itself
    graph.add_router(sources=[tool], router=llm, destinations=[tool, end])
    graph.compile()
    return graph, calls


class TestMaxSteps:
    @pytest.mark.asyncio
    async def test_router_loop_raises_max_steps(self):
        # router never chooses end within the budget
        graph, calls = _build_router_loop(max_steps=5, stop_after=1000)
        with pytest.raises(MaxStepsError) as exc:
            await graph.execute({"input": {}})
        assert exc.value.max_steps == 5
        # start + 4 router/tool nodes were invoked, the 6th node never ran
        assert calls["router"] + calls["tool"] == 4

    @pytest.mark.asyncio
    async def test_router_loop_within_budget_completes(self):
        # start, llm, tool, llm, tool, llm(end choice), end -> 7 node invocations
        graph, calls = _build_router_loop(max_steps=7, stop_after=2)
        result = await graph.execute({"input": {}})
        assert result["x"] == 2
        assert calls == {"router": 3, "tool": 2}

    @pytest.mark.asyncio
    async def test_sequential_chain_raises_max_steps(self):
        @node(start=True)
        async def a(input: str):
            """A"""
            return {"input": input}

        @node
        async def b(input: str):
            """B"""
            return {"input": input}

        @node
        async def c(input: str):
            """C"""
            return {"input": input}

        @node(end=True)
        async def d(input: str):
            """D"""
            return {"input": input}

        graph = Graph(max_steps=2)
        for n in (a, b, c, d):
            graph.add_node(n)
        graph.add_edge(a, b)
        graph.add_edge(b, c)
        graph.add_edge(c, d)
        graph.compile()
        with pytest.raises(MaxStepsError):
            await graph.execute({"input": "x"})


@pytest.mark.asyncio
async def test_parallel_fan_out_join_loop_raises_max_steps():
    """router -> [tool_a, tool_b] -> join -> router ... must also be bounded."""
    calls = {"router": 0}

    @node(start=True)
    async def start(input: dict):
        """Start"""
        return {}

    @router(name="fan_router")
    async def fan_router(input: dict):
        """Always fans out"""
        calls["router"] += 1
        return {"choices": ["tool_a", "tool_b"]}

    @node(name="tool_a")
    async def tool_a(input: dict):
        """A"""
        return {"a": 1}

    @node(name="tool_b")
    async def tool_b(input: dict):
        """B"""
        return {"b": 2}

    @node(end=True)
    async def end(input: dict):
        """End"""
        return {}

    g = Graph(max_steps=6)
    g.add_node(start).add_node(fan_router).add_node(tool_a).add_node(tool_b).add_node(
        end
    )
    g.add_edge(start, fan_router)
    g.add_edge(fan_router, tool_a)
    g.add_edge(fan_router, tool_b)
    g.add_join([tool_a, tool_b], fan_router)
    g.add_edge(fan_router, end)

    with pytest.raises(MaxStepsError):
        await g.execute({"input": {}})
    # start(1), router(2), fan-out(3), router(4), fan-out(5), router(6) -> raise,
    # the same budget a sequential router -> tool loop gets
    assert calls["router"] == 3


@pytest.mark.asyncio
async def test_default_limit_allows_eight_tool_calls():
    # each round is two steps (router -> tool, tool -> router), so the default has
    # to leave room for an agent that calls eight tools before it ends
    graph, calls = _build_router_loop(max_steps=Graph().max_steps, stop_after=8)
    result = await graph.execute({"input": {}})
    assert result["x"] == 8
    assert calls == {"router": 9, "tool": 8}


@pytest.mark.asyncio
@pytest.mark.parametrize("joined", [True, False])
@pytest.mark.parametrize("max_steps, ran", [(2, []), (3, ["tool_a", "tool_b"])])
async def test_parallel_layer_does_not_start_at_the_limit(
    joined: bool, max_steps: int, ran: list[str]
):
    """start -> router uses one step and the layer the next, joined or not."""
    calls: list[str] = []

    @node(start=True)
    async def start(input: dict):
        """Start"""
        return {}

    @router
    async def fan_router(input: dict):
        """Picks both tools"""
        return {"choices": ["tool_a", "tool_b"]}

    @node(end=not joined)
    async def tool_a(input: dict):
        """A"""
        calls.append("tool_a")
        return {}

    @node(end=not joined)
    async def tool_b(input: dict):
        """B"""
        calls.append("tool_b")
        return {}

    @node(end=True)
    async def end(input: dict):
        """End"""
        return {}

    g = Graph(max_steps=max_steps)
    for n in (start, fan_router, tool_a, tool_b, end):
        g.add_node(n)
    g.add_edge(start, fan_router)
    g.add_parallel(fan_router, [tool_a, tool_b])
    if joined:
        g.add_join([tool_a, tool_b], end)

    if joined or not ran:
        # with a join, the move to `end` is one step more than the layer
        with pytest.raises(MaxStepsError):
            await g.execute({"input": {}})
    else:
        await g.execute({"input": {}})
    assert calls == ran
