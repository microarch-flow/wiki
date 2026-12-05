# InfiniBand 怎样通过专用 Fabric 传输 RDMA 操作？

在[一次 RDMA 操作的完成语义](m02-rdma-operations-completion.md)中，A 的 RNIC 将 4 KiB 数据划分为四个包，B 的 RNIC 接收这些包并处理远端写入。

在两张网卡之间增加交换机之后，问题就变了：交换机怎样知道这些包要去哪里？多个端点同时传输时，交换机怎样决定先发送哪个包？如果接收端暂时没有空间，数据会不会丢失？

InfiniBand（IB）提供了专门的交换网络、链路资源组织、传输服务及管理机制。本文沿用这笔 RDMA Write，追踪它怎样在真实网络中推进，以及网络提供的保证怎样衔接端点工作完成。

## 先建立一条可以通信的路径

设 A、B 和 C 各有一个 InfiniBand HCA（Host Channel Adapter，主机通道适配器），通过两台 InfiniBand Switch 构成同一子网。

A 仍将 src 中的 4 KiB 数据写入 B.slot。B 的 slot 位于已注册的 8 KiB 区域中，从偏移 2 KiB 开始。C 是后来加入的另一通信端点，用于观察链路竞争。

本篇采用经典 Native InfiniBand 的单子网、传统 RC（Reliable Connection）及普通数据链路格式。假定端口与设备支持示例中的多个数据 VL，路径 MTU 为 1024 B。所有地址、队列标识和信用容量均为教学取值。

IBTA 已于 2026 年 7 月 31 日发布 Volume 1 和 Volume 2 Release 2.1 的公开更新说明。完整现行规范有访问条件；本文核查经典机制，不假设这些历史格式和计数规则必然适用于每种现代可选特性。[1][2]

### 连接好了交换机，为什么还不能立即发送？

在 InfiniBand 中，仅仅完成物理链路连接还不够。端点需要有可用的子网地址，交换机需要知道每个地址对应哪一个输出端口。

如果 S1 收到一个要去 B 的包，却没有相应的转发配置，就无法仅根据线缆连接知道应该从哪个端口送出。

这里需要一个子网管理功能，称为 SM（Subnet Manager，子网管理器）。它负责发现子网拓扑、配置端口及地址、建立交换机的转发表和相关策略，使端口进入适当的可通信状态。[2][3]

SM 可以运行在支持该功能的主机或交换机中。同一子网可以存在多个 SM 实例，按约定确定主 SM 和备用 SM；不是所有实例同时参与每份数据的转发。

子网管理还涉及 SA（Subnet Administrator，子网管理信息服务）。应用可以通过相应的通信管理机制取得可用路径信息，例如目标地址、路径 MTU 和服务等级。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A、C 连接交换机 S1，S1 与 S2 相连，B 连接 S2。SM 配置地址、转发及服务策略；A 到 B 的数据沿三个物理链路传送，反馈沿反方向独立转发。](assets/m03-fabric-path.svg)](assets/m03-fabric-path.svg)

<figcaption>SM 和 SA 提供管理与路径配置，交换机在数据面按已经建立的转发状态处理包。图中管理关系不表示 RDMA 数据需要绕经 SM。</figcaption>

</figure>

经典 IB 中，SM 可以通过 SMP（Subnet Management Packet，子网管理包）发现和配置设备。适用的管理包可以按管理路径传输，而不必等待业务所需的全部地址和路由配置完成。

典型 SMP 使用管理 QP0 与特殊的 VL15。它的传输资源不同于普通业务 VL；不能推广为所有管理报文或 SA 查询都使用 QP0/VL15。[3]

当拓扑发生变化，SM 可以按照实现与配置重新处理相关路径和策略。但它的主要作用是建立、维护转发状态，并非对每个 RDMA 包实时计算一次路由。

### LID、GID 和 QP 标识分别用来做什么？

在本文采用的传统子网格式中，端点端口可以获得 LID（Local Identifier，本地标识），用于子网内的路径选择。

