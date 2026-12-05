# 片上事务与 SoC 互连

沿着真实的访存或设备访问请求，理解 SoC 如何将通用通信机制落实为 IP 接口、地址映射、协议桥接和片上网络。读完能够判断一笔读写何时被接纳、怎样返回数据、何时完成，以及在跨位宽、时钟域和网络边界时需要保留哪些语义。

## 贯穿算例与阅读边界

沿用计算单元 C 读取 SRAM M（0x4000_0120 处的 42）及 N（0x5000_0120 处的 99）的算例，加入 CPU H 和 C 的控制寄存器窗口（基址 0x6000_0000）。先跟踪 CPU 访问 STATUS、CMD 与 RESULT，再将读写落实为 AXI 五通道，扩展到多笔在途与 SRAM 数据搬运，最后接入桥接器和多端点 NoC。

这里主讲片上协议及系统集成。交换结构、路由、仲裁与反压的一般原理由共同机制专题负责；DMA 引擎内部与任务执行归计算微架构，地址翻译和存储服务归存储系统，软件设备管理归编译器与运行时系统。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![本专题知识关系：寄存器与地址路由衔接AXI 五通道；AXI 五通道衔接在途、Burst 与排序；AXI 五通道衔接桥接与时钟域；在途、Burst 与排序衔接桥接与时钟域；在途、Burst 与排序衔接NI 与 NoC 承载；桥接与时钟域衔接NI 与 NoC 承载](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

初版规划 5 篇（5 篇常规、0 篇深化）；五篇常规正文已全部发布，首轮重构完成。建议按问题及前置认知选择阅读，深化不是基本主线的必修。编号仅供规划与阅读定位，具体篇数可以按认知密度合并或拆分。

| 编号 | 文章计划 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| F01 | [CPU 怎样把一次寄存器访问送到目标 IP？](f01-soc-address-and-register-access.md) | Memory 与 MMIO、发起端与目标端、地址范围译码；一次寄存器读写的接纳、目标服务、返回和完成；错误地址的处理边界。选取一个最小点到点访问，不预设整套 AXI 协议。 | 已能区分读写请求、响应与完成，认识地址空间、寄存器以及基本握手。 | 已发布 |
| F02 | [一次 AXI 读写为什么需要五条通道？](f02-axi-five-channel-transactions.md) | AXI 的 AR/R、AW/W/B 五通道、独立握手与依赖关系；地址和数据的传送、目标服务、写响应与读返回，用逐拍示例区分各事件。 | 理解一次 MMIO 访问及 Ready/Valid 接纳，再分析真实 AXI 通道中的时序。 | 已发布 |
| F03 | [多笔 AXI 事务怎样同时在途并正确完成？](f03-axi-burst-outstanding-ordering.md) | Burst、Size、Length、地址对齐、WSTRB、ID、在途事务与返回匹配；同 ID 等顺序约束、反压及错误响应；区分一次事务与多拍数据。 | 能够跟踪一笔 AXI 读写，再结合事务标识、读写顺序和反压认识多笔并发。 | 已发布 |
| F04 | [接口、位宽与时钟不同的模块怎样连接？](f04-soc-bridges-and-streaming.md) | AXI-Lite、AHB、APB 的适用场景和关键区别，AXI-Stream 的数据流语义；跨协议、跨位宽、跨时钟域桥接以及事务拆分重组；异步 FIFO 只建立接口契约。 | 理解基础 AXI 读写、传输粒度和标识，认识不同的时钟域。 | 已发布 |
| F05 | [一笔 AXI 事务怎样穿过片上 NoC？](f05-axi-noc-network-interface.md) | SI/NI 端点适配、封包/拆包、请求和返回路径、ID 重映射与重组；分层 SoC 的地址路由与访问约束；CPU、DMA、存储控制器之间的典型数据路径。 | 了解 AXI 的在途事务、桥接接口、网络端口和路由流控，再跟踪一笔跨 NoC 的访问。 | 已发布 |

五篇正文形成从地址映射、局部握手、并发事务、接口桥接到多跳 NoC 承载的完整认知路径。沿着同一计算与 SRAM 算例，区分原接口接纳、各级交付、目标服务、返回匹配、接口完成和任务结果可用。

## 从哪里来，接下来往哪读

按需要从[互连共同基础](../01-foundations/README.md)、[交换架构与拓扑](../02-switching-architecture/README.md)、[路由、仲裁与流控](../03-routing-and-flow-control/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[缓存一致性与一致性互连](../07-coherent-interconnect/README.md)、[Chiplet 与封装内互连](../08-die-to-die/README.md)、[主机与设备 I/O 互连（PCIe）](../09-pcie/README.md)、[互连性能分析、建模与设计权衡](../18-performance/README.md)。

## 既有学习资料

- [旧版：片上事务与总线](../../../series/interconnect/BUS/README.md)
- [旧版：片上网络（NoC）](../../../series/interconnect/NOC/README.md)

这些既有资料用于深入学习和后续重构核查，不等同于新版已发布正文。

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
