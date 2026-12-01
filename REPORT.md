# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Nguyen Vu Thanh Long · **MSSV:** 2A202603635 · **Provider / model:** `LLM_PROVIDER=anthropic`, `MODEL_STRONG=claude-haiku-5-5`, `MODEL_FAST=claude-haiku-5-5` (giá 0,10 / 0,50 USD mỗi 1 triệu token vào / ra). Chỉ dùng BM25.

*Khai báo: code TODO, bonus và báo cáo do trợ lý AI (Claude Code) viết theo yêu cầu của học viên.*

## 0. Đọc repo

1. **Công bằng:** mọi hệ thống gọi chung `llm.chat()`, cùng model; 5 hệ retrieval dùng chung `generate()` nên chỉ khác context (`closed_book` dùng system prompt riêng). Token judge không tính. Mỗi thread đếm riêng; `imap` cộng (có khoá) bộ đếm của worker vào thread gọi. Cache hit phát lại latency gốc.
2. **Metadata:** `url, title, section, prev, next, links, symbols`. `links`, `next` dùng cho cạnh `LINKS_TO`, `NEXT` (Part 5) và `follow_links` (Part 3); `symbols` thành node Symbol (Part 5), seed (Part 6); `prev` không dùng.
3. **Loại câu:** single_hop 13, multi_hop 4, cross_component 3, aggregation 2, unanswerable 2, conflict 1. Giả thuyết flat thua ở conflict, cross_component, multi_hop (ghi khi viết báo cáo, không phải dự đoán mù).

## 1. Khám phá corpus

| timeline-js | timeline-react | examples | features | installing | basics | best-practices | integrations | about | graph-nexus | site |
| ----------- | -------------- | -------- | -------- | ---------- | ------ | -------------- | ------------ | ----- | ----------- | ---- |
| 24          | 21             | 13       | 12       | 10         | 8      | 7              | 6            | 5     | 3           | 1    |

- **Dài nhất:** `timeline-js-api` 41.246 ký tự, `timeline-react-api` 34.757, `graph-nexus-api` 19.027. **Ngắn nhất:** `examples-teammessages` 105, `examples-projecttimeline` 119, `examples-servicemap` 121.
- **Gần trùng** (Jaccard shingle 5 từ ≥ 0,5): 17 cặp, gồm 16 cặp timeline JS ↔ React (cao nhất 0,98 ở `handling-time`) và 1 cặp cài đặt React ↔ Vue (0,57, cùng section nên không bị khử trùng).
- **Top symbol** (số trang, trong 266 symbol): `Chart.load` 12, `Chart.layout` 10, `Chart.foreground` 8; `expand`, `merge`, `options`, `setProperties`, `Graph.neighbours` cùng 6.

**Nhận xét:** trang gần trùng tranh chỗ trong top-k; thông tin rải nhiều trang (q23 cần 3 trang; q18 flat thiếu `installing-upgrading`); có mâu thuẫn giữa các trang (q11) nên lấy đúng trang chưa chắc đúng đoạn; độ dài trang chênh rất lớn.

## 2. Chunking, BM25, flat RAG

`fixed`: 499 chunk (trung vị 1.200 ký tự). `heading`: 808 chunk (trung vị 386, lớn nhất 3.578). Số trang gold có trong top-6:

| Câu | Gold page (tên rút gọn)                     | `fixed`                    | `heading` |
| --- | ------------------------------------------- | -------------------------- | --------- |
| q01 | webgl                                       | 1/1                        | 1/1       |
| q04 | combos, layout-basics                       | 2/2                        | 2/2       |
| q09 | map-mode, combos                            | 1/2                        | 1/2       |
| q10 | 3d-view, map-mode                           | 1/2                        | 1/2       |
| q11 | pdf-export, security, third-party-libraries | **2/3** (thiếu pdf-export) | **3/3**   |
| q18 | deprecation-process, upgrading              | 1/2                        | 1/2       |
| q23 | performance, combos, layout-basics          | 3/3                        | 3/3       |