| 对象 | 教学取值 | 用途 |
| --- | --- | --- |
| A 的 HCA 端口 | LID 0x0011 | 子网内标识 A 的端口 |
| B 的 HCA 端口 | LID 0x0022 | 子网内标识 B 的端口 |
| C 的 HCA 端口 | LID 0x0033 | 子网内标识 C 的端口 |
| A 的通信 QP | QPN 0x000021 | 在 A 内区分通信资源 |
| B 的通信 QP | QPN 0x000032 | 在 B 内区分通信资源 |

这里每个 HCA 端口使用一个传统 16 bit 单播 LID。实际端口可以获得多个 LID；交换机外部转发端口也不要求像 HCA 端口一样各自取得业务目的 LID，交换机自身的管理地址另行处理。[2]

如果网络规模扩展至多个 IB 子网，还需要 GID（Global Identifier，全局标识）。经典 GID 为 128 bit，由子网前缀及接口标识组成。在经典格式中跨子网路径需要使用包含源和目的 GID 的 GRH（Global Route Header，全局路由头）。

IB Router 根据相应的全局地址进行跨子网转发，再建立下一子网所需的本地寻址信息。经典单子网内的普通交换机则不需要根据 GID 进行逐包全局路由。本例同一子网，选择不携带 GRH 的路径。

GID 具有类似 IPv6 的地址结构，但 Native InfiniBand 的 RDMA 包不因此成为 UDP/IP 报文。[2][4]

LID 或 GID 解决的是到达哪个端口的问题。到达 B 后，B 的 HCA 还要利用目的 QPN 确定哪个 QP 处理这笔操作。

在此之后才是[内存注册与访问授权](m01-rdma-resources.md)讨论的 MR、PD、访问密钥和具体内存位置。网络可达与具有目标内存访问许可，是两种不同的条件。

## 一个包怎样经过 S1 和 S2 到达 B？

假定 SM 已经配置了本文所需的固定单播路径。S1 的端口 p1 接 A，p2 接 C，p3 接 S2；S2 的端口 p1 接 S1，p2 接 B。

经典单播交换机可使用 LFT（Linear Forwarding Table，线性转发表），根据目的 LID 选择输出端口。本例仅列与 A/B 传输相关的条目。

| 目的 LID | S1 的输出端口 | S2 的输出端口 |
| --- | --- | --- |
| 0x0011（A） | p1 | p1 |
| 0x0022（B） | p3 | p2 |
| 0x0033（C） | p2 | p1 |

A 发往 B 的包带有 DLID（Destination LID）0x0022。S1 从 p1 收到该包，查表选择 p3；S2 从 p1 收到，同样查找 DLID，选择 p2。

因此，四个包都通过 A→S1→S2→B 的三条物理链路。反向 ACK 的目的 LID 是 0x0011，S2 和 S1 按各自的反向表项转发。

表项的来源与实际转发是两个过程。例如 NVIDIA OpenSM 的 MinHop 路由实现先计算到不同 LID 的路径关系，再选择各交换机到目的 LID 的出口并建立 LFT。[5]

它与[共同路由机制](../03-routing-and-flow-control/c01-routing.md)中的查表式选择类似，但表项和查找字段属于 IB。并非 Ethernet 的源 MAC 地址学习，也不应将示例中的固定路径泛化为所有支持自适应路由的 IB 实现。

### A 的 HCA 需要生成什么样的数据包？

A 仍然提交普通 RDMA Write 工作 W0，非 inline、signaled，目标地址为 B.slot，并使用适用的 RC QP。假设源端和目的端各自的内存授权及连接状态已经建立。

按照 1024 B 的 Path MTU，这笔 4 KiB 操作形成四个各带 1024 B 载荷的数据包 P0、P1、P2、P3。为了把多个包关联到同一传输进度，传统 RC 使用 PSN（Packet Sequence Number，包序号）。

假设本次操作起始 PSN 为 0x000100。经典包中的几个主要头部承担不同责任：

| 头部 | 本例长度 | 主要信息 |
| --- | ---: | --- |
| LRH（Local Route Header） | 8 B | 子网内转发所需的 DLID、SLID、SL 及 VL 等信息 |
| BTH（Base Transport Header） | 12 B | 操作码、目的 QPN、PSN、P_Key 等 |
| RETH（RDMA Extended Transport Header） | 16 B | 普通 RDMA Write 首包中的远端地址、rkey、操作长度 |

