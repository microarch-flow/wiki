# RDMA 怎样运行在以太网上，遇到拥塞怎么办？

在[InfiniBand 专用 Fabric](m03-infiniband-fabric.md)中，A 的 HCA 将 4 KiB RDMA Write 拆成四个包，经 S1 和 S2 两台交换机送到 B。

如果数据中心已经部署了大量 Ethernet 交换机，能否仍然使用 RNIC 直接搬运应用内存，而不再使用 InfiniBand 的子网地址、交换机及逐 VL 信用机制？

RoCE（RDMA over Converged Ethernet）把 RDMA 传输放在以太网上。端点仍执行相应的 RDMA 操作，网络路径却变成 Ethernet 或基于 Ethernet 的 IP 网络。

本文先跟踪同一笔写入的封装与转发，再观察两个发送者竞争一个出口时，网卡和交换机如何共同处理接收空间与拥塞。

## 同一笔 RDMA 操作怎样换一种网络承载？

仍使用前面的三段链路：A 连接 S1.p1，C 连接 S1.p2，S1.p3 连接 S2.p1，S2.p2 连接 B。将这些端口替换为支持相应协议的 Ethernet 设备。

A 的 src 起始地址仍为 `0x1000_0000`，B.slot 从 `0x2000_0800` 开始，数据为 4 KiB。采用支持普通 RC Write 的 QP，仍假设每个数据包携带 1024 B 载荷。

在[端点资源](m01-rdma-resources.md)中建立的注册、授权、工作记录和完成队列机制并没有因为更换网络而消失。A 的 RNIC 仍根据 WQE 生成传输包，B 的 RNIC 仍负责接收并按权限处理目标内存。

真正需要改变的是这些传输包如何进入网络、如何被交换机识别、以及每条链路如何提供传输资源。

### RoCEv1：直接利用 Ethernet 的转发能力

IBTA 在 2010 年发布初始 RoCE 规范，2014 年发布增加三层路由能力的 RoCEv2。[1]

在 RoCEv1 中，RDMA 传输头由 Ethernet 封装。Ethernet 使用专用的 EtherType 0x8915 表明后续是该协议负载。

与经典 Native IB 的 LRH 不同，这种包利用 Ethernet MAC 地址通过二层交换网络。它还携带 GRH（Global Route Header），用于端到端相关的寻址信息。

虽然 GRH 的格式具有与 IPv6 类似的结构，但 RoCEv1 帧本身不是由普通 IP 路由器依据 IP 目的地址转发的 IP 包。因此，经典 RoCEv1 通信限定在适用的 Ethernet 二层域内。[2]

### RoCEv2：增加可以经过 IP 路由器的承载

如果 A 与 B 已经处于不同的二层网络，只有 MAC 地址转发就不够了。RoCEv2 用 IP 头及 UDP 头替代 RoCEv1 的 GRH 承载部分。

IP 提供网络源地址和目的地址，普通 IP 网络能够根据目的地址选择下一跳。UDP 提供一种可以被现有网络设备识别的封装，目的端口使用 4791。[2][3]

但 UDP 没有提供 RC 的可靠交付保证。RDMA 传输仍由 RNIC 中的相应传输服务实现；支持 RC 的 RoCEv2 端点仍需管理 QP 状态、PSN、确认及重试。

UDP 目的端口也不是应用自己为每个 QP 分配的普通 Socket 端口。B 的 RNIC 需要继续通过 RDMA 传输头中的目的 QPN 等信息区分端点资源。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![经典 Native IB 与 RoCEv1、RoCEv2 IPv4 的普通 RDMA Write 首包格式对照。RoCEv1 用 Ethernet 与 GRH，RoCEv2 IPv4 用 Ethernet、IPv4 和 UDP；三者保留 BTH、首包 RETH 和 1024 B 数据载荷。](assets/m04-roce-encapsulation.svg)](assets/m04-roce-encapsulation.svg)

