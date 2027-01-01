"""用本地 BGE Cross-Encoder 对问题和候选片段联合打分。"""

from functools import lru_cache

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from model_cache import DATA, prepare_model

MODEL_DIR = DATA / "bge-reranker-base"
REVISION = "280bcc27a84e0b898c251e06fddb25171bd9b101"
FILES = {
    "onnx/model_quantized.onnx": "dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244",
    "tokenizer.json": "48564c5c7d3fa64d85d95e65414a542385f88b0f128fd8d4163fd7a57f2be05c",
}


class BGEReranker:
    def __init__(self):
        prepare_model(MODEL_DIR, REVISION, FILES)
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        self.tokenizer.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(
            str(MODEL_DIR / "model_quantized.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def score(self, query: str, passages: list[str]) -> list[float]:
        # 每行同时包含问题和一条文档，返回原始相关性分数，分数越大越相关。
        scores = []
        for start in range(0, len(passages), 4):
            pairs = [(query, text) for text in passages[start:start + 4]]
            batch = self.tokenizer.encode_batch(pairs)
            inputs = {
                "input_ids": np.asarray([b.ids for b in batch], dtype=np.int64),
                "attention_mask": np.asarray([b.attention_mask for b in batch], dtype=np.int64),
            }
            logits = self.session.run(None, inputs)[0]
            scores.extend(logits.reshape(-1).tolist())
        return scores


@lru_cache(maxsize=1)
def get_reranker():
    return BGEReranker()
