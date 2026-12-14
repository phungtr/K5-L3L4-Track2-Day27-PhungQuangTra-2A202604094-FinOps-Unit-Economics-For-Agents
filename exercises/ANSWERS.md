# Bài làm Ngày 27 · FinOps

Họ tên: Phùng Quang Trà
Mã sinh viên: 2A202604094

> Trả lời ngắn gọn, dẫn số liệu bạn chạy được. Câu hỏi đầy đủ nằm trong README của từng bài.

**Kết quả tự chấm:** `pytest -q` → **55 passed** (đủ 7 bài).

**Deliverable (trong `exercises/`):**

| Deliverable Lab 27 | File |
|---|---|
| Cost ledger per resolved ticket | `cost_ledger.txt` (output bài 1) + bảng ledger ở Bài 1 bên dưới |
| Router Pareto | `pareto.csv` + biểu đồ `pareto.svg` (bài 3) |
| Showback report Markdown | `showback.md` (bài 2) |
| Script pass/fail cho mỗi lần cắt | `gate_results.txt` (bài 7, cả 4 ứng viên kèm exit code) |
| (Tuỳ chọn) Thứ tự prefix trên llama.cpp | `ex04_prompt_caching/llama_prefix_cache.py` → `llama_prefix_cache_results.txt`, `llama_prefix_cache.csv` (bài 4 câu 4) |
| (Tuỳ chọn) Semantic cache với embedding thật | `ex05_semantic_cache_trap/real_embedding.py` → `real_embedding_results.txt` (bài 5 câu 4) |

## Bài 1 · Unit economics

Cost ledger (100 ticket mỗi cấu hình, escalation giả định $1.50/ticket):

| Cấu hình | $/call | Model | Tool | Human escalation | Tổng | Resolved | **$/resolved** |
|---|---:|---:|---:|---:|---:|---:|---:|
| A · Sonnet, 3 call/ticket | $0.0100 | $3.00 (19.7%) | $0.20 (1.3%) | $12.00 (78.9%) | $15.20 | 92 | **$0.1652** |
| B · Haiku, 4 call/ticket | $0.0005 | $0.20 (0.4%) | $0.20 (0.4%) | $45.00 (99.1%) | $45.40 | 70 | **$0.6486** |

Kiểm tra với slide: request RAG 8,200 in + 500 out trên Sonnet = **$0.0214**.

1. B rẻ hơn A **20×** per call ($0.0005 so với $0.0100) nhưng đắt hơn **3.93×** per resolved ticket ($0.6486 so với $0.1652).
   Phần lớn cost của B là **human escalation**: 30 ticket × $1.50 = $45.00, tức 99.1% tổng chi phí. Dù mỗi ticket thêm một call,
   model cost của B chỉ có $0.20. B tiết kiệm được $2.80 tiền model nhưng phải trả thêm $33 cho 22 ticket escalate nhiều hơn A.
2. Gọi H là chi phí escalation/ticket. Khi đó A = (3.2 + 8H)/92 và B = (0.4 + 30H)/70.
   A = B khi 70(3.2 + 8H) = 92(0.4 + 30H), giải ra **H = 187.2 / 2200 ≈ $0.085/ticket** (khi đó cả hai bằng $0.04218/resolved).
   H < $0.085 thì B rẻ hơn, H > $0.085 thì A rẻ hơn. $0.085 thấp hơn nhiều so với chi phí thật để một người xử lý một ticket
   (dù chỉ vài phút công), nên trong thực tế A gần như chắc chắn rẻ hơn per resolved ticket.
3. "Requests served" và "per token" là chỉ số đo **đầu vào**, không đo **kết quả**:
   - Model rẻ per token có thể cần nhiều call hơn (loop, retry: 4 so với 3) và giải quyết ít ticket hơn (70 so với 92).
   - Hai chỉ số này bỏ sót chi phí nằm ngoài hoá đơn LLM: tool, người xử lý (79–99% tổng chi phí ở đây), cùng các hệ quả như khiếu nại hay hoàn tiền.
   - Chúng tạo động cơ sai. Chọn B làm bill LLM giảm 20× nên dashboard trông đẹp, trong khi tổng chi phí tăng gần 3× ($15.2 → $45.4).
     "Requests served" thậm chí còn tăng lên khi agent phải loop hoặc retry nhiều hơn, tức chỉ số "đẹp lên" đúng lúc chất lượng xấu đi.

   Đơn vị đúng để đo là **cost per resolved ticket**.