<figcaption>采用无 VLAN、无 IP 选项、无立即数的教学包格式，不按字节比例画图。不计前导码、帧间隔和物理层编码等开销。</figcaption>

</figure>

RoCE 保留适用的 RDMA BTH（Base Transport Header）及操作扩展头，例如普通 Write 首包的 RETH（RDMA Extended Transport Header）。

Native IB 的 LRH、VCRC 和逐 VL 信用机制并不会随这些传输字段一起移植到 Ethernet。

Ethernet FCS 负责当前链路的帧检错，RDMA ICRC 则按协议处理适用的端到端不变信息。IP 路由、ECN 等允许变化的字段需要按照相应规则处理校验，不能把整个外层 IP 头当成网络中不得修改的内容。[2][4]

### 同样的 4 KiB，换了封装以后需要多少传输量？

继续使用四个数据包 P0–P3，普通 Write 的首包携带 16 B RETH，后三包不重复携带这个扩展头。

采用经典 Native IB 及两种常见 RoCE 格式，分别按照以下字节口径计算。RoCEv2 IPv4 不使用 IP 选项，IPv6 不使用扩展头；Ethernet 不带 VLAN 标签。

| 包含的字段 | Native IB（本例） | RoCEv1 | RoCEv2 IPv4 | RoCEv2 IPv6 |
| --- | ---: | ---: | ---: | ---: |
| Ethernet 首部 | — | 14 B | 14 B | 14 B |
| LRH | 8 B | — | — | — |
| GRH | — | 40 B | — | — |
| IP 首部 | — | — | 20 B | 40 B |
| UDP 首部 | — | — | 8 B | 8 B |
| BTH | 12 B | 12 B | 12 B | 12 B |
| RETH（仅 P0） | 16 B | 16 B | 16 B | 16 B |
| 数据 | 1024 B | 1024 B | 1024 B | 1024 B |
| ICRC | 4 B | 4 B | 4 B | 4 B |
| VCRC | 2 B | — | — | — |
| Ethernet FCS | — | 4 B | 4 B | 4 B |

例如，RoCEv2 IPv4 的首帧长度为 14 + 20 + 8 + 12 + 16 + 1024 + 4 + 4 = 1102 B。

| 传输格式 | P0 | P1–P3（每包） | 四包合计 | 三链路工作量 |
| --- | ---: | ---: | ---: | ---: |
| Native IB | 1066 B | 1050 B | 4216 B | 12648 B·hop |
| RoCEv1 | 1114 B | 1098 B | 4408 B | 13224 B·hop |
| RoCEv2 IPv4 | 1102 B | 1086 B | 4360 B | 13080 B·hop |
| RoCEv2 IPv6 | 1122 B | 1106 B | 4440 B | 13320 B·hop |

这里只计算 A→B 数据方向的四包，不计 ACK、CNP、PFC、重传及物理层开销。其他操作码、可选字段或 VLAN 标签需要重新计算。

为什么前一篇中的 RDMA Path MTU 为 1024 B，却能传送超过 1024 B 的 Ethernet 帧？

本例的 RDMA Path MTU 限定每个数据包能够承载的 RDMA 数据载荷大小，而 Ethernet MTU 和 IP MTU 约束的是不同层的对象。不能直接用 1024 B 判断整个帧的长度。

本例 RoCEv2 IPv4 首包的 IP 数据报长度为 1084 B；RoCEv1 首帧的 Ethernet 载荷长度为 1096 B。二者在相应承载上均可容纳于 1500 B 的假设 MTU。

## 交换机怎样找到 B 的 RNIC？

### 情况一：A 和 B 位于同一个二层域

在 Native IB 中，SM 为交换机建立 DLID 到出口的对应关系。换成 Ethernet 时，可以利用[以太网帧的二层转发](../12-system-networking/l02-ethernet-switching.md)中讨论的 FDB（Forwarding Database，转发数据库）。

假设 A、B、C 的 MAC 与端口对应关系已经建立。A 发给 B 的 RoCEv1 帧的目的 MAC 是 B 的接口 MAC。S1 查表从 p3 转发，S2 查表从 p2 转发。

