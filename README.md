> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 面包捐赠接收点推荐

捐赠调度员通过当日面包批单核对候选。收货剩余保质期、装箱整包、路线容量排序。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m bakeryrelay.cli search primary
```

本地端口为 `18203`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。通过接口或 CLI 使用。

```sh
docker compose exec -T app python -m bakeryrelay.cli cases
docker compose exec -T app python -m bakeryrelay.cli search exception
docker compose exec -T app python -m bakeryrelay.cli evaluate --cutoff 5
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 若需使用新台账，将文件挂载到容器并执行 `python -m bakeryrelay.cli inspect 请求.json --ledger 台账.json`。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `surplus_descriptor` | `/api/v1/surplus_descriptor` |
| `receiver_register` | `/api/v1/receiver_register` |
| `catchment_recall` | `/api/v1/catchment_recall` |
| `handover_clearance` | `/api/v1/handover_clearance` |
| `box_yield` | `/api/v1/box_yield` |
| `donation_account` | `/api/v1/donation_account` |
| `session_pager` | `/api/v1/search/pages` · `/api/v1/search/pages/next` |

翻页检索：`POST /api/v1/search/pages` 发出首页并返回 `next_cursor`，凭它调 `/api/v1/search/pages/next` 续页，直到 `done` 取完本次候选名单。续页按当前名录重算：失效站点从待发剔除（见 `pruned`），新放行站点补入（见 `joined`），已发出站点不重复。本地可用 `python -m bakeryrelay.cli pages primary --page-size 2` 查看完整翻页过程。