其中，P_Key（Partition Key，分区标识）用于适用的 Fabric 分区约束。它与上一章 MR 的访问密钥不是同一种资源，也不代表对载荷加密。两端仍需满足对应的分区与端点授权条件。[2]

A 的 HCA 在首包中提供远端地址、rkey 和本次操作的总长度。B 的 HCA 处理该包时可以建立后续数据对应的传输上下文，后续 Middle 和 Last 包不需要再次携带完整的 RETH。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![传统 IB 普通 RC Write 分为 First、Middle、Middle 和 Last 四包；首包含 LRH、BTH 和 RETH，后三包不重复携带 RETH。四包 PSN 分别为 0x000100 至 0x000103。](assets/m03-packet-headers.svg)](assets/m03-packet-headers.svg)

<figcaption>这是同子网、无 GRH、无立即数、载荷按 4 B 对齐的经典数据包格式。尺寸不是全部物理编码开销，图形也不按字节比例绘制。</figcaption>

</figure>

经典数据包还具有 ICRC（Invariant CRC，不变字段循环冗余检查）和 VCRC（Variant CRC，可变字段循环冗余检查）。本例分别按 4 B 和 2 B 计入。[4][6]

ICRC 用于适用的端到端完整性检查，计算时按规定处理在路径中可以变化的字段。VCRC 则覆盖适用的链路包内容，支持逐跳检错和转发变化。这两种检错机制并不等于传输已经可靠完成。

| 包 | PSN | 操作片段 | 数据载荷 | 经典包字节数 |
| --- | --- | --- | ---: | ---: |
| P0 | 0x000100 | Write First | 1024 B | 1066 B |
| P1 | 0x000101 | Write Middle | 1024 B | 1050 B |
| P2 | 0x000102 | Write Middle | 1024 B | 1050 B |
| P3 | 0x000103 | Write Last | 1024 B | 1050 B |

例如 P0 的长度为 8 + 12 + 16 + 1024 + 4 + 2 = 1066 B；P1 至 P3 不带 RETH，每包 1050 B。

因此，无重传时一条链路传送的这四个数据包共 4216 B。在三条链路上的总工作量为 4216 × 3 = 12648 B·hop，其中有效载荷为 4096 × 3 = 12288 B·hop。

计算未计 ACK、信用反馈、物理层定界、编码或空闲等，也不表示需要在同一时刻为所有包预留相同空间。使用不同链路格式或可选字段时，需要重新计算。

### Switch 需要理解 RDMA Write 才能转发吗？

S1 的普通转发数据通路主要处理入端口的包、LRH 中的目的地址和服务信息、出口查找和局部资源状态。它不需要像设备端点一样解析这次工作对应的 MR 内容或写入 B 的内存。

这与[交换节点的数据通路](../02-switching-architecture/b02-switch-node.md)的职责划分一致：输入解析、路由选择、缓存、资源分配和输出是相邻但不同的处理阶段。

实际交换机可以在完整包到达前开始推进合法的转发，也可以进行缓存后再发送。本文不规定具体交换芯片的内部缓存位置、数据通路宽度或流水时序。

对普通业务包，S1 和 S2 只负责将包推进至下一段链路；B 的 HCA 才负责对应 QP 的传输状态、远端授权与数据放置。

## 如果多个业务都需要同一条链路，怎样分配资源？

A 的四个包要经过 S1→S2 的链路。现在 C 也有一份数据要送到 B。两组包通过 S1 的不同输入端口进入，却需要竞争同一个输出端口 p3。

如果只按一个 FIFO 保存等待发送的包，一组数据因为下游缓冲不足而不能推进时，另一组原本可以发送的包也可能被挡在它后面。

InfiniBand 使用 VL（Virtual Lane，虚拟通道）组织链路上的不同流量资源，使同一物理链路可以服务多个逻辑流。这个思路与[虚拟通道](../03-routing-and-flow-control/c05-virtual-channels.md)中的资源隔离相同。

### 为什么需要同时存在 SL 和 VL？

A 的通信路径具有一个服务标记 SL（Service Level，服务等级），本文假定 SL=3。这个值随包携带，用于按路径策略区分业务。

VL 是具体某条链路上的流控及调度资源。每一跳可以根据配置，把服务标记映射到适当的输出 VL，而不是要求包沿途使用同一个 VL 编号。

