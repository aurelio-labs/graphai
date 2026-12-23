import pytest
from graphai import node, router, Graph
from graphai.graph import GraphCompileError


@pytest.mark.asyncio
async def test_parallel_branches_merge_state():
    """Two successors from a single node should run concurrently and merge results."""

    @node(start=True)
    async def start(input: dict):
        return {}

    @node
    async def branch_a(input: dict):
        return {"a": 1}

    @node
    async def branch_b(input: dict):
        return {"b": 2}

    @node(end=True)
    async def end(input: dict):
        return {}

    g = Graph()
    # add nodes
    g.add_node(start).add_node(branch_a).add_node(branch_b).add_node(end)
    # define edges so start branches to A and B in parallel
    g.add_edge(start, branch_a)
    g.add_edge(start, branch_b)
    # both branches lead to a common end
    g.add_edge(branch_a, end)
    g.add_edge(branch_b, end)
    result = await g.execute(input={"input": {}})
    # both branch outputs should be present in the final state
    assert result.get("a") == 1
    assert result.get("b") == 2


@pytest.mark.asyncio
async def test_parallel_nested_branches():
    """Nested parallel execution (branching at multiple levels) should merge all results."""

    @node(start=True)
    async def start(input: dict):
        return {}

    @node
    async def mid(input: dict):
        return {"mid": True}

    @node
    async def branch_a(input: dict):
        return {"a": 1}

    @node
    async def branch_b(input: dict):
        return {"b": 2}

    @node(end=True)
    async def end(input: dict):
        return {}

    g = Graph()
    g.add_node(start).add_node(mid).add_node(branch_a).add_node(branch_b).add_node(end)
    # linear edge to mid
    g.add_edge(start, mid)
    # mid forks to two branches
    g.add_edge(mid, branch_a)
    g.add_edge(mid, branch_b)
    # both branches go to end
    g.add_edge(branch_a, end)
    g.add_edge(branch_b, end)

    result = await g.execute(input={"input": {}})
    assert result["mid"] is True
    assert result["a"] == 1
    assert result["b"] == 2


@pytest.mark.asyncio
async def test_add_parallel():
    """The add_parallel convenience method should wire up multiple edges for concurrent execution."""

    @node(start=True)
    async def start(input: dict):
        return {}

    @node
    async def branch_a(input: dict):
        return {"a": 1}

    @node
    async def branch_b(input: dict):
        return {"b": 2}

    @node(end=True)
    async def end(input: dict):
        return {}

    g = Graph()
    g.add_node(start).add_node(branch_a).add_node(branch_b).add_node(end)
    # use the new helper to branch in parallel
    g.add_parallel(start, [branch_a, branch_b])
    g.add_edge(branch_a, end)
    g.add_edge(branch_b, end)

    result = await g.execute(input={"input": {}})
    assert result["a"] == 1
    assert result["b"] == 2


@pytest.mark.asyncio
async def test_router_node_not_parallel():
    """A router node should still choose one successor, not branch in parallel."""

    @node(start=True)
    async def start(input: dict):
        return {}

    @router
    async def chooser(input: dict):
        # always choose branch_a
        return {"choice": "branch_a"}

    @node(name="branch_a")
    async def branch_a(input: dict):
        return {"a": 1}

    @node(name="branch_b")
    async def branch_b(input: dict):
        return {"b": 2}

    @node(end=True)
    async def end(input: dict):
        return {}

    g = Graph()
    g.add_node(start).add_node(chooser).add_node(branch_a).add_node(branch_b).add_node(
        end
    )
    # linear to router
    g.add_edge(start, chooser)
    # router can go to either branch, but chooser selects 'branch_a'
    g.add_edge(chooser, branch_a)
    g.add_edge(chooser, branch_b)
    # both branches connect to end
    g.add_edge(branch_a, end)
    g.add_edge(branch_b, end)

    result = await g.execute(input={"input": {}})
    # only branch_a should run; branch_b's output should not appear
    assert result.get("a") == 1
    assert "b" not in result