若 A 使用 RoCEv2，且 B 仍在同一二层域，相应的 IP 数据报也可以由这些二层交换机承载；IP 的存在并不要求每经过一台二层交换机就完成一次三层路由。

### 情况二：B 位于不同的 IP 子网

现在保持设备连接关系不变，将 S2 用作两个 IP 子网之间的三层转发节点。A 与 C 在一个子网，B 在另一个子网。

对 RoCEv2，A 选择路由及下一跳邻接，首先把以太网帧送往 S2 的路由接口。S2 根据 IP 目的地址选择 B 所在的下一跳或直连网络，再重新构造出接口的以太网头。

在本例无 NAT、隧道或分片的条件下，端到端 IP 源地址仍是 A，IP 目的地址仍是 B；在路由边界，下一跳 MAC、IPv4 TTL 及相应校验信息发生适用的变化。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![RoCEv1 在同一 Ethernet 二层域中转发，RoCEv2 可在 S2 的三层路由边界更换下一跳 MAC，同时保持 A 到 B 的端到端 IP 目的地及相应 RDMA 端点。](assets/m04-roce-routing.svg)](assets/m04-roce-routing.svg)

<figcaption>两种网络是独立实验，物理连线相同而逻辑转发配置不同。RoCEv1 不能用普通 IP 路由来跨越这两个二层域。</figcaption>

</figure>

这些路径选择机制与[IP 三层路由](../12-system-networking/l03-ip-routing.md)的共同机制一致。RoCEv2 的 UDP 源端口还可以提供流散列所需的信息，供支持相应策略的 ECMP 选择路径。[2]

通常应区分按流选择路径与任意逐包分散。传统有序 RC 对包序号及交付顺序有要求，随意改变包的路径可能产生乱序和恢复开销；支持多路径或乱序放置的特性需要另行核查。

RoCE 不依赖 Native IB 的 SM 分配 LID 或编程 LFT；它需要适用的 Ethernet/IP 地址、网络路径、端点模式及通信资源。IP 可达不能代替 QP、MR 与权限检查，也不能证明 RDMA 业务路径已经具备所需性能。

## 两股 RDMA 流量遇到同一个出口，为什么会积压？

回到 A、C 同时向 B 搬运的连接。我们只观察 S1.p3→S2 的共享出口，假设两个输入及该输出对应的服务能力都为 100 Gb/s。

这里不再只提交一次短的 4 KiB 操作，而是连续提交许多这样的工作，从而形成持续的流量。每一股输入均以 100 Gb/s 到达 S1，初始队列为空。

为便于手算，下面采用流体队列模型：已计入模型的字节采用相同口径，忽略分帧、线路开销、调度粒度及其他业务。共享出口有积压时平均每股流服务 50 Gb/s。

从出口看，净积压速率为：

**(100 + 100 − 100) ÷ 8 = 12.5 GB/s = 12,500 B/μs**

从入口看，假设各个入口优先级组拥有可分别计量的资源。各股流的积压速率为：

**(100 − 50) ÷ 8 = 6.25 GB/s = 6,250 B/μs**

在这个模型中，出口 Q 的总积压等于两个入口归属的 q₁、q₂ 之和。这是对同一组等待的数据采用两个统计视角；不是三份独立的物理数据副本。

真实交换机可能采用共享池、入口优先级组、出口队列及内部单元等不同组织。理解实际阈值之前，需要先核对计量口径，不能把所有计数器直接相加。

如果短时间内无法将有效发送需求降到共享出口能提供的容量，就要同时考虑两个问题：下一个包有没有接收空间，以及怎样让持续到达的流量减少。

## PFC：怎样要求相邻的设备先暂停？

在 Native IB 的数据 VL 中，下游通过累计信用授权上游发送多少数据。Ethernet 的 PFC（Priority-based Flow Control，基于优先级的流控）采用另一种思路。

