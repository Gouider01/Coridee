"""Module 1 - User management · Sprint 3 · story 1.10  ·  Owner: Alaaeddine Guouider

Turns a sentence into 384 numbers that describe its MEANING: "je ne peux plus voyager" and "I
cannot travel anymore" get close numbers although they share no word. The network is a pre-trained
multilingual MiniLM (50 languages). It is too big for GitHub (118 MB), so each member installs
it once, and it then works without internet:

    python manage.py download_ai_models
"""
import hashlib
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parent / "models"
SOURCE = ("https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/"
          "resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/")        # one fixed version
# our file name: (file at the source, SHA-256)
FILES = {
    "sentences.onnx": ("onnx/model_quint8_avx2.onnx", "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f"),
    "sentences_tokenizer.json": ("tokenizer.json", "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
}
MAX_TOKENS = 128
PADDING = 1

_loaded = None


def installed():
    return all((MODELS / name).exists() for name in FILES)


def download(say=print):
    """Install the missing files. A file that is not exactly the expected one is refused."""
    for name, (path, expected) in FILES.items():
        target = MODELS / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
            say(f"{name}: already installed")
            continue
        say(f"{name}: downloading…")
        with urllib.request.urlopen(SOURCE + path, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"{name}: the downloaded file is damaged or was changed. Try again.")
        part = target.with_suffix(".part")          # never leave a half-written model behind
        part.write_bytes(data)
        part.replace(target)
        say(f"{name}: installed ({len(data) // 1_000_000} MB)")


def _load():
    global _loaded
    if _loaded is None:
        import onnxruntime
        from tokenizers import Tokenizer
        text = (MODELS / "sentences_tokenizer.json").read_text(encoding="utf-8")
        _loaded = (Tokenizer.from_str(text).compile(),
                   onnxruntime.InferenceSession((MODELS / "sentences.onnx").read_bytes(),
                                                providers=["CPUExecutionProvider"]))
    return _loaded


def embed(sentences, batch=32):
    """One row of 384 numbers per sentence, each row of length 1."""
    import numpy as np

    tokenizer, network = _load()
    rows = []
    for start in range(0, len(sentences), batch):
        ids = [tokenizer.encode(s).ids[:MAX_TOKENS] for s in sentences[start:start + batch]]
        longest = max(map(len, ids))
        ids = np.array([i + [PADDING] * (longest - len(i)) for i in ids], dtype=np.int64)
        mask = (ids != PADDING).astype(np.int64)
        words = network.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})[0]
        mean = (words * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        rows.append(mean / np.linalg.norm(mean, axis=1, keepdims=True))
    return np.vstack(rows)