## Bài 2 · Visibility & attribution

Showback prod theo tenant: acme $0.1320 (40.8%), lawfirm $0.1160 (35.8%), startup_x $0.0487 (15.1%), **(untagged) $0.0270 (8.3%)**, tổng $0.3237.
Theo feature: summary 39.8%, contract_review 35.8%, support_chat 17.6%, (untagged) 5.6%, faq_bot 1.2%.
Log thiếu tag bắt buộc: req-007 (`user_id`) và req-008 (`feature`), tương ứng **5.8%** spend prod.

1. Report trả lời **acme** ($0.132, 40.8% spend prod), chủ yếu do feature `summary` chạy Sonnet (riêng req-004 đã tốn $0.09).
   Câu trả lời này **không vững**:
   - acme chỉ hơn lawfirm $0.016, trong khi nhóm (untagged) có tới $0.027 (req-012: không có tag tenant, `team_id = null`).
     Nếu khoản này thuộc lawfirm thì lawfirm ($0.143) vượt acme.
   - $0.036 của lawfirm (req-010) chỉ được gán qua fallback `team_id`.

   Vì vậy nên trả lời CFO kèm điều kiện: "acme, nhưng còn 8.3% spend chưa gán được, đủ để đảo thứ hạng top 2".
   Ngoài ra, report chỉ tính prod. Spend dev/staging là $0.157, chiếm **32.7%** tổng spend ($0.481); riêng một lần chạy dev
   (req-006, $0.15) đã tốn hơn cả tenant lớn nhất, nên CFO cũng cần một dòng báo cáo riêng cho non-prod.
2. Luật đề xuất: **"enrich rồi mới enforce"**, tức gateway lấy tag từ nguồn tin cậy thay vì tin client.
   - Mọi request phải đi qua virtual key gắn sẵn metadata. Gateway tự điền `user_id` (từ auth/JWT hoặc header end-user),
     `tenant` (từ key/team), `env` (từ deployment) và `model` (model mà gateway route tới).
   - `feature` khai báo theo key hoặc route, mỗi service/feature dùng một key riêng. Client chỉ được override bằng giá trị trong allowlist.
   - Sau bước enrich, request ở prod mà vẫn thiếu tag bắt buộc thì bị **reject 400** kèm thông báo lỗi rõ ràng.
     Đồng thời thêm `tenant` vào danh sách bắt buộc: req-012 đủ 3 tag nên lọt qua kiểm tra, nhưng vẫn không gán được tenant
     (vì thế `untagged_share` = 5.8% còn nhóm tenant untagged = 8.3%).
   - Để không chặn nhầm request hợp lệ:
     - Chạy 1–2 tuần ở chế độ **log-only/warn** để đo request hợp lệ nào sẽ bị chặn, rồi mới bật enforce.
     - Call hệ thống không có end-user (health check, batch job) được gán `user_id = system:<service>` thay vì để trống.
     - Dev/staging chỉ cảnh báo, không chặn.
     - Thêm alert khi `untagged_share > 0`.
3. Nên bắt đầu bằng **showback**. Dữ liệu attribution chưa đủ sạch để tính tiền: 8.3% spend prod chưa gán được tenant, một phần
   phải dựa vào fallback, và chưa có quy tắc phân bổ chi phí chung (dev, eval, cache). Showback cho tenant thấy và đối chiếu số liệu,
   để sửa tag trước khi tính tiền.
   **Rủi ro:** showback không kéo theo hệ quả tài chính nên dễ bị phớt lờ. Team đọc report nhưng không đổi hành vi
   (vẫn dùng Opus cho `contract_review`, vẫn chạy job dev $0.15).
   Cách giảm rủi ro: gắn budget và alert cho từng tenant, review hằng tháng với owner, và đặt mốc chuyển sang chargeback
   khi `untagged_share` < ~2% trong vài tháng liên tiếp.

## Bài 3 · Routing & cascade theo Pareto

Baseline 100% Sonnet: resolution 98.3%, $0.00819/resolved. Kết quả quét đầy đủ ở `pareto.csv`, biểu đồ ở `pareto.svg`.

