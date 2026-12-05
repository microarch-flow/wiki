# 集群与机架级 Scale-out 架构

把端点、设备互连及节点间网络组合为系统，能够从节点和机架拓扑、物理流量、共享出口及故障域分析集群通信能力。

## 贯穿算例与阅读边界

两台计算服务器，每台各有两张加速卡和一张网卡。首先追踪 A1 到 B0 的 4 MiB 载荷，比较主存中转与 PCIe P2P，明确两张卡共用 NIC 的 PCIe 分支与网络出口。

再把节点扩展到两个机架、八台服务器与两台 Spine，计算共享上行及方向截面容量。随后用四端口 Fat-tree 与多轨、多平面理解进一步扩展。

对四张卡的集合通信更改环顺序，检查各方向的 GPU、PCIe、NIC 和 Spine 负载；在同一八节点拓扑中比较专家派发、阶段激活与 KV 状态迁移。最后观察故障后的可用路径、剩余容量、未完成通信及计算状态。

解释互连在计算节点、机架与集群中的实际组织。模型并行策略、分布式请求调度、任务恢复归编译器与运行时；通用性能公式及动态模型归性能分析专题。选择对应的实际网络和节点接口即可，不强制先完成所有协议路线。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![本专题知识关系：整机通信路径衔接机架与集群拓扑；机架与集群拓扑衔接流量及瓶颈；机架与集群拓扑衔接故障域和恢复；流量及瓶颈可用于故障容量退化分析](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

初版规划 4 篇（4 篇常规、0 篇深化）；四篇常规正文均已发布，首轮重构完成。建议按问题及前置认知选择阅读，深化不是基本主线的必修。编号仅供规划与阅读定位，具体篇数可以按认知密度合并或拆分。

| 编号 | 文章计划 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| N01 | [一台服务器中的计算单元怎样连接跨节点网络？](n01-node-communication-path.md) | 节点内 CPU、GPU/NPU、内存、NIC、PCIe 和 Scale-up/Scale-out 的物理路径；独立控制、数据及完成方向；NIC 位置、NUMA、亲和性、跨设备访问条件；先用普通服务器建立独立入口，再扩展到加速器节点。 | 理解主机、内存、网卡和设备间数据交换；遇到具体加速器接口时可按需补充。 | 已发布 |
| N02 | [怎样把大量计算节点连接成一个集群？](n02-cluster-fabric-topology.md) | 服务器、机架及网络层级；ToR、Leaf-Spine、Clos、Fat-tree 的实际组织；Multi-rail 和多平面；计算、服务、存储与管理网络；上下行端口、收敛比、物理截面与路径容量；选取实际 Ethernet 或 InfiniBand 网络解释连接部署。 | 理解节点到网卡的数据路径、多级交换拓扑及一种网络的基本转发机制。 | 已发布 |
| N03 | [同样的通信量为什么会产生不同的任务完成时间？](n03-cluster-traffic-bottlenecks.md) | 从 TP、PP、EP、PD 等任务抽象得到实际通信需求；按路径及方向统计出口流量；四卡两节点环形集合通信的共享出口对照；区分本地、跨节点及跨机架流量；热点、Incast、尾延迟和任务同步；区分性能下界和实际系统完成时间。 | 了解集群拓扑和实际链路容量，以及集合通信、模型数据划分所产生的流量。 | 已发布 |
| N04 | [链路或节点失效时，计算网络怎样继续运行？](n04-cluster-fault-domains.md) | 系统及网络故障域、共享组件与路径冗余；链路或端点失效后的检测、路径恢复与资源重建；故障对网络容量、通信操作和任务完成的影响；业务隔离、遥测与状态观测点；区分网络路径恢复、未完成通信处置及上层任务恢复。 | 理解集群的交换层级、多路径，以及链路异常后通信设备怎样报告与恢复；可参考前篇的容量与流量算例。 | 已发布 |

## 从哪里来，接下来往哪读

按需要从[互连共同基础](../01-foundations/README.md)、[交换架构与拓扑](../02-switching-architecture/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[加速器 Scale-up 互连](../11-scale-up/README.md)、[Ethernet 与通用系统网络](../12-system-networking/README.md)、[RDMA 与高性能网络传输](../13-rdma/README.md)、[多端通信与网内计算](../05-multi-endpoint-communication/README.md)、[互连性能分析、建模与设计权衡](../18-performance/README.md)。

## 既有学习资料

- [既有资料：四张 GPU 做一次 AllReduce，哪个出口最忙？](../../../series/interconnect/SCALEUP/04-software-and-collectives/four-gpu-allreduce-egress.md)
- [旧版：05 负载与性能](../../../series/interconnect/SCALEUP/05-workloads-and-performance/README.md)
- [旧版：07 性能、诊断与查阅](../../../series/interconnect/NETWORK/07-performance-and-reference/README.md)

这些既有资料用于深入学习和后续重构核查，不等同于新版已发布正文。

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
