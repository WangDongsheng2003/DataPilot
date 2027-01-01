"""DataPilot 的执行图。条件边只读取状态，节点负责更新状态。"""

from functools import partial

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from agent_state import AgentState
from nodes import calculate, decide, execute_sql, plan_turn, record_step, retrieve_step, summarize


def after_plan(state: AgentState):
    return "retrieve" if state["intent"] == "analysis" else END


def after_retrieval(state: AgentState):
    return "decide" if state["outcome"] == "ready" else "record"


def after_decision(state: AgentState):
    action = state["outcome"]
    return action if action in {"calculate", "execute_sql"} else "record"


def after_sql(state: AgentState):
    return "repair_sql" if state["outcome"] == "repair_sql" else "record"


def after_record(state: AgentState):
    return "retrieve" if state["step"] < len(state["plan"]) else "summarize"


def build_graph(model):
    graph = StateGraph(AgentState)
    graph.add_node("plan_turn", partial(plan_turn, model=model))
    graph.add_node("retrieve", retrieve_step)
    graph.add_node("decide", partial(decide, model=model))
    graph.add_node("calculate", calculate)
    graph.add_node("execute_sql", execute_sql)
    graph.add_node("repair_sql", partial(decide, model=model, repair=True))
    graph.add_node("record", record_step)
    graph.add_node("summarize", partial(summarize, model=model))

    graph.add_edge(START, "plan_turn")
    graph.add_conditional_edges("plan_turn", after_plan, ["retrieve", END])
    graph.add_conditional_edges("retrieve", after_retrieval, ["decide", "record"])
    for node in ("decide", "repair_sql"):
        graph.add_conditional_edges(node, after_decision, ["calculate", "execute_sql", "record"])
    graph.add_edge("calculate", "record")
    graph.add_conditional_edges("execute_sql", after_sql, ["repair_sql", "record"])
    graph.add_conditional_edges("record", after_record, ["retrieve", "summarize"])
    graph.add_edge("summarize", END)
    return graph.compile(checkpointer=InMemorySaver())
