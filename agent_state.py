"""LangGraph 在节点间传递的状态，以及模型必须遵守的计划格式。"""

from typing import Literal

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field, model_validator

MAX_STEPS = 4
MAX_REPAIRS = 2


class Step(BaseModel):
    kind: Literal["knowledge", "sales", "conversion"]
    task: str = Field(min_length=1, max_length=500)
    queries: list[str] = Field(default_factory=list, max_length=2)


class Plan(BaseModel):
    intent: Literal["chat", "clarify", "refuse", "analysis"]
    reply: str = ""
    steps: list[Step] = Field(default_factory=list, max_length=MAX_STEPS)

    @model_validator(mode="after")
    def check_plan(self):
        if self.intent == "analysis":
            if not self.steps:
                raise ValueError("分析任务需要执行步骤")
        elif not self.reply.strip() or self.steps:
            raise ValueError("直接回答和追问只需 reply")
        return self


class AgentState(MessagesState, total=False):
    # messages 由 LangGraph 追加。其余字段由节点返回的新值覆盖。
    intent: str
    plan: list[dict]
    step: int
    findings: list[dict]
    sources: list[str]
    evidence: str
    sql: str
    sql_error: str
    repairs: int
    sql_history: list[dict]
    outcome: str
    result: str
    args: dict
