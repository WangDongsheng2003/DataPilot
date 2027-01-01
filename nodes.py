"""每个节点只返回它更新的状态字段。"""

import json
import re
import sqlite3
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from agent_state import AgentState, MAX_REPAIRS, Plan
from database import sales_schema
from prompts import ANSWER, DECIDE, PLAN, REPAIR
from tools import calculate_conversion_rate, query_sales, search_knowledge


def as_json(value):
    return json.dumps(value, ensure_ascii=False)


def current(state: AgentState):
    return state["plan"][state["step"]]


def plan_turn(state: AgentState, model):
    # 只在这里开始新一轮。规划器看最近的对话，不沿用上一轮的 SQL 或来源。
    history = state["messages"][-9:]
    planner = model.bind(response_format={"type": "json_object"})
    request = [SystemMessage(content=PLAN), *history]
    for _ in range(2):
        raw = planner.invoke(request)
        try:
            plan = Plan.model_validate_json(raw.content)
            break
        except ValidationError:
            request.append(HumanMessage(content="请按指定 JSON 格式重新规划，检查步骤数量、类型和必填字段。"))
    else:
        plan = Plan(intent="clarify", reply="未能生成有效计划，请把问题拆成更小的任务。")

    update = {
        "intent": plan.intent, "plan": [s.model_dump() for s in plan.steps],
        "step": 0, "findings": [], "sources": [], "sql_history": [],
        "sql": "", "repairs": 0, "sql_error": "", "evidence": "",
        "args": {}, "outcome": "", "result": "",
    }
    if plan.intent != "analysis":
        update["messages"] = [AIMessage(content=plan.reply)]
    return update


def retrieve_step(state: AgentState):
    step = current(state)
    sources = set(state["sources"])
    sections = {}
    queries = [q.strip() for q in step["queries"] if q.strip()] or [step["task"]]
    for query in dict.fromkeys(queries):
        try:
            msg = search_knowledge.invoke({
                "type": "tool_call", "name": search_knowledge.name,
                "id": uuid4().hex, "args": {"query": query},
            })
        except (OSError, ValueError):
            # 读取失败时让销售步骤安全停止，单纯的转化率计算仍可继续。
            break
        if msg.artifact:
            sources.update(msg.artifact)
            for part in re.split(r"\n\n(?=\[[^\n]+\.md:\d+\])", msg.content):
                sections[part.split("]", 1)[0]] = part

    # 上个步骤的资料不能作为本步查库的许可。
    evidence = "\n\n".join(sections.values())
    update = {"evidence": evidence, "sources": sorted(sources), "sql_error": "",
              "sql": "", "args": {}, "repairs": 0, "outcome": "ready", "result": ""}
    if not evidence and step["kind"] != "conversion":
        update.update(outcome="missing", result="未找到相关业务依据，未执行查询。")
    elif step["kind"] == "knowledge":
        update.update(outcome="knowledge", result="依据检索到的原文回答。")
    return update


def decide(state: AgentState, model, *, repair=False):
    """正常决策和纠错共享上下文。SQL 修正时附加原语句及 SQLite 报错。"""
    step = current(state)
    is_sql = step["kind"] == "sales"
    tool = query_sales if is_sql else calculate_conversion_rate
    context = {
        "当前任务": step["task"],
        # 定义步骤传递真实原文，查数步骤只传结果，避免重复发送所有 SQL 示例。
        "前序结果": [
            {"任务": r["task"], "状态": r["status"],
             "依据或结果": r["evidence"] if r["status"] == "knowledge" else r["result"]}
            for r in state["findings"]
        ],
        "业务依据": state["evidence"],
    }
    update = {}
    if is_sql:
        try:
            context["实际表结构"] = sales_schema()
        except (sqlite3.Error, RuntimeError):
            return {"outcome": "failed", "result": "无法读取 sales 表，请检查本地数据库。"}
    if repair:
        context.update(错误SQL=state["sql"], 数据库报错=state["sql_error"])
        update["repairs"] = state["repairs"] + 1

    response = model.bind_tools([tool]).invoke([
        SystemMessage(content=DECIDE + ("\n" + REPAIR if repair else "")),
        HumanMessage(content=as_json(context)),
    ])
    calls = response.tool_calls
    if not calls:
        return {**update, "outcome": "skipped",
                "result": response.content or "模型未给出可执行的工具请求。"}
    if len(calls) != 1 or calls[0]["name"] != tool.name:
        return {**update, "outcome": "failed", "result": "当前步骤需要一个匹配的工具请求。"}
    args = calls[0]["args"]
    try:
        tool.get_input_schema().model_validate(args)
    except ValidationError:
        return {**update, "outcome": "failed", "result": "工具参数缺失或类型不正确。"}
    if not is_sql:
        return {"args": args, "outcome": "calculate"}

    sql = args["sql"].strip()
    if any(log["step"] == state["step"] and log["sql"] == sql for log in state["sql_history"]):
        return {**update, "outcome": "failed", "result": "模型重复生成失败的 SQL，已停止重试。"}
    return {**update, "sql": sql, "outcome": "execute_sql"}


def execute_sql(state: AgentState):
    """只允许纠正可修复的执行错误。权限拒绝、超时、空结果不会触发改写。"""
    sql = state["sql"]
    msg = query_sales.invoke({"type": "tool_call", "id": uuid4().hex,
                              "name": query_sales.name, "args": {"sql": sql}})
    error = msg.artifact.get("error", "")
    history = [*state["sql_history"], {
        "step": state["step"], "sql": sql, "error": error, "repairs": state["repairs"],
    }]
    outcome = "success"
    if error:
        outcome = "failed"
        if msg.artifact["retryable"] and state["repairs"] < MAX_REPAIRS:
            outcome = "repair_sql"
    elif not json.loads(msg.content)["rows"]:
        outcome = "empty"
    return {"sql_history": history, "sql_error": error, "outcome": outcome, "result": msg.content}


def calculate(state: AgentState):
    result = calculate_conversion_rate.invoke(state["args"])
    return {"outcome": "failed" if result.startswith("无法计算") else "success", "result": result}


def record_step(state: AgentState):
    finding = {"task": current(state)["task"], "status": state["outcome"],
               "result": state["result"], "evidence": state["evidence"]}
    return {"findings": [*state["findings"], finding], "step": state["step"] + 1}


def summarize(state: AgentState, model):
    payload = {"用户问题": state["messages"][-1].content, "各步骤实际结果": state["findings"]}
    reply = model.invoke([SystemMessage(content=ANSWER), HumanMessage(content=as_json(payload))])
    sources = set(state["sources"])
    text = reply.content
    cited = set(re.findall(r"\[[^\[\]\n]+\.md:\d+\]", text))
    for ref in cited - sources:
        text = text.replace(ref, "")
    if sources and not cited.intersection(sources):
        text += "\n本轮检索来源：" + " ".join(sorted(sources))
    return {"messages": [AIMessage(content=text)]}
