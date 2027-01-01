"""中文混合检索、名次融合和 Cross-Encoder 重排。"""

import argparse
import hashlib
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from embeddings_local import REVISION, LocalBGE
from lexical import rewrite_query, tokens
from model_cache import DATA
from reranker import get_reranker

KNOWLEDGE = Path(__file__).with_name("knowledge")
INDEX = DATA / "knowledge.npz"
MIN_LOGIT = -5.0  # 本地重排的原始分数下限，可按业务需要修改


def load_sections(folder=KNOWLEDGE):
    docs = []
    for path in sorted(folder.rglob("*.md")):
        text = path.read_text(encoding="utf-8-sig")
        headings = list(re.finditer(r"^## (.+)$", text, re.M))
        for i, heading in enumerate(headings):
            end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
            body = text[heading.end():end].strip()
            if not body:
                continue
            title = heading[1].strip()
            line = text.count("\n", 0, heading.start()) + 1
            docs.append(Document(
                page_content=f"{title}\n{body}",
                metadata={"title": title, "source": path.relative_to(folder).as_posix(), "line": line},
            ))
    if not docs:
        raise ValueError("知识库为空。请在 knowledge/ 的 Markdown 文件中添加 ## 小节。")
    return docs


class KnowledgeIndex:
    def __init__(self, folder=KNOWLEDGE, cache=INDEX):
        self.docs = load_sections(folder)
        texts = [d.page_content for d in self.docs]
        self.bm25 = BM25Okapi([tokens(t) for t in texts])
        self.encoder = LocalBGE()

        # 文档或模型版本变化时，重新生成向量。缓存只保存数值和指纹。
        key = hashlib.sha256((REVISION + "\0".join(texts)).encode()).hexdigest()
        if cache.exists():
            with np.load(cache, allow_pickle=False) as stored:
                if stored["key"].item() == key:
                    self.vectors = stored["vectors"]
                    return
        vectors = []
        for start in range(0, len(texts), 16):
            vectors.extend(self.encoder.embed_documents(texts[start:start+16]))
        self.vectors = np.asarray(vectors, dtype=np.float32)
        np.savez(cache, key=key, vectors=self.vectors)

    def search(self, query, k=3, *, explain=False):
        if not query.strip() or k <= 0:
            return []
        rewritten = rewrite_query(query)
        dense = self.vectors @ np.asarray(self.encoder.embed_query(rewritten))
        lexical = self.bm25.get_scores(tokens(rewritten))

        # 两路各取前 10。保留向量候选到精排阶段，BM25 只收有词项命中的结果。
        scores = defaultdict(float)
        for ranking in (dense, lexical):
            for rank, idx in enumerate(np.argsort(-ranking)[:10], start=1):
                if ranking is lexical and ranking[idx] <= 0:
                    break
                scores[idx] += 1 / (60 + rank)

        # 同一个小节在融合时只有一个编号，不会重复送进重排模型。
        order = sorted(scores, key=lambda i: (scores[i], dense[i]), reverse=True)
        candidates = [self.docs[i] for i in order[:10]]
        logits = get_reranker().score(rewritten, [d.page_content for d in candidates])
        ranked = sorted(zip(logits, candidates), key=lambda pair: pair[0], reverse=True)
        if explain:
            print(f"[改写] {rewritten}")
            print("[分词]", tokens(rewritten))
            for score, doc in ranked:
                print(f"[重排] {score:6.2f}  {doc.metadata['title']}")
        return [doc for score, doc in ranked if score >= MIN_LOGIT][:k]


@lru_cache(maxsize=1)
def get_index():
    return KnowledgeIndex()


def retrieve(query: str, *, explain=False) -> tuple[str, list[str]]:
    results = get_index().search(query, explain=explain)
    passages = []
    sources = []
    for doc in results:
        meta = doc.metadata
        source = f"[{meta['source']}:{meta['line']}]"
        sources.append(source)
        passages.append(f"{source} {doc.page_content}")
    text = "\n\n".join(passages) or "未检索到相关业务依据，请补充问题或查阅其他资料。"
    return text, sources


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本地检索，不调用 DeepSeek")
    parser.add_argument("query", nargs="?")
    parser.add_argument("--explain", action="store_true", help="查看分词、改写与候选重排分数")
    args = parser.parse_args()
    if args.query:
        print(retrieve(args.query, explain=args.explain)[0])
    else:
        index = get_index()
        get_reranker()
        print(f"索引和重排序模型已就绪，共 {len(index.docs)} 个业务小节。")