| Ngưỡng | Escalate | Resolution | $/resolved | Gate 90% |
|---:|---:|---:|---:|:--:|
| 0.0–0.3 | 0% | 81.8% | $0.00049 | FAIL |
| 0.5 | 10.7% | 87.4% | $0.00145 | FAIL |
| **0.6** | 17.4% | **90.5%** | **$0.00199** | **PASS** |
| 0.7 | 24.0% | 93.8% | $0.00249 | PASS |
| 0.9 | 70.7% | 98.0% | $0.00620 | PASS |
| 1.0 | 100% | 98.3% | $0.00860 | PASS |

1. Ngưỡng được chọn là **0.6**: resolution 90.5%, escalate 17.4%, $0.00199/resolved.
   So với gọi thẳng Sonnet ($0.00819), cách này **tiết kiệm 75.6%** cost per resolved ticket,
   đổi lại resolution giảm 7.8 điểm % (98.3% → 90.5%).
2. Khi `human_cost_usd=1.5`, ngưỡng tối ưu chuyển lên **1.0** (escalate 100%, $0.03454/resolved).
   Các ngưỡng thấp trở nên rất đắt: ngưỡng 0.6 lên $0.1595, ngưỡng 0.0 lên $0.334. Đường Pareto chỉ còn đúng một điểm.
   Lý do:
   - Một ticket không giải quyết được tốn $1.50, gấp khoảng **186 lần** một call Sonnet (~$0.008). Mất 1 điểm % resolution
     (10 ticket) tốn $15, gần gấp đôi toàn bộ bill Sonnet cho 1,000 ticket ($8.05).
   - Vì vậy cost và resolution hết còn đánh đổi nhau: cấu hình nào resolution cao hơn thì cũng rẻ hơn.
   - Ngay cả ngưỡng 1.0 vẫn **đắt hơn gọi thẳng Sonnet 1.2%** ($0.03454 so với $0.03413), vì phải trả thêm call Haiku vô ích.

   Kết luận: với giả định này, không nên cascade mà gọi thẳng Sonnet, rồi tìm cách tăng resolution thay vì cắt tiền model.
3. Trong bảng quét bước 0.1, chỉ ngưỡng **1.0** đắt hơn gọi thẳng Sonnet ($0.00860 so với $0.00819, +5%).
   Quét mịn hơn cho thấy cascade bắt đầu đắt hơn từ ngưỡng **0.98** (escalate 96.0%, $0.00827).
   Cơ chế: ticket bị escalate trả **cả hai** lần call, và Haiku tốn đúng 5% giá Sonnet ($0.10/$0.50 so với $2/$10).
   Do đó tổng cost cascade ≈ (0.05 + e) × cost của 100% Sonnet, với e là escalation rate, nên vượt Sonnet khi e > 95%.
   Ở ngưỡng 1.0, không ticket nào đạt confidence ≥ 1.0, nên mọi ticket trả 1.05× mà resolution không cao hơn Sonnet → lỗ 5%.
4. Cần kiểm thêm trước khi đưa vào production:
   - **Biên thống kê:** 90.5% trên n = 1,000 có khoảng tin cậy 95% là **88.7%–92.3%**. Ngưỡng 0.6 chỉ vượt gate 0.5 điểm %,
     nằm trong nhiễu, nên chọn ngưỡng có biên an toàn (0.7: 93.8%) hoặc đo trên tập lớn hơn.
   - **Tính đại diện:** replay ticket thật gần đây, phân tầng theo tenant, intent và ngôn ngữ. Tỉ lệ 70/30 dễ/khó là giả lập.
   - **Calibration của confidence:** precision của Haiku theo từng khoảng confidence trên dữ liệu thật, và drift khi prompt
     hoặc model version thay đổi.
   - **Chất lượng theo segment:** trung bình đạt ≥ 90% không có nghĩa segment khó (ví dụ `contract_review`) cũng đạt.
   - **Latency:** ticket escalate gọi model 2 lần nối tiếp. Ở bài 7, p95 latency của cascade là 3,900 ms, sát SLO 4,000 ms.
   - **Chi phí escalation thật:** câu 2 cho thấy có tính human cost hay không làm đổi hẳn ngưỡng tối ưu.
   - Sau đó cho qua cut gate (bài 7), chạy shadow/canary vài % traffic, theo dõi resolution online, CSAT và tỉ lệ reopen, sẵn sàng rollback.

## Bài 4 · Prompt caching