| 23 câu có gold                                 | recall@1 | recall@3 | recall@6 | MRR   |
| ---------------------------------------------- | -------- | -------- | -------- | ----- |
| `fixed`                                        | 64,5%    | 88,4%    | 92,0%    | 0,862 |
| `heading`                                      | 72,5%    | 89,9%    | 93,5%    | 0,949 |
| `heading`, bỏ breadcrumb                       | 65,9%    | 89,9%    | 93,5%    | 0,886 |
| `heading`, bỏ tách camelCase / tên có dấu chấm | 74,6%    | 87,7%    | 95,7%    | 0,949 |

- `heading` đủ gold ở 20/23 câu, `fixed` 19/23; ở k=6 chỉ q11 khác nhau, dù chunk `fixed` dài hơn.
- **Breadcrumb** giúp đoạn không tự nhắc chủ đề vẫn khớp từ trong tiêu đề: lợi ở thứ hạng đầu (recall@1 +6,6 điểm, MRR +0,063), không đổi recall@6.
- **Tokenizer** cho "web gl support" khớp `webGLSupport`. Ở đây lợi ích không rõ: tách giúp @3 (+2,2 điểm) nhưng kém ở @1 và @6, có thể do mảnh phổ biến như `chart` gây nhiễu; chênh 1–2 câu chưa đủ kết luận.

## 3. Agentic loop

| Câu                                                                                           | Bước | Chuỗi hành động                                                | Dừng vì                                              |
| --------------------------------------------------------------------------------------------- | ---- | -------------------------------------------------------------- | ---------------------------------------------------- |
| q01                                                                                           | 1    | answer                                                         | judge cho là đủ                                      |
| Câu thăm dò\*: "What does the page linked as next after Map Mode say about timing and dates?" | 4    | search → follow_links(map-mode) → open_page(time-bar) → answer | judge cho là đủ                                      |
| q25 (Svelte)                                                                                  | 2    | search("Svelte installation") → search("svelte")               | kẹt, không thêm bằng chứng; trả lời "does not cover" |

\* 25 câu benchmark không gọi `follow_links` nên dùng câu ngoài. q24 hết 4 lần search rồi từ chối đúng.

- **Chi phí so với flat:** 2,20 vs 1,00 lời gọi/câu; token vào 3.053 vs 1.583, ra 451 vs 299; 0,00053 vs 0,00031 USD (+72%); latency 3,64 vs 1,96 s; accuracy lại thấp hơn (86% vs 90%).
- **Judge dễ dãi:** 22/25 câu dừng ngay bước 1, trong đó q09, q10, q11, q18 còn thiếu trang gold (q11 thiếu PDF Export nên trả lời "Yes" một phía). Search đầu chỉ lấy k=4 (flat k=6), nên dừng sớm là thấy ít bằng chứng hơn flat.

## 4. Compiled wiki

- 22 trang chủ đề, khử 16 trang gần trùng, 53 dòng xung đột trong `_lint.md`.
- **Mâu thuẫn PDF (nguyên văn):** _"CONFLICT: PDF export needs no dependency because the PDF writer is built into Nexus [graph-nexus-features-pdf-export] vs using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins [graph-nexus-about-security]."_
- **Kiểm tra trang gốc, mâu thuẫn là thật:** `features-pdf-export` ghi "None. The PDF writer is built into Nexus"; `about-security` ghi "requires importing PDFKit and optionally SVG-to-PDFKit"; `third-party-libraries` ghi "PDF export uses PDFKit"; `installing-upgrading` ghi `pdfkit.standalone.cjs` "Required for PDF export".
- **Chỗ vênh thật thứ hai:** `showEventFolds` mặc định hiện (trang Events, API `default: true`) nhưng bảng ở trang Migration ghi 2.0 là `false`.
- **Báo động giả:** có dòng so thao tác chuột của hai demo khác nhau (`3d-view`), có dòng tự ghi là không xung đột. Cần người duyệt `_lint.md`.
- **Chi phí index:** 132 lời gọi, 303.794 / 168.707 token, 0,1147 USD, 710,6 s thời gian LLM.

## 5. Knowledge graph

