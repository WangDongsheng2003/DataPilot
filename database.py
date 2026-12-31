"""只读访问本地电商数据库。"""

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).with_name("data") / "retail.db"
MAX_ROWS = 20


def connect():
    return sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True, timeout=2)


def sales_schema() -> str:
    """从 SQLite 读取实际建表语句，提供给模型生成 SQL。"""
    with closing(connect()) as db:
        row = db.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name='sales'").fetchone()
        if not row:
            raise RuntimeError("未找到 sales 表，请先导入交易数据。")
        return row[0]


def authorize(action, table, function, database, source):
    # 仅放行查询、读取 sales 和常用统计函数。其余操作（包括 ATTACH）一律拒绝。
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and table == "sales":
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and function in {
        "sum", "avg", "count", "min", "max", "round", "abs", "nullif", "coalesce",
        "date", "datetime", "strftime", "substr", "like", "lower", "upper", "trim",
        "rank", "dense_rank", "row_number", "lag", "lead",
    }:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def run_query(sql: str) -> str:
    with closing(connect()) as db:
        db.set_authorizer(authorize)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 8000)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1000000)
        deadline = time.monotonic() + 5
        db.set_progress_handler(lambda: time.monotonic() > deadline, 10000)

        # execute 只执行一条语句。多取一行，用于判断结果是否被截断。
        cursor = db.execute(sql)
        if not cursor.description:
            raise ValueError("请提供一条返回数据的查询。")
        rows = cursor.fetchmany(MAX_ROWS + 1)
        return json.dumps({
            "columns": [column[0] for column in cursor.description],
            "rows": rows[:MAX_ROWS],
            "truncated": len(rows) > MAX_ROWS,
        }, ensure_ascii=False)