Khớp slide: không cache $0.02140/request (**$64,200/tháng** ở 100k request/ngày); cache hit 80% còn $0.01004/request (**$30,120/tháng**, giảm 53%).
Mô phỏng thứ tự prefix: layout prefix ổn định trước đạt **9 hit / 1 miss**, layout order ID lên đầu chỉ **2 hit / 8 miss**.

1. Hit rate hoà vốn (Sonnet): **TTL 5 phút = 0.25/1.20 = 20.8%**, **TTL 1 giờ = 1/1.95 = 51.3%** (Haiku, TTL 5 phút: 21.7%).
   Nên trả thêm cho TTL 1 giờ khi các request dùng chung prefix thường cách nhau **hơn 5 phút**
   (tenant ít traffic, ban đêm, job chạy theo lịch, agent chờ người dùng hoặc tool lâu), khiến cache 5 phút liên tục hết hạn.
   Tuy vậy, TTL 1 giờ phải nâng hit rate đủ nhiều để bù write premium gấp đôi:
   - Nếu TTL 5 phút đạt 20% (hệ số prefix 1.01) thì TTL 1 giờ cần > 50.8%.
   - Nếu TTL 5 phút đã đạt 50% thì TTL 1 giờ cần > 69.2%.

   Với traffic đều (≥ 1 request mỗi 5 phút cho mỗi prefix), TTL 5 phút đã gần như luôn hit, vì mỗi lần hit làm mới TTL, nên không cần TTL 1 giờ.
2. Prompt caching hoạt động theo **prefix match**: khoá cache gồm mọi token từ đầu prompt đến breakpoint.
   - Khi order ID đứng đầu, prompt của hai đơn khác nhau lệch ngay từ token đầu tiên (`shared_prefix_tokens = 0`),
     nên 8,000 token system/policy/tools phía sau không bao giờ được dùng lại.
   - Hit chỉ xảy ra khi cùng một đơn hỏi lại (2/10 trong mô phỏng), nhưng mỗi lần miss vẫn **ghi** cache với hệ số 1.25×,
     tức là trả premium cho entry không ai đọc.
   - Hit 20% thấp hơn mức hoà vốn 20.8%, nên cost là $0.02156/request (+0.7% so với không cache). Với traffic thật nhiều đơn khác nhau,
     hit rate về 0 và cost lên $0.02541/request (**+18.7%**). Điều này khớp với ứng viên ở bài 7 (+11% cost/resolved).

   Cách sửa: đặt phần ổn định trước, phần biến đổi (order ID, câu hỏi) sau breakpoint.
3. Sau khi cache (hit 80%), $0.01004 gồm prefix $0.00464 (46.2%), suffix $0.00040 (4.0%) và **output $0.00500 (49.8%)**.
   Output chiếm khoảng một nửa, đơn giá output Sonnet gấp 5× input, và cache không giảm được phần này. Các đòn bẩy tiếp theo:
   - Cắt output token: đặt `max_tokens`, yêu cầu câu trả lời ngắn hoặc structured output, giới hạn reasoning token khi không cần.
   - Routing/cascade sang Haiku (output $0.50 so với $10/MTok, xem bài 3).
   - Dùng Batch API (−50%) cho việc không cần realtime.