当接收端的某类受控资源接近其暂停条件时，它向直接相连的上游端口发送暂停控制帧，要求对方暂时停止发送相应优先级的数据。

PFC 由 IEEE 802.1Qbb 定义，作用于全双工 Ethernet 的逐优先级流控，并非某条 RDMA QP 的专用协议。[5]

### 为什么需要优先级而不是停止整个链路？

普通 Ethernet PAUSE 可以停止该链路方向的普通数据发送，而 PFC 使用对应优先级的暂停信息，使其他未被暂停且具备资源的类别仍可能获得发送服务。

如果来自 A 的多个 QP 被映射到同一个受暂停优先级，A 的网卡不能仅根据其中一个 QP 的目标是否拥塞决定继续发送该优先级的其他流。

因此 PFC 可以隔离某些业务类别，却不能保证同一类别的不同流之间互不影响。

实际设备通过适用策略将 Ethernet VLAN PCP、IP DSCP 或其他分类结果映射到内部优先级与流量类。数据帧可以没有 VLAN 标签；DSCP 本身也不是 PFC 暂停编号。映射取决于路径的具体配置。

### PFC 帧里表达的是时间，不是可用字节数

经典 PFC 控制帧有针对多个优先级的使能信息以及各自的 16 bit 暂停时间值。被选中的优先级根据该时间更新暂停状态，时间单位为 512 bit times。[5][6]

例如在 100 Gb/s 的链路上，一个暂停时间单位为 512 ÷ 100 Gb/s = 5.12 ns。若教学值为 1000，则对应 5.12 μs 的计时长度。

这不是下游授予 1000 个缓冲槽，也不是确认之前发送的某一包。暂停时间到期后可以恢复相应发送；适用的新的暂停更新可以刷新计时，值为零可用于解除相应暂停。

### 接收缓冲已经快满了，为什么还需要剩余空间？

沿用先前的两个输入，假设 S1 每个入口受控优先级组的容量为 50,000 B，暂停门槛 XOFF 为 37,500 B，恢复门槛 XON 为 25,000 B。

这些都是独立的教学参数，不是任何一款交换机的实际推荐配置。

若 A 和 C 一直保持原速，每个入口组每微秒增长 6250 B，因此在第 6 μs 达到各自的暂停门槛。

S1 向 A 和 C 的直接相连端口分别发送 PFC 控制帧。但是它们不会在 S1 发出控制帧的瞬间停止。控制帧要经过链路，发送端要处理它，已经发出的数据还需要到达 S1。

假设从达到暂停门槛到最后的旧速输入抵达需要 1 μs，并把门槛检测、传播及停止响应的时间纳入这段教学延迟。

如果这段时间下游完全不能排空，一条 100 Gb/s 输入最多仍可到达：

100 Gb/s × 1 μs ÷ 8 = 12,500 B

在本例的保守模型中，每个入口应有至少 12,500 B 的剩余容量来吸收这些已经在途或响应期间产生的数据。这个预留空间称为 Headroom。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![S1 两个 100 Gb/s 入口竞争 100 Gb/s 出口。每个入口组在 6 μs 达到 37500 B 的 XOFF；暂停生效前 1 μs 的保守附加输入为 12500 B，Headroom 为 12500 B。](assets/m04-pfc-headroom.svg)](assets/m04-pfc-headroom.svg)

<figcaption>教学容量与延迟假设用于解释暂停期间的在途数据，不是设备配置值。每个入口组独立承担其相邻发送者的在途流量。</figcaption>

</figure>

若原模型中的出口仍然平均每股流服务 50 Gb/s，第 6–7 μs 每个入口实际继续增长 6250 B。因此，到第 7 μs 时，每项积压为 43,750 B，而不是保守上界 50,000 B。

假设后续这两个优先级都停止输入，并且积压仍以每股 6250 B/μs 的速度排空，那么再过 3 μs，每个入口积压降至 XON=25,000 B。

