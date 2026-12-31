# DataPilot · 第 5 课：Text2SQL

本机已建好 `data/retail.db`。激活虚拟环境后运行 `python main.py`，依次输入以下问题。

1. 2011 年 11 月有多少笔订单，销售额是多少？
2. 同月按销售额排名前三的国家分别是哪些？列出销售额和订单数。

看终端里的 `[工具请求]` 和 `[工具结果]`。第一问应得到 2,769 笔订单、£1,509,496.33。第二问应沿用 2011 年 11 月，返回 United Kingdom、France、EIRE。输入 `/exit` 结束。

## 顺着一次查询读代码

1. `main.py` 的 `chat()` 把实际建表语句和统计口径放进系统消息。DeepSeek 生成 SQL 作为 `query_sales` 的参数。
2. `tools.py` 的 `query_sales()` 调用 `database.py` 中的 `run_query()`。SQLite 以只读方式打开，仅允许查询 sales 和使用指定函数，限制执行时间和返回行数。
3. `main.py` 的 `run_agent()` 把工具结果放回会话。模型可以修正 SQL，或根据查询结果回答。每个问题最多请求模型 5 次。

数据库保存在本地。表结构、问题、会话历史和工具返回的结果（每次最多 20 行）会发送给 DeepSeek，调用可能产生费用。需要总数或金额时用 SQL 聚合，不能把前 20 行当成全部数据。

## 数据来源与口径

使用 Daqing Chen 的 [Online Retail](https://archive.ics.uci.edu/dataset/352/online%2Bretail)（UCI，2015，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)）。交易覆盖 2010-12-01 至 2011-12-09，最后一个月只有部分数据。

`import_retail.py` 从 541,909 行中排除取消单、数量或单价非正的行，不导入客户编号，保留 530,104 条正向销售明细。销售额按英镑统计，未扣退款。订单按发票号去重。数据集没有网站访问量，无法独立计算网站支付转化率。

## 用户交互层规划

当前课程沿用命令行。进入 Web 阶段后，在 `frontend/` 中使用 **React** 开发界面，后端使用 **FastAPI**。

1. 先做一个对话页。React 提交问题，FastAPI 调用 LangChain 并返回答案。
2. 再通过 SSE 接收执行进度和流式回答，让用户能看到检索、查询和报告生成进度。
3. 最后加入历史会话、SQL 查看、数据表格和图表。模型密钥和数据库凭据只保存在后端。

## 在其他电脑上重建环境

使用 Python 3.11。在新的项目副本中复制 `.env.example` 为 `.env`，填写 `DEEPSEEK_API_KEY`。在本目录的 PowerShell 中执行以下命令。数据文件不提交到 Git，只需首次下载并导入。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Path data -Force
curl.exe -fL https://archive.ics.uci.edu/static/public/352/online+retail.zip -o data/online_retail.zip
.\.venv\Scripts\python.exe import_retail.py
.\.venv\Scripts\python.exe main.py
```
