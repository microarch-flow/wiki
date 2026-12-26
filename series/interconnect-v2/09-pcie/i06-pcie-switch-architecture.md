# PCIe Switch 怎样同时接收和转发多个端口的 TLP？

在此前的双卡系统中，主机向 A 发出一笔 512 B 读取，向 B 发出一笔 4 B 读取。这两笔请求经过同一个 Switch，返回的 Completion 也要经过它。

假设 A 和 B 同时向主机返回数据，而主机又正在向 B 写入一个寄存器。Switch 内部需要同时组织三个方向的传输：A 到主机、B 到主机，以及主机到 B。

这三笔传输是否必须一个接一个完成？如果 A 已经没有空间接收新的读请求，主机发往 B 的读请求是否也必须等待？这两个问题正是设计交换芯片时需要解决的资源竞争问题。

本文沿用已有的 PCIe 4.0 Non-Flit Mode 算例。先认识每个端口必须实现的外部协议行为，再构造一套能够解释并发、等待、缓冲与恢复的内部结构。内部结构是教学模型，不是某一厂商未公开的芯片设计。

## 从一颗透明 Switch 的端口看进去

回顾此前的[拓扑与枚举](i01-pcie-topology-and-enumeration.md)，这颗 Switch 有一个上行端口和两个下行端口。软件看到它们是逻辑上的 PCI-PCI Bridge。

为便于描述芯片内部的流动，接下来分别用 U、A、B 表示 Switch 的三个端口。EP A、EP B 仍指两张加速卡，而不是这两个端口自身。

| Switch 端口 | 对应 Bridge | 外部连接 | 协商宽度 |
| --- | --- | --- | --- |
| U | USP `01:00.0` | RP `00:01.0` | x16 |
| A | DSP A `02:01.0` | EP A `03:00.0` | x8 |
| B | DSP B `02:02.0` | EP B `04:00.0` | x8 |

这三个端口各有独立的接收与发送方向。Bus 02 是 Switch 内部的逻辑总线，不意味着内部必须实现一条所有数据都要占用的共享物理总线。

### 接收端口究竟接收了什么？

假设加速卡 A 正在把 512 B 读取的第一片返回数据 C0 发给 Switch。A 的链路传来的是承载 TLP 的编码数据，以及必要的链路控制信息。

端口 A 的物理层（PHY）首先恢复物理传输。数据链路层（DLL）根据本条链路的序号、LCRC 等状态识别和接纳有效的 TLP。

链路 ACK、NAK 和 UpdateFC 等控制信息（DLLP）由相邻链路两端处理，并不是需要寻址到其他端口的事务。因此，它们不作为普通业务 TLP 在 Fabric 中交换。

端口 A 解出 C0 后，Switch 得到需要向外转发的事务语义。它必须确定 C0 的类型、目标端口、排序关系和资源需求，并把数据交给有能力继续推进的内部路径。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![概念上的 Switch 内部转发路径：入口 PHY 与 DLL 处理本跳保护，事务层解析路由及分类，数据进入缓冲，经仲裁及 Fabric 到出口缓冲和调度，出口 DLL 与 PHY 建立新一跳保护。](assets/pcie-switch-forwarding-pipeline.svg)](assets/pcie-switch-forwarding-pipeline.svg)

<figcaption>一种便于分析资源的逻辑分工。解析、接收存储与查表可以在硬件中重叠；图不规定流水级数、物理存储归属或实际 Fabric 结构。</figcaption>

</figure>

在[通用交换节点](../02-switching-architecture/b02-switch-node.md)中，我们已经知道，确定输出端口、取得内部交换机会、取得下一跳接纳许可，是三个不同的条件。

出口 U 的链路序号、LCRC 与重放记录属于 U–RP 这一跳，而不是 A–EP A 的链路状态。普通透明转发应保留原 TLP 中的可选端到端 ECRC，而不是逐跳重新生成它。

可选的过路 ECRC 检查与本跳 LCRC 检查不同；发现 ECRC 错误时按规范报告，普通转发仍保留 TLP，由最终接收者按适用规则处置，而不是启动链路重放。

PCIe Switch 也需要这些条件。不过它不是简单地将每个 TLP 看成互不相关的数据包。它还需要维持 PCIe 的事务排序、分类流控与错误处理规则。

## Switch 从 TLP 的哪些信息决定出口？