4. (Tuỳ chọn) **Đã đo trên llama.cpp.**
   - **Thiết lập:** llama.cpp b12977, chạy Vulkan trên GPU AMD Radeon 780M; model Qwen2.5-0.5B-Instruct Q4_K_M;
     `llama-server -np 1 -c 16384 --cache-ram 8192`.
   - **Prompt:** dựng bằng văn bản thật theo đúng `SEGMENT_TOKENS` (system 3,000 + policy 4,000 + tools 1,000 token,
     cộng order và câu hỏi, tổng 8,138 token). Gửi đúng chuỗi 10 order như `caching.py`.
   - Mỗi layout chạy trên một server mới để cache sạch. Script là `ex04_prompt_caching/llama_prefix_cache.py`,
     output nằm trong `llama_prefix_cache_results.txt` và `llama_prefix_cache.csv`.

   | Layout | Hit / miss | Token dùng lại khi hit | TB token phải xử lý/request | TTFT trung vị | TTFT khi hit | TTFT khi miss |
   |---|---:|---:|---:|---:|---:|---:|
   | Prefix ổn định trước | **9 / 1** | 8,011 | 928 | **107 ms** | 104 ms | 2,760 ms |
   | Order ID lên đầu | **2 / 8** | 8,137 (chỉ khi đơn A1, B2 hỏi lại) | 6,504 | **2,715 ms** | 76 ms | 2,729 ms |

   - Số hit/miss **khớp đúng với mô phỏng** `simulate_hits` (9/1 so với 2/8).
   - Khi order ID đứng đầu, lần miss chỉ dùng lại được **9 token**, tức phần chữ chung "Thông tin đơn hàng đang hỏi: mã đơn"
     đứng trước mã đơn. Prefix match dừng ngay ở token khác đầu tiên, nên 8,000 token system/policy/tools phía sau
     đều phải xử lý lại.
   - Một lần hit giảm TTFT khoảng **26 lần** (104 ms so với 2,760 ms). TTFT trung vị của layout order ID lên đầu
     cao hơn **25 lần** (2,715 ms so với 107 ms).
   - Tổng thời gian GPU xử lý prompt cho 10 request là 3.5 giây so với 21.5 giây (**gấp 6.1 lần**); số token phải xử lý
     là 9,281 so với 65,043. Với self-host, chi phí chính là thời gian GPU, nên layout sai tốn gấp khoảng 6 lần.
   - Khác với API của Anthropic, llama.cpp không tính phí ghi cache. Đổi lại, cache tốn RAM: hai lần hit của đơn A1 và B2
     đến từ prompt cache trên RAM (`--cache-ram`), vì lúc đó slot đang giữ prompt của C3.

## Bài 5 · Semantic-cache trap

| Ngưỡng | Hits | False hits | False-hit rate | Với entity guard |
|---:|---:|---:|---:|---|
| 0.80 | 11 | 8 | 73% | 3 hits, 0 false |
| **0.85** | 8 | 7 | **88%** | 1 hit, 0 false |
| 0.90 | 7 | 6 | 86% | 1 hit, 0 false |
| 0.95 | 0 | 0 | 0% | 0 hits |

1. Ở ngưỡng 0.85, false-hit rate là **87.5%** (7/8 hit sai; true hit duy nhất là cặp "giao hàng chủ nhật").
   7 trên 8 cặp near-miss lọt qua (similarity 0.892–0.930). Hậu quả cho khách hàng:
   - Hỏi về đơn #48291 nhưng nhận trạng thái của đơn #48213: báo đã giao, đã hoàn tiền hay đã huỷ trong khi thực tế chưa.
   - Nghiêm trọng hơn là **lộ dữ liệu cá nhân của người khác**: hỏi "số 0903123465 đã đặt đơn nào?" lại nhận danh sách đơn
     của số 0903123456, vi phạm quy định bảo vệ dữ liệu cá nhân.
   - Mã SALE20 bị báo "còn dùng được" theo đáp án của SALE50, dẫn tới tranh chấp giá.

   Kết quả là thêm ticket khiếu nại, nên cost per resolved ticket tăng chứ không giảm.
2. Ở ngưỡng 0.95, false hit về 0 nhưng **true hit cũng về 0** (hit rate 0%). Cache trở nên vô dụng mà mỗi request vẫn tốn
   chi phí embedding và tra cứu vector.
   Gốc vấn đề là similarity của hai nhóm **chồng lên nhau**: near-miss nằm trong khoảng 0.826–0.930, paraphrase trong khoảng 0.509–0.924,
   và cặp có điểm cao nhất (0.930, SALE50/SALE20) lại là near-miss. Không có ngưỡng nào vừa có true hit vừa không có false hit.
   Similarity đo độ giống bề mặt: đổi 1–2 chữ số gần như không làm đổi điểm, trong khi đáp án đổi hoàn toàn.
   Chỉnh ngưỡng không giải quyết được; cần thêm tín hiệu khác, như entity guard.
