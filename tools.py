"""DataPilot 的计算和数据库查询工具。"""

import sqlite3

from langchain_core.tools import tool

from database import run_query


@tool
def query_sales(sql: str) -> str:
    """执行一条 SQLite 只读查询，统计 sales 表中的销售数据。最多返回 20 行。"""
    try:
        return run_query(sql)
    except (sqlite3.Error, ValueError, OverflowError) as error:
        return f"查询失败：{error}。请核对表结构和 SQLite 语法，只能读取 sales。"


@tool
def calculate_conversion_rate(visits: int, paid_visits: int) -> str:
    """计算支付转化率。visits 是总访问次数，paid_visits 是其中完成支付的访问次数。"""
    if visits <= 0:
        return "无法计算：总访问次数必须大于 0。"
    if not 0 <= paid_visits <= visits:
        return "无法计算：支付访问次数必须在 0 和总访问次数之间。"

    rate = paid_visits / visits
    return f"{paid_visits} ÷ {visits} = {rate:.2%}"