首先解决路由问题。如果 C0 不带有原请求所访问的完整 BAR 地址，Switch 怎样知道它该送向主机？

原因是 PCIe 并不要求所有事务使用同一个路由字段。不同类型的 TLP 需要采用不同的路由方法。

### 按地址路由

假设主机向 A 的 SRAM 字写入 43。Memory Write TLP 的地址是 `0x8000_0120`。它从 U 进入 Switch。

通过此前配置好的两个桥窗口，可以判断这个地址属于 A 下游分支：

| 下游分支 | 桥窗口 | 本次地址是否命中 |
| --- | --- | --- |
| A | `0x8000_0000–0x800F_FFFF` | 是 |
| B | `0x8010_0000–0x801F_FFFF` | 否 |

因此这笔写入应从端口 A 发出。A 卡再根据自己的 BAR 命中及 BAR 内偏移决定片内资源；Switch 不需要知道 SRAM 字位于 EP 内部的哪个物理存储单元。

传统透明桥主要利用已配置的转发窗口建立这类路径。来自下游、需要继续向上转发的 Memory Request 也应按适用的桥、地址和策略规则确定去向。

### 按 ID 路由

C0 的头部包含 Requester ID=`0x0008`、Tag=`0x12` 等信息。Requester 位于 Bus 00，不在两个下行端口的 Bus Number 范围内。

Switch 因此按 Completion 的 Requester ID 把它转发到 U。主机侧最终利用 Requester ID 与 Tag 匹配原先的读取。

这里有一个重要区别：**Tag 是请求匹配标识，不是反向路由标识。**

一颗执行普通透明转发的 Switch 不需要为每笔途经它的读取保存一张“返回时请走原端口”的事务路由表。它在正向请求与返回 Completion 上独立执行各自的路由规则。

配置请求也是 ID 路由的例子。但配置桥会按规则选择转发或本地结束，并在适用边界将 Type 1 配置请求转换为 Type 0；不能理解为所有 TLP 都必须原样搬运头部。

### 按消息规定的路径路由

某些 Message TLP 本身就指定了应当采用的路由方式。例如送往 Root Complex 的错误消息，应继续沿上行路径转发。

这种路由不需要目标 BAR 地址，也不需要利用 Tag 记住请求路径。其他 Message 的规则可以是地址路由、ID 路由、向下广播、局部结束等，要依据其消息类别和路由编码判断。

注意，MSI/MSI-X 虽然名称中有 Message，但正常发出的 MSI/MSI-X 中断事务是 Memory Write，不是上述 Message TLP 类别。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![相同双卡拓扑的三种路由：Memory Write 按地址窗口从 USP 去 DSP A；CplD 按主机 Requester ID 返回 USP；去往 Root Complex 的错误 Message 按隐式路由规则从 DSP A 转向 USP。](assets/pcie-switch-routing-cases.svg)](assets/pcie-switch-routing-cases.svg)

<figcaption>三种路由使用不同的头部字段和已配置状态。实际转发还需满足端口状态及适用的访问控制等条件。</figcaption>

</figure>

例如 EP A 如果向 EP B 的 BAR 发出合法 Memory Request，Switch 可能直接选择端口 B，无需绕到主机再返回。但 ACS（Access Control Services）、平台资源映射及设备能力可能使路径改变或访问不成立。

这里仅说明内部路由能力。实际 P2P 需要满足哪些系统条件，将在设备 DMA 与 P2P 的讨论中详细分析。

## 不同端口什么时候能并行？

现在 Switch 中已经有三个完成解析、符合排序且获得下游接纳许可的 TLP。令 C0 为 EP A 返回的载荷 128 B 的 CplD，CB 为 EP B 返回的载荷 4 B 的 CplD，W 为主机发往 B 的 4 B Memory Write。

| TLP | 输入端口 | 输出端口 | 基本 TLP 字节数 |
| --- | --- | --- | ---: |
| C0 | A | U | 140 B |
| CB | B | U | 16 B |
| W | U | B | 16 B |

这里的长度只包括 3 DW 基本头部与数据，不含链路保护及物理封装开销。我们观察的是一个独立的转发场景，而不是给此前的读取强加新的实际时间线。

如果内部实现了一套能独立连接不同输入和输出的 Crossbar，那么 A 到 U 与 U 到 B 可以同时具有传输通路。

