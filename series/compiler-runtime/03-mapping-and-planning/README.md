# 资源映射与执行规划

一个矩阵乘法可以有许多合法执行方案。芯片的计算资源、缓冲容量和数据供给能力不同，软件需要选择分块、放置、搬运和执行顺序。

## 贯穿算例与阅读边界

沿用[多个 MAC 协作的矩阵](../../microarchitecture-v2/04-compute-arrays/d01-macs-and-array-data-paths.md#single-mac)。X 有两行四列，W 有四行两列。要得到四个输出，两个单元可以各算一行。它们同时用到 W 的第一列，适合把这一列读一次，送到两个单元。

换到第二列，第一列的存储能不能直接拿来用？先排出每次读写的时间，再把最后一次读取和下一次覆盖放在一起看。只要发现时间冲突，就得调整分工、日程或地址。

这里研究软件能选哪些方案。硬件怎样供数，见[计算微架构](../../microarchitecture-v2/README.md)。决定方案之后，继续看[内核生成](../04-code-generation/README.md)、[驱动提交](../05-device-driver/e03-command-submission.md)和[异步执行](../06-execution-runtime/f02-asynchronous-execution.md)。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![C01 → C02；C02 → C03；C03 → C04；C01 → C05（关联）；C02 → C05（关联）；C03 → C05（关联）；C04 → C05（关联）](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>图中实线表示本专题内的主要前置关系，虚线表示按场景参考；跨专题先修知识见下表。 点击可查看大图。</figcaption>
</figure>


## 阅读顺序 {#计划阅读顺序}

先确定分工和驻留位置，再用同一张时间表算出两件事。一是结果何时可读，二是哪几份数据要同时占用空间。最后比较不同方案的代价。

| 编号 | 文章 | 读完应理解什么 | 主要前置知识 | 状态 |
| --- | --- | --- | --- | --- |
| C01 | [一块矩阵怎样分给有限数量的计算单元？](c01-tensor-mapping.md) | 计算分解、张量分块、时空映射、任务分配、Placement、尾块与资源约束。 | A03、A04（所需读写依赖在本篇说明） | 已发布 |
| C02 | [同一组数据怎样安排布局和驻留，才能减少搬运？](c02-layout-and-dataflow-planning.md) | Layout 选择、数据复用、Dataflow 选择、存储层次、布局转换代价。 | C01 | 已发布 |
| C03 | [计算与数据搬运怎样安排在同一张时间表上？](c03-static-execution-planning.md) | Task DAG、静态调度、资源占用、DMA 编排、通信规划、计算搬运重叠。 | A05、C02 | 已发布 |
| C04 | [已经使用过的缓冲空间，什么时候可以交给下一项任务？](c04-static-buffer-allocation.md) | 静态 Buffer 生命周期、分配、复用、干涉关系、容量及别名约束。 | C03、B04；按需 B05 | 已发布 |
| C05 | [许多方案都能正确执行，怎样找到更好的一个？](c05-cost-model-and-search.md) | 合法性与优化目标、代价模型、设计空间、搜索、Auto-tuning、Pareto、Shape 专门化。 | C01–C04 的相关知识；按需 K03 | 已发布 |

## 从哪里来，接下来往哪读

主要衔接：[软件执行共同基础](../01-foundations/README.md)、[编译前端与程序优化](../02-frontend-and-optimization/README.md)。

硬件机制参考[计算微架构](../../microarchitecture-v2/README.md)、[存储系统](../../storage/README.md)和[芯片与系统互连](../../interconnect/README.md)。

后续方向：[算子实现与代码生成](../04-code-generation/README.md)、[通用执行运行时](../06-execution-runtime/README.md)、[分布式执行与通信编排](../09-distributed-execution/README.md)、[性能分析、建模与验证](../11-performance/README.md)。

更多阅读路线见[编译器与运行时系统系列首页](../README.md)。