S1 可以按照适用的恢复机制解除暂停。发送者再次发出的数据到达 S1 仍有延迟，因此这里的数值演进只算到第 10 μs 的恢复门槛，不假定之后的队列状态。

实际 Headroom 需要覆盖相应链路速度、距离、设备响应、正在传输的帧、阈值及缓存分配粒度，并考虑多端口是否共享资源。[5][7] 本例未为这些额外不确定量另行留出余量。

### 暂停为什么可能向上游传播？

PFC 帧只作用于当前相邻链路，不会像 RDMA 数据帧一样被交换机逐跳转发。

如果另一种情形下 S2 无法及时向 B 发送数据，它可能先向 S1 发 PFC，使 S1.p3 对应的优先级无法继续排空。

S1 的相应积压又可能继续增大，随后 S1 独立产生新的 PFC 帧发给 A、C。这就是暂停传播，并非 S2 发出的同一帧一路传回源端。

停顿可能使共享队列中的其他流发生队头阻塞。若等待关系形成循环且没有恢复条件，还可能导致持续不前进。

因此，PFC 保护的是局部缓冲接纳条件。它不会增加共享出口容量，也不能单独保证网络全局无拥塞、无死锁或无丢包。

## ECN：能不能在缓冲快满之前，让源端减速？

如果只依赖 PFC，上游不断经历发送、暂停和恢复，而两股流最初的长期需求仍然可能超过共享出口。

需要让源端知道网络中出现拥塞，并适时降低其后续注入速率。RoCEv2 可以利用 IP 头中的 ECN（Explicit Congestion Notification，显式拥塞通知）传递信号。

### 拥塞发生在 S1，A 怎样知道？

ECN 在 IP 头中使用两个比特表达适用的拥塞状态。[8]

| 两比特值 | 基本含义 |
| --- | --- |
| 00（Not-ECT） | 该包不采用此 ECN 能力 |
| 10（ECT(0)） | 端点采用对应 ECN 能力 |
| 01（ECT(1)） | 端点采用另一 ECN codepoint |
| 11（CE） | 网络报告经历拥塞 |

在本文的传统 RoCEv2 教学场景中，采用支持 ECN 的普通 ECT 数据包。交换机可以在适用的拥塞条件下将可标记的包设置为 CE，再继续转发。

标记不等于包被服务完成，也不保证一定存在空间供它进入网络：如果队列已满且无法接收，仍可能丢弃包。这里解释的是 RoCEv2 的 IP ECN，不能将相同 IP 头字段用于 RoCEv1 的普通 Ethernet 帧。

将 S1 出口的教学 ECN 标记门槛设为总积压 Q = 25,000 B。在前面的持续输入模型中，第 2 μs 达到这个条件。

A 的 RNIC 此时还没有直接看到 S1 的队列状态。标记位在一个发往 B 的包上，它需要跟随数据通过后续路径。

### CNP：把 B 观察到的拥塞报告给发送端

当这个被标记的包到达 B 时，B 的 RNIC 可以依据适用的 RoCEv2 拥塞反馈规则产生 CNP（Congestion Notification Packet，拥塞通知包），发向该流的源端。

CNP 从 B 经 S2、S1 回到 A，A 的 RNIC 根据反馈调节该流发送速率。C 也有属于自身通信流的反馈过程。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![S1 的共享出口出现积压，对支持 ECN 的包设置 CE；B 的 RNIC 收到后依据反馈规则向 A 或 C 发送 CNP，源 RNIC 调节对应流的注入速率，后续数据到达 S1 后才改变积压。](assets/m04-ecn-cnp-loop.svg)](assets/m04-ecn-cnp-loop.svg)

<figcaption>以传统 RoCEv2 的反馈链为例：CP 表示产生拥塞标记的位置，NP 表示根据标记反馈的接收端，RP 表示调整发送速率的源端。反馈不是 RC ACK。</figcaption>

</figure>

传统的 DCQCN 方案还限制同一流的 CNP 产生频率。例如多个被标记包到达 B，不必对应相同数量的 CNP；也不能把收到的 CNP 数当成精确的已标记包数。[9]