U 同时参与两笔传输，但一笔使用它的接收方向，另一笔使用它的发送方向。PCIe 是全双工链路，两个方向不必在物理链路上轮流发送。

C0 与 CB 则都需要从 U 的发送方向出去。两条内部路径即使可以同时把数据推进到 U 的某个缓冲，也仍要争用同一个外部发送方向。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![教学交换矩阵的两个调度机会：第一轮 A 到 U 的 C0 与 U 到 B 的 W 独立获准，B 到 U 的 CB 等待；第二轮 CB 获得 U 输出。](assets/pcie-switch-parallel-paths.svg)](assets/pcie-switch-parallel-paths.svg)

<figcaption>以“一次选择一个完整 TLP 的通路”为抽象授权单位，并非实际芯片中等长的时钟周期。真实芯片还可采用更细粒度内部传输及不同调度策略。</figcaption>

</figure>

第一轮选择 C0 和 W，是一种合法的交换匹配。在没有其他排序依赖的条件下，也可以先选择 CB 与 W。具体哪一笔先获得机会，需要由仲裁器决定。

这与[多个输入争用同一输出的仲裁](../03-routing-and-flow-control/c02-arbitration.md)相同。区别在于 PCIe 的仲裁器不只是比较来源编号，还需要考虑哪些 TLP 已具备协议上的发送资格。

### 公平是包数公平，还是带宽公平？

假设 A 与 B 都持续产生可发送的 Completion。A 每个 TLP 的有效数据为 128 B，B 每个 TLP 为 4 B。

如果采用每个输入轮流发送一包的简单仲裁，A、B 各获得一次机会，发送的基本 TLP 字节却分别是 140 和 16。

因此按包分配机会并不等于按字节分配带宽。要兑现某种带宽份额，需要把包长、可用信用、资源占用时间及实际服务量纳入设计。

## 为什么只有一笔请求被阻塞，却可能拖住整个输入端口？

在另一轮独立实验中，主机通过 U 连续发出两笔 Memory Read：

| 事务 | 地址 | Tag | 目标 | 读长度 |
| --- | --- | --- | --- | ---: |
| R A | `0x8000_0200` | `0x12` | EP A | 512 B |
| R B | `0x8010_0120` | `0x13` | EP B | 4 B |

两笔都是 3 DW 的无数据 MRd TLP。在 TC0、默认排序属性且两笔读取相互独立的条件下，规范允许后到的 NP 读取越过前一笔被阻塞的 NP。

假设端口 A 已经用完 EP A 给它的 NPH Credit。R A 因而不能发送。而与 EP B 相连的端口 B 仍拥有 NPH Credit。

如果 U 的所有输入数据只按一个不可越过队头的 FIFO 组织，队首是 R A，第二位 R B。此时 R B 虽然可以被 B 接收，也没有机会成为仲裁候选。

这就是[队头阻塞](../02-switching-architecture/b04-switch-buffers.md)在 PCIe Switch 上的具体表现。瓶颈发生在 A，但 B 的链路也被输入队列挡住了。

### 按输出组织逻辑队列

一种改法是将去往不同输出的包分别排队，例如为每个可能出口建立 VOQ（Virtual Output Queue，虚拟输出队列）。

这样 R A 在去往 A 的队列中等待，R B 成为去往 B 的合法候选。只要选择器还检查其他协议依赖，B 就可以独立推进。

但这还不够。假设在 R A 后面又来了一个写 A 的 W A，属于 Posted 类型。EP A 虽然缺少 NPH Credit，却仍有 PH/PD Credit。

按照此前讨论的[PCIe 排序与前进性](i04-pcie-ordering-and-credit.md)，在适用条件下不能让先到、被阻塞的 NP 请求永久挡住后到且符合自身条件的 P 或 Completion。

也就是说，如果 A 对应的 VOQ 里面依然只有一个严格 FIFO，R A 还是可能挡住 W A。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![一个输入队列内 R A 在 NPH 不足时挡住 R B；每个输出分别排队可以让 R B 发往 B；同一个 A 输出中 P/NP/C 仍需按协议区分候选，使合法 W A 可绕过被阻塞的 NP。](assets/pcie-switch-hol-queues.svg)](assets/pcie-switch-hol-queues.svg)

<figcaption>三个队列组织对照。后到包是否能推进还取决于排序关系；例如后到的默认普通 NP 读不能任意越过前序相关 Posted 写。</figcaption>