假设本文路径所涉及的设备支持以下映射，并已由管理机制配置：

| 发送端及实际路径 | 包中的 SL | 输出 VL |
| --- | ---: | ---: |
| A → S1 | 3 | VL1 |
| S1：p1 → p3 | 3 | VL2 |
| S2：p1 → p2 | 3 | VL1 |
| S1：p2 → p3（来自 C） | 5 | VL3 |

对于经典单播交换机，SL 到 VL 的映射可以依入口端口、出口端口和 SL 选择。HCA 也按适用的端口配置解释 SL。相同的 SL 不必在每一跳都映射到相同编号的 VL。[5][7]

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 包的 SL3 经三条链路分别映射为 VL1、VL2、VL1；C 的 SL5 经 S1 的另一入口映射为中间链路 VL3。不同 VL 共享同一物理链路。](assets/m03-sl-vl-mapping.svg)](assets/m03-sl-vl-mapping.svg)

<figcaption>SL 表达路径上的服务分类，VL 组织当前链路的资源。映射和 VL 数量取决于设备能力与配置；并非每个 VL 都对应一条独立的物理线。</figcaption>

</figure>

经典机制提供 16 种 SL，以及编号 0–14 的数据 VL 和特殊的管理 VL15；实际支持的数据 VL 数量由端口及配置决定。[2] 本例假定相关端口已支持并启用必要的 VL。

即使每个 VL 有各自的信用状态，物理链路仍然共享。选择 VL2 不等于获得物理链路全部带宽，选择 VL3 也不意味着必然获得固定比例的服务。

### 有一个可发送的包，交换机就可以发出吗？

只有路径选择正确还不够。输出方向需要满足相应 VL 的下游可接纳条件，并在竞争时得到该输出的仲裁服务。

经典 IB 可由配置的 VL 仲裁机制在不同类别的可用流量之间选择，例如两级优先级与加权仲裁。具体策略、权重及设备支持能力取决于实际配置。[7]

因此要区分两个问题：

- 某个 VL 有没有足够的下游接收资源，能够成为发送候选？
- 在多个候选同时存在时，哪个 VL 获得使用共享链路的机会？

这分别对应[流量控制](../03-routing-and-flow-control/c03-credit-backpressure.md)和[仲裁](../03-routing-and-flow-control/c02-arbitration.md)的职责。接下来观察这两类条件怎样影响四个 RDMA 数据包。

## Credit 怎样防止下一个端口的缓冲被写满？

先只观察 S1.p3→S2.p1 这个方向上的 VL2。假设 S2 为这条数据 VL 提供有限的接收容量，暂时无法继续向 B 推进数据。

如果 S1 不知道下游已经没有空间，就可能继续向它发送包。IB 的经典链路信用流控解决的是如何让上游根据下游已经承诺的容量决定是否发送。

接收端通告累计允许发送的量；发送端跟踪已使用的计数。只有余量足以承担本次包的全部流控开销，才允许在相应数据 VL 上发出包。[8]

### 一个 1 KiB 数据包占用多少信用？

在本文的经典链路模型中，流控计量单位为 64 B 的块。每个数据包按相应包长度（从 LRH 到 VCRC）向上取整成独立的流控块。[8]

因此 P0 需要 ⌈1066 / 64⌉ = 17 块，而 P1、P2、P3 每个也需要 ⌈1050 / 64⌉ = 17 块。

如果只用 1024 / 64 = 16 来计算，就漏掉了报头与校验开销。

四包累计使用 68 块信用（计量上等效 4352 B），但这不等于 4352 B 的链路包长，也不是接收端实际同时需要的存储容量。

### 接收端怎样补充信用？

设中间链路 VL2 的初始授权总量为 34 块。为了观察计数，采用经典累计信用的简化模型，忽略计数回绕及同步报文的细节。

发送端维护 FCTBS（Flow Control Total Blocks Sent，累计已发送的流控块数），及最近收到的 FCCL（Flow Control Credit Limit，累计信用上限）。

剩余可发送信用 = FCCL − FCTBS

接收端维护 ABR（Adjusted Blocks Received，调整后的累计接收块数），根据当前可用的接收容量计算并通告累计信用上限。在本例无丢失且不回绕的简化条件下：