| Lớp           | Node                                                                                            | Cạnh (loại: số lượng)                                                                                                                 |
| ------------- | ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| deterministic | 398: Symbol 266, Page 110, Section 11, Object 11                                                | 1.242: MENTIONS 434, LINKS_TO 347, MEMBER_OF 256, IN_SECTION 110, NEXT 95                                                             |
| llm           | 684: Feature 240, Option 128, Value 122, Method 69, Library 46, Component 36, Event 27, Mode 16 | 809: REQUIRES 231, CONFIGURED_BY 220, PART_OF 132, DEFAULT_IS 91, ALTERNATIVE_TO 42, INCOMPATIBLE_WITH 41, IGNORES 36, REPLACED_BY 16 |
| derived       | 0                                                                                               | 1.780: MENTIONED_IN 1.168, RELATED 612                                                                                                |

Tổng 1.082 node, 3.831 cạnh. Index: 110 lời gọi, 214.930 / 174.227 token, 0,1086 USD.

- **Loại triple:** 811 triple thô, loại 2 vì sai ontology (0,2%: `REQUIRED_BY`, `IGNORED_BY`), 0 vì sai evidence. 51 triple được nhận (6,3%) có evidence không khớp nguyên văn, qua nhờ định dạng hoặc ngưỡng trùng 70% từ.
- **3 triple hữu ích:** `view3d -[INCOMPATIBLE_WITH]-> Map mode` [features-3d-view] (q10); `PDF export -[REQUIRES]-> PDFKit` [third-party-libraries] (một vế q11); `graph.degrees -[IGNORES]-> self links` [features-self-links] (q06).
- **Triple sai lọt lưới:** `PDF export -[ALTERNATIVE_TO]-> Chart.export`, evidence "The chart.export function also supports exporting to PDF document format": PDF là chức năng của `chart.export`, không phải thứ thay thế. Lọt vì bộ lọc chỉ kiểm ontology và câu trích có trong trang, không kiểm câu trích chứng minh quan hệ. Mẫu ngẫu nhiên 35 triple (trợ lý AI đọc): 5 sai rõ (khoảng 14%), có lỗi đảo chiều.

## 6. GraphRAG

- **q11:** subgraph 194 node, 417 cạnh, 47 trang; context đủ 3 trang gold, flat top-6 cũng vậy. Nhưng cả hai chỉ lấy đoạn `PDF Export > Introduction`, nên câu "writer is built into Nexus" ở `> Dependencies` **không đến được generator**; graph cũng không có triple nào cho vế "không cần thư viện" (ontology thiếu quan hệ phủ định). graph 0,5, hybrid 0.
- **Một đoạn mỗi trang là điểm yếu:** q17 lấy `Enabling aggregate links` thay vì `Introduction` (chứa "currently in beta") nên không xác nhận được tiền đề (0,5).
- **Seed nhiễu:** q14 khớp `component`, `timeline`, `react`; subgraph 77 trang có hai trang Migration nhưng chúng không vào top-6 → "does not cover" (0).

| Trung bình 25 câu | node | cạnh  | token context (ước lượng) | page recall | accuracy |
| ----------------- | ---- | ----- | ------------------------- | ----------- | -------- |
| hub cut-off 40    | 274  | 609   | 2.539                     | 89,9%       | 80%      |
| bỏ cut-off        | 555  | 1.483 | 2.487                     | 89,9%       | 84%      |

Bỏ cut-off làm subgraph to gấp đôi, đổi trang context ở 15/25 câu, recall không đổi, accuracy tăng nhờ q05, q20; token không tăng vì context chỉ giữ 40 fact và 6 trang. Lần chạy này **không chứng minh được cut-off lợi về chất lượng**; nó chủ yếu giảm việc duyệt đồ thị.

## 7. Benchmark

| system      | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
| ----------- | -------- | ---------------- | ----------- | --------- | --------------- | -------------- | ------ |
| closed_book | 10%      | 0%               | 3.99        | 1.0       | 80 / 428        | 0.0002         | 0      |
| flat        | 90%      | 93%              | 1.96        | 1.0       | 1583 / 299      | 0.0003         | 0      |
| agentic     | 86%      | 92%              | 3.64        | 2.2       | 3053 / 451      | 0.0005         | 0      |
| wiki        | 92%      | 98%              | 2.25        | 1.0       | 5080 / 367      | 0.0007         | 0      |
| graph       | 80%      | 90%              | 2.45        | 1.0       | 4381 / 397      | 0.0006         | 0      |
| hybrid      | 84%      | 98%              | 2.25        | 1.0       | 4550 / 351      | 0.0006         | 0      |

