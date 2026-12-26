# Prefill 与 Decode：计算、状态与资源需求

<div class="inference-legacy-anchors" aria-hidden="true"><span id="01-llm-推理基础prefill-decode-两阶段-inference-fundamentals"></span></div>

上级：[本专题导读](README.md)

请求 A 输入了 8 个 token，输出了 4 个。日志显示它只做了 3 轮 Decode，结束前也只有 11 个位置的 KV。两个数字都对。**模型在当前位置给下一个位置打分，刚选出的编号要等到下一轮才参与计算。**

<div class="inference-legacy-anchors" aria-hidden="true"><span id="概念-concept"></span></div>

## 从自回归依赖到两个阶段

先把 8 个输入编号记为 $p_1$ 到 $p_8$，把还不知道的输出记为 $y_1$ 到 $y_4$。假设每轮最多处理 5 个输入位置。先处理提示（Prefill），随后每次把刚选出的编号送回模型，做一次增量生成（Decode）。

本例使用全因果注意力，保留各层已算出的键和值（KV）。不复用其他请求的前缀，不做推测解码。下表只看 A，先不管同一轮还在算谁。

| 轮次 | A 本轮送入模型 | 轮末有效 KV 位置数 | 新选出的输出 |
|---|---|---:|---|
| 1 · Prefill | $p_1$ 至 $p_5$ | 5 | 无 |
| 2 · Prefill | $p_6$ 至 $p_8$ | 8 | $y_1$ |
| 3 · Decode | $y_1$ | 9 | $y_2$ |
| 4 · Decode | $y_2$ | 10 | $y_3$ |
| 5 · Decode | $y_3$ | 11 | $y_4$ |

**为什么提示可以分块算？** 提示里的编号全都已知。同一层的输入就绪后，多个位置能同时做投影。因果掩码规定每个查询只能看自己和前面的键。算第 6 个位置时能用前 5 个位置的 KV，算完第 8 个位置也不会反过来改变它们。

**为什么第 2 轮就能选出首个输出？** 位置 8 的隐藏向量经词表投影，给出紧接整段提示的候选分数（logits）。采样器根据这些分数和生成规则选出 $y_1$。此时输入连同输出已有 9 个编号，却只计算了前 8 个位置。

**下一轮还缺什么？** 要预测 $y_2$，先得把 $y_1$ 送回模型。这个依赖让单条序列的普通生成逐步推进。达到输出上限后，$y_4$ 无需再送回模型。若只要 1 个输出，连第 3 轮都可以省掉。

所以，提示有 $s_p$ 个位置，生成 $N\ge1$ 个输出，刚选完最后一个编号时，已处理的位置数是 $s_p+N-1$。这只计到请求结束前，不含为了继续对话而补算的最后一个位置，也不代表预分配的缓存容量。

