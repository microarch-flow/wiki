# 主机与设备 I/O 互连（PCIe）

主机在一张加速卡上读到了 42。卡里存放这个数的地址是 `0x4000_0120`，但总线上读请求携带的地址却是 `0x8000_0120`。谁替它换了地址？

先看[基地址寄存器与桥窗口](i02-pcie-address-windows-bar.md)，再跟[带数据的返回包](i03-pcie-tlp-read-write-completion.md)回到主机。只关心两卡互传时，可以直接从[设备 DMA 与 P2P](i07-pcie-device-dma-and-p2p.md#p2p-bounds)进入。

## 贯穿算例与阅读边界

一台主机通过一颗透明 PCIe Switch 连接两张加速卡 A、B。先从固定的物理连线发现逻辑树，再为两卡分配 BAR 地址，跟踪寄存器读写，继而观察并发 DMA、P2P、出口竞争、链路恢复和资源组织。

本例假设 PCIe 4.0、Non-Flit Mode、单 PCI domain 0000；RP 至 USP 为 x16，下行至两张卡各为 x8。后续在讨论新代际时明确改变的协议模式和条件。

| 对象 | BDF | 桥的 P / S / Sub |
| --- | --- | --- |
| Root Port | `00:01.0` | 00 / 01 / 04 |
| Switch 上行桥 USP | `01:00.0` | 01 / 02 / 04 |
| Switch 下行桥 DSP A | `02:01.0` | 02 / 03 / 03 |
| Switch 下行桥 DSP B | `02:02.0` | 02 / 04 / 04 |
| 加速卡 A | `03:00.0` | — |
| 加速卡 B | `04:00.0` | — |

编号均为教学示例。Bus 02 是 Switch 内部逻辑总线，不是额外的物理链路。

两张卡各使用一个 64 KiB 非预取、32 位 Memory BAR0，PCIe 地址基址分别为 `0x8000_0000`、`0x8010_0000`。DSP A/B 的非预取窗口各为 1 MiB，RP 与 USP 覆盖连续 2 MiB。采用非恒等主机桥映射：Host PA `0x4_8000_0000`～`0x4_801F_FFFF` 对应上述 2 MiB PCIe 地址范围。

A 的 BAR0 内偏移 `0x100` 为 32 位版本寄存器（`0x0001_0002`），偏移 `0x120` 为保存 42 的 SRAM 字；本例卡内将 BAR0 起点映射到 `0x4000_0000`。

### 查阅算例中的地址和事务标识

沿 SRAM 的 4 B 读写解释 TLP 及完成：主机侧教学 Requester ID 为 `0x0008`（BDF `00:01.0`），A 的 Completer ID 为 `0x0300`；读的 Tag 为 `0x12`，成功 CplD 交付 42，再对照普通 Posted Write 更新为 43。真实 RC 的 Requester ID 取值由平台决定。

并发篇从 PCIe Requester 的生成边界观察 A 的连续 SRAM 区：`0x8000_0200` 起读 512 B，同一 Tag=`0x12`，MPS=128 B、MRRS=512 B、A RCB=128 B，四个 CplD 交错于 B 的 4 B 读取（Tag=`0x13`）。沿 A→DSP A 的有限 Completion Credit 观察逐跳归还、反压及排序。

链路生命周期篇观察同一 Gen4 x8 的 A–DSP A 链路：在初始信用充足的独立实验中，前三个 128 B CplD 使用链路序号 0x010–0x012，跟踪训练、累计确认、重放及原事务状态，再对照 Flit Mode、Recovery 与 DPC 隔离边界。

Switch 微架构篇定义 U/A/B 三个端口，沿同一读写说明地址、ID 与消息路由，比较独立并行路径和上行竞争。在独立实验中用 NP 阻塞、VOQ 与 P/NP/C 候选、两槽接收与一槽出口复算容量承诺，再分析 x16/x8 汇聚比例及实际产品公开的架构。

设备 DMA 篇沿 A 的 512 B SRAM 区，增加主机 DMA IOVA 0x3000_0000 / 0x3000_1000、SQ/CQ 和 BAR0+0x108 Doorbell。追踪 A 的主动 MRd 四片返回、四笔 Posted MWr 写回、CQE/MSI-X 与数据消费；再对照授权的 A/B Peer 窗口 Push/Pull、主机中转和实际路由条件。

深化篇在独立实验中把 A 扩展为 PF 与两个 VF，同一 x8 链路、独立 RID 和 VF BAR 地址；对照单 Function 的 PASID 地址空间、ATS/PRI 翻译协同，再引入 H0/H1 的独立分区、NTB 授权窗口、资源交接与异常恢复。

本专题主讲 PCIe 的配置、事务、链路规则及 Switch 内部架构。DMA 引擎内部、IOMMU 翻译机制、驱动与软件生命周期分别归其他系列，高速电信号由物理层分支负责；区分协议要求与厂商可选实现。

## 知识关系

<figure class="micro-v2-map micro-v2-map-wide" markdown="1">

[![本专题知识关系：拓扑与枚举衔接BAR 与地址路由；BAR 与地址路由衔接TLP 与完成；TLP 与完成衔接在途、顺序、Credit；TLP 与完成衔接链路生命周期；在途、顺序、Credit衔接Switch 内部架构；链路生命周期衔接Switch 内部架构；在途、顺序、Credit衔接DMA 与 P2P；Switch 内部架构衔接执行上下文与多主机；DMA 与 P2P衔接执行上下文与多主机](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

第一次读可以只跟踪一个数。卡 A 的 SRAM 保存着 42，主机怎样找到它，又怎样认出返回值？熟悉这条路径后，再加入卡 B，比较两个返回包争用同一出口与 A 直接把数据送给 B。

| 编号 | 文章 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| I01 | [主机怎样从一棵 PCIe 拓扑树找到设备？](i01-pcie-topology-and-enumeration.md) | RC、EP、Switch、Port、Link、Lane、Function、BDF；配置空间、枚举及 Bus Number 分配；区分逻辑拓扑与物理连接。 | 认识端点及交换拓扑、地址和配置访问；无需先掌握高速电路。 | 已发布 |
| I02 | [CPU 访问一个 BAR 地址时，请求怎样找到设备？](i02-pcie-address-windows-bar.md) | BAR 的资源分配、桥地址窗口、MMIO、地址译码及路由；配置和 Memory 事务的角色与方向。 | 理解设备枚举、BDF 和配置空间，认识物理地址与设备寄存器访问。 | 已发布 |
| I03 | [为什么 PCIe 读取需要 Completion，而普通写入通常不需要？](i03-pcie-tlp-read-write-completion.md) | TLP 类型、Memory Read/Write、Posted/Non-posted、Completion、Requester/Completer/Tag、Message；错误响应与事务完成边界。 | 认识 PCIe 设备、地址窗口，能够区分请求、响应和目标服务。 | 已发布 |
| I04 | [多笔 PCIe 事务同时在途时，怎样进行控制？](i04-pcie-ordering-and-credit.md) | MPS、MRRS、拆分和边界、多个 Completion、在途窗口、Tag、顺序规则和属性、TC/VC、Credit 类型及反压；区分链路层确认与事务完成。 | 会跟踪 Memory TLP 及 Completion，理解信用流控、在途事务和多笔请求的竞争。 | 已发布 |
| I05 | [PCIe 链路怎样建立，传输出错后又怎样恢复？](i05-pcie-link-lifecycle-and-reliability.md) | 宽度与速率协商、LTSSM 状态；传统 Non-Flit 与 Flit Mode 的校验、确认及 Replay 差异、FEC 的位置；AER、DPC 及故障时的在途事务处置。 | 理解 PCIe 的链路和事务，认识错误检测、确认、重传及链路建立的基本概念。 | 已发布 |
| I06 | [PCIe Switch 怎样同时接收和转发多个端口的 TLP？](i06-pcie-switch-architecture.md) | 入口解析、地址/ID/隐式路由、内部交换 Fabric、端口缓冲、VC、可能采用的 VOQ 等组织、流控域、返回路径、仲裁、错误传播、端口规模与瓶颈；区分规范要求与实现选择。 | 认识 PCIe 的地址路由、TLP、信用及链路状态；理解交换矩阵、队列和仲裁。 | 已发布 |
| I07 | [PCIe 设备怎样在主机内存和其他设备之间搬运数据？](i07-pcie-device-dma-and-p2p.md) | DMA 描述符、Doorbell、MSI/MSI-X 的接口及通知路径；主机内存 DMA 与设备 P2P；拓扑、地址、权限、隔离、完成和消费条件；ATS 接口按需。 | 了解 PCIe 地址和在途事务、DMA 发起端及设备内存的接口；有交换机时了解其路由。 | 已发布 |
| I08 | [一个 PCIe 设备怎样服务多个执行上下文或主机？（深化）](i08-pcie-virtualization-and-multi-host.md) | SR-IOV、PASID/ATS/PRI、NTB、多主机分区；设备及地址空间隔离、Hotplug 和资源生命周期概念；不展开软件实现。 | 知道设备发现和地址路由、交换机结构、DMA 与 P2P，以及地址空间和访问权限。 | 已发布 |

## 从哪里来，接下来往哪读

先通过配置读确定设备身份和树上分支，再用 BAR 和桥地址窗口解决业务资源访问。之后沿同一笔读写引入 Completion、Tag、多笔在途事务、信用和链路保护。

有了这些可观察的协议行为，再深入 Switch 的内部解析、队列、仲裁和转发。随后把请求发起方从主机换到加速卡，跟踪 DMA 与 P2P；执行上下文和多主机组织是进一步的深化。

按需要从[互连共同基础](../01-foundations/README.md)、[交换架构与拓扑](../02-switching-architecture/README.md)、[路由、仲裁与流控](../03-routing-and-flow-control/README.md)、[链路可靠传输](../04-link-reliability/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[系统级内存互连（CXL）](../10-memory-fabric/README.md)、[RDMA 与高性能网络传输](../13-rdma/README.md)、[电信号传输与高速电链路](../16-electrical-links/README.md)、[互连性能分析、建模与设计权衡](../18-performance/README.md)。

## 既有学习资料

- [旧版：系统 I/O 互连：从发现设备到完成一次 DMA](../../../series/interconnect/PCIE/README.md)

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
