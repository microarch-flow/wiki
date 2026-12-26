# 延迟、吞吐与 SLO：先确定测量边界

<div class="inference-legacy-anchors" aria-hidden="true"><span id="02-服务指标与-slo-serving-metrics-slos"></span></div>

上级：[本专题导读](README.md)

一份报告写着“平均每个 token 等 30 ms”。如果服务承诺首个输出之后的每次停顿都不超过 35 ms，这份报告能说明达标吗？

假设客户端在发出请求后第 **100、120、160 ms** 各收到一个 token。第一次等了 100 ms，接下来等了 20 ms 和 40 ms。后两次平均恰好是 30 ms，但最后一次已经超过了 35 ms。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="概念-concept"></span><span id="机制-mechanism定义表"></span><span id="1-e2e-分解-sla-判定的骨架式"></span></div>

## 在同一条时间线上定义延迟

本文的客户端指标使用同一单调时钟。$t_0$ 是客户端发出请求的时间，$t_1,\ldots,t_N$ 是客户端观测到各输出 token 的时间。输入上传、网络、排队和服务端处理都可能包含在内。

| 指标 | 定义 | 边界条件 |
|---|---|---|
| TTFT，首 token 时延 | $t_1-t_0$ | 首次收到有效输出；不能把空响应头当首 token |
| ITL，token 间时延 | $t_j-t_{j-1}$，$j=2,\ldots,N$ | 每个相邻 token 间隔都是一个样本 |
| TPOT，每输出 token 时间 | $(t_N-t_1)/(N-1)$ | 仅在 $N>1$ 时定义 |
| E2E，端到端时延 | $t_N-t_0$ | 此处终点为最后一个 token；完整响应结束可另计 |

整段时间由首次等待和之后的 $N-1$ 个间隔组成。对单个请求且 $N>1$，有

$$\mathrm{E2E}=\mathrm{TTFT}+(N-1)\mathrm{TPOT}$$

代入开头的构造例，TTFT 为 100 ms，两个 ITL 为 20、40 ms，TPOT 为 30 ms，E2E 就是 100 + 2 × 30 = 160 ms。首个输出之前的等待只算了一次。

如果再收到一条只有 2 个输出、间隔 60 ms 的请求，按请求平均的 TPOT 是 (30 + 60) / 2 = 45 ms。把所有 ITL 放在一起，平均值却是 (20 + 40 + 60) / 3 = 40 ms。后一种算法给第一条请求分了两份权重。

若只有 1 个输出，就没有相邻间隔，本文将 TPOT 记为不适用。无输出、失败和取消也要分别计数。报告中应说明这些情况如何参与达标判定。

### 如果只拿到两个流式片段

回到第一个例子，让服务把后两个 token 合在一起发送。客户端只记到第 100、160 ms 各收到一段内容。能直接量到的只有一次 **60 ms 的片段间隔**。即便知道总共生成了 3 个 token，也无法从两个片段还原服务端何时选出了第二个编号。

有些工具也把请求内的平均间隔称为 ITL。例如 [AIPerf v0.12.0](https://docs.nvidia.com/aiperf/v0.12.0/reference/ai-perf-metrics-reference) 给出请求级 ITL，另用 ICL 统计片段间隔。[vLLM v0.10.2 的压测代码](https://docs.vllm.ai/en/v0.10.2/api/vllm/benchmarks/serve.html#vllm.benchmarks.serve.calculate_metrics) 则分开收集 TPOT 和 ITL 样本。

因此看到“p99 ITL”时，先问一个样本是整条请求、两个片段之间的间隔，还是两个 token 之间的间隔。即使字段同名，三种统计也可能回答不同的问题。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="量化与公式-quantification"></span><span id="2-throughputlatency-tradeoff-与-batch-旋钮"></span><span id="3-goodput-架构探索的目标函数"></span></div>

## 吞吐与 goodput 的单位必须明确

在固定观察窗口 $\Delta t$ 内，可以统计完成请求数、输出 token 数或输入加输出 token 数。它们分别对应 request/s、output token/s 等单位，不能混写为 TPS。

服务目标（SLO）可以同时限制首次等待和后续停顿。要算有效吞吐（goodput），先给每个请求定义成功条件。令 $I_i=1$ 表示请求成功，且其 TTFT、TPOT 等请求级阈值全部满足；否则 $I_i=0$。

以下按完成时刻把请求归入窗口，$N_i$ 表示第 $i$ 条请求的输出 token 数。时间窗口以秒计，两个式子分别得到每秒达标请求数和这些请求每秒贡献的输出 token 数。

$$G_{\rm req}=\frac{\sum_i I_i}{\Delta t},\qquad
G_{\rm tok}=\frac{\sum_i I_iN_i}{\Delta t}$$

长输出请求对第二个指标权重更高。因此最大化请求 goodput 与最大化 token goodput 不等价。只报成功请求的延迟而不报失败数，会掩盖过载。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="与架构建模的接口-modeling-interface"></span></div>

## 请求阈值与总体百分位不是同一层

“99% 请求的 TTFT 不超过 1 s”是总体目标。“本请求 TTFT 为 800 ms”是一个样本。若同一请求集合中 TTFT 与 TPOT 各有 99% 达标，联合达标比例可能只有 98%，因为两类失败可能落在不同请求上。

单次停顿也不能决定 p99。构造 1,000 个样本：999 个为 25 ms，1 个为 570 ms。最近秩 p99 取排序后的第 990 个，仍为 25 ms。报告百分位时，应给样本量、估计方法、观察窗口及错误比例。

即使把提示处理和后续生成分给两个设备池，第一池的出队节奏也会改变第二池收到请求的时刻。还要传输 KV，才知道请求何时能在第二池继续生成。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="4-mbu-decode-效率的单一数字"></span></div>

## 利用率需要说明分子来自哪里

模型算力利用率 MFU 常用“估算的模型 FLOP ÷ 时间 ÷ 指定精度峰值”。它描述模型工作量相对于设备规格，不等于硬件计算单元忙碌比例。

模型带宽利用率 MBU 可以定义为“逻辑字节估算 ÷ 时间 ÷ 峰值带宽”，但必须明确它是模型口径。若要声称实测 HBM 带宽，应使用相应硬件计数器，并说明读写、缓存和时间边界。

低 MBU 可能来自计算、通信、同步、启动或批组成，并不自动证明内核访存实现差。软件优化还可能降低实际字节量，此时利用率变化与性能收益未必同向。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="算例示意非某型号实测"></span><span id="延伸阅读-references"></span></div>

## 一个可核对的小例子

回到开头的 3 个输出。若应用要求 TTFT 不超过 110 ms、TPOT 不超过 35 ms，这条请求通过。只把第二项改成“每个 ITL 都不超过 35 ms”，最后一个 40 ms 就让整条请求未达标。两种结果来自同一组记录。

这个差别能改变调度决策。试着把[事件模型中的每轮预算从 5 提到 6](../09-measurement-and-cases/trace-and-event-model.md#只改变每轮预算)，看 A 的平均间隔和最长间隔是否一起变化。若想追查长停顿的来源，继续读[朴素引擎的瓶颈](03-naive-bottlenecks.md)。真实压测还要固定[到达过程和统计窗口](../09-measurement-and-cases/benchmarking-and-profiling.md)。