@pytest.mark.asyncio
async def test_parallel_state_brances():
    """Parallel execution without join edge will result in multiple end outputs."""

    @node(start=True)
    async def start(input: dict, state: dict):
        state["history"] = ["start"]
        return {}

    @node
    async def branch_a(input: dict, state: dict):
        state["history"].append("branch_a")
        return {}

    @node
    async def branch_b(input: dict, state: dict):
        state["history"].append("branch_b")
        return {}

    @node(end=True)
    async def end(input: dict, state: dict):
        state["history"].append("end")
        return {}

    g = Graph()
    g.add_node(start).add_node(branch_a).add_node(branch_b).add_node(end)
    # linear to router
    g.add_edge(start, branch_a)
    g.add_edge(start, branch_b)
    # both branches connect to end
    g.add_edge(branch_a, end)
    g.add_edge(branch_b, end)

    _ = await g.execute(input={"input": {}})
    # assert that the state contains everything from both branches
    state = g.get_state()
    assert "start" in state["history"] 
    assert "branch_a" in state["history"] 
    assert "branch_b" in state["history"] 
    assert "end" in state["history"] 
    # assert that we have two "end" in state history
    assert len([x for x in state["history"] if x == "end"]) == 2


@pytest.mark.asyncio
async def test_parallel_state_join():
    """Parallel execution with join edge will result in one end output."""

    @node(start=True)
    async def start(input: dict, state: dict):
        state["history"] = ["start"]
        return {}

    @node
    async def branch_a(input: dict, state: dict):
        state["history"].append("branch_a")
        return {}

    @node
    async def branch_b(input: dict, state: dict):
        state["history"].append("branch_b")
        return {}

    @node(end=True)
    async def end(input: dict, state: dict):
        state["history"].append("end")
        return {}

    g = Graph()
    g.add_node(start).add_node(branch_a).add_node(branch_b).add_node(end)
    # linear to router
    g.add_edge(start, branch_a)
    g.add_edge(start, branch_b)
    # both branches connect to end via join
    g.add_join([branch_a, branch_b], end)

    _ = await g.execute(input={"input": {}})
    # assert that the state contains everything from both branches
    state = g.get_state()
    assert "start" in state["history"]
    assert "branch_a" in state["history"]
    assert "branch_b" in state["history"]
    assert "end" in state["history"]
    # assert that we only have one "end" in state history
    assert len([x for x in state["history"] if x == "end"]) == 1


@pytest.mark.asyncio
async def test_router_parallel_choices():
    """Router returning multiple choices should execute all in parallel."""

    @node(start=True)
    async def start(input: dict):
        return {}

    @router
    async def parallel_router(input: dict):
        return {"choices": ["tool_a", "tool_b"]}

    @node(name="tool_a")
    async def tool_a(input: dict):
        return {"a_result": 1}

    @node(name="tool_b")
    async def tool_b(input: dict):
        return {"b_result": 2}

    @node(end=True)
    async def end(input: dict):
        return {}

    g = Graph()
    g.add_node(start).add_node(parallel_router).add_node(tool_a).add_node(tool_b).add_node(end)
    g.add_edge(start, parallel_router)
    g.add_edge(parallel_router, tool_a)
    g.add_edge(parallel_router, tool_b)
    g.add_edge(tool_a, end)
    g.add_edge(tool_b, end)

    result = await g.execute({"input": {}})

    assert "tool_a" in result["choices"]
    assert "tool_b" in result["choices"]
    assert result.get("a_result") == 1
    assert result.get("b_result") == 2


@pytest.mark.asyncio
async def test_router_parallel_with_join():
    """Router with join should return to specified node after parallel execution."""

    call_count = {"router": 0}

    @node(start=True)
    async def start(input: dict):
        return {}

    @router(name="parallel_router")
    async def parallel_router(input: dict):
        call_count["router"] += 1
        if call_count["router"] > 1:
            return {"choice": "end"}
        return {
            "choices": ["tool_a", "tool_b"],
        }

    @node(name="tool_a")
    async def tool_a(input: dict):
        return {"a_result": 1}

    @node(name="tool_b")
    async def tool_b(input: dict):
        return {"b_result": 2}

    @node(name="tool_c")
    async def tool_c(input: dict):
        return {"c_result": 3}

    @node(end=True)
    async def end(input: dict):
        return {"final": "done"}

    g = Graph()
    g.add_node(start).add_node(parallel_router).add_node(tool_a).add_node(tool_b).add_node(tool_c).add_node(end)
    g.add_edge(start, parallel_router)
    g.add_edge(parallel_router, tool_a)
    g.add_edge(parallel_router, tool_b)
    g.add_edge(parallel_router, tool_c)
    g.add_join([tool_a, tool_b, tool_c], parallel_router)
    g.add_edge(parallel_router, end)

    result = await g.execute({"input": {}})

    assert call_count["router"] == 2
    assert "a_result" in result
    assert "b_result" in result
    assert "c_result" not in result
    assert result["final"] == "done"


