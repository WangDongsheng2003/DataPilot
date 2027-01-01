"""为业务问题补全指标词，给 BM25 保留中文术语和 SQL 标识符。"""

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

import jieba

from model_cache import DATA

DICTIONARY = Path(__file__).with_name("knowledge") / "terms.json"
TERMS = json.loads(DICTIONARY.read_text(encoding="utf-8-sig"))
PROTECTED = set(TERMS).union(*TERMS.values())
STOP = set("是 的 怎么 如何 什么 哪些 是否 多少 多少钱 了吗 可以 这个 哪个 为什么 时候".split())
PARTS = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+")


@lru_cache(maxsize=1)
def segmenter():
    DATA.mkdir(exist_ok=True)
    jieba.setLogLevel(logging.WARNING)
    cutter = jieba.Tokenizer()
    cutter.tmp_dir = str(DATA)
    for term, aliases in TERMS.items():
        for word in [term, *aliases]:
            if not word.isascii():
                cutter.add_word(word, freq=100000)
    return cutter


def tokens(text: str) -> list[str]:
    result = []
    for part in PARTS.findall(text.lower()):
        if part.isascii():
            result.append(part)
            continue
        for w in segmenter().cut(part, HMM=False):
            if w in STOP or len(w) < 2:
                continue
            result.append(w)
            # 词典内术语保留整体。长词用双字补充匹配，避免跨词拼出无意义片段。
            if w not in PROTECTED and len(w) > 2:
                result.extend(w[i:i+2] for i in range(len(w) - 1) if w[i:i+2] not in STOP)
    return result


def rewrite_query(query: str) -> str:
    """保留原句，只补入命中的标准业务词，避免把英文列名拆开。"""
    query = query.strip()
    normalized = query.lower()
    identifiers = set(re.findall(r"[a-z0-9_]+", normalized))
    extra = []
    for term, aliases in TERMS.items():
        if term in normalized:
            continue
        for alias in aliases:
            matched = alias in identifiers if alias.isascii() else alias in normalized
            if matched:
                extra.append(term)
                break
    return " ".join([query, *extra])
