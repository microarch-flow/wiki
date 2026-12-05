# 加速器 Scale-up 互连

从一张加速卡访问另一张加速卡的内存出发，理解远端访问契约、紧耦合加速器域的交换结构及真实协议怎样承载多卡协作。

## 贯穿算例与阅读边界

以两颗加速器 A、B 开始：A 通过授权映射读取 B 的 4 KiB 缓冲区，先跟踪第四个 32 位整数，再观察 16 笔 256 B 教学读事务及两个方向的链路工作量。再加入 C、D 和交换节点 S，对照 A 读 B、C 读 D 与 A、C 同读 B 的有向链路流量和端口竞争；进一步观察并行交换平面、在途窗口和访问域。最后沿四卡各 4 KiB 输入划分的四个 1 KiB 块，将环、树、网内归约与非均匀专家路由映射到有向物理链路并核对完成依赖。

通用拓扑、路由、流控和多端通信机制由相应共同机制专题主讲，本专题解释其在 Scale-up 系统中的实际应用。设备驱动、Peer Buffer 生命周期、模型并行切分及集合通信编排归编译器与运行时；具体芯片产品的完整架构归芯片架构实例。仅在对应系统使用相关接口时回顾 PCIe、一致性、Ethernet 等知识。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![本专题知识关系：对端地址与访问衔接多卡交换 Fabric；多卡交换 Fabric衔接协议及实现差异；多卡交换 Fabric衔接集合通信硬件路径](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

初版规划 4 篇（4 篇常规、0 篇深化）；四篇常规正文已全部完成首轮编写，按下表提供完整的认知主线。建议按问题及前置认知选择阅读，深化不是基本主线的必修。编号仅供规划与阅读定位，具体篇数可以按认知密度合并或拆分。

| 编号 | 文章计划 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| K01 | [加速器怎样读取另一颗加速器的内存？](k01-peer-memory-access.md) | Scale-up 的需求与访问域；远端地址、地址映射、访问权限、memory semantics 与 message semantics；远端读、写、原子操作的适用条件；请求、目标服务与响应匹配；完成、可见性、消费者同步和一致性域的区别。 | 理解内存读写、地址和一次请求从发起到完成的基本过程。 | 已发布 |
| K02 | [多颗加速器怎样共享高带宽通信网络？](k02-scale-up-fabric.md) | 直连、多跳和交换式 Fabric；多个加速器的端口组织、请求与返回路径、共享资源竞争、在途窗口；流控、访问域隔离及故障边界；实际物理链路的方向性带宽和端点服务能力。 | 了解远端内存怎样访问，以及多个端点怎样通过交换网络共享链路。 | 已发布 |
| K03 | [NVLink、UALink 等互连怎样实现多卡通信？](k03-scale-up-protocols.md) | 以有公开资料支持的协议与系统案例比较 NVLink/NVSwitch、UALink、AMD xGMI/Infinity Fabric 和 Scale-up Ethernet；比较实际支持的操作、交换路径、协议层次、端口和管理能力，核对具体协议版本与系统配置，不根据链路速率推断互操作或访问保证。 | 了解加速器间的远端事务及交换式互连的基本工作过程。 | 已发布 |
| K04 | [多卡集合通信的数据究竟经过哪些物理链路？](k04-accelerator-collective-paths.md) | 将集合通信的数据块映射到实际加速器、端口、链路及交换设备；沿具体环、树或分层网络统计物理流量；理解多播分支、局部完成、全组完成以及网内归约资源；区分硬件交付、同步依赖与任务完成。 | 理解多卡通信路径、集合操作的基本语义以及网络复制与归约。 | 已发布 |

## 从哪里来，接下来往哪读

按需要从[互连共同基础](../01-foundations/README.md)、[交换架构与拓扑](../02-switching-architecture/README.md)、[路由、仲裁与流控](../03-routing-and-flow-control/README.md)、[多端通信与网内计算](../05-multi-endpoint-communication/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[主机与设备 I/O 互连（PCIe）](../09-pcie/README.md)、[Ethernet 与通用系统网络](../12-system-networking/README.md)、[RDMA 与高性能网络传输](../13-rdma/README.md)、[集群与机架级 Scale-out 架构](../14-scale-out/README.md)、[互连性能分析、建模与设计权衡](../18-performance/README.md)。

## 既有学习资料

- [旧版：加速器互连：多颗加速器怎样访问对端资源？](../../../series/interconnect/SCALEUP/README.md)
- [旧版：01 访问语义](../../../series/interconnect/SCALEUP/01-access-semantics/README.md)
- [旧版：02 交换结构](../../../series/interconnect/SCALEUP/02-fabric-architecture/README.md)
- [旧版：03 协议与系统案例](../../../series/interconnect/SCALEUP/03-protocols-and-systems/README.md)
- [旧版：04 软件与集体通信](../../../series/interconnect/SCALEUP/04-software-and-collectives/README.md)
- [旧版：05 负载与性能](../../../series/interconnect/SCALEUP/05-workloads-and-performance/README.md)

这些既有资料用于深入学习和后续重构核查，不等同于新版已发布正文。

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
