# giant-switchyard 架构

> 来源：《求职方向：AI Agent 工程 + golang/python 后端》(2026-12-24)
> 定位：**Go 高并发 LLM 韧性网关**，OpenAI 兼容接口 + SSE 流式透传。

## 请求流转

```
client ──POST /v1/chat/completions──▶ api(鉴权/请求校验)
        ◀──── SSE 流式 chunks ──────
                                      │
                                      ▼
                                 router(选上游/权重/优先级)
                                      │
                     ┌── 主上游 ──▶ upstream A
                     │      限流(令牌桶, per-API-key)
                     │      熔断(滑动窗口错误率: Closed→Open→Half-Open)
                     └── Fallback ─▶ upstream B/C (超时/429/5xx)
                                      │
                                      ▼
                              tokens 统计 ──▶ Channel 缓冲 ──▶ 批量异步写库 (Postgres)
                                      │
                                      ▼
                                /metrics (Prometheus)
```

## 错误分类

| 类别 | 场景 | 处理 |
|---|---|---|
| 客户端错误 | 401 无效 API Key、400 参数 | 不重试，直接返回 |
| 上游可重试 | 429、5xx、连接超时 | 指数退避 + Jitter，切 Fallback |
| 上游不可重试 | 4xx(非 429) | 不重试，原样透传 |
| 客户端断开 | `r.Context().Done()` | 取消上游请求，回收 goroutine |

## Context 传播与关闭

- 入口 `http.Request.Context()` 一路传入上游 `http.NewRequestWithContext`。
- SSE 转发用 `io.Copy` 或手写 flush 循环，每个 chunk 后 `flusher.Flush()`。
- 客户端断开 → ctx cancel → 上游请求终止；**不允许**上游 goroutine 泄漏。
- 异步 token 统计用 buffered channel，满了丢弃 / 阻塞可配置，不阻塞主链路。

## 状态码

| 网关返回 | 含义 |
|---|---|
| 200 + SSE | 正常流式 |
| 429 | 本网关限流 |
| 502/503 | 所有上游失败 |
| 504 | 上游超时且无备用 |

## 关键取舍（README 要写 3 个）

1. 单机令牌桶 vs Redis 令牌桶（精度 vs 分布式）。
2. 滑动窗口错误率熔断 vs 简单连续失败计数。
3. token 统计异步落库（Channel + 批量）vs 同步写（不丢 vs 不阻塞）。