新 FCCL = ABR + 可用接收块数

实际协议还包含计数同步、反馈丢失处理和模运算；这里仅跟踪正常推进过程中的累计状态。[8]

| 事件（发送端观察） | FCTBS | 最近收到的 FCCL | 剩余信用 |
| --- | ---: | ---: | ---: |
| 初始 | 0 | 34 | 34 |
| 发出 P0 | 17 | 34 | 17 |
| 发出 P1 | 34 | 34 | 0 |
| S2 释放 P0，但新反馈尚未到达 | 34 | 34 | 0 |
| 收到新 FCCL | 34 | 51 | 17 |
| 发出 P2 | 51 | 51 | 0 |
| 收到下游释放 P1 后的 FCCL | 51 | 68 | 17 |
| 发出 P3 | 68 | 68 | 0 |

在 P0 和 P1 都被 S2 接纳之后，接收端的 ABR 为 34，初始 34 块容量已用完，所以其信用上限仍然是 34。

当 S2 能够把 P0 继续推进，并实际释放对应的 17 块接收资源时，ABR 不会倒退。新的上限为 34 + 17 = 51。S1 必须等到该更新到达，才可以据此发出 P2。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![中间链路 VL2 的初始累计信用上限为 34；P0、P1 各使用 17 块后信用耗尽；S2 释放 P0、P1 并反馈新的累计上限后，P2、P3 才获得发送许可。](assets/m03-vl-credit.svg)](assets/m03-vl-credit.svg)

<figcaption>表格与图跟踪累计授权及发送端可见的信用，不表示固定周期。释放资源与发送方收到更新之间可以有延迟。34 块是教学容量，并非规范要求的实际设备配置。</figcaption>

</figure>

因此，S1 的物理链路可能暂时空闲，P2 也已经等待在发送路径上，但 VL2 没有剩余信用，它就不能直接发出 P2。

此时，如果来自 C 的包在 VL3 中等待，VL3 有独立的可用信用且能够获得仲裁，它就可能先利用这条链路。

不同 VL 分离了一部分等待关系，但多个流仍然竞争物理链路及实现中的共享缓存和调度资源。不能据此断言一个 VL 完全不会影响其他 VL。

经典数据 VL 的信用控制也不是 VL15 的通用规则。管理 VL15 具有特殊机制，不采用同样的普通数据 VL 信用约束，管理端点或缓冲也可能遇到资源压力。[3][8]

## 每一跳都有信用，为什么还需要可靠传输？

链路信用能够约束发送量，减少在符合流控约定时由下游缓冲不足造成的溢出。但它不会证明包没有传输错误，更不会证明数据已经到达 B 的内存。

首先，包在经过链路时可能因物理传输错误或其他异常而无效。经典 IB 使用适用的 CRC 检查来检测错误。交换机可采用不同的转发实现，检错并不要求所有设备都等待完整包后才开始内部推进。

其次，链路流控信息本身可能丢失。经典信用机制使用累计计数及适用的同步机制来恢复流控账本，而不是把每次释放表示为一个必须可靠传递的单独增量。[8]

账本重新同步，也不等于原本缺失的数据包已经重新交付给其目标 QP。

### B 的 HCA 怎样知道这笔 Write 还缺一个包？

回到 W0 的四个 RC 数据包。假设在一种独立的故障场景中，P0 正常到达 B，P1 因传输错误没有被 B 的传输层接纳，而 P2 到达。

在传统的有序 RC 模型中，B 的 QP 维护期望的 PSN。接纳 P0 后，期待的下一包是 0x000101。

当 B 收到 PSN 为 0x000102 的 P2 时，不能把它当成期望的下一个包直接推进原操作。接收端根据适用的序号检查及重试规则处理缺失；本例显示序号异常触发 NAK（Negative Acknowledgement，否定确认）的情况。

假设 A 已经发出 P0、P1、P2，但 P3 尚未发出。A 根据相应的序号反馈重试缺失位置及所需的在途数据。例如重新发送 P1 和 P2，再首次发送 P3。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![独立的传统 RC 故障算例：P0 被接纳，P1 未被接纳，P2 的序号超出期待位置；B 报告期待 PSN 0x000101，A 重试 P1 和 P2 后首次发送 P3，B 确认相应传输进度。](assets/m03-rc-recovery.svg)](assets/m03-rc-recovery.svg)

