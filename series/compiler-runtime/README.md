# 编译器与运行时系统

同一块矩阵乘法，两个单元用 8 拍就能算完。为什么有的程序要等 16 拍才能交付结果？换一份时间表，能省下几拍？设备还在读取的数据，软件什么时候才可以覆盖？

## 从共同基础到三条软件主线

**编译器决定工作怎么排。** 从[一个张量在内存中的排列](01-foundations/a03-tensor-representation.md)开始，给[矩阵乘法分工](03-mapping-and-planning/c01-tensor-mapping.md)。再把[搬入、计算、写回排在一起](03-mapping-and-planning/c03-static-execution-planning.md#schedule-lab)，试着把 16 拍缩到 12 拍。

**设备运行时保证工作按条件推进。** 沿着[驱动提交命令](05-device-driver/e03-command-submission.md)、[等待异步执行](06-execution-runtime/f02-asynchronous-execution.md)、[复用缓冲区](06-execution-runtime/f03-runtime-buffer-management.md)走一遍。尤其留意哪一个事件只说明提交成功，哪个事件才允许读结果。

**推理引擎决定这一轮服务谁。** 从[处理提示到生成下一个 token](07-model-execution/g02-prefill-and-decode.md)开始。加入第二条请求后，比较[哪一轮能让它进来](08-request-scheduling/h01-continuous-batching.md)，再用[三条请求的时间记录](11-performance/k04-trace-and-event-model.md)复算等待时间。

## 十一个专题的知识关系

<figure class="micro-v2-map micro-v2-map-wide" markdown="1">

[![A 共同基础衔接 B 编译前端和 E 驱动；B 衔接 C 映射和 D 代码生成，C 与 D 相互关联；E 衔接 F，F 衔接 G，G 衔接 H 和 I，H 与 I 衔接 J；K 贯穿所有路线。](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示主要认知衔接，虚线表示按场景补充的知识。K 是贯穿各路线的方法论，不是统一的最后一站。各篇主要前置知识见专题导读。 点击可查看大图。</figcaption>
</figure>


下表列出 59 篇正文所在的 11 个专题。图中的字母对应表格第一列。若只想解决眼前的问题，可以从相关专题进入，按需要查前置知识。

| 专题 | 核心问题 | 建议先了解 | 篇数 |
| --- | --- | --- | ---: |
| A · [软件执行共同基础](01-foundations/README.md) | 软件怎样表达计算，并和硬件建立执行契约？ | 基本编程；硬件接口按需补充 | 5 |
| B · [编译前端与程序优化](02-frontend-and-optimization/README.md) | 怎样把程序转成 IR，并在保持语义的前提下优化？ | A 中程序与张量表示 | 6 |
| C · [资源映射与执行规划](03-mapping-and-planning/README.md) | 怎样选择资源映射、数据布局和静态执行方案？ | A、B 中的依赖分析和硬件契约 | 5 |
| D · [算子实现与代码生成](04-code-generation/README.md) | 怎样生成目标指令、任务或可执行内核？ | A、B；AI 内核参考 C | 8 |
| E · [设备驱动与底层资源管理](05-device-driver/README.md) | 软件怎样取得设备、映射内存和提交命令？ | A 中执行契约；存储和互连接口 | 4 |
| F · [通用执行运行时](06-execution-runtime/README.md) | 怎样加载任务、管理异步依赖和动态资源？ | A、E 中的设备接口和完成语义 | 5 |
| G · [模型执行与生成控制](07-model-execution/README.md) | 怎样运行模型、维护状态并控制生成？ | 任务启动、异步执行与缓冲复用、模型计算需求 | 9 |
| H · [请求调度与批处理](08-request-scheduling/README.md) | 多个请求同时到达，下一轮应该执行哪些工作？ | G 中单请求执行、生成与状态 | 3 |
| I · [分布式执行与通信编排](09-distributed-execution/README.md) | 怎样把模型计算与状态分布到多个设备？ | A、F、相关模型和 G 状态；按场景补充 H | 5 |
| J · [推理服务系统](10-serving/README.md) | 怎样组织副本、请求流转和持续服务？ | G、H；分布式场景参考 I | 3 |
| K · [性能分析、建模与验证](11-performance/README.md) | 怎样用可复现的证据验证正确性与分析性能？ | 按要分析的机制选择 | 6 |


## 按学习目标选择

- **读编译器源码**　先认出[程序表示](01-foundations/a02-program-representation.md)，沿[前端与优化](02-frontend-and-optimization/README.md)走到[目标指令和内核](04-code-generation/README.md)。做 AI 编译器时，加上[资源映射](03-mapping-and-planning/README.md)。
- **接入一块新设备**　先看[设备与内存管理](05-device-driver/README.md)，再看[如何加载程序](06-execution-runtime/f01-module-loading-and-dispatch.md)。分析错误时，先厘清[设备完成与资源归还](05-device-driver/e04-completion-and-error-handling.md)。
- **调试推理服务**　单机先查[状态与显存预算](07-model-execution/g04-model-state-and-memory-budget.md)，再看[请求准入](08-request-scheduling/h03-admission-and-request-scheduling.md)。多卡先查[怎样切分矩阵](09-distributed-execution/i01-tensor-parallelism.md)，多副本再看[路由与扩容](10-serving/README.md)。
- **验证优化**　先[确认结果正确](11-performance/k02-correctness-and-validation.md)，再[固定测量口径](11-performance/k01-performance-metrics.md)，最后[定位瓶颈](11-performance/k03-benchmarking-and-profiling.md)。

## 与相邻系列的分工

[算法与模型](../workload/README.md)解释模型所要执行的计算；[计算微架构](../microarchitecture-v2/README.md)解释指令、数据通路与硬件执行；[存储系统](../storage-v2/README.md)解释物理数据保存与访问；[芯片与系统互连](../interconnect-v2/README.md)解释数据传输。本系列负责软件表示、选择和组织执行方案，利用这些硬件机制完成计算。

## 版本说明

本页是独立建设中的新系列导读。旧版 29 篇[推理运行时资料](../inference-runtime/README.md)仍可正常阅读，重构期间保持旧版源码与公开地址。新版稳定后再评估迁移、归档和链接兼容。

完整知识域、文章基线、迁移清单与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/compiler-runtime-plan.md)。
