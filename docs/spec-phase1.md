# 第 1–3 天 Spec（2026-12-25 → 2026-12-27）

## 交付物

1. `docs/architecture.md`（本仓库已有初稿，逐条审过再定稿）
2. `mock/llm_mock.py`：Python Mock LLM Server
3. `go.mod` + `cmd/gateway/main.go` 骨架（能起 HTTP、返回健康检查）

## Mock LLM Server 规格（Python，stdlib 即可）

- 端点：`POST /v1/chat/completions`
- 支持 `stream: true`：按 chunk 逐个吐 `data: {...}\n\n`，最后 `data: [DONE]`
- 可配置首字延迟（`FIRST_TOKEN_DELAY_MS`，默认 200）
- 可配置 chunk 间隔（`CHUNK_DELAY_MS`，默认 50）
- 故障注入（通过环境变量或 /admin 开关）：
  - `FAIL_RATE`：随机返回 429/500
  - `TIMEOUT_RATE`：故意睡很久
  - `BREAK_RATE`：吐一半直接断流
- 端口默认 9001，`python3 mock/llm_mock.py` 即可跑

## 验收

- `curl -N localhost:9001/v1/chat/completions -d '{"stream":true}'` 能看到逐 chunk 输出
- 注入 30% 失败时，人工确认返回里出现 429/500
- 网关骨架 `go run ./cmd/gateway` 能起在 8080 并返回 `/healthz`