<figcaption>这个示例只说明传统 RC 序号与重试的基本逻辑。ACK 可以覆盖多个包，不要求每包单独确认；实际恢复还取决于错误类型、在途状态、超时、重试配置及支持的传输特性。</figcaption>

</figure>

这里的 PSN 是包序号，而不是 TCP 的字节序号；QP 建立和传输状态定义了序号的进展以及重复包的处理。传统 RC 恢复机制不能直接等同于每条链路的局部重放。[2][4][9]

某些产品还可以包含额外的链路局部恢复，例如 NVIDIA 产品文档中的 Link Level Retransmission（LLR）功能。必须核查这些能力的适用设备，不应将其当成所有 IB 代际必备的相同协议机制。[10]

如果传输无法恢复、重试耗尽，发起端需要处理错误，而不是无条件得到成功 CQE。即使重试成功，B 的普通 Write 也没有自动生成接收 CQE。

### 三条链路信用与一条 RC 连接有什么关系？

这一笔操作经过三个物理链路，每个方向和相应 VL 都有自己的流控状态。B 的 HCA 则和 A 的 HCA 维护端到端传输进度。

例如 S2 把 P0 送向 B 后释放自己的接收资源，使 S1 恢复信用，并不要求 B 的应用已经可以消费 P0 对应的数据。S2 归还的是 S1→S2 的 VL 容量，而不是整个 RDMA 操作的完成。

传统 RC 中与 Receive 工作供给相关的端到端流控信息（在适用的接收机制下）又是另一个层次，不能与此处每跳的 VL 信用合并成一个计数器。

| 资源或反馈 | 观察范围 | 不能直接据此断言 |
| --- | --- | --- |
| VL 信用 | 当前定向链路及对应接收资源 | 目标端点已经完成操作 |
| RC ACK/NAK 与 PSN | 两个传输端点之间的进度与可靠性 | 远端 CPU 已消费数据 |
| Receive 工作 | 适用操作的端点接收资源 | 交换网络肯定有空闲缓冲 |
| CQE | 特定工作及传输服务的完成状态 | 其他消费者已经结束 |
| 应用级 slot 许可 | 目的缓冲的使用权 | 任意路径和队列都已退役 |

前一篇已说明，传统 RC Write 的成功完成必要条件不等于 B 的 CPU 已经能安全读取整个 4 KiB。网络机制并未改变这一点。

## 信用流控能够消除网络拥塞吗？

如果 A 与 C 以接近两条输入链路容量的速度持续注入数据，而 S1→S2 只能提供一条链路的容量，它们的总需求仍然可以超过这个共享出口。

队列产生积压、信用耗尽并将等待传回上游。提高缓冲容量只能吸收一定数量的暂态积压，不能增加这个出口的长期服务能力。

这与[共享网络中的拥塞](../03-routing-and-flow-control/c06-congestion-and-qos.md)相同：逐跳流控解决局部接纳问题，端到端拥塞管理还需要影响源端注入及业务服务。

路由、虚拟通道映射、资源容量与仲裁也必须满足实际拓扑的前进条件。信用能够防止一部分溢出，却不能单独保证没有循环等待、饥饿或永久阻塞。[5]

例如 OpenSM 的多种路由策略对拓扑、路由方向和 VL 使用有不同要求。这些设计需要与配置相匹配；不能任意修改 SL→VL 映射后仍假定原有前进性证明成立。

在真实设备中，端口的 XmitWait 等计数能够辅助观察端口为何没有发出数据。但它的增长可以与缺乏信用或未获得仲裁有关，不能单凭这一指标推断 B 的内存设备出现性能瓶颈。[11]

网络还可以采用其支持的拥塞管理与路径机制。这些是协议版本、硬件及部署配置相关的能力，而不是仅凭存在 Credit 就自动具有的保证。

## 回到最初的问题

InfiniBand 并不是把 RDMA 操作直接送进一条无限容量的管道。

