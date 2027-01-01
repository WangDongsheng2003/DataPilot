"""DataPilot 第 8 课：LangGraph 任务规划、条件路由与 SQL 纠错。"""

import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_deepseek import ChatDeepSeek
from openai import APIError

from graph import build_graph


def create_model():
    load_dotenv(Path(__file__).with_name(".env"))
    if not os.getenv("DEEPSEEK_API_KEY", "").strip():
        raise SystemExit("请先在 DataPilot/.env 中填写 DEEPSEEK_API_KEY。")
    return ChatDeepSeek(
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
        timeout=60,
        max_retries=0,
    )


def session_config():
    # 每次新建一个线程 ID，隔离对话历史。递归上限是全图的最后一道保护。
    return {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 48}


def show_progress(node, update):
    if node == "plan_turn":
        print(f"[路由] {update['intent']}")
        for n, task in enumerate(update["plan"], 1):
            print(f"[计划 {n} · {task['kind']}] {task['task']}")
    elif node == "retrieve":
        refs = [line.split("]", 1)[0] + "]" for line in update["evidence"].splitlines()
                if line.startswith("[")]
        print("[本步检索]", " ".join(refs) or "没有匹配的资料")
    elif node in ("decide", "repair_sql") and update.get("sql"):
        label = f"修正 SQL 第 {update['repairs']} 次" if node == "repair_sql" else "SQL"
        print(f"[{label}] {update['sql']}")
    elif node == "execute_sql" and update["sql_error"]:
        print("[SQL 错误]", update["sql_error"])
    elif node == "record":
        finding = update["findings"][-1]
        print(f"[步骤 {update['step']} · {finding['status']}] {finding['result']}")
    if update.get("messages"):
        print(f"DataPilot：{update['messages'][-1].content}")


def main():
    app = build_graph(create_model())
    config = session_config()
    print("DataPilot 已启动。/reset 开始新对话，/exit 或 退出 结束。")
    while True:
        try:
            question = input("你：").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question.lower() in {"/exit", "退出"}:
            break
        if not question:
            continue
        if question.lower() == "/reset":
            config = session_config()
            print("已开始新对话。")
            continue

        # 每轮只提交新问题。LangGraph 从对应线程的检查点恢复对话。
        try:
            inputs = {"messages": [HumanMessage(content=question)]}
            for event in app.stream(inputs, config, stream_mode="updates"):
                for node, update in event.items():
                    show_progress(node, update)
        except APIError as exc:
            print(f"模型请求失败（{type(exc).__name__}），请检查网络、余额和密钥。")


if __name__ == "__main__":
    main()