@pytest.mark.asyncio
async def test_router_single_choice_still_works():
    """Existing single-choice router behavior should be unchanged."""

    @node(start=True)
    async def start(input: dict):
        return {}

    @router
    async def single_router(input: dict):
        return {"choice": "tool_a"}

    @node(name="tool_a")
    async def tool_a(input: dict):
        return {"a_result": 1}

    @node(name="tool_b")
    async def tool_b(input: dict):
        return {"b_result": 2}

    @node(end=True)
    async def end(input: dict):
        return {}

    g = Graph()
    g.add_node(start).add_node(single_router).add_node(tool_a).add_node(tool_b).add_node(end)
    g.add_edge(start, single_router)
    g.add_edge(single_router, tool_a)
    g.add_edge(single_router, tool_b)
    g.add_edge(tool_a, end)
    g.add_edge(tool_b, end)

    result = await g.execute({"input": {}})

    assert result["a_result"] == 1
    assert "b_result" not in result
    assert "parallel_results" not in result


@pytest.mark.asyncio
async def test_router_parallel_duplicate_node_names():
    """Router returning duplicate node names should execute the same node multiple times.

    Uses different sleep durations (1s vs 3s) to verify all branches are waited for.
    """
    import asyncio

    call_count = {"tool_a": 0, "router": 0}
    sleep_times = [3, 3, 1]  # Last invocation is fast, others are slow

    @node(start=True)
    async def start(input: dict):
        return {}

    @router(name="parallel_router")
    async def parallel_router(input: dict):
        call_count["router"] += 1
        if call_count["router"] > 1:
            return {"choice": "end"}
        # Return the same node name multiple times
        return {"choices": ["tool_a", "tool_a", "tool_a"]}

    @node(name="tool_a")
    async def tool_a(input: dict):
        call_count["tool_a"] += 1
        sleep_time = sleep_times.pop()
        await asyncio.sleep(sleep_time)
        return {"a_result": call_count["tool_a"]}

    @node(end=True)
    async def end(input: dict):
        return {"final": "done"}

    g = Graph()
    g.add_node(start).add_node(parallel_router).add_node(tool_a).add_node(end)
    g.add_edge(start, parallel_router)
    g.add_edge(parallel_router, tool_a)
    g.add_join([tool_a], parallel_router)
    g.add_edge(parallel_router, end)

    result = await g.execute({"input": {}})

    # tool_a should have been called 3 times (once for each duplicate in choices)
    assert call_count["tool_a"] == 3
    # Router should have been called twice (first for parallel, second to continue to end)
    assert call_count["router"] == 2
    assert result["final"] == "done"


@pytest.mark.asyncio
async def test_router_parallel_mixed_duplicate_nodes():
    """Router returning a mix of unique and duplicate node names."""
    import asyncio

    call_count = {"tool_a": 0, "tool_b": 0, "router": 0}

    @node(start=True)
    async def start(input: dict):
        return {}

    @router(name="parallel_router")
    async def parallel_router(input: dict):
        call_count["router"] += 1
        if call_count["router"] > 1:
            return {"choice": "end"}
        # Mix of unique and duplicate nodes
        return {"choices": ["tool_a", "tool_b", "tool_a", "tool_b", "tool_a"]}

    @node(name="tool_a")
    async def tool_a(input: dict):
        call_count["tool_a"] += 1
        await asyncio.sleep(0.01)
        return {"a_count": call_count["tool_a"]}

    @node(name="tool_b")
    async def tool_b(input: dict):
        call_count["tool_b"] += 1
        await asyncio.sleep(0.01)
        return {"b_count": call_count["tool_b"]}

    @node(end=True)
    async def end(input: dict):
        return {"final": "done"}

    g = Graph()
    g.add_node(start).add_node(parallel_router).add_node(tool_a).add_node(tool_b).add_node(end)
    g.add_edge(start, parallel_router)
    g.add_edge(parallel_router, tool_a)
    g.add_edge(parallel_router, tool_b)
    g.add_join([tool_a, tool_b], parallel_router)
    g.add_edge(parallel_router, end)

    result = await g.execute({"input": {}})

    # tool_a should have been called 3 times
    assert call_count["tool_a"] == 3
    # tool_b should have been called 2 times
    assert call_count["tool_b"] == 2
    # Router called twice
    assert call_count["router"] == 2
    assert result["final"] == "done"


