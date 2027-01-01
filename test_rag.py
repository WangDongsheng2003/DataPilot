"""本地检索回归测试。使用真实 BGE、Markdown 和 SQLite，不调用聊天 API。"""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from database import run_query
from rag import KNOWLEDGE, KnowledgeIndex, get_index
from tools import search_knowledge

# 问法与期望小节。每个小节至少覆盖一次，另测跨小节的问题。
CASES = [
    ("GMV 怎么算", "销售额与 GMV"),
    ("为什么发票笔数和表的行数不同", "订单数与明细行数"),
    ("每笔订单平均花了多少钱", "客单价 AOV"),
    ("商品排行按卖出的件数排序", "销量与商品排行"),
    ("平均每件商品卖多少钱", "平均成交单价"),
    ("访问支付转化率", "支付转化率"),
    ("上月为零时怎么算环比", "环比与百分点"),
    ("为什么 2011 年 12 月数据不完整", "数据来源与时间范围"),
    ("扣除退款后的金额能算吗", "退款、取消单和净销售额"),
    ("stock_code", "商品与订单字段"),
    ("英国和爱尔兰用什么英文过滤", "国家和地区字段"),
    ("invoice_date 按月筛选", "交易日期与时间筛选"),
    ("下单用户的复购率和留存", "客户、复购与留存"),
    ("毛利率能算吗", "成本和利润"),
    ("11月有多少笔订单，销售额是多少", "订单数与明细行数", "销售额与 GMV"),
    ("客单价和平均成交单价有什么区别", "客单价 AOV", "平均成交单价"),
]


class TestRAG(unittest.TestCase):
    def test_top_three(self):
        index = get_index()
        for query, *expected in CASES:
            with self.subTest(query=query):
                titles = [doc.metadata["title"] for doc in index.search(query)]
                self.assertTrue(set(expected) <= set(titles), titles)

    def test_no_match(self):
        for query in ("", "明天天气预报", "哪个渠道的广告回报率最高"):
            self.assertEqual(get_index().search(query), [])

    def test_tool_sources(self):
        msg = search_knowledge.invoke({
            "type": "tool_call", "id": "check", "name": "search_knowledge",
            "args": {"query": "客单价"},
        })
        self.assertTrue(msg.artifact)
        for ref in msg.artifact:
            filename, line = ref[1:-1].split(":")
            header = (KNOWLEDGE / filename).read_text(encoding="utf-8").splitlines()[int(line)-1]
            self.assertIn(ref + " " + header.removeprefix("## "), msg.content)

    def test_index_update(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc = folder / "metrics.md"
            cache = folder / "index.npz"
            doc.write_bytes((KNOWLEDGE / doc.name).read_bytes())
            first = KnowledgeIndex(folder, cache)
            self.assertTrue(cache.exists())
            self.assertTrue((first.vectors == KnowledgeIndex(folder, cache).vectors).all())
            doc.write_bytes((KNOWLEDGE / "dataset.md").read_bytes())
            updated = KnowledgeIndex(folder, cache)
            self.assertFalse((first.vectors == updated.vectors).all())
            self.assertEqual(updated.search("复购率")[0].metadata["title"], "客户、复购与留存")

    def test_metric_values(self):
        data = json.loads(run_query("""
            SELECT ROUND(SUM(quantity*unit_price)/COUNT(DISTINCT invoice_no), 2),
                   ROUND(SUM(quantity*unit_price)/SUM(quantity), 2)
            FROM sales WHERE invoice_date >= '2011-11-01' AND invoice_date < '2011-12-01'
        """))
        self.assertEqual(data["rows"], [[545.14, 2.0]])


if __name__ == "__main__":
    unittest.main()