这次反馈本身还可能竞争网络资源。拥塞标记、被标记包的服务与到达、CNP 返回、RNIC 作出速率调整以及新速率下的数据到达 S1，都需要时间。

因此，ECN 并不像本地暂停控制一样直接作用于相邻发送端，也不会立即给 S1 释放缓冲空间。

### DCQCN 怎样根据 CNP 改变发送速率？

ECN 提供拥塞标记，CNP 提供反馈消息。DCQCN（Data Center Quantized Congestion Notification）是一种利用这条反馈链调整源端速率的算法。

2015 年发表的 DCQCN 原论文以 RoCEv2 为背景，讨论交换机标记、接收端反馈和源端速率控制。它既利用拥塞反馈避免长时间依赖 PFC，也考虑反馈存在延迟。[9]

以原论文的反应点算法为例，发送端每个受控流保存当前速率 R_C、恢复目标速率 R_T 和拥塞减速因子 α。

当收到一次适用反馈时，原论文的减速关系为：

**R<sub>T</sub> ← R<sub>C</sub>；R<sub>C</sub> ← R<sub>C</sub> × (1 − α/2)**

并按增益 g 更新拥塞减速因子：

**α ← (1 − g) × α + g**

如果当前 R_C 为 100 Gb/s、α 为 1，则一次减速后 R_C 为 50 Gb/s，目标 R_T 保存减速前的 100 Gb/s。若 α 为 0.5，当前速率则变为 75 Gb/s。

只有把两股流的有效注入速率之和降到出口容量以下，现有积压才能持续减少。每股流都降到 50 Gb/s 时，总输入正好等于 100 Gb/s，只能停止增长，不能排空原有积压。

若没有新的反馈，原方案周期性减小 α，并通过定时器与字节计数触发速率恢复。快速恢复阶段把当前速率向目标靠近，随后逐步提高目标速率。[9]

例如 R_C=50、R_T=100 Gb/s，快速恢复一步将当前速率更新为 (50+100)/2=75 Gb/s。继续加速是一种容量探索：太慢会使链路利用率降低，太快则可能重新产生拥塞。

原论文的具体反馈间隔、增益、恢复阶段和阈值是特定算法及实验条件。它的标记模型可使用概率变化，不是本文的单一确定门槛。不同 NIC、固件及新算法也可能采用不同的状态与参数。

## PFC 和端到端减速同时存在时，会发生什么？

在相同的两股 100 Gb/s 输入中，分别考虑两个独立的反事实实验。它们不是一次真实 DCQCN 控制环的测量结果。

两个实验都假设 ECN 标记从第 2 μs 开始，入口暂停门槛等参数与前文相同。

### 实验一：减速效果较早到达

假设从第 2 μs 开始标记，到两股流的有效速率变化抵达 S1，共需要 3 μs。该时间包含标记包的排队，后续传输、CNP 返回与速率变化传播。第 5 μs 起，每股流到达 S1 的速率降为 40 Gb/s。

这只是为解释反馈与积压关系选取的速率，不是从 DCQCN 的某次单独 CNP 计算出来的结果。

第 5 μs 时，出口总积压为 62,500 B，各入口对应积压为 31,250 B，尚未达到各自的暂停门槛。

此后总输入为 80 Gb/s，出口以 100 Gb/s 服务已有积压，总队列以 (100−80)/8 = 2.5 GB/s，即 2500 B/μs 减少。

若速率保持不变且无其他业务输入，则还需要 62,500 ÷ 2500 = 25 μs，积压在第 30 μs 排空。这个过程无需触发本例的 PFC 暂停。

### 实验二：减速效果还没有到达

若直到第 6 μs 两股流仍以原速进入 S1，出口积压达到 75,000 B，各入口达到 XOFF=37,500 B。于是本例先触发 PFC。

此时 ECN 可能早已标记了一些包，CNP 也可能正在返回。但这些事件尚未改变实际抵达 S1 的流量，不能据此认为本地接收空间已经有保障。