def _build_router_as_join_source(picks: list[dict]) -> tuple[Graph, list[str]]:
    """start -> [llm(router), other] -> join -> end, where llm makes `picks` in order."""
    ran: list[str] = []
    remaining = iter(picks)

    @node(start=True)
    async def start(input: dict):
        """Start"""
        return {}

    @router
    async def llm(input: dict):
        """Router that is also a join source"""
        ran.append("llm")
        return dict(next(remaining))

    @node
    async def tool_a(input: dict):
        """A"""
        ran.append("tool_a")
        return {"a": 1}

    @node
    async def tool_b(input: dict):
        """B"""
        ran.append("tool_b")
        return {"b": 2}

    @node
    async def other(input: dict):
        """The other parallel branch"""
        ran.append("other")
        return {"other": 3}

    @node(end=True)
    async def end(input: dict):
        """End"""
        ran.append("end")
        return {}

    g = Graph()
    for n in (start, llm, tool_a, tool_b, other, end):
        g.add_node(n)
    g.add_parallel(start, [llm, other])
    # tools go back to the router, which picks end once it is done
    g.add_router(sources=[tool_a, tool_b], router=llm, destinations=[tool_a, end])
    g.add_edge(llm, tool_b)
    g.add_join([llm, other], end)
    g.compile()
    return g, ran


@pytest.mark.asyncio
async def test_router_in_join_runs_its_choice():
    """A router's pick must run even when the router is also a join source."""
    g, ran = _build_router_as_join_source([{"choice": "tool_a"}, {"choice": "end"}])
    result = await g.execute({"input": {}})
    assert ran.count("tool_a") == 1
    assert result["a"] == 1 and result["other"] == 3
    # picking the join's destination means waiting at the join, not running it twice
    assert ran.count("end") == 1
    assert ran[-1] == "end"


@pytest.mark.asyncio
async def test_router_in_join_runs_all_its_choices():
    """The same for a router that picks several nodes at once."""
    g, ran = _build_router_as_join_source(
        [{"choices": ["tool_a", "tool_b"]}, {"choice": "end"}]
    )
    g.add_join(["tool_a", "tool_b"], "llm")
    result = await g.execute({"input": {}})
    assert ran.count("tool_a") == ran.count("tool_b") == ran.count("end") == 1
    assert result["a"] == 1 and result["b"] == 2 and result["other"] == 3


def _build_recorded(
    names: list[str], picks: dict[str, list[dict]]
) -> tuple[Graph, list[str]]:
    """Graph of the named nodes, start and end included, that record when they run.
    Names in `picks` are routers, which make those picks in order."""
    ran: list[str] = []
    g = Graph()

    def _add(name: str):
        remaining = iter(picks.get(name, []))

        async def fn(input: dict):
            """Records its run"""
            ran.append(name)
            return dict(next(remaining)) if name in picks else {name: True}

        if name in picks:
            g.add_node(router(name=name)(fn))
        else:
            g.add_node(node(name=name, start=name == "start", end=name == "end")(fn))

    for name in ("start", *names, "end"):
        _add(name)
    return g, ran


@pytest.mark.asyncio
@pytest.mark.parametrize("nested", [False, True])
async def test_join_of_last_steps_runs_its_destination(nested: bool):
    """The join's sources can be further along than the layer's first nodes."""
    g, ran = _build_recorded(["a1", "a2", "b1", "b2", "c", "d"], {})
    g.add_parallel("start", ["a1", "b1"])
    if nested:
        # a1 opens a layer of its own, which joins at a2
        g.add_parallel("a1", ["c", "d"])
        g.add_join(["c", "d"], "a2")
    else:
        g.add_edge("a1", "a2")
    g.add_edge("b1", "b2")
    g.add_join(["a2", "b2"], "end")
    result = await g.execute({"input": {}})
    assert ran.count("end") == 1 and ran[-1] == "end"
    assert ran.count("a2") == ran.count("b2") == 1
    assert result["a2"] and result["b2"] and result["end"]


