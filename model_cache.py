"""共享的 ONNX 模型文件准备逻辑。只下载缺失或校验失败的权重。"""

import hashlib
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

DATA = Path(__file__).resolve().parent / "data"


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def prepare_model(folder, revision, files):
    folder.mkdir(parents=True, exist_ok=True)
    for name, checksum in files.items():
        path = folder / Path(name).name
        if path.exists() and sha256(path) == checksum:
            continue
        print(f"正在下载 {folder.name}/{name} …")
        url = f"https://huggingface.co/Xenova/{folder.name}/resolve/{revision}/{name}"
        with NamedTemporaryFile(dir=folder, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            with urlopen(url, timeout=180) as response, temp.open("wb") as output:
                shutil.copyfileobj(response, output)
            if sha256(temp) != checksum:
                raise ValueError(f"{name} 校验失败，请重新下载。")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