</figure>

因此，交换机需要同时区分目的出口和协议类别。除了分开的逻辑队列，也可以用共享存储、描述符链表与可选择的队列头实现这种效果。

规范规定的是哪类事务必须能够继续推进、哪类事务不能违规超越，而不是物理上必须为每一个目的端配置三块 SRAM。

### TC、VC 和 P/NP/C 怎样影响内部仲裁？

TC 是 TLP 中的 Traffic Class。VC 是某条链路上的逻辑传输通道；VC0/TC0 是基本支持，其他 VC 取决于产品和配置。

同一条链路两端的 TC→VC 映射需一致；Switch 不同端口可分别配置。排序以适用的同 TC 规则为范围，不同 TC 即使共用 VC 也未因此产生规定的相互排序。

对于每个启用的 VC，传统 PCIe 分别维护 Posted、Non-Posted、Completion 的头部和数据信用。

规范也把出口服务中的竞争区分为两类：同一个出口 VC 上来自不同入口或内部来源的竞争，以及不同 VC 之间对该物理出口服务机会的竞争。

因此可以把出口调度的职责理解为：

1. 识别目标出口及其 VC。
2. 检查相应类型的 Credit、排序约束和本地状态，形成合法候选。
3. 在合法候选中，按满足规范的策略分配出口或内部交换机会。

这些职责不要求硬件严格分成三段流水，也不能将 P/NP/C 简化成固定优先级。若一个后到读不能越过前序 Posted 写，仅仅拥有 NPH 并不会使它具备发送资格。

同样，额外 VC 可以帮助区分逻辑资源及服务，但它不会增加一条物理链路的 Lane 数。不同链路映射及协议依赖的前进性仍需要分析。

## Credit 对应的容量究竟在哪里？

继续回到 EP A 返回 512 B 数据的算例。为了接收 EP A 发来的 CplD，Switch 在 A 端口上为 VC0 通告有限的 Completion Credit。

采用此前的教学额度，假设 Switch 最大支持 MPS 为 128 B：两片、每片 128 B 数据，初始 CplH=2、CplD=16（每个数据信用为 16 B）。本例未启用缩放信用。

EP A 发出 C0、C1 后，Switch 已经承诺的两个返回片容量全部占用。即使 EP A 已收到链路 ACK，也不能直接再发一片 C2。

但 Switch 的内部并不只是入口缓冲。在一种实现中，U 的出口还有独立的存储空间。此时需要明确，数据的所有权以及可以重新分配的容量在哪里。

### 数据放进出口缓冲，什么时候可以归还入口额度？

假设 U 的出口缓冲还有一个独立且能够容纳 C0 的位置。Switch 为这次转移取得出口存储资源，将完整的 C0 从 端口 A 的接收缓冲移入 U 的出口缓冲。

C0 仍然在 Switch 内等待上行传输，却已经不再占有 端口 A 的接收位置。若该位置能够安全复用，Switch 就可以按协议将这一个头信用和八个数据信用重新通告给 EP A。

在累计信用记账中，接收方的对应通告计数可从 (2,16) 增至 (3,24)。EP A 在收到有效的信用更新之后，可以使用新增额度发送 C2。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![在有限 Completion Credit 的独立模型中，C0 和 C1 占满接收缓冲；将 C0 转入预留的独立出口存储释放入口，累计额度增至 (3,24)，EP A 收到更新后可发送 C2。主机 Tag 与出口链路重放各有自己的生命周期。](assets/pcie-switch-buffer-credit-lifecycle.svg)](assets/pcie-switch-buffer-credit-lifecycle.svg)

<figcaption>此处假设入口和出口使用彼此独立、已保证容量的存储。以本地缓冲容量复用为信用归还的条件，不以主机已接收数据为条件。</figcaption>

</figure>

如果内部实际使用共享 Packet RAM，只是把 C0 的描述符从入口队列移到出口队列，而数据仍占用同一个存储块，情况就不同。

此时不能仅依据“队列指针已经移动”就承诺新的接收容量。除非共享池另外有已保证可用的容量，否则重新通告信用可能使总存储被超额承诺。

**Credit 不是队列长度的简单镜像，而是接收组件向相邻发送方作出的容量承诺。** 实现可以不同，但必须保证已通告额度对应的协议接纳能力。