3. Entity guard chỉ bắt các từ có chữ số. Mình đã kiểm: `extract_entities` trả tập rỗng cho mọi câu ví dụ dưới đây, nên guard cho qua hết.
   - **Phủ định:** "Shop có giao hàng không?" so với "Shop không giao hàng à?"; "được hoàn tiền" so với "không được hoàn tiền".
   - **Ngày giờ viết bằng chữ:** "thứ hai" so với "chủ nhật", "hôm nay" so với "ngày mai", "tháng ba" so với "tháng tư".
   - **Entity không có chữ số:** địa danh ("ship ra Hà Nội" so với "Đà Nẵng"), sản phẩm, màu, size, mã giảm giá toàn chữ ("FREESHIP" so với "NEWUSER").
   - **Số viết bằng chữ:** "hai món" so với "ba món".
   - **Ngữ cảnh ngầm theo người hỏi:** hai khách khác nhau cùng hỏi "Đơn của tôi đang ở đâu?". Câu giống hệt (similarity 1.0,
     cùng tập entity rỗng) nhưng đáp án khác nhau.

   Hướng xử lý:
   - Chỉ dùng semantic cache cho intent FAQ không cá nhân hoá (phân loại intent trước).
   - Đưa tenant và user vào cache key với intent cá nhân hoá.
   - Bổ sung NER cho địa danh, ngày tháng, sản phẩm và phát hiện phủ định, hoặc verify bằng cross-encoder/NLI cho các hit sát ngưỡng.
4. **Đã đo** bằng `gemini-embedding-001`, cùng model với `semantic_cache.py`. Script là `ex05_semantic_cache_trap/real_embedding.py`,
   output nằm trong `real_embedding_results.txt`.

   | Similarity | Near-miss (khác đáp án) | Paraphrase (cùng đáp án) |
   |---|---|---|
   | Trigram (offline) | 0.826–0.930 (TB 0.898) | 0.509–0.924 (TB 0.747) |
   | Gemini embedding | 0.860–0.950 (TB 0.908) | 0.930–0.996 (TB 0.963) |

   | Ngưỡng (Gemini) | Hits | False hits | False-hit rate | Với entity guard |
   |---:|---:|---:|---:|---|
   | 0.85 | 16 | **8** | 50% | 8 hits, 0 false |
   | 0.90 | 13 | 5 | 38% | 8 hits, 0 false |
   | 0.95 | 5 | 0 | 0% | 5 hits, 0 false |

   Kết quả cho thấy bẫy **nhẹ đi ở khả năng tách, nhưng nặng thêm ở ngưỡng đang dùng**:
   - **Tách tốt hơn:** điểm paraphrase tăng mạnh (TB 0.747 → 0.963), còn near-miss chỉ tăng nhẹ (0.898 → 0.908).
     Embedding thật có để ý tới con số ở mức nào đó: cặp SALE50/SALE20 từ điểm cao nhất (0.930) tụt xuống thấp nhất (0.860).
     Ở ngưỡng 0.95 có 5/8 true hit mà không có false hit nào.
   - **Ở ngưỡng 0.85 lại tệ hơn:** vì mọi điểm đều tăng, **cả 8/8 near-miss lọt qua** (trigram chỉ lọt 7/8).
     False-hit rate giảm từ 87.5% xuống 50% chỉ vì có thêm true hit; số false hit tuyệt đối vẫn tăng.
     Ngưỡng hiệu chỉnh cho embedding này không mang sang embedding khác được.
   - **Biên cực mỏng:** near-miss cao nhất ("Hủy đơn #55501" so với "#55510") có điểm 0.949996, nên ngưỡng 0.95 loại được nó
     chỉ nhờ chênh 0.000004. Có 3 paraphrase (0.9499, 0.946, 0.930) vẫn thấp hơn near-miss này, tức hai nhóm vẫn chồng lên nhau.
     Chọn ngưỡng 0.95 từ 16 cặp là overfit; với dữ liệu thật có nhiều mã đơn hơn, sẽ có near-miss vượt ngưỡng.
   - **Entity guard kết hợp embedding thật là cấu hình tốt nhất:** ở ngưỡng 0.80–0.90 bắt được **8/8 paraphrase, 0 false hit**
     (hit rate 50%), trong khi trigram kết hợp guard chỉ được tối đa 3/8.

   Bài học: phải hiệu chỉnh lại ngưỡng cho từng embedding model trên một tập near-miss có nhãn, và không bao giờ dựa vào ngưỡng
   một mình; entity guard cùng việc scope cache theo user/tenant vẫn bắt buộc.

## Bài 6 · Log sampling

Kết quả: 50,000 log → giữ 8,538 (**giảm 5.9×**), giữ **98/98** log ERROR.
Với 1M log/ngày, 4 KB/log: **$2.10/ngày → $0.36/ngày**.

