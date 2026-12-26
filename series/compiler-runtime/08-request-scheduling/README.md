# 请求调度与批处理

B 的回答已经结束，A 还在逐步生成，C 正好发来一个新问题。能把 C 加到下一轮吗？要看这一轮能处理多少输入，还要看处理之后的状态有没有地方存。

## 贯穿算例与阅读边界

A 和 B 同时到达，输入长度分别为 8、3，输出上限分别为 4、2。C 晚到，最多生成 3 个 Token。每篇都从头安排这批请求。**C 的长度、到达时刻和资源限制随问题改变**，跨篇比较时先核对下表。

| 要判断什么 | C 的输入与到达 | 引擎限制 |
| --- | --- | --- |
| [能否换掉已完成的 B](h01-continuous-batching.md#continuous-batching) | 6 个，14 ms | 最多两条序列，完整处理提示 |
| [C 加进来多少合适](h02-chunked-prefill.md#token-budget) | 12 个，14 ms | 最多两条序列，从第 3 轮起比较有无 5 个新位置的上限 |
| [最后一个缓存块给谁](h03-admission-and-request-scheduling.md#admission-choices) | 6 个，第 2 轮执行中 | 最多两条序列，只有三个四位置块，不指定每轮时间 |
| [亲手调节预算](../../inference-runtime/09-measurement-and-cases/trace-and-event-model.md#只改变每轮预算) | 6 个，5 ms | 从首轮起最多 5 或 6 个新位置，不另限序列数与容量 |

这里讨论一个引擎内部的安排。若问题是把请求交给哪个副本，见[请求路由](../10-serving/j01-request-routing.md)。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![H01 → H02；H01 → H03；H02 → H03（关联）](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>图中实线表示本专题内的主要前置关系，虚线表示按场景参考；跨专题先修知识见下表。 点击可查看大图。</figcaption>
</figure>


## 阅读顺序 {#计划阅读顺序}

先看调度器每轮交给执行器哪些工作，再逐步加上时间和存储限制。

| 编号 | 文章 | 读完应理解什么 | 主要前置知识 | 状态 |
| --- | --- | --- | --- | --- |
| H01 | [同一批请求长短不一，新请求能不能立即加入？](h01-continuous-batching.md) | 静态批、动态批、Continuous Batching、请求与迭代生命周期、Padding 与 Packed Batch 的工作清单。 | G02、G03；F05 按需 | 已发布 |
| H02 | [一个很长的提示词，怎样避免长时间阻塞正在生成的请求？](h02-chunked-prefill.md) | Chunked Prefill、混合批处理、Token 预算、Prefill 与 Decode 的调度取舍。 | H01、G02 | 已发布 |
| H03 | [KV 空间不足时，应该接纳、等待还是抢占哪个请求？](h03-admission-and-request-scheduling.md) | 引擎准入、资源预算、优先级、公平、抢占、暂停、恢复、重算与避免反复抢占。 | H01、G04、G05；按需 H02、G07 | 已发布 |

## 从哪里来，接下来往哪读

主要衔接：[模型执行与生成控制](../07-model-execution/README.md)。

模型计算原理参考[算法与模型](../../workload/README.md)。重构期间也可查阅[旧版推理运行时](../../inference-runtime/README.md)。

后续方向：[分布式执行与通信编排](../09-distributed-execution/README.md)、[推理服务系统](../10-serving/README.md)、[性能分析、建模与验证](../11-performance/README.md)。

更多阅读路线见[编译器与运行时系统系列首页](../README.md)。