### 三份不同的资源，为什么不能一起释放？

此时 C0 在 U 出口等待。它可能尚未取得调度服务，或在其他流量发送期间等待。即使 RC 在此方向通告无限 Completion Credit，物理发送方向也不是无限容量。

当 C0 经过 U 送往 RP 时，U 的发送数据链路还需保存未确认传输所需的重放信息。它能否复用原出口存储，取决于实现是否还需要这些数据实现重放。

| Switch / 主机资源 | 何时可复用 |
| --- | --- |
| 端口 A 的接收容量 | 数据已安全转交、容量可重新用于接收 |
| U 的内部出口容量 | 数据已安全移交给后续阶段，仍需保证待重放副本 |
| U 的链路发送重放资源 | 对应上行链路确认推进 |
| 主机的读取 Tag `0x12` | 收全四片正确返回数据，或进行规定的错误终止 |

这些条件意味着：EP A 与 Switch 之间的信用，即使已经归还，也不代表 Switch 已经把 C0 交付给 RP。

如果 U 长期无法发送，出口空间逐渐耗尽，端口 A 入口的容量也难以恢复。其他来源可能受到共享资源影响，最终 EP A 看到 Credit 不足而暂停新的 CplD。

这就是[逐跳反压](../03-routing-and-flow-control/c03-credit-backpressure.md)的传播。每个方向和 VC 的信用关系都是局部的；不能把整个 Switch 的空闲字节直接作为每个端口都可以独立使用的额度。

## 怎样组织 Fabric 和缓冲区？

现在我们已经知道一个内部实现至少要处理三个问题：让没有冲突的事务尽可能并行，避免一个阻塞队首挡住可推进的事务，以及使接收信用有真实资源支撑。

不同的存储组织可以用来实现这些目标。

| 缓冲组织 | 主要做法 | 设计取舍 |
| --- | --- | --- |
| 输入排队 | 在入口保存等待数据 | 便于本地 Credit 记账；严格单 FIFO 会发生队头阻塞 |
| 输出排队 | 进入相应出口缓冲后等待发送 | 容易按出口组织服务；多入口同时写入一个出口需要足够的内部写带宽及准入 |
| VOQ | 按目的出口组织输入侧逻辑队列 | 降低不同出口间的队头阻塞；队列状态与匹配仲裁复杂度增加 |
| 共享缓冲 | 多端口共用存储池，并按描述符组织队列 | 可以复用空闲空间；要处理存取带宽、信用预留、资源隔离以及高负载端口占用 |

这些不是互斥的四类产品。一颗 Switch 可以使用共享 Packet RAM，同时为不同入口、出口、协议类别维护逻辑队列，并设置独立的接收资源保证。

共享缓冲尤其要注意 P/NP/C 的相互依赖。若一类 NP 流量可以耗尽其他类别必需的资源，即使仲裁器理论上允许 P 和 C 绕过 NP，实际也可能没有可供它们进入的空间。

设计中可以利用预留、分级独立额度或其他等效隔离手段保证接纳及前进条件。这些是架构选择，不代表对应的 PCIe 规范要求采用固定数量的物理队列。

### 从三端口 Crossbar 到更多端口

在三端口模型中，直接构造 Crossbar 很容易理解。但当几十个端口的宽度和速率不同时，数据宽度、连接数、交叉布线、仲裁以及 SRAM 访问本身都会成为设计成本。

可以按端口分组，采用局部交换加中央交换，也可以采用多级 Fabric、共享内存或混合结构。[多级交换架构](../02-switching-architecture/b05-multistage-fabrics.md)中讨论的路径容量和非阻塞条件同样适用。

内部结构无阻塞只意味着在满足相应条件时，可为某种输入与输出匹配提供可行路径。它并不能让两个入口同时向只有一个有限速率的外部方向无限发送。

### 一定要接收完整 TLP 再开始转发吗？

如果采用 Store-and-forward，Switch 等到完整 TLP 通过相应链路检查后再把它作为正常 TLP 向下一跳发送。其好处是转发前已经得到完整的接收结果。

Cut-through 则允许在适用条件下，解析到足以确定去向和转发资格的信息后就开始下一跳传输，而不必等待整个包到齐。这样可以降低部分转发延迟。