| 事件 | 较早减速实验 Q | 较晚反馈实验 Q |
| --- | ---: | ---: |
| t = 2 μs：开始标记 | 25,000 B | 25,000 B |
| t = 5 μs | 62,500 B，随后减速 | 62,500 B |
| t = 6 μs | 60,000 B | 75,000 B，触发暂停 |
| t = 7 μs | 57,500 B | 87,500 B，暂停停止输入 |
| t = 10 μs | 50,000 B | 50,000 B，达到恢复门槛 |
| t = 30 μs | 0 B | 不继续推导 |

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![两个独立实验中的出口积压演进：早反馈 t5 降低到达速率并开始排空；晚反馈在 t6 触发入口 PFC，t7 停止输入后逐步减小，至 t10 达到恢复门槛。](assets/m04-congestion-timeline.svg)](assets/m04-congestion-timeline.svg)

<figcaption>图中的 ECN 阈值以出口总字节数表示；XOFF/XON 是两个对称入口组的阈值，在本教学模型中对应总量 75,000/50,000 B。它们不是两份物理缓存的相加，也不是所有硬件上可直接比较的同一计数器。</figcaption>

</figure>

真实的暂停会影响后续数据在上游的积压和服务。如果要继续计算第 10 μs 之后的状态，就必须把上游排队、PFC 恢复传播及源端实际调速状态纳入模型。

这两个实验说明：减速足够早且降幅足够时，可以减少或避免局部暂停；反馈来不及降低实际输入时，接收端仍可能需要先保护自己的缓冲空间。

## 以太网有了 PFC、ECN，是否就等于 InfiniBand？

| 机制 | 观察对象 | 控制或反馈范围 |
| --- | --- | --- |
| InfiniBand 经典数据 VL Credit | 下游已承诺的接收资源 | 相邻链路、对应 VL |
| Ethernet PFC | 受控优先级的接收资源与门槛 | 相邻链路、对应优先级 |
| RoCEv2 ECN/CNP/DCQCN | 路径拥塞信号及源端速率 | 端到端对应流 |
| RDMA RC 确认、重试与 CQE | 传输端点的可靠进展及工作状态 | 适用 QP 与操作 |

InfiniBand 本身也存在版本及设备相关的拥塞管理和路径机制。表格仅对照本文使用的经典 IB 信用与 RoCE 流控/调速路径，不把局部流控当作完整网络的唯一控制机制。

PFC 和 ECN 都不是 RC ACK，也不对应用表示 WQE 结束或内存可以被消费。无论采用哪种网络承载，仍要遵循[RDMA 操作的完成及资源回收条件](m02-rdma-operations-completion.md)。

也不能说所有 RoCE 网络都必然启用 PFC。例如 NVIDIA Onyx 与相关网络软件提供同时支持 PFC 和 ECN 的模式，以及使用 ECN 而不启用 PFC 的 lossy 模式。[10]

是否可以在特定业务中采用无 PFC 路线而仍满足性能和正确性需求，需要检查 RNIC、交换设备、传输恢复及拥塞控制能力。“无损”也只是针对一定条件和丢帧原因的设计目标，不表示任何错误、拥塞或复位下都能可靠完成。

相似的 Verbs 接口也不能让 iWARP、Ultra Ethernet 与 RoCE 在网络中直接互通：iWARP 采用适用的 TCP 等承载及 DDP/RDMAP；Ultra Ethernet 另有自身的传输及路径控制机制。后续再对照它们的可靠性、拥塞和多路径契约。[11]

## 回到最初的问题

RoCE 让 RNIC 保留 RDMA 端点的操作与完成语义，同时利用 Ethernet 或 UDP/IP 进行网络转发。

它需要处理的是共享网络的真实资源限制：

- **封装与转发**让数据包能够到达目标端点。
- **PFC**在适用部署中按相邻链路的优先级控制局部输入，保护缓冲。
- **ECN、CNP 和源端拥塞控制**让发送者观察网络中的拥塞并改变持续的注入需求。