1. Mức giảm đo được là **5.9×**, thấp hơn 10–100× vì hai lý do:
   - **567/5,000 trace (11.3%) bắt buộc giữ 100%**: 369 trace có WARN/ERROR, 176 trace chậm hơn 10s, 45 trace tốn hơn $1.
     Riêng nhóm này đã có 5,670 log, tức 66% số log giữ lại. Dù bỏ hết trace bình thường, mức giảm tối đa cũng chỉ **8.8×**.
   - Trace bình thường có 60% log là INFO, giữ ở tỉ lệ 10%, nên nhóm này cũng chỉ giảm được ~15.5×.

   Dữ liệu giả lập có tỉ lệ bất thường cao (5% WARN, 2% ERROR, 3% chậm, 1% đắt). Hệ thống thật với tỉ lệ lỗi dưới 1%,
   nhiều DEBUG hơn hoặc rate INFO thấp hơn mới đạt được 10–100×.
2. Dùng chung `bucket(trace_id)` thì quyết định giữ hay bỏ **nhất quán cho cả trace**:
   - Trace được giữ là trace **đầy đủ**: có mọi bước INFO của agent loop, và với 1% trace có bucket thấp nhất thì có cả DEBUG
     (vì bucket < 0.01 nằm trong bucket < 0.10). Nhờ đó dựng lại được cả chuỗi plan → tool call → kết quả.
   - Tung đồng xu riêng cho từng log sẽ giữ 10% log rải rác trên mọi trace: trace nào cũng thủng lỗ, không lần được bước nào
     dẫn tới bước nào, và không tính được latency hay cost theo trace.
   - Hash là deterministic: mọi service hay collector đưa ra cùng một quyết định mà không cần phối hợp, chạy lại cho cùng kết quả,
     và tỉ lệ vẫn đúng (INFO giữ ≈ 10%).
3. Head sampling quyết định ngay **đầu trace**, khi chưa biết trace đó sẽ chậm hay đắt. Hệ quả là trace chậm hơn 10s và trace
   tốn hơn $1 chỉ được giữ theo tỉ lệ nền (10% INFO, 1% DEBUG): mất khoảng 90% trong số 176 trace chậm và 45 trace đắt.
   Đó lại chính là những trace FinOps cần nhất (agent loop lặp vòng, retry dồn dập, context phình to). Lỗi xảy ra ở bước cuối
   cũng bị bỏ theo. Tail sampling phải buffer cả trace tới khi kết thúc (tốn bộ nhớ collector, có độ trễ ra quyết định)
   nhưng giữ được 100% các outlier.
4. Một số cách chỉnh mà không vỡ ngân sách log:
   - **Thêm một mẫu full-fidelity nhỏ:** giữ đủ mọi level cho 2% trace bình thường (bucket < 0.02) và 10% INFO cho phần còn lại.
     Mình đã đo: 8,770 log (giảm 5.7×, $0.37/ngày, chỉ +3%) mà số trace đầy đủ để xem pattern tăng gấp đôi.
   - **Stratified sampling theo feature/tenant:** đảm bảo mỗi feature có tối thiểu N trace/ngày, để feature ít traffic
     (như `faq_bot`) không bị mất mẫu.
   - **Tách ingest khỏi index:** index chiếm phần lớn cost ($1.70 cho 1M event, so với $0.40 ingest cho 4 GB).
     Ingest 100% vào archive rẻ nhưng chỉ index phần đã sample tốn $0.69/ngày, vẫn rẻ hơn 3× so với $2.10,
     và có thể rehydrate khi cần debug.
   - **Ngân sách cố định với adaptive rate:** rate = budget / volume. Đồng thời ghi metric (token, latency, cost, số bước)
     cho 100% request để thấy pattern tổng quát với chi phí rất thấp, và dùng debug flag tạm thời theo tenant, có TTL.

## Bài 7 · Cut-validation gate

SLO: eval ≥ 0.90, giảm tối đa 0.02 so với baseline, p95 latency ≤ 4,000 ms, p95 TTFT ≤ 800 ms, cost phải giảm. Baseline (100% Sonnet): eval 0.920, $0.00819/resolved.