但 TLP 的链路检错信息在包尾。如果已经开始向另一条链路发送，之后才发现本跳的 TLP 损坏，就必须采用规范规定的失效标记机制，使下游不把这份不完整或损坏的传输当成有效事务。

所以直通转发并不是“先向设备执行写入，再发一包消息撤销写入”。接收端和发送端仍须满足各跳的有效传输及错误处置规则。

一般透明转发中的普通业务 TLP 也不是可以任意分段、重新合并的数据流。Switch 的内部可以分块搬运数据，但外部必须维持合法的 TLP 边界与事务语义。

## 一颗 PCIe Switch 可以提供多少带宽？

先把内部交换能力与外部端口容量分开。PCIe 4.0 每条 Lane 的速率为 16 GT/s，Non-Flit 采用 128b/130b 编码。

只扣除编码开销、进一步忽略其他传输开销，每个方向的容量为：

$$
B_{\text{encoded}}=\frac{16\times N}{8}\times\frac{128}{130}\quad\text{GB/s}
$$

对于本例：

| Link | 每个方向的编码后上限 |
| --- | ---: |
| RP–U：Gen4 x16 | 31.508 GB/s |
| A–EP A：Gen4 x8 | 15.754 GB/s |
| B–EP B：Gen4 x8 | 15.754 GB/s |

如果 A、B 的返回仅需汇聚到主机，两个 x8 的编码后容量之和恰好与 x16 上行匹配。这说明在这组理想容量下没有由宽度比例造成的必然超额订阅。

但是，若主机方向的输出因为[链路降宽](i05-pcie-link-lifecycle-and-reliability.md)只剩 Gen4 x8，两条下行接入的总容量就变为上行的两倍。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![三端口 Gen4 Switch 的容量对照：正常 x16 上行 31.508 GB/s，两个 x8 下行各 15.754 GB/s；上行降至 x8 后成为 2:1 汇聚瓶颈，理想均分编码后容量各约 7.877 GB/s。](assets/pcie-switch-capacity-and-bottleneck.svg)](assets/pcie-switch-capacity-and-bottleneck.svg)

<figcaption>单方向、仅扣编码开销的理论容量，未计 TLP、数据链路控制及其他开销。实际服务份额取决于负载和调度，而非由协议保证两卡均分。</figcaption>

</figure>

如果两卡以同等负载持续争用降宽后的上行方向，理想等字节分配也至多得到每卡约 7.877 GB/s 的编码后容量。若持续输入超过实际服务能力，有限缓冲会逐渐用满，最终反压限制注入。

即使仍是 x16 上行，也可能存在其他竞争：从 U 和 B 同时向 A 发送，两笔流量都需要 A 的 x8 出口。此时瓶颈并不是主机上行端口。

### 总交换容量的统计口径

这颗 Switch 的三个端口拥有 32 条 Lane。把所有端口的入口方向相加，编码后容量约为 63.015 GB/s。当流量矩阵可以由各入口与出口容量共同承载时，内部还需支持相应的并行和调度能力，才可能充分利用这些方向。

若把各端口的接收和发送方向都相加，数值约为 126.031 GB/s。一笔正常转发的 TLP 在入口与出口各经过一次，因此后一数字不能直接当成业务穿越一次 Fabric 的吞吐量。

计算 Switch 规模时，应同时注明方向、端口组、内部数据搬运次数和实际流量矩阵。即便端口容量之和很大，某一出口或内部路径也可能成为瓶颈。

不妨把流量换个方向，只让 A 给 B 送数据。若允许本地转发，数据只经过 A 的接收方向和 B 的发送方向。两个端口各统计一次，同一个字节却只交付给 B 一次。将两个计数器求和，读数就会比交付量大一倍。