这些机制会影响操作完成所需的时间，却不能代替内存访问授权和消费者同步。接下来将改变目的缓冲区的位置，观察当内存属于 GPU 或其他加速器时，RNIC 的真实数据路径如何改变。

## 参考资料

1. [IBTA: InfiniBand Trade Association Releases Updated Specification for RoCE, 2014](https://infinibandta.org/infiniband-trade-association-releases-updated-specification-for-remote-direct-memory-access-over-converged-ethernet-roce/)（RoCEv2 的历史及三层路由能力）。
2. [NVIDIA DOCA 3.5.0: RDMA over Converged Ethernet](https://networking-docs.nvidia.com/doca/archive/3-5-0/rdma-over-converged-ethernet) 与 [NVIDIA MLNX_OFED: RoCE](https://networking-docs.nvidia.com/mlnxofedswum/562090/rdma-over-converged-ethernet-roce)（v1/v2 封装、地址模式、UDP 及路径）。
3. [IANA: Service Name and Transport Protocol Port Number Registry](https://www.iana.org/assignments/service-names-port-numbers?search=4791)（RoCEv2 UDP 目的端口登记）。
4. [Cisco Live BRKDCN-2945: Best Practice and Design — IP Fabric for Storage Networks, 2023](https://www.ciscolive.com/c/dam/r/ciscolive/global-event/docs/2023/pdf/BRKDCN-2945.pdf#page=14)（第 14 页，RoCEv1/v2 封装、ICRC 与 Ethernet FCS 对照）。
5. [IEEE 802.1Qbb: Priority-based Flow Control](https://1.ieee802.org/dcb/802-1qbb/)（逐优先级链路流控的规范范围）。
6. [Cisco IOS XR: Priority Flow Control](https://www.cisco.com/c/en/us/td/docs/iosxr/cisco8000/modular_qos/modular-qos-config-cisco8000/wrapper-qos-pfc/priority-flow-control.html)（逐优先级 Pause timer、512 bit time 与逐跳作用范围）。
7. [NVIDIA Cumulus Linux: Buffer and Queue Management](https://docs.nvidia.com/networking-ethernet-software/cumulus-linux-43/Layer-1-and-Switch-Ports/Buffer-and-Queue-Management/)（入口缓冲、Headroom、暂停及恢复的产品实现说明）。
8. [IETF RFC 3168, §5: The Addition of Explicit Congestion Notification (ECN) to IP](https://www.rfc-editor.org/rfc/rfc3168.html#section-5)（IP ECN 各 codepoint 及标记、丢弃边界）。
9. [Zhu et al., Congestion Control for Large-Scale RDMA Deployments, SIGCOMM 2015](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/lossless.pdf)，§3–4（DCQCN 标记、反馈、减速、恢复和进出口资源门槛；实验参数不代表行业统一配置）。
10. [NVIDIA Onyx: RoCE Commands](https://networking-docs.nvidia.com/onyxum/3102002/roce-commands)、[Cumulus Linux 5.15: RDMA over Converged Ethernet](https://docs.nvidia.com/networking-ethernet-software/cumulus-linux-515/Layer-1-and-Switch-Ports/Quality-of-Service/RDMA-over-Converged-Ethernet-RoCE/)（实际产品的有 PFC / 无 PFC 模式，仅作为能力边界参考）。

11. [IETF RFC 5045: Applicability of RDMA Protocols](https://www.rfc-editor.org/rfc/rfc5045.html)、[Ultra Ethernet Consortium: Specification History](https://ultraethernet.org/specification-history/)（不同传输路线的定位，详细版本与能力比较留给后续）。

上一篇：[InfiniBand 怎样通过专用 Fabric 传输 RDMA 操作？](m03-infiniband-fabric.md)

下一篇：[网卡怎样直接访问加速器中的内存？](m05-gpu-direct-rdma.md)

返回 [RDMA 与高性能网络传输](README.md)。
