# 交换架构与拓扑

从端点连接和共享资源出发，解释交换节点的组成、队列组织及多级网络，建立分析 NoC、PCIe Switch、Ethernet Switch 所需的通用交换架构视角。

## 贯穿算例与阅读边界

沿用共同基础中的 4 B 读取案例，增加计算单元 D，与 C 分别访问连接独立 SRAM 的 M、N，再改变 D 的地址，使两个请求端访问同一目标。比较专线、共享总线与交叉开关；再将交换资源组织成节点、连接多个节点，观察队列阻塞、路径冗余与多级连接的结构成本。

本专题讲静态资源结构与可连接关系，仲裁、动态路由、信用与死锁由路由、仲裁与流控专题深入；协议特定报文解析及实际 Switch 架构在相应协议专题展开。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![本专题知识关系：共享资源与 Crossbar衔接交换节点结构；交换节点结构衔接多跳拓扑；交换节点结构衔接队列与 HOL；多跳拓扑衔接多级交换网络](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

初版规划 5 篇（5 篇常规、0 篇深化）；五篇正文已全部发布，完成首轮重构。建议按问题及前置认知选择阅读，深化不是基本主线的必修。编号仅供规划与阅读定位，具体篇数可以按认知密度合并或拆分。

| 编号 | 文章计划 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| B01 | [两个端点为什么不能总是同时访问不同目标？](b01-shared-bus-and-crossbar.md) | 比较点到点连接、Shared Bus、Bus Matrix 与 Crossbar；端点、端口、链路、共享资源、同时可建立的连接、结构成本；共享总线可以工作，但其共享带宽和并行性存在约束。 | 理解端点之间的一次通信和最基本的握手。 | 已发布 |
| B02 | [一个交换节点怎样把数据送往正确的输出端口？](b02-switch-node.md) | 交换节点的输入输出端口、报文解析、目标选择的抽象接口、交换矩阵、缓冲及流水线；输入到输出的结构与数据路径；NI、Bridge、Gateway 的职责区别。不提前推导具体路由算法或资源分配策略。 | 理解交叉开关，以及一笔通信怎样被封装成数据包。 | 已发布 |
| B03 | [多个交换节点怎样组成一个网络？](b03-network-topologies.md) | 通过直接连接与间接连接构建 Ring、Mesh、Torus、Tree 等基础拓扑；节点、边、逻辑与物理连接、端口度数、路径长度、网络直径及路径冗余。以静态路径观察拓扑差异。 | 知道一个交换节点有多个输入与输出端口，可以将数据交付给下一节点。 | 已发布 |
| B04 | [为什么一个阻塞的数据包会挡住另一个可以发送的数据包？](b04-switch-buffers.md) | 交换节点的输入排队、输出排队、共享缓冲区及组织差异；有限缓冲下的排队关系与队头阻塞；Virtual Output Queue 的设计动机、空间与端口结构代价。具体调度及虚通道控制留给后续。 | 知道交换节点中存在有限端口，接收方不能接纳时发送方需要等待。 | 已发布 |
| B05 | [当端口越来越多时，为什么要采用多级交换？](b05-multistage-fabrics.md) | 单级交换规模与结构成本；多级 Crossbar、Clos、Fat-tree 的连接和路径选择空间；阻塞与非阻塞的具体定义和条件、截面容量；复杂拓扑及多芯片交换进一步作为选读。 | 理解交叉开关的连接方式、交换节点之间的路径及端口数量约束。 | 已发布 |

## 从哪里来，接下来往哪读

按需要从[互连共同基础](../01-foundations/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[路由、仲裁与流控](../03-routing-and-flow-control/README.md)、[多端通信与网内计算](../05-multi-endpoint-communication/README.md)、[片上事务与 SoC 互连](../06-soc-interconnect/README.md)、[主机与设备 I/O 互连（PCIe）](../09-pcie/README.md)、[Ethernet 与通用系统网络](../12-system-networking/README.md)、[集群与机架级 Scale-out 架构](../14-scale-out/README.md)。

## 既有学习资料

- [既有资料：Shared Bus、Bus Matrix 与 Crossbar](../../../series/interconnect/BUS/04-microarchitecture-integration/shared-bus-bus-matrix-crossbar.md)
- [既有资料：两笔读能同时通过吗？从共享总线、交叉开关到多跳 NoC](../../../series/interconnect/NOC/01-overview/bus-vs-noc-vs-crossbar.md)
- [既有资料：NoC 路由器怎样逐步转发一个 Flit？](../../../series/interconnect/NOC/02-router-microarchitecture/router-pipeline-stages.md)
- [既有资料：输入缓冲如何组织和分配空间？](../../../series/interconnect/NOC/02-router-microarchitecture/input-buffer-organization.md)
- [旧版：03 拓扑与物理组织](../../../series/interconnect/NOC/03-topology/README.md)

这些既有资料用于深入学习和后续重构核查，不等同于新版已发布正文。

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
