# 业务模块与边界测试

领域 `AI/ML` · 子方向 `搜索与推荐`。

## 功能模块

| 编号 | 业务子包 | 职责 | 核心文件 | 测试 |
|---|---|---|---|---|
| M1 | surplus_descriptor | 当日面包批单约束与归一化 | `src/bakeryrelay/surplus_descriptor/parsing.py` | `tests/test_surplus_descriptor.py` |
| M2 | receiver_register | 按查询时间重建版本与隔离脏行 | `src/bakeryrelay/receiver_register/mapping.py` | `tests/test_receiver_register.py` |
| M3 | catchment_recall | 关键词和业务结构多路检索 | `src/bakeryrelay/catchment_recall/matching.py` | `tests/test_catchment_recall.py` |
| M4 | handover_clearance | 业务硬约束与裁决理由 | `src/bakeryrelay/handover_clearance/rules.py` | `tests/test_handover_clearance.py` |
| M5 | box_yield | 业务价值重排和结果摘要 | `src/bakeryrelay/box_yield/scoring.py` | `tests/test_box_yield.py` |
| M6 | donation_account | 批内守恒、基线对比与结果复核 | `src/bakeryrelay/donation_account/metrics.py` | `tests/test_donation_account.py` |

## 风险与验证

| 编号 | 业务风险 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-45 | 全角、组合字符使查询证据偏移 | `src/bakeryrelay/surplus_descriptor/parsing.py` | `tests/test_surplus_descriptor.py::test_original_offsets` |
| TRAP-42 | 未来版本污染索引 | `src/bakeryrelay/catchment_recall/matching.py` | `tests/test_catchment_recall.py::test_session_uses_historical_index` |
| TRAP-25 | 同一版本冲突时任取一条 | `src/bakeryrelay/receiver_register/mapping.py` | `tests/test_receiver_register.py::test_conflicting_revisions_are_isolated` |
| TRAP-23 | 生效窗口端点双算 | `src/bakeryrelay/receiver_register/mapping.py` | `tests/test_receiver_register.py::test_exact_effective_end_belongs_to_next_window` |
| TRAP-50 | 把关键词与业务原始得分直接相加 | `src/bakeryrelay/catchment_recall/matching.py` | `tests/test_catchment_recall.py::test_rank_fusion_is_scale_invariant` |
| TRAP-43 | 无正例单据评估除零 | `src/bakeryrelay/donation_account/metrics.py` | `tests/test_donation_account.py::test_empty_truth_kept_as_separate_slice` |
| TRAP-53 | 回放顺序改变单据得分 | `src/bakeryrelay/donation_account/metrics.py` | `tests/test_donation_account.py::test_batch_does_not_change_short_request` |