继续看[同一批 512 B 数据块改走主机中转](i07-pcie-device-dma-and-p2p.md#p2p-bounds)时，哪几个方向开始承担流量，以及主机链路降宽后谁先达到上限。

### 小包为什么可能先达到处理能力上限？

假设只有 128 B CplD，每个基本 TLP 长 140 B。在 Gen4 x8 方向上，可以得到只计基本 TLP 的理想上界：

$$
P=\frac{15.753846\times10^9}{140}\approx112.53\ \text{百万包/秒}
$$

因为每包只有其中 128 B 是有效数据，理想应用数据上界约为 14.40 GB/s。

再用 4 B Memory Write 对照。其基本 TLP 是 16 B，相同方向的理论包数上界约为 984.62 百万包/秒，但有效数据上界只有约 3.94 GB/s。

| 基本 TLP | 每包长度 | Gen4 x8 理想最大包数 | 有效数据上界 |
| --- | ---: | ---: | ---: |
| 128 B CplD | 140 B | 112.53 Mpps | 14.40 GB/s |
| 4 B MWr | 16 B | 984.62 Mpps | 3.94 GB/s |

这些是忽略 LCRC、定界、DLLP、空闲及其他开销的数学上界，不能当作任何芯片的真实包率。实际小包受到额外开销影响尤其明显。

它们说明了为什么仅设计足够宽的 Fabric 并不足够：头部解析、出口选择、队列描述符更新及仲裁也必须有足够的每秒处理能力。

## 链路发生故障时，哪些内部资源需要恢复？

假设 A–EP A 链路上的一个 TLP 损坏，且通过[链路重放](i05-pcie-link-lifecycle-and-reliability.md)恢复。端口 A 应继续维持相应链路的接收序号和重放关系，不能把这笔读取的 Tag 当成新请求。该跳的重放也不要求 U–RP 重新发送已经确认的 TLP。

如果 A–EP A 的物理链路失效，数据链路层进入 DL_Inactive，Switch 就不能继续把此前的信用和可靠传输状态视为有效。

内部需要处置与这一方向相关的排队数据，并避免失效链路继续占住其他端口正常业务所需的资源。接收缓冲、待发队列和重放状态也须依照协议恢复。

例如某笔仍在 Switch 等待发往故障端口的 NP 请求，满足下行链路失效规则的待发 NP 必须由 Switch 生成 UR Completion；已开始处理而无法产生合理 Completion 的请求则由原 Requester 的超时机制终止。

普通 Posted 写没有逐笔事务 Completion。即使 Switch 清理了它的缓冲，不能据此判断设备已经执行写入或任务已成功。

如果端口支持且启用了 DPC，符合触发条件的错误可以隔离 A 下游分支。但其他端口能否完全不受影响还取决于资源组织及系统恢复策略。

上行端口失效、仅下行端口失效和整个芯片复位有不同的影响范围。设计时需要明确不同事件会阻止哪些新流量、怎样清理或隔离待处理状态，以及何时恢复容量承诺。

可见，可靠性不只是 PHY 和 DLL 模块的职责。内部缓冲和调度也必须配合错误边界，避免释放尚不能安全复用的资源，或保留永远无法完成的等待关系。

## 真实 Switch 产品采用了怎样的结构？

上述模型表明，PCIe 规范不会替设计者选择 Crossbar、共享内存、VOQ 或多级 Fabric。但有些产品公开的资料确实披露了部分实现。

| 公开产品 | 可以从官方公开资料确认的设计或规格 |
| --- | --- |
| PLX PEX8533（Gen1） | 32 Lane、6 Port。2008 年 Data Book 介绍了端口分组、内部交换结构、Packet RAM、Crossbar 控制、仲裁及直通转发。 |
| PLX PEX8733（Gen3） | 32 Lane、18 Port。产品简介介绍动态共享缓冲及流控信用池，端口间可配置资源分配。 |
| Broadcom PEX88000 系列（Gen4） | 产品简介声明支持全端口线速，在 x16→x16 条件下的直通包延迟低于 100 ns。该公开简介并未披露足以还原内部队列、存储和 Fabric 的详细结构。 |
| Microchip Switchtec PM40100（Gen4） | 系列规格给出最多 100 Lane、52 Port，并公开列出 AER、DPC 及 Completion Timeout Synthesis 等产品级故障处置能力。 |

其中 PEX8533 是早期 Gen1 的具体产品。它将 32 条 Lane 分为两个各含 16 条 Lane 的端口组（Station），各端口实现 PHY/DLL，组内事务控制汇聚到中央 Fabric 与 Packet RAM。

其 Crossbar 控制负责队列和排序，出口事务控制负责调度至相应端口。这说明分组、中央存储与交换的组合是真实的设计选择，但不能据此确认今天的 Gen4/Gen5 器件沿用同样结构。

PEX8733 的公开资料则说明，流控信用所对应的资源可以来自动态共享池，而不是始终为每个端口固定分配大小相同的存储。

产品上宣称的直通延迟需要符合指定的测试条件和统计口径。它既不是 PCIe 规定的统一延迟，也不等于 CPU 读取设备寄存器的完整往返时间。

系统厂商同样需要进行组织权衡。Dell 的 PowerEdge R7425 资料展示了两个 CPU 分别连接 Switch、每颗 Switch 服务 12 块 NVMe 设备的配置。使用交换方式增加连接数量和保留其他 I/O 槽位，也可能降低某些负载下可分配的总体带宽。

因此在选择芯片及规划服务器拓扑时，不能只比较 Lane 数和最大 Port 数。还需要回答目标工作负载中哪些端口经常互相通信、哪里汇聚、最小包处理率是多少，以及故障和反压会影响哪些业务。

## 将协议约束与微架构选择分开

回到起初的问题：Switch 能同时接收多个方向的 TLP，因为端口分别维护链路状态，并可以由内部交换结构连接多个输入与输出。

一笔 TLP 能否推进，需要相应的路由结果、合法的排序关系、接收及内部容量，以及仲裁提供的交换和发送机会。

PCIe 规定必须实现的外部通信契约；一个芯片采用哪些缓冲、怎样分组和仲裁、是否直通，以及能够提供多少实际容量，则属于架构设计及具体实现。

在设计一颗 Switch 时，可以先建立上述单个 TLP 的状态变化和资源账本，再把它扩展成端口、VC、队列、共享池及链路方向的并发模型。此时性能分析才不会把路由成功误认为已经交付，也不会把端口总带宽当作任意通信路径的实际吞吐量。

下一步，我们将把发起请求的角色从主机换成加速卡，分析[设备怎样使用 PCIe DMA 访问主机内存，以及什么时候能够直接访问另一张卡](i07-pcie-device-dma-and-p2p.md)。

## 相关阅读与参考资料

- [上一篇：PCIe 链路怎样建立，传输出错后又怎样恢复？](i05-pcie-link-lifecycle-and-reliability.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- [互连共同基础](../01-foundations/README.md)、[交换架构与拓扑](../02-switching-architecture/README.md)、[路由、仲裁与流控](../03-routing-and-flow-control/README.md)：通用交换匹配、输入/输出缓冲、VOQ、信用、路由及前进性。
- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)：§1.3.3 Switch；§2.2.4、§2.3.2 路由；§2.4–2.6 排序、VC 与信用；§2.9 错误与链路失效；§3.6 链路可靠传输及直通失效处理；§6.3、§6.12 仲裁及 ACS。本文主要限定 Gen4 Non-Flit Mode，未把具体教学缓冲模型视为规范规定。
- PLX，[PEX 8533-AA Data Book v1.6（2008）](https://docs.broadcom.com/doc/PEX_8533-AA_Data_Book_v1.6_25Jan08.pdf#page=71)，尤其 §4.1、§4.3：特定 Gen1 Switch 的结构与端口内部组织。PLX，[PEX8733 Product Brief（2011）](https://docs.broadcom.com/doc/12351852#page=3)：动态缓冲及信用资源池。
- Broadcom，[PEX88000 Series Product Brief](https://docs.broadcom.com/doc/BC-0484EN#page=2)：Gen4 线速及特定宽度下的直通延迟声明。Microchip，[Switchtec PFX Gen 4 Fanout PCIe Switch Family](https://www.microchip.com/content/dam/mchp/documents/DCS/ProductDocuments/Brochures/00002866D.pdf)：产品规模与错误处置能力。
- Dell，[NVMe and I/O Topologies for Dell EMC PowerEdge Servers v1.4（2020）](https://dl.dell.com/manuals/common/dellemc-nvme-io-topologies-poweredge.pdf#page=26)：PowerEdge R7425 的直连与 Switch 配置。Linux，[PCI Peer-to-Peer DMA Support](https://docs.kernel.org/driver-api/pci/p2pdma.html)：拓扑与 ACS 对 P2P 可达路径的影响。
- 既有 Wiki：[PCIe 拓扑与交换](../../interconnect/PCIE/02-link-transaction-basics/topology-root-complex-switch-endpoint.md)、[带宽与信用](../../interconnect/PCIE/05-performance-debug/bandwidth-latency-credit-mps-mrrs.md)、[P2P 与实际拓扑条件](../../interconnect/PCIE/07-advanced-topics/p2p-switch-topology-constraints.md)。