| Ứng viên | Eval | p95 latency | p95 TTFT | Cost | Kết quả |
|---|---:|---:|---:|---:|---|
| Cascade ngưỡng 0.6 | 0.905 | 3,900 ms | 700 ms | −76% | **PASS** (exit 0) |
| 100% Haiku | 0.818 | 1,900 ms | 300 ms | −94% | FAIL `eval_below_min`, `eval_regression` |
| Scale-to-zero ban đêm | 0.920 | 9,400 ms | 8,900 ms | −17% | FAIL `latency_p95`, `ttft_p95` |
| Cache, order ID lên đầu | 0.920 | 3,350 ms | 560 ms | +11% | FAIL `no_savings` |

1. Rẻ nhất là **100% Haiku** ($0.00049/resolved, −94%). Ứng viên này bị loại vì eval 0.818 thấp hơn mức tối thiểu 0.90,
   và giảm 0.102 so với baseline trong khi chỉ được phép giảm tối đa 0.02. Con số $/resolved "rẻ" ở đây chưa tính chi phí
   của ~18% ticket không giải quyết được. Bài 1 đã cho thấy khi cộng human escalation, cấu hình rẻ per call lại đắt gấp 3.9×
   per resolved ticket. Gate chặn đúng kiểu cắt cost bằng cách hạ chất lượng.
2. Nguyên nhân là **cold start**: 2/20 mẫu (10%) mất khoảng 9 giây. Với nearest-rank, p95 của 20 mẫu là phần tử thứ 19,
   nên chỉ cần hơn 1 mẫu (5%) bị cold start là fail. Đề xuất giữ phần lớn khoản tiết kiệm:
   - **Scale ban đêm về 1 replica ấm** (`min_replicas=1`) thay vì về 0. Phần lớn khoản tiết kiệm GPU vẫn còn (từ N replica xuống 1)
     mà người dùng không bao giờ gặp cold start.
   - Hoặc **fallback routing**: khi cụm self-hosted đang ở 0 replica, route request sang API managed trong lúc scale-up ở nền.
   - Kết hợp **pre-warm theo lịch** trước giờ traffic tăng và rút ngắn cold start (cache weights trên disk local).
     Mục tiêu đo: tỉ lệ request gặp cold start dưới 5%.
3. Ứng viên này được gọi là "cắt cost" nhưng thực tế làm cost **tăng 11%** ($0.0091 so với $0.00819), vì bật cache sai layout
   nên trả write premium mà không có hit (xem bài 4). Gate phải fail vì:
   - Mục đích duy nhất của thay đổi là tiết kiệm. Không tiết kiệm thì chỉ còn lại rủi ro (thêm config, thêm chỗ có thể hỏng) mà không có lợi gì.
   - Nếu gate chỉ kiểm chất lượng và SLO, ứng viên này sẽ PASS (eval và latency giữ nguyên baseline) và được ship.
     Forecast tài chính khi đó sẽ ghi nhận một khoản "tiết kiệm từ prompt caching" không hề tồn tại. Check `no_savings`
     bắt được lỗi triển khai này trước khi lên prod.
   - Cost **bằng** baseline cũng phải fail: thay đổi không mang lại lợi ích thì không đáng ship.

   Có thể siết thêm bằng cách yêu cầu mức tiết kiệm tối thiểu (ví dụ ≥ 3–5%) để vượt qua nhiễu đo.
4. Gắn script vào các điểm sau:
   - **CI:** làm required status check cho mọi PR thay đổi thứ ảnh hưởng tới cost hoặc chất lượng: config router và ngưỡng
     cascade, model ID, prompt template, cấu hình cache, autoscaling. Pipeline chạy eval offline để sinh `candidate.json`,
     rồi chạy `gate.py baseline.json candidate.json`; exit 1 thì chặn merge.
   - **CD:** chạy lại gate trên số liệu canary (5–10% traffic) trước khi lên 100%, fail thì tự rollback.
   - **Định kỳ** (hằng đêm hoặc hằng tuần): chạy lại để bắt drift. `baseline.json` được version hoá và cập nhật sau mỗi lần ship.

   Quyền override:
   - Tác giả PR **không** được tự override.
   - Cần **2 người duyệt**: owner của feature (chịu trách nhiệm chất lượng và SLO) và FinOps lead. Phải ghi lý do,
     đặt thời hạn để ngoại lệ tự hết hạn, và lưu audit log.
   - Fail về eval (chất lượng) phải khó override hơn fail `no_savings`.
   - Ngoại lệ khẩn cấp: on-call/SRE được override khi rollback về cấu hình an toàn trong sự cố, và hậu kiểm sau đó.