把前两轮合成一次完整 Prefill，A 仍然做 3 轮 Decode。同一请求的[完整 Prefill 状态图](../../compiler-runtime/07-model-execution/g02-prefill-and-decode.md#generation-progress)把“已经知道编号”和“已经算出 KV”分了两种颜色。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="机制-mechanism"></span><span id="一个-decoder-layer-做什么用于后面计数"></span><span id="形状差异-computememory-bound-分野的根因"></span></div>

## 一层模型在处理什么

在一层稠密 Transformer 中，每个新位置先产生查询 Q、键 K 和值 V。Q 与可见的 K 做点积，分数经 softmax 归一化后再对 V 加权求和。层内还有输出投影、前馈网络（MLP）、归一化和残差连接。可以对照[一层的矩阵形状](../../workload/01-foundation-model-components/attention-and-transformer.md#从形状理解加权读取)。

对一个查询头，A 的第一块有 $1+2+3+4+5=15$ 对可见的查询和键。第二块有 $6+7+8=21$ 对。两块合计 36 对，恰好等于一次处理 8 个位置。把第二块当成独立的短提示，会漏掉 $3\times5=15$ 对跨块依赖。

第一次 Decode 的新查询仍要看 9 个位置，其中 8 个来自缓存，1 个是刚算出的当前位置。省下的是前 8 个位置的投影、MLP 和旧查询的注意力计算。随着历史变长，新查询要读的历史依然会增长。

同一个投影矩阵在第一轮可以供 5 行输入共用，在第二轮供 3 行共用。进入 Decode 后，A 每轮只提供 1 行。若多条序列合批，仍有机会让同一份权重服务多行。对照[拆成两轮会多读什么](../../compiler-runtime/07-model-execution/g02-prefill-and-decode.md#split-traffic)，可以算出分块的代价。

这解释了“Prefill 常偏计算、低批量 Decode 常偏带宽”的经验。但短输入、小算子、启动开销、长上下文、大批量或通信，都可能改变主要限制。判断方法见[资源下界与实际瓶颈](../../storage/01-memory-hierarchy/03-performance/memory-bound-vs-compute-bound.md)。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="量化与公式-quantification"></span><span id="1-kv-cache-字节数-最常用的一条"></span></div>

## KV 容量公式及其边界

再看容量。假设各层采用相同的全注意力布局，K 与 V 维度相同。下表中的头数按整个模型每层计，暂不拆到多张卡。

| 符号 | 含义 |
|---|---|
| $L$ | 注意力层数 |
| $h_q,h_{kv}$ | 查询头数、KV 头数 |
| $d_h$ | 每头维度 |
| $p_{kv}$ | 每个 KV 元素的存储字节数 |
| $k_{kv}$ | 每个 token 在所有层的 KV 有效载荷，byte/token |

$$k_{kv}=2Lh_{kv}d_hp_{kv}$$

每层每个 KV 头为一个位置保存两条长为 $d_h$ 的向量，所以有因子 2。分组查询注意力（GQA）让多个查询头共用一组 K、V。保存时按 KV 头数计，各查询头算分数时仍要分别计数。

例如 $L=80,h_{kv}=8,d_h=128,p_{kv}=2$，得到 $k_{kv}=327680$ byte/token，即 320 KiB/token。8,192 个已缓存位置占 2.5 GiB 有效载荷。分页尾部、缩放参数、复制和块表另算。

MLA、滑动窗口和混合注意力／循环状态模型不直接套用这个式子。应逐层、逐状态池计数，见[完整内存预算](../04-state-and-memory/runtime-state.md)。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="2-decode-的算术强度与-roofline"></span></div>

## 从工作量估算到时间边界

只看一轮普通 Decode。假设选中 $B_{\rm req}$ 条请求，每条只有一条序列。第 $i$ 条序列在本轮之前有 $m_i$ 个历史 KV 位置，本轮查询能看到 $s_i=m_i+1$ 个位置。A 的第一轮 Decode 对应 $m_i=8$、$s_i=9$。

对每个可见位置，QK 点积和 V 的加权累加各需约 $d_h$ 次乘加。每次乘加按 2 FLOP 计，乘上查询头数和层数，得到两项矩阵运算的估算值。

$$F_{\rm attn}\approx4Lh_qd_h\sum_i s_i$$

另有线性层。用 $P$ 近似每个位置参与稠密矩阵乘的权重元素数，工作量约为 $2PB_{\rm req}$ FLOP。两项相加仍未计入 softmax、归一化等操作。若模型按需选择专家，不能直接用全部专家参数量替代 $P$。

再单独数读取量。假设整批共用的权重只读一次，每个权重元素占 $p_w$ byte。每条序列的旧 KV 各读一次，当前 K、V 算好后直接使用。于是本轮权重和旧 KV 的逻辑读取量约为

$$D_{\rm logical}\approx Pp_w+k_{kv}\sum_i m_i$$

注意两式差的那个位置。按前例 320 KiB/位置，A 第一次 Decode 要用到 9 个位置，旧 KV 读取量却是 $8\times320=2560$ KiB。另有 320 KiB 的新 KV 要保存。中间张量、缓存命中和内核重复读取还会改变实际高带宽内存（HBM）流量。

若某一段计算必须完成 $F$ FLOP，指定接口必须传输 $D$ byte，设备相应精度的算力上限为 $C_{\rm peak}$ FLOP/s，接口带宽上限为 $BW_{\rm peak}$ byte/s。即使两项工作可以完全重叠，也至少需要较长的那段时间。

$$T_{\rm resource}\ge\max(F/C_{\rm peak},D/BW_{\rm peak})$$

只有确认这些字节必须经过该接口，才能把它们当成下界的依据。直接代入上面的逻辑读取量，只能得到特定假设下的估计。多个算子若必须串行，还应分别算出占用时间，再沿依赖路径相加。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="3-由带宽直接得-decode-时延吞吐下界"></span><span id="与架构建模的接口-modeling-interface"></span></div>

## 何时可以把迭代时间写成 token 间隔

假设本轮用时 $T_{\rm step}$ 秒，每条入批请求都产出 1 个 token，则本轮合计输出速率为 $B_{\rm req}/T_{\rm step}$。单条请求若连续两轮都在轮末产生输出，两次生成的间隔等于后一轮用时。要让客户端也观察到相近的间隔，还得两次输出的交付延迟相近。

如果中间跳过 A 一轮，A 就得多等一轮。推测解码一次提交多个 token、流式输出合并多个片段，或是 Prefill 与 Decode 分开部署时的状态交接，也会改变这种对应关系。

涉及多设备时，先查清权重和 KV 怎样切分、哪些传输可以重叠。卡间链路或 SSD 只承担分配给它的那部分数据，计算传输时间时要用这部分字节数除以对应链路的带宽。

<div class="inference-legacy-anchors" aria-hidden="true"><span id="延伸阅读-references"></span></div>

## 来源与后续

- [Transformers v4.53.3 的生成循环](https://huggingface.co/docs/transformers/v4.53.3/en/cache_explanation)展示如何用末位置分数选出新编号，再将它作为下一轮输入。
- [模型结构背景](../../workload/01-foundation-model-components/attention-and-transformer.md)解释 Attention 的数学语义。
- [GQA 原论文](https://arxiv.org/abs/2305.13245)说明查询头与 KV 头的分组。
- [Transformer 推理扩展研究](https://arxiv.org/abs/2211.05102)讨论批量、并行与资源约束。
- 继续阅读[服务指标](02-metrics-slo.md)；具体数字的使用方式见[条件算例](../09-measurement-and-cases/15-quantitative-estimation.md)。
