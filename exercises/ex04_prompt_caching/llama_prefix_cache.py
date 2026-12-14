"""Bài 4 · Câu 4 (tuỳ chọn): thí nghiệm thứ tự prefix trên llama.cpp.

So sánh hai layout prompt giống build_prompt() trong caching.py:
  - "prefix ổn định trước": system → policy → tools → order → question
  - "order ID lên đầu"    : order → system → policy → tools → question
Mỗi layout chạy trên một llama-server MỚI (cache sạch), gửi cùng chuỗi order ID như caching.py,
đo số token prompt dùng lại từ cache (cache hit) và time-to-first-token (TTFT).

    python ex04_prompt_caching/llama_prefix_cache.py --model C:/path/to/model.gguf

Cần llama-server (llama.cpp) trong PATH hoặc truyền --llama-server. Chỉ dùng thư viện chuẩn.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # để import _loader / common

from _loader import load_impl

caching = load_impl("ex04_prompt_caching", "caching")
SEGMENT_TOKENS = caching.SEGMENT_TOKENS
ORDERS = ["A1", "B2", "C3", "A1", "B2", "D4", "E5", "F6", "G7", "H8"]  # giống caching.py

QUESTION = (
    "Chào shop, mình đặt đơn này hôm thứ hai nhưng tới giờ vẫn chưa thấy giao. Trên ứng dụng trạng thái cứ hiện "
    "'đang xử lý' mấy ngày liền. Mình cần nhận hàng trước cuối tuần vì là quà sinh nhật. Shop kiểm tra giúp mình "
    "đơn đang ở đâu, bao giờ giao được, và nếu không kịp thì mình có được huỷ đơn và hoàn tiền về ví không? "
    "Nếu hoàn tiền thì mất bao lâu và có bị trừ phí gì không? Cảm ơn shop nhiều."
)


# ----------------------------------------------------------------------------
# HTTP tới llama-server
# ----------------------------------------------------------------------------
def post_json(url: str, payload: dict, timeout: float = 600.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_healthy(base: str, proc: subprocess.Popen, timeout: float = 300.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"llama-server thoát sớm (exit {proc.returncode})")
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=5) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(0.5)
    raise TimeoutError("llama-server không sẵn sàng")


def count_tokens(base: str, text: str) -> int:
    return len(post_json(f"{base}/tokenize", {"content": text})["tokens"])


def text_with_tokens(base: str, source: str, n_tokens: int) -> str:
    """Cắt `source` còn đúng khoảng n_tokens token (tokenize rồi detokenize)."""
    tokens = post_json(f"{base}/tokenize", {"content": source})["tokens"]
    if len(tokens) < n_tokens:
        raise ValueError(f"văn bản nguồn chỉ có {len(tokens)} token, cần {n_tokens}")
    return post_json(f"{base}/detokenize", {"tokens": tokens[:n_tokens]})["content"]


def stream_completion(base: str, prompt: str, n_predict: int) -> dict:
    """Gửi /completion dạng stream; trả về TTFT đo ở client và timings của server."""
    payload = {"prompt": prompt, "n_predict": n_predict, "cache_prompt": True,
               "stream": True, "temperature": 0.0}
    req = urllib.request.Request(f"{base}/completion", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    ttft_ms = None
    final: dict = {}
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw in resp:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            chunk = json.loads(line[5:].strip())
            if ttft_ms is None and chunk.get("content"):
                ttft_ms = (time.perf_counter() - t0) * 1000
            if chunk.get("stop"):
                final = chunk
                break
    timings = final.get("timings", {})
    prompt_n = int(timings.get("prompt_n", 0))
    cache_n = timings.get("cache_n")
    total = final.get("tokens_evaluated")
    if cache_n is None:
        cache_n = (total or prompt_n) - prompt_n
    if total is None:
        total = int(cache_n) + prompt_n
    return {
        "ttft_ms": ttft_ms if ttft_ms is not None else (time.perf_counter() - t0) * 1000,
        "prompt_ms": float(timings.get("prompt_ms", 0.0)),
        "prompt_n": prompt_n,
        "cache_n": int(cache_n),
        "total": int(total),
    }


# ----------------------------------------------------------------------------
# Dựng prompt có kích thước khớp SEGMENT_TOKENS
# ----------------------------------------------------------------------------
def _source(kind: str) -> str:
    """Văn bản nguồn đủ dài, nội dung cố định (deterministic) cho từng segment."""
    if kind == "system":
        line = ("Quy tắc {i}: Bạn là agent chăm sóc khách hàng của cửa hàng thương mại điện tử. Luôn xưng hô lịch sự, "
                "xác minh mã đơn trước khi tra cứu, không hứa thời gian giao hàng nếu hệ thống chưa xác nhận, "
                "chuyển cho nhân viên khi khách yêu cầu hoặc khi cần hoàn tiền trên 2 triệu đồng.")
    elif kind == "policy":
        line = ("Điều {i}. Chính sách đổi trả và vận chuyển: hàng lỗi do nhà sản xuất được đổi mới trong 7 ngày, "
                "phí vận chuyển do cửa hàng chịu; đơn nội thành giao trong 1-2 ngày, ngoại thành 3-5 ngày; "
                "hoàn tiền về ví trong 24 giờ, về thẻ ngân hàng trong 5-7 ngày làm việc kể từ khi duyệt.")
    elif kind == "tools":
        line = ('{{"tool_{i}": {{"name": "lookup_order_{i}", "description": "Tra cứu trạng thái đơn hàng theo mã đơn", '
                '"parameters": {{"order_id": "string", "include_history": "boolean"}}, '
                '"returns": {{"status": "string", "eta": "date", "carrier": "string"}}}}}}')
    else:
        raise ValueError(kind)
    return "\n".join(line.format(i=i) for i in range(1, 400))


def build_segments(base: str) -> dict[str, str]:
    segs = {k: text_with_tokens(base, _source(k), SEGMENT_TOKENS[k]) for k in ("system", "policy", "tools")}
    segs["question"] = QUESTION
    return segs


def order_segment(order_id: str) -> str:
    return f"Thông tin đơn hàng đang hỏi: mã đơn {order_id}, khách hàng thành viên, thanh toán qua ví."


def build_prompt(segs: dict[str, str], order_id: str, stable_first: bool) -> str:
    order = order_segment(order_id)
    parts = ([segs["system"], segs["policy"], segs["tools"], order, segs["question"]] if stable_first
             else [order, segs["system"], segs["policy"], segs["tools"], segs["question"]])
    return "\n\n".join(parts) + "\n\nTrả lời:"


# ----------------------------------------------------------------------------
# Chạy thí nghiệm
# ----------------------------------------------------------------------------
def run_layout(args, stable_first: bool, log_dir: Path) -> tuple[list[dict], dict[str, int]]:
    base = f"http://127.0.0.1:{args.port}"
    name = "stable_first" if stable_first else "order_first"
    log_path = log_dir / f"llama-server-{name}.log"
    cmd = [args.llama_server, "-m", args.model, "-c", str(args.ctx), "-np", "1", "-ngl", str(args.ngl),
           "--port", str(args.port), "--host", "127.0.0.1", "--cache-ram", str(args.cache_ram)]
    with open(log_path, "w", encoding="utf-8", errors="replace") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_healthy(base, proc)
            segs = build_segments(base)
            sizes = {k: count_tokens(base, v) for k, v in segs.items()}
            sizes["order"] = count_tokens(base, order_segment("A1"))
            rows = []
            for i, oid in enumerate(args.orders, 1):
                r = stream_completion(base, build_prompt(segs, oid, stable_first), args.n_predict)
                r.update(layout=name, req=i, order_id=oid, hit=r["cache_n"] >= 0.5 * r["total"])
                rows.append(r)
            return rows, sizes
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="đường dẫn file .gguf")
    ap.add_argument("--llama-server", default="llama-server")
    ap.add_argument("--port", type=int, default=8089)
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--ngl", type=int, default=99, help="số layer đưa lên GPU (0 = chỉ CPU)")
    ap.add_argument("--cache-ram", type=int, default=8192, help="prompt cache trên RAM (MiB), 0 = tắt")
    ap.add_argument("--n-predict", type=int, default=8)
    ap.add_argument("--orders", nargs="+", default=ORDERS)
    ap.add_argument("--csv", help="ghi kết quả từng request ra CSV")
    args = ap.parse_args(argv)

    log_dir = Path(tempfile.mkdtemp(prefix="llama_prefix_cache_"))
    all_rows: list[dict] = []
    sizes: dict[str, int] = {}
    for stable_first in (True, False):
        rows, sizes = run_layout(args, stable_first, log_dir)
        all_rows += rows

    print(f"Model: {Path(args.model).name} | ngl={args.ngl} | cache-ram={args.cache_ram} MiB | log: {log_dir}")
    print("Token mỗi segment: " + ", ".join(f"{k}={v}" for k, v in sizes.items()) + "\n")
    print(f"{'layout':<13} | {'#':>2} | {'order':<5} | {'prompt':>6} | {'từ cache':>8} | {'xử lý mới':>9} | "
          f"{'prompt_ms':>9} | {'TTFT ms':>8} | hit")
    for r in all_rows:
        print(f"{r['layout']:<13} | {r['req']:>2} | {r['order_id']:<5} | {r['total']:>6} | {r['cache_n']:>8} | "
              f"{r['prompt_n']:>9} | {r['prompt_ms']:>9.1f} | {r['ttft_ms']:>8.1f} | {'HIT' if r['hit'] else 'miss'}")

    print(f"\n{'layout':<13} | {'hit/miss':>8} | {'hit rate':>8} | {'TB token xử lý':>14} | "
          f"{'TTFT TB':>8} | {'TTFT trung vị':>13} | {'TTFT hit':>8} | {'TTFT miss':>9}")
    for name in ("stable_first", "order_first"):
        rs = [r for r in all_rows if r["layout"] == name]
        hits = [r for r in rs if r["hit"]]
        misses = [r for r in rs if not r["hit"]]
        mean = lambda xs: statistics.mean(xs) if xs else float("nan")  # noqa: E731
        print(f"{name:<13} | {len(hits):>3}/{len(misses):<4} | {len(hits) / len(rs):>8.0%} | "
              f"{mean([r['prompt_n'] for r in rs]):>14.0f} | {mean([r['ttft_ms'] for r in rs]):>8.0f} | "
              f"{statistics.median(r['ttft_ms'] for r in rs):>13.0f} | {mean([r['ttft_ms'] for r in hits]):>8.0f} | "
              f"{mean([r['ttft_ms'] for r in misses]):>9.0f}")

    if args.csv:
        import csv
        keys = ["layout", "req", "order_id", "total", "cache_n", "prompt_n", "prompt_ms", "ttft_ms", "hit"]
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(all_rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
