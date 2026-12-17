"""De-duplication, pass 1: exact matches (free, instant).

Two conversations are exact duplicates when the customer's messages are the same after
normalising: lower case, punctuation and extra spaces removed. Normalising catches copies that
differ only in "Where is my order?" vs "where is my order". Copies that differ in words
("pls" vs "please") need pass 2: semantic similarity with an embedding model.
"""

import hashlib
import re
from collections import defaultdict


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def fingerprint(conv: dict) -> str:
    customer = " | ".join(normalise(t["text"]) for t in conv["transcript"] if t["role"] == "customer")
    return hashlib.sha1(customer.encode()).hexdigest()


def exact_duplicates(logs: list[dict]) -> list[list[str]]:
    """Groups of conversation IDs whose customer side is identical (groups of 2 or more)."""
    groups = defaultdict(list)
    for conv in logs:
        groups[fingerprint(conv)].append(conv["conversation_id"])
    return [sorted(g) for g in groups.values() if len(g) > 1]


# ---------- pass 2: near duplicates, by meaning ----------

EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def customer_text(conv: dict) -> str:
    return " ".join(t["text"] for t in conv["transcript"] if t["role"] == "customer")


def embed(texts: list[str], model_name: str = EMBED_MODEL, cache_dir: str = ".cache/models"):
    """Unit-length vectors, so a dot product is the cosine similarity (1 = same meaning)."""
    import numpy as np
    from fastembed import TextEmbedding
    vecs = np.array(list(TextEmbedding(model_name, cache_dir=cache_dir).embed(texts)))
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


ORDER_ID = re.compile(r"\bORD-?\s?(\d{5})\b", re.I)


def order_ids(conv: dict) -> frozenset:
    return frozenset(ORDER_ID.findall(customer_text(conv)))


def near_duplicate_pairs(logs: list[dict], vecs, threshold: float, same_customer: bool = True,
                         same_orders: bool = False):
    """Pairs of conversations at least `threshold` similar.
    same_customer: only pair chats of the same customer (two customers asking "where is my
    order?" are not duplicates, however similar the words).
    same_orders: also require the same order IDs mentioned (the same person asking about two
    different orders is two conversations, not one logged twice)."""
    sims = vecs @ vecs.T
    orders = [order_ids(c) for c in logs] if same_orders else None
    pairs = []
    for i in range(len(logs)):
        for j in range(i + 1, len(logs)):
            if sims[i, j] >= threshold and (not same_customer or
                                            logs[i]["customer_id"] == logs[j]["customer_id"]) \
                    and (not same_orders or orders[i] == orders[j]):
                pairs.append((logs[i]["conversation_id"], logs[j]["conversation_id"], float(sims[i, j])))
    return pairs
