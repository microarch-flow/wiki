# RDMA 与高性能网络传输

从远端内存操作的端点资源和完成契约入手，理解 RDMA 的共同机制及其在不同网络承载上的实现，进一步分析加速器内存的实际通信路径。

## 贯穿算例与阅读边界

主机 A 的应用准备一块 4 KiB 数据（src），请求将数据送到主机 B 的缓冲区（slot）。B 的 slot 位于 8 KiB 已注册区域内偏移 2 KiB 处，采用 4 KiB 页的教学模型；本次指定的 4 KiB 范围与 MR 授权范围不同。对照消息发送、远端读和远端写，逐步替换网络承载并跟踪两端的完成通知、可见性及缓冲区复用条件；最后把缓冲区移到加速器内存。消息发送和带立即数写入比较独立的接收工作资源；读取由 B 发起，仍保持数据 A→B；原子操作使用独立的 8 B 计数器。InfiniBand 承载沿 A→S1→S2→B 的三段链路追踪四个 1 KiB 包，加入 C 对照共享出口、SL/VL 映射与逐跳信用。RoCE 复用同样的四包、三链路与两个源端，比较 Ethernet/UDP/IP 封装、100 Gb/s 共享出口、入口 PFC 与端到端 ECN/CNP 调速。将 B.slot 及随后 A.src 迁移至 GPU 内存，比较主机中转与合法 PCIe P2P 的路径工作量、映射和消费者同步。深化篇为 S1–S2 增加 U/L 两条候选中间链路，复算路径负载、乱序放置与选择性恢复，并对照传输方案的完成与拥塞边界。

RDMA 共同操作不依赖完整 Ethernet/TCP/IP；InfiniBand、RoCE 及其他承载依据具体协议解释。设备内存映射、注册、连接和队列管理仅为硬件路径提供必要上下文，不展开完整驱动或 Verbs 教程。软件资源生命周期与任务同步归编译器与运行时。

## 知识关系

<figure class="micro-v2-map micro-v2-map-wide" markdown="1">

[![本专题知识关系：RDMA 资源与授权衔接操作与完成；操作与完成衔接InfiniBand；操作与完成衔接RoCE 与拥塞；操作与完成衔接加速器内存路径；InfiniBand衔接新型高性能传输；RoCE 与拥塞衔接新型高性能传输](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

初版规划 6 篇（5 篇常规、1 篇深化）；六篇正文（五篇常规、1 篇深化）已全部发布，首轮重构完成。建议按问题及前置认知选择阅读，深化不是基本主线的必修。编号仅供规划与阅读定位，具体篇数可以按认知密度合并或拆分。

| 编号 | 文章计划 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| M01 | [为什么网卡可以直接访问应用程序的内存？](m01-rdma-resources.md) | 普通网络数据路径与 RNIC 卸载；Memory Region、Memory Registration、Protection Domain、访问密钥；QP、SQ、RQ、WQE、CQ/CQE 等端点资源；DMA 与内存访问授权；硬件资源状态与缓冲区生命周期。 | 理解 DMA、地址权限、发送与接收队列以及通信操作的完成语义。 | 已发布 |
| M02 | [一次 RDMA 读、写或消息发送什么时候真正完成？](m02-rdma-operations-completion.md) | Send/Recv、Read、Write 与 Atomic；不同操作需要的远端资源及访问权限；请求、数据放置、响应和完成队列；不同传输服务的保证范围；本地完成、远端通知、数据可见和消费者同步；普通 Write 与 Write with Immediate 的边界。 | 了解 RNIC 的内存授权、提交队列及完成队列。 | 已发布 |
| M03 | [InfiniBand 怎样通过专用 Fabric 传输 RDMA 操作？](m03-infiniband-fabric.md) | InfiniBand 的端点、HCA、Switch、Subnet Manager、LID/GID；转发、SL/VL、逐跳 Credit；可靠传输服务与 RDMA 操作的匹配；端点状态及资源竞争；网络的局部可靠性、前进性与传输完成。 | 理解 RDMA 操作、交换网络和信用流控。 | 已发布 |
| M04 | [RDMA 怎样运行在以太网上，遇到拥塞怎么办？](m04-roce-congestion.md) | RoCEv1/v2 的承载与封装；以太网队列和拥塞如何影响 RDMA 操作；PFC、暂停传播、ECN、CNP、DCQCN 的不同层次与基本反馈机制；逐跳流控与端到端控制的区别；与 InfiniBand、iWARP、UET 的定位和交付机制作必要对照。 | 理解 RDMA 操作、以太网转发、IP 分组、UDP 及共享网络的拥塞问题。 | 已发布 |
| M05 | [网卡怎样直接访问加速器中的内存？](m05-gpu-direct-rdma.md) | RNIC 和加速器的 DMA/P2P 数据路径；具体平台中的拓扑、地址映射、内存授权及路由条件；GPUDirect RDMA 的端点与缓冲区关系；网卡完成、加速器数据可见性及消费者同步；核对平台能力，不假设任意设备之间均能直接访问或自动保持一致性。 | 了解 RDMA 远端读写、设备之间的数据访问路径及加速器内存的可见性。 | 已发布 |
| M06 | [高性能网络为什么还在探索新的传输协议？（深化）](m06-rdma-transport-alternatives.md) | InfiniBand、RoCE、iWARP、Ultra Ethernet 等传输方案的语义、承载、可靠性和拥塞机制对照；UET 的协议子层及 Profile、选择性重传、多路径、Packet Spraying 与拥塞反馈；以明确版本和配置比较能力，不将各家标准视为可无条件互换。 | 理解 RDMA 操作与完成语义，并至少掌握一种实际的高性能网络承载。 | 已发布 |

阅读时先区分端点资源与完成契约，再按需要选择实际承载或加速器内存路径。InfiniBand 与 RoCE 是从共同操作语义分出的两条路线，并非先后相依；新传输方案的比较属于深化阅读。

## 从哪里来，接下来往哪读

按需要从[互连共同基础](../01-foundations/README.md)、[交换架构与拓扑](../02-switching-architecture/README.md)、[路由、仲裁与流控](../03-routing-and-flow-control/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[Ethernet 与通用系统网络](../12-system-networking/README.md)、[主机与设备 I/O 互连（PCIe）](../09-pcie/README.md)、[加速器 Scale-up 互连](../11-scale-up/README.md)、[集群与机架级 Scale-out 架构](../14-scale-out/README.md)。

## 既有学习资料

- [旧版：系统网络：节点之间怎样传输数据并确认完成？](../../../series/interconnect/NETWORK/README.md)
- [既有资料：同样发 4 KiB，TCP 和 RDMA 什么时候能复用缓冲区？](../../../series/interconnect/NETWORK/01-foundations/host-nic-data-path.md)
- [旧版：03 RDMA 端点](../../../series/interconnect/NETWORK/03-rdma-endpoints/README.md)
- [旧版：04 RoCE](../../../series/interconnect/NETWORK/04-roce/README.md)
- [旧版：05 InfiniBand](../../../series/interconnect/NETWORK/05-infiniband/README.md)
- [旧版：06 系统集成与新协议](../../../series/interconnect/NETWORK/06-system-integration/README.md)

这些既有资料用于深入学习和后续重构核查，不等同于新版已发布正文。

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