@pytest.mark.asyncio
@pytest.mark.parametrize("sources", [["c1", "d1", "b"], ["c2", "d2", "b"]])
async def test_join_shared_with_an_outer_branch_runs_once(sources: list[str]):
    """An inner layer leaves a join to the outer one when that has a source too."""
    g, ran = _build_recorded(["a", "b", "c1", "c2", "d1", "d2"], {})
    g.add_parallel("start", ["a", "b"])
    g.add_parallel("a", ["c1", "d1"])
    g.add_edge("c1", "c2")
    g.add_edge("d1", "d2")
    g.add_join([*sources], "end")
    result = await g.execute({"input": {}})
    assert ran.count("end") == 1 and ran[-1] == "end"
    assert all(result[source] for source in sources)


@pytest.mark.asyncio
async def test_nested_router_loop_joins_without_the_tools_it_did_not_pick():
    """A tool left out of the router's picks doesn't hold up its own join."""
    g, ran = _build_recorded(
        ["llm", "tool_a", "tool_b", "tool_c", "other", "after"],
        {"llm": [{"choices": ["tool_a", "tool_b"]}, {"choice": "after"}]},
    )
    g.add_parallel("start", ["llm", "other"])
    g.add_parallel("llm", ["tool_a", "tool_b", "tool_c", "after"])
    g.add_join(["tool_a", "tool_b", "tool_c"], "llm")
    g.add_join(["after", "other"], "end")
    await g.execute({"input": {}})
    assert ran.count("llm") == 2 and "tool_c" not in ran
    assert ran.count("after") == ran.count("end") == 1 and ran[-1] == "end"


@pytest.mark.asyncio
async def test_nested_router_loop_skips_a_tool_with_a_join_of_its_own():
    """A skipped tool that splits and rejoins still belongs to the router's layer."""
    g, ran = _build_recorded(
        ["llm", "t1", "t2", "t3", "p", "q", "z", "other", "after"],
        {"llm": [{"choices": ["t1", "t2"]}, {"choice": "after"}]},
    )
    g.add_parallel("start", ["llm", "other"])
    g.add_parallel("llm", ["t1", "t2", "t3", "after"])
    g.add_parallel("t3", ["p", "q"])
    g.add_join(["p", "q"], "z")
    g.add_join(["t1", "t2", "z"], "llm")
    g.add_join(["after", "other"], "end")
    await g.execute({"input": {}})
    assert ran.count("llm") == 2 and "t3" not in ran
    assert ran.count("after") == ran.count("end") == 1 and ran[-1] == "end"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "pick, tools",
    [
        ({"choice": "tool_a"}, ["tool_a"]),
        ({"choices": ["tool_a", "tool_b"]}, ["tool_a", "tool_b"]),
    ],
)
async def test_router_in_join_whose_tools_lead_to_its_destination(
    pick: dict, tools: list[str]
):
    """The destination runs once, after every branch, not once more in the branch."""
    g, ran = _build_recorded(["llm", "tool_a", "tool_b", "other"], {"llm": [pick]})
    g.add_parallel("start", ["llm", "other"])
    g.add_parallel("llm", ["tool_a", "tool_b"])
    g.add_edge("tool_a", "end")
    g.add_edge("tool_b", "end")
    g.add_join(["llm", "other"], "end")
    result = await g.execute({"input": {}})
    assert sorted(ran) == sorted(["start", "llm", "other", *tools, "end"])
    assert ran[-1] == "end"
    assert result["other"] and all(result[tool] for tool in tools)


def test_compile_reaches_a_node_that_only_a_join_leads_to():
    g, _ = _build_recorded(["a", "b"], {})
    g.add_parallel("start", ["a", "b"])
    g.add_join(["a", "b"], "end")
    g.compile(strict=True)


def test_compile_refuses_a_join_that_nothing_leads_to():
    g, _ = _build_recorded(["a", "b", "c"], {})
    g.add_edge("start", "end")
    g.add_join(["a", "b"], "c")
    with pytest.raises(GraphCompileError, match=r"\['a', 'b', 'c'\]"):
        g.compile()


def test_strict_compile_refuses_a_loop_through_a_join():
    g, _ = _build_recorded(["llm", "a", "b"], {"llm": []})
    g.add_edge("start", "llm")
    g.add_parallel("llm", ["a", "b", "end"])
    g.add_join(["a", "b"], "llm")
    g.compile()
    with pytest.raises(GraphCompileError, match="cycle detected"):
        g.compile(strict=True)
