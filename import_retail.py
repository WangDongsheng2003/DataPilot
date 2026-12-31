"""一次性导入 UCI Online Retail 公开交易数据，日常问答无需运行。"""

import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

DATA = Path(__file__).with_name("data")


def sales_rows(sheet):
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows)
    if headers[:8] != ("InvoiceNo", "StockCode", "Description", "Quantity",
                       "InvoiceDate", "UnitPrice", "CustomerID", "Country"):
        raise ValueError("表头与 UCI Online Retail 数据集不匹配。")

    for invoice, code, name, qty, date, price, _, country in rows:
        # 统计正向销售，保留原始明细粒度，不导入客户编号。
        if str(invoice).upper().startswith("C") or qty <= 0 or price <= 0:
            continue
        yield str(invoice), str(code), name, qty, date.isoformat(" "), price, country


def main():
    with ZipFile(DATA / "online_retail.zip") as archive:
        workbook = load_workbook(BytesIO(archive.read("Online Retail.xlsx")), read_only=True)

    # 建表和导入在同一个事务内完成，失败时回滚，已有表不会被覆盖。
    with closing(workbook), closing(sqlite3.connect(DATA / "retail.db")) as db, db:
        db.execute("BEGIN")
        db.execute("""
            CREATE TABLE sales (
                invoice_no TEXT NOT NULL,
                stock_code TEXT NOT NULL,
                description TEXT,
                quantity INTEGER NOT NULL,
                invoice_date TEXT NOT NULL,
                unit_price REAL NOT NULL,
                country TEXT NOT NULL
            )
        """)
        db.executemany("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?, ?)", sales_rows(workbook.active))
        db.execute("CREATE INDEX idx_sales_date ON sales(invoice_date)")
        count = db.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        print(f"已导入 {count:,} 条销售明细。")


if __name__ == "__main__":
    main()