| type                | closed_book | flat | agentic | wiki | graph | hybrid |
| ------------------- | ----------- | ---- | ------- | ---- | ----- | ------ |
| single_hop (13)     | 4%          | 96%  | 96%     | 88%  | 85%   | 92%    |
| multi_hop (4)       | 12%         | 88%  | 75%     | 100% | 75%   | 62%    |
| cross_component (3) | 0%          | 83%  | 67%     | 83%  | 67%   | 83%    |
| aggregation (2)     | 0%          | 75%  | 75%     | 100% | 75%   | 100%   |
| conflict (1)        | 0%          | 50%  | 50%     | 100% | 50%   | 0%     |
| unanswerable (2)    | 75%         | 100% | 100%    | 100% | 100%  | 100%   |

**1. Thắng theo loại**

- _single_hop:_ flat, agentic. Wiki mất ý khi nén (q13 nói không có gì thay closed groups, trang gốc ghi "instead of groups users can now open and close the lens"); graph q03 nói không rõ layout mặc định của `chart.expand()` dù trang Layout Basics ghi là organic.
- _multi_hop:_ wiki. q18 wiki gộp được "major release roughly once a year" từ trang Upgrading; flat không lấy trang đó (0,5).
- _aggregation:_ wiki, hybrid. q07 flat nói tài liệu không cho biết betweenness có xét hướng, dù trang centrality ghi `directed:true`.
- _conflict:_ chỉ wiki nêu mâu thuẫn q11 (phát hiện sẵn lúc biên dịch). _cross_component:_ flat, wiki, hybrid hoà; graph thấp do q14. _unanswerable:_ mọi hệ retrieval 100%.
- Nhóm `multi_hop + cross_component + conflict`: wiki 93,8%, flat 81,2%, graph 68,8%, hybrid 62,5%: graph/hybrid **không** hơn flat. Giả thuyết mục 0 (flat thua): đúng ở conflict, đúng một phần ở multi_hop (chỉ kém wiki), sai ở cross_component (đồng hạng cao nhất).

**2. Recall và accuracy:** liên quan nhưng không đủ: recall = 1 (102 lượt) điểm TB 0,877; recall < 1 (13 lượt) 0,654. Recall cao vẫn sai: hybrid q11 recall 100%, 0 điểm (đúng trang, sai đoạn). Recall 0,5 vẫn đúng: q10 flat, agentic, wiki. Recall của graph chỉ tính 6 trang gắn đoạn văn.

**3. Hoà vốn:** N = chi phí index / (chi phí mỗi câu của flat − của hệ thống). flat 0,000308; wiki 0,000693; graph 0,000636; hybrid 0,000630 USD. Mẫu số âm nên **không bao giờ hoà vốn**, kể cả so với agentic (0,000530). Wiki đắt 2,25 lần flat mỗi câu, cộng 0,1147 USD index (graph 0,1086).

**4. Kiểm tra tay 5 câu** (lấy ngẫu nhiên phân tầng, seed 17: 2 câu điểm 1, 2 câu 0,5, 1 câu 0; học viên chấm điểm, cột lý do do trợ lý AI soạn):

| Lượt       | Judge | Chấm tay | Lý do                                                                     |
| ---------- | ----- | -------- | ------------------------------------------------------------------------- |
| hybrid q19 | 1     | 1        | đủ 3 ý (có rào đón thừa)                                                  |
| graph q25  | 1     | 1        | corpus không nhắc Svelte, từ chối đúng                                    |
| hybrid q23 | 0,5   | 1        | đủ 2 ý; ý thêm diễn đạt lủng củng nhưng trang Combos có nói (ca sát ranh) |
| flat q09   | 0,5   | 1        | đủ 3 ý; chi tiết thêm có thật trên trang Map Mode                         |
| hybrid q11 | 0     | 0,5      | chọn một phía, theo rubric của judge là 0,5                               |

**Đồng ý 2/5** (mẫu cố ý nhiều câu bị trừ nên không đại diện cho 150 lượt). Judge cùng model với generator có thể tự ưu tiên câu của mình (chưa đo). Mẫu này judge lại **khắt khe** (trừ cả ý thêm đúng vì không thấy tài liệu) và không nhất quán (q11 cùng hành vi: flat, graph 0,5; hybrid 0). Một câu lệch 0,5 điểm làm accuracy đổi 2 điểm %, bằng chênh lệch wiki – flat.

