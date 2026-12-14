"""Bài 5 · Câu 4 (tuỳ chọn): đo bẫy near-miss với embedding thật của Gemini.

Cần biến môi trường GEMINI_API_KEY, hoặc file .env ở thư mục gốc repo chứa dòng:
    GEMINI_API_KEY=...
(.env đã nằm trong .gitignore, không commit key.)

    python ex05_semantic_cache_trap/real_embedding.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # để import _loader / common

import numpy as np

from _loader import load_impl

REPO_ROOT = HERE.parent.parent
MODEL = "gemini-embedding-001"  # cùng model với semantic_cache.py
THRESHOLDS = (0.80, 0.85, 0.90, 0.95, 0.97, 0.99)


def load_api_key() -> str:
    """Đọc GEMINI_API_KEY từ biến môi trường, nếu không có thì từ <repo>/.env."""
    key = os.environ.get("GEMINI_API_KEY")
    env_file = REPO_ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and name.strip().removeprefix("export ").strip() == "GEMINI_API_KEY":
                key = value.strip().strip('"').strip("'")
                break
    if not key:
        sys.exit(f"Chưa có GEMINI_API_KEY: đặt biến môi trường hoặc tạo {env_file} với dòng GEMINI_API_KEY=...")
    return key


def embed_all(texts: list[str], api_key: str) -> dict[str, np.ndarray]:
    """Embed mọi câu (không trùng) một lần, trả về dict text -> vector."""
    from google import genai

    client = genai.Client(api_key=api_key)
    unique = list(dict.fromkeys(texts))
    vectors: dict[str, np.ndarray] = {}
    batch = 50
    for i in range(0, len(unique), batch):
        chunk = unique[i:i + batch]
        resp = client.models.embed_content(model=MODEL, contents=chunk)
        for text, emb in zip(chunk, resp.embeddings):
            vectors[text] = np.array(emb.values)
    return vectors


def main() -> None:
    trap = load_impl("ex05_semantic_cache_trap", "trap")
    pairs = trap.load_pairs()
    vectors = embed_all([t for p in pairs for t in (p["cached"], p["incoming"])], load_api_key())

    real = trap.score_pairs(pairs, embed_fn=lambda t: vectors[t])
    offline = {(s["cached"], s["incoming"]): s["similarity"] for s in trap.score_pairs(pairs)}

    print(f"Embedding thật: {MODEL}\n")
    print(f"{'thật':>6} | {'trigram':>7} | {'nhãn':<12} | cặp")
    for s in sorted(real, key=lambda x: -x["similarity"]):
        tag = "cùng đáp án" if s["same_answer"] else "KHÁC đáp án"
        print(f"{s['similarity']:>6.3f} | {offline[(s['cached'], s['incoming'])]:>7.3f} | {tag:<12} | "
              f"{s['cached']}  ||  {s['incoming']}")

    for name, scored in (("trigram (offline)", list(trap.score_pairs(pairs))), (f"thật ({MODEL})", real)):
        nm = [s["similarity"] for s in scored if not s["same_answer"]]
        pp = [s["similarity"] for s in scored if s["same_answer"]]
        print(f"\n{name}: near-miss {min(nm):.3f}–{max(nm):.3f} (TB {np.mean(nm):.3f}) | "
              f"paraphrase {min(pp):.3f}–{max(pp):.3f} (TB {np.mean(pp):.3f})")

    print(f"\n{'ngưỡng':>6} | {'hits':>4} | {'true':>4} | {'false':>5} | {'false-hit rate':>14} | với entity guard")
    for th in THRESHOLDS:
        r = trap.evaluate_threshold(real, th)
        g = trap.evaluate_threshold(real, th, guard=trap.entity_guard)
        print(f"{th:>6.2f} | {r['hits']:>4} | {r['true_hits']:>4} | {r['false_hits']:>5} | "
              f"{r['false_hit_rate']:>14.0%} | {g['hits']} hits, {g['false_hits']} false")


if __name__ == "__main__":
    main()
