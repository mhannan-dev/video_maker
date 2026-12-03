"""Local E5 embeddings and a workspace-scoped, exact SQLite vector index."""
import argparse
from contextlib import closing
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sqlite3

from .workspace import read_json, write_json

MODEL = "intfloat/multilingual-e5-small"


def model_directory(root):
    return Path(root) / ".tools/models/multilingual-e5-small"


def embedding_ready(root):
    path = model_directory(root)
    try:
        manifest = read_json(path/"prepared.json")
        return (manifest.get("model")==MODEL and isinstance(manifest.get("revision"),str)
                and importlib.util.find_spec("sentence_transformers") is not None
                and (path/"config.json").is_file() and (path/"model.safetensors").is_file())
    except (OSError,ValueError,AttributeError):
        return False


class LocalEmbedder:
    def __init__(self, root):
        path = model_directory(root)
        if not embedding_ready(root):
            raise RuntimeError("Intelligent search needs local embeddings: install fast_api/requirements-search.txt "
                               "and run python -m pipeline.stock_embeddings --prepare from fast_api/.")
        from sentence_transformers import SentenceTransformer
        manifest = read_json(path / "prepared.json")
        if manifest.get("model") != MODEL or not isinstance(manifest.get("revision"), str):
            raise RuntimeError("Invalid local embedding model; run the embedding preparation command again")
        self.identity = MODEL + "@" + manifest["revision"]
        self.model = SentenceTransformer(str(path), device="cpu", local_files_only=True, trust_remote_code=False)

    def encode(self, texts, query=False):
        prefix = "query: " if query else "passage: "
        return self.model.encode([prefix + text for text in texts], normalize_embeddings=True,
                                 show_progress_bar=False).tolist()


def normalized(vector):
    if not isinstance(vector, (list, tuple)) or not vector:
        raise ValueError("Embedding must be a nonempty vector")
    values = [float(value) for value in vector]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Embedding contains non-finite values")
    norm = math.sqrt(sum(value * value for value in values))
    if norm <= 0:
        raise ValueError("Embedding must have a positive norm")
    return [value / norm for value in values]


class VectorIndex:
    """Small exact cosine index; IDs/text/vectors only, never signed media URLs."""
    def __init__(self, path, embedder):
        self.path, self.embedder = Path(path), embedder
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS embeddings (model TEXT, key TEXT, text_hash TEXT, "
                       "vector TEXT, PRIMARY KEY(model,key))")

    def search(self, query, documents):
        if not documents:
            return {}
        query_vectors = self.embedder.encode([query], query=True)
        if len(query_vectors) != 1:
            raise ValueError("Embedding query count mismatch")
        q = normalized(query_vectors[0])
        model = self.embedder.identity
        vectors, missing = {}, []
        with closing(sqlite3.connect(self.path)) as db, db:
            for key, text in documents.items():
                digest = hashlib.sha256(text.encode()).hexdigest()
                row = db.execute("SELECT text_hash,vector FROM embeddings WHERE model=? AND key=?",
                                 (model, key)).fetchone()
                try:
                    vector = normalized(json.loads(row[1])) if row and row[0] == digest else None
                except (ValueError, TypeError):
                    vector = None
                if vector is not None and len(vector) == len(q):
                    vectors[key] = vector
                else:
                    missing.append((key, text, digest))
            if missing:
                encoded = self.embedder.encode([text for _, text, _ in missing])
                if len(encoded) != len(missing):
                    raise ValueError("Embedding document count mismatch")
                for (key, _, digest), raw in zip(missing, encoded):
                    vector = normalized(raw)
                    if len(vector) != len(q):
                        raise ValueError("Embedding dimensions do not match")
                    vectors[key] = vector
                    db.execute("INSERT OR REPLACE INTO embeddings VALUES (?,?,?,?)",
                               (model, key, digest, json.dumps(vector)))
        return {key: max(0.0, min(1.0, sum(a*b for a,b in zip(q, vector))))
                for key, vector in vectors.items()}


def prepare(root):
    from huggingface_hub import HfApi, snapshot_download
    path = model_directory(root)
    revision = HfApi().model_info(MODEL).sha
    path.mkdir(parents=True, exist_ok=True)
    (path / "prepared.json").unlink(missing_ok=True)
    snapshot_download(MODEL, revision=revision, local_dir=path, allow_patterns=[
        "config.json", "model.safetensors", "modules.json", "sentence_bert_config.json",
        "tokenizer*", "special_tokens_map.json", "sentencepiece.bpe.model", "1_Pooling/*"])
    # Verify actual local loading/encoding before declaring readiness.
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(str(path), device="cpu", local_files_only=True, trust_remote_code=False)
    normalized(model.encode(["query: local model readiness"], normalize_embeddings=True)[0].tolist())
    write_json(path / "prepared.json", {"model": MODEL, "revision": revision})
    print("Local stock-search embedding model prepared.")


if __name__ == "__main__":
    from .paths import PROJECT_ROOT
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true", required=True)
    parser.parse_args()
    try:
        prepare(PROJECT_ROOT)
    except Exception as error:
        import sys
        print(f"Embedding preparation failed ({type(error).__name__}). Check network/dependencies and rerun --prepare.",file=sys.stderr)
        raise SystemExit(1) from None