- **管理面**建立端口、地址、路径及相关资源策略。
- **交换网络**根据包头找到下一跳，将流量映射到相应 VL，再依据下游信用及仲裁推进数据。
- **端点传输逻辑**利用 QP、PSN 和反馈维持适用传输服务的状态，继续完成相应内存访问。

同一笔 4 KiB Write 可以在网络的多个阶段等待，也可以由不同资源推进。分析性能或正确性问题时，需要分别判断阻塞发生在路径、链路、交换资源、端点还是消费者。

如果不使用专门的 InfiniBand 交换网络，而是希望复用 Ethernet 设施，RDMA 操作的共同语义可以保留，但网络的承载、流控及拥塞反馈方式需要相应改变。

## 参考资料

1. [IBTA: InfiniBand Architecture Specification](https://infinibandta.org/ibta-specification/)、[What’s New in Vol. 1 and 2 Release 2.1, 2026-07-31](https://infinibandta.org/wp-content/uploads/2026/08/Whats-New-in-Vol.-1-and-2-Release-2.1-2026-07-31.pdf)（现行版本、公开更新与完整规范入口）。
2. [IETF RFC 4392: IP over InfiniBand Architecture, 2006](https://www.rfc-editor.org/rfc/rfc4392.html)（经典 IB 的端口、寻址、子网管理、分区及传输服务；本文不是 IPoIB 实现教程）。
3. [NVIDIA InfiniBand Security Overview and Guidelines, May 2025](https://docs.nvidia.com/networking/display/nvidia-infiniband-security-overview-and-guidelines.pdf)（SM 与分区管理、管理资源及适用访问边界）。
4. [Mellanox: Introduction to InfiniBand, Rev 1.80](https://network.nvidia.com/sites/default/files/related-docs/whitepapers/IB_Intro_WP_180.pdf)（IB 1.0 语境的经典路由头、传输头、ICRC/VCRC、设备及交换网络）。
5. [NVIDIA MLNX_OFED: InfiniBand Network](https://docs.nvidia.com/networking/display/mlnxofedv23102131201lts/infiniband-network.pdf)、[OpenSM: Routing Algorithms](https://github.com/linux-rdma/opensm/blob/master/doc/current-routing.txt)（MinHop、LFT、路由约束及实际管理实现）。
6. [Linux kernel: InfiniBand packet header definitions](https://github.com/torvalds/linux/blob/master/include/rdma/ib_hdrs.h)、[RXE transport opcode definitions](https://github.com/torvalds/linux/blob/master/drivers/infiniband/sw/rxe/rxe_opcode.c)（公开实现的经典头部及共享传输操作字段交叉核查；RXE 是软件 RoCE，并非 IB 链路实现）。
7. [NVIDIA DOCA: InfiniBand QoS](https://docs.nvidia.com/doca/archive/3-1-0-core-update/InfiniBand-QoS/index.html)（SL2VL、VL 仲裁和服务策略）。
8. [Mellanox: InfiniBand Credit-Based Link-Layer Flow-Control, IEEE 802 Plenary, March 2014](https://grouper.ieee.org/groups/802/1/files/public/docs2014/new-dcb-crupnicoff-ibcreditstutorial-0314.pdf)（第 3–7 页，经典逐 VL 流控、64 B 块、ABR/FCTBS/FCCL 累计计数及同步；不是现行所有可选格式的完整规范）。
9. [rdma-core: ibv_modify_qp(3)](https://man7.org/linux/man-pages/man3/ibv_modify_qp.3.html)（QP 状态、初始包序号、Path MTU、ACK 超时和重试配置）。
10. [NVIDIA: Unbreakable Link – Adapter and Switch Technology](https://networking-docs.nvidia.com/mlnxosum/3112006/unbreakable-link-adapter-and-switch-technology)（特定产品的链路恢复能力）。
11. [NVIDIA Base Command Manager: Metrics, Health Checks and Actions](https://docs.nvidia.com/base-command-manager/product-manuals/admin/metricshealthchecksactions)（实际端口等待及丢弃计数）。

上一篇：[一次 RDMA 读、写或消息发送什么时候真正完成？](m02-rdma-operations-completion.md)

下一篇：[RDMA 怎样运行在以太网上，遇到拥塞怎么办？](m04-roce-congestion.md)

返回 [RDMA 与高性能网络传输](README.md)。