**5. Bootstrap** (ghép cặp, 1.000 lần, hiệu accuracy theo điểm %):

| Cặp     | wiki − flat | agentic − flat | graph − flat | hybrid − flat | wiki − graph | flat − closed_book |
| ------- | ----------- | -------------- | ------------ | ------------- | ------------ | ------------------ |
| Hiệu    | +2          | −4             | −10          | −6            | +12          | +80                |
| KTC 95% | [−8; +12]   | [−12; +4]      | [−24; +2]    | [−18; +6]     | [−2; +26]    | [+68; +90]         |

Mọi khoảng giữa các hệ retrieval đều chứa 0: **chưa đủ bằng chứng hệ nào hơn**; chỉ khác biệt có/không retrieval là rõ. Với 25 câu, chênh lệch phải trên khoảng 10–14 điểm % mới đáng tin.

**Giới hạn:** 25 câu (conflict 1), một lần chạy, một model nhỏ cho mọi vai trò, giá niêm yết Haiku 5.5, không embedding. Sửa ngoài TODO: cache an toàn đa luồng (`kb/llm.py`), BM25 cộng điểm theo thứ tự cố định.

## 7b. Bonus — Global summaries kiểu GraphRAG (`kb/global_rag.py`)

Louvain (seed 17, bỏ cạnh cấu trúc) chia đồ thị thành 17 cộng đồng, mỗi cộng đồng được tóm tắt từ các triple của nó. Hỏi: _map_ qua 17 báo cáo (ý + điểm 0–100) → _reduce_ các ý điểm cao (≤ 8.000 ký tự) → `generate()` chung. Index thêm: 17 lời gọi, 67.976 / 44.964 token, 0,0293 USD. Đo trên 2 câu `aggregation`:

| system     | q07   | q21   | accuracy | LLM calls | tokens in / out | cost / q (USD) | latency (s) |
| ---------- | ----- | ----- | -------- | --------- | --------------- | -------------- | ----------- |
| flat       | 0,5   | 1     | 75%      | 1         | 1.459 / 382     | 0,00034        | 2,10        |
| agentic    | 0,5   | 1     | 75%      | 2,5       | 4.256 / 768     | 0,00081        | 4,85        |
| wiki       | 1     | 1     | 100%     | 1         | 6.572 / 292     | 0,00080        | 1,83        |
| graph      | 0,5   | 1     | 75%      | 1         | 4.038 / 735     | 0,00077        | 3,65        |
| hybrid     | 1     | 1     | 100%     | 1         | 4.038 / 492     | 0,00064        | 2,69        |
| **global** | **1** | **0** | **50%**  | 18        | 28.868 / 713    | 0,00324        | 5,73 (thực) |

- **q07 đạt.** **q21 trượt:** không triple nào ghi danh sách ngôn ngữ ở trang WebGL (`graph.json` không có "Thai") nên báo cáo cộng đồng thiếu; graph local đúng nhờ gắn đoạn văn gốc.
- **2 câu bao quát** (không chấm): global trích 44 và 22 trang (flat, graph: 6), nhiều thư viện hơn nhưng sót jQuery, csvtojson.
- **Kết luận:** đắt khoảng 9,5 lần flat mỗi câu; hứa hẹn cho câu tổng quan nhưng chưa chứng minh được độ đúng (2 câu, một lần chạy).

## 8. Khuyến nghị

Với một bộ tài liệu SDK thật, tôi sẽ chọn **flat RAG (heading chunk + BM25)** làm mặc định: 90% accuracy, rẻ và nhanh nhất trong các hệ retrieval, không cần index, chưa hệ nào hơn nó có ý nghĩa. Tôi sẽ **biên dịch wiki như bước kiểm tra tài liệu offline** (0,11 USD) để tìm mâu thuẫn, có người duyệt, thay vì trả lời mọi câu (đắt 2,25 lần). Chưa triển khai graph (80%, đắt hơn, seed nhiễu, triple sai). Trước khi đổi quyết định cần nhiều câu hỏi hơn và một judge độc lập.
