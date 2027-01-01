# DataPilot · 第 7 课：中文混合检索与语义重排

在虚拟环境中运行 `python main.py`，试着连续追问。

1. 客单价和平均成交单价有什么区别？
2. 2011 年 11 月这两个指标分别是多少？
3. 那同月的复购率呢？

第一问检索指标公式。第二问还需要查库，结果是每单 £545.14、每件 £2.00。第三问应指出数据库没有客户编号。回答中的 `[metrics.md:9]` 表示 `knowledge/metrics.md` 第 9 行，指向口径原文。交易统计值可以对照终端里的 SQL 及返回结果。

## 本地查看检索过程

```powershell
python rag.py
python rag.py --explain "每张小票平均花了多少钱"
```

以上命令不调用 DeepSeek。第一次运行会下载并校验 [中文 BGE](https://huggingface.co/Xenova/bge-small-zh-v1.5) 和 [BGE Reranker Base](https://huggingface.co/Xenova/bge-reranker-base) 的量化 ONNX 权重与分词器。文件保存在 `data/` 下，后续可离线检索。`--explain` 依次打印改写后的查询、切词、候选得分和入选片段。重排分数为原始 logit，不能解读为概率。

## 检索流程

1. `main.py` 提示 DeepSeek 根据会话补全追问。比如问过 2011 年 11 月的客单价后，可以接着问“那法国呢？”。
2. `lexical.py` 保留原问句，再按 [业务词典](knowledge/terms.json) 补充指标名。Jieba 保留完整业务术语，普通长词增加双字片段，英文列名按整体匹配。给词典加英文别名时使用小写。
3. `rag.py` 用 BGE 向量和 BM25 各取最多 10 个小节，经 RRF 按名次融合及去重，保留最多 10 个候选。向量检索阶段不按固定相似度提前丢弃候选。
4. `reranker.py` 把问题与各候选组成文本对，在 CPU 上联合打分。`rag.py` 中的 `MIN_LOGIT = -5.0` 是可调的初始值。返回达到下限的前 3 节，无匹配时提示补充问题。
5. `tools.py` 的 `search_knowledge` 将原文送回模型，把来源列表放进 `ToolMessage.artifact`。程序只允许本轮检索命中后查库。引用编号会与本轮来源核对，结论是否得到原文支持仍需人工判断。

## 更新知识库

编辑 [指标公式](knowledge/metrics.md)、[数据字典](knowledge/dataset.md)、[SQL 示例](knowledge/sql_examples.md)，或在 `knowledge/` 添加 Markdown 文件。每个 `## 标题` 及下方正文构成一个可引用片段。尽量保持小节简短，向量编码最多读取 512 个 token，重排的 512 个 token 由问题与小节共享。保存后重启程序，首次检索按内容指纹刷新 `data/knowledge.npz`。

## 复查销售额

本机已建好 `data/retail.db`。激活虚拟环境后运行 `python main.py`，依次输入以下问题。

1. 2011 年 11 月有多少笔订单，销售额是多少？
2. 同月按销售额排名前三的国家分别是哪些？列出销售额和订单数。

看终端里的 `[工具请求]` 和 `[工具结果]`。第一问应得到 2,769 笔订单、£1,509,496.33。第二问应沿用 2011 年 11 月，返回 United Kingdom、France、EIRE。输入 `/exit` 结束。

## 顺着一次查询读代码

1. `main.py` 的 `chat()` 把实际建表语句放进系统消息。DeepSeek 先检索业务口径，再生成 SQL 作为 `query_sales` 的参数。
2. `tools.py` 的 `query_sales()` 调用 `database.py` 中的 `run_query()`。SQLite 以只读方式打开，仅允许查询 sales 和使用指定函数，限制执行时间和返回行数。
3. `main.py` 的 `run_agent()` 把工具结果放回会话。模型可以修正 SQL，或根据查询结果回答。每个问题最多请求模型 5 次。

数据库保存在本地。运行对话时，表结构、问题、会话历史、检索命中的业务原文和 SQL 结果（每次最多 20 行）会发送给 DeepSeek，调用可能产生费用。需要总数或金额时用 SQL 聚合，不能把前 20 行当成全部数据。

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
.\.venv\Scripts\python.exe rag.py
.\.venv\Scripts\python.exe main.py
```
