# 一致性事务怎样经过真实的片上互连？

在之前的文章中，核心 B 只想读取一个整数。但是如果 A 的 Cache 持有这条行的最新数据，系统就必须找到 A，协调它的权限，再把正确的数据交给 B。

我们用 GetS、GetM、Inv 和 Ack 等教学消息说明了这个过程；[上一篇](g04-coherence-ordering-and-io.md)又区分了缓存一致性、内存顺序和 I/O 的可见性。但真实的互连怎样区分这些消息？如果一笔读请求需要经过多个节点，数据和完成确认又怎样找到各自的事务？

本篇沿用同一条缓存行，将前面的教学模型分别落实到 Arm ACE 和 CHI。ACE 以 [Arm IHI 0022H 的 Part D](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf) 为基线，CHI 以 [Arm IHI 0050E.c（2022 年）](https://documentation-service.arm.com/static/63341ee5da191e7fe057d04b) 为基线，不将不同版本的特性和字段混用。

## AXI 已经可以读写内存，为什么还需要 ACE？ {#ace}

沿用之前的算例：变量 `x` 占 4 B，物理地址为 0x1008，所在缓存行为 0x1000～0x103F。A 已写入 x=1，B 没有有效副本，下层存储 L 中仍为 0。

在[AXI 五通道](../06-soc-interconnect/f02-axi-five-channel-transactions.md)中，发起端可以通过 AR 发出读请求，再通过 R 接收数据。可是这五类通道本身并未定义怎样反向探查另一个发起端的私有 Cache。

如果 B 的请求通过普通 AXI 到达存储控制器，而存储控制器只读取 L，就可能返回旧值。仅凭 AXI 的地址、ID 以及读响应无法解决副本和权限问题。

ACE（AXI Coherency Extensions）在 AXI 风格接口之上定义一致性事务、属性、缓存状态以及探查接口等能力。完整的 ACE 接口允许互连反向向带一致性 Cache 的主设备发起探查。

| 通道或信号 | 方向（相对于带 Cache 的主设备） | 传达什么 |
| --- | --- | --- |
| AR、AW | 主设备 → 互连 | 地址、操作及请求属性，包括一致性操作 |
| R、B | 互连 → 主设备 | 读数据与响应（R 含适用一致性信息）、写响应 |
| W | 主设备 → 互连 | 写数据 |
| AC | 互连 → 主设备 | Snoop 地址及请求类型 |
| CR | 主设备 → 互连 | Snoop 处理结果及状态信息 |
| CD | 主设备 → 互连 | Snoop 所需返回的缓存行数据 |
| RACK、WACK | 主设备 → 互连 | ACE 定义的读写确认信号 |

AC、CR、CD 各自使用 Valid/Ready 握手。CR 的响应会说明有没有数据需要通过 CD 返回、是否保留共享副本、是否移交脏数据责任。

ACE 还在 AR/AW、R 等既有通道中扩展相应字段，例如 ARSNOOP（读请求类型）和 RRESP 中的一致性状态信息。它们的职责不同于 AXI 本身的普通响应状态位。

### 同一个 x，在 ACE 上怎样由 A 提供给 B？

先认识几个真实的状态名称。它们同时表达本地副本是否唯一，以及它是否承担脏数据责任。

| 状态 | 含义（本篇涉及的稳定状态） |
| --- | --- |
| I（Invalid） | 无有效副本 |
| UC（Unique Clean） | 唯一有效副本，干净 |
| UD（Unique Dirty） | 唯一有效副本，承担脏数据责任 |
| SC（Shared Clean） | 共享可读副本，不承担脏数据写回责任 |
| SD（Shared Dirty） | 共享可读副本，承担脏数据写回责任 |

SC 并不保证最终内存一定已经更新。如果另一个共享端点仍处于 SD，最新数据责任可以留在那里。

本例初始 A 为 UD，B 为 I。B 需要读取一条可缓存的共享行，于是通过 AR 发送 ReadShared；互连收到以后通过 AC 探查 A。

<figure class="micro-diagram" style="max-width:900px;margin:1.2rem auto" markdown="1">

[![B 经 AR 发 ReadShared，H 经 AC 探查 A；A 通过 CR 报告保留共享脏副本，通过 CD 交出数据。H 通过 R 向 B 返回新行，B 进入 SC 并发 RACK。](assets/g05-ace-readshared.svg)](assets/g05-ace-readshared.svg)

<figcaption>选择 ACE 允许的一个路径：A 从 UD 降为 SD，继续承担脏数据责任；B 为 SC。CR 和 CD 为独立通道，图示到达顺序不是二者的通用强制顺序。</figcaption>
</figure>

| 事件 | 字段及数据 | 本例中的含义 |
| --- | --- | --- |
| A 接纳探查 | AC：ReadShared | A 处理共享读取 |
| A 返回探查结果 | CRRESP：DataTransfer=1，PassDirty=0，IsShared=1 | 将提供行数据，保留共享副本，不转交脏责任 |
| A 交出数据 | CD：64 B，x=1 | 内容来自 A，不是 L 的旧值 |
| B 接收返回 | R：64 B；RRESP 的 IsShared=1，PassDirty=0 | B 获得共享干净副本 |
| B 发确认 | RACK | 在最后一个 R 数据拍握手结束后，按 ACE 规则确认 |

在这条路径上，A 仍负责未来需要的脏数据写回，所以最后 A 为 SD、B 为 SC，两边都读到 1，而 L 可以保持 0。这与前面介绍的 MOESI 脏共享思路相近，但不能把协议状态直接一一替换。

此例分别展示了数据交付、状态响应和接收确认。RACK 是 ACE 接口上的确认信号，不等同于 CPU 的指令提交，不证明另一地址的软件同步已经建立。

若 B 起初为 I，希望部分写入整条行中的四字节，则可以采用 ReadUnique 来获取数据及唯一权限。若本地仍有有效共享副本，只缺唯一权限，则某些场景可用 CleanUnique；并发探查使原副本失效时，仍须重新满足数据需求。

具体合法状态及访问条件见 IHI 0022H 的 D3、D4、D5、D6。图示不是所有 ReadShared 都必须选择的状态路径。

ACE-Lite 则面向不需要接收私有 Cache 探查的发起端（例如某些 DMA 引擎），可发出对 CPU 缓存一致的访问，但不具有完整 ACE 接口上的 AC、CR、CD 等职责。因此不能根据接口没有可探查的设备 Cache 就认定其 DMA 必然非一致。

## 将协调、请求和供数分别放在不同节点上 {#chi-nodes}

如果芯片里有很多处理器簇、多个内存控制器以及 I/O 设备，不只需要定义一对接口的交互，还需要描述多节点系统怎样传达一致性语义。

AMBA CHI（Coherent Hub Interface）定义用于分组化一致性互连的协议。它将不同功能分为请求节点、归属节点、从属节点，并定义节点间消息及接口。它不是规定必须使用某种 Mesh 或环形交换结构的拓扑规范。

我们继续用 A、B、H 和 L，但把真实节点职责显式画出来。

<figure class="micro-diagram" style="max-width:900px;margin:1.2rem auto" markdown="1">

[![A、B 通过 RN-F 接入一致性网络，I/O 设备 D 经 RN-I 接入；HN-F 协调地址，SN-F 连接下层存储。REQ、SNP、RSP、DAT 分别承担不同方向职责。](assets/g05-chi-roles.svg)](assets/g05-chi-roles.svg)

<figcaption>逻辑角色图，不是物理布线图。一台 RN-F 可以连接处理器簇，多个 Home 可以分配不同地址范围；网络拓扑和系统缓存的组织由具体架构确定。</figcaption>
</figure>

| 本例节点 | CHI 类型 | 职责 |
| --- | --- | --- |
| A、B | RN-F（Fully-coherent Request Node） | 发起读写请求，并处理针对本地一致性缓存的探查 |
| D | RN-I（I/O-coherent Request Node） | 发起 I/O 一致性访问，不承担 RN-F 式可探查缓存职责 |
| H | HN-F（Fully-coherent Home Node） | 协调所属地址的请求、探查与一致性事务 |
| M | SN-F（用于普通内存的 Subordinate Node） | 接收相应下游请求，连接本文的后备存储 L |

例如实际 Arm CoreLink CCN-508 的 HN-F 包含针对地址范围的序列化与一致性逻辑、探查过滤器以及分布式 L3 的一部分；见 [官方 TRM 的 HN-F 说明](https://developer.arm.com/documentation/100020/0001/functional-description/about-the-functions/fully-coherent-home-node?lang=en)。

这里的 H 不必是整颗芯片唯一的 Home，目录也不必与数据阵列采用同一种组织方式。重要的是同一地址的冲突仍有相应的协调责任。

### 真实协议怎样表达四类不同的消息？

CHI 把本例需要观察的消息分为四类通道：

| 通道 | 内容 | 示例 |
| --- | --- | --- |
| REQ | 访问请求 | ReadShared、ReadUnique、ReadNoSnp |
| SNP | 对缓存副本的探查 | SnpShared、SnpUnique |
| RSP | 不带数据的响应 | SnpResp、CompAck、RetryAck、PCrdGrant |
| DAT | 数据及其附带的响应信息 | SnpRespData、CompData |

这些是协议与接口定义中的不同消息类型。对于一个具体节点，所具有的收发通道取决于它的角色；例如 RN-F 会接收探查，不代表 RN-I 也需要这一输入。

内部交换网络可以用不同虚拟网络、物理链路或其他缓冲组织来承载它们。不能从“四类通道”直接推导四张物理网络，也不能把 CHI 的通道与 AXI 的五通道机械对应。

## 用 CHI 的实际消息追踪脏行读取 {#chi-dirty-read}

回到 A 的 UD 行包含 x=1，B 为 I，L=0 的状态。CHI 同样具有 UC、UD、SC、SD 等状态。本例不涉及其他扩展状态。

为清晰观察事务关联，假定 A、B、H、M 的 NodeID 分别为 1、2、16、32（十进制）。它们只是在本系统内分配的示例值，不是规范对特定节点的固定编号。

B 发 ReadShared（Addr=0x1000，Size=0b110，即 64 B）；H 查找副本信息并向 A 发 SnpShared。选择允许 A 保持 SD 的响应路径（DoNotGoToSD=0），A 停止独占写，交出当前数据，但仍承担脏数据责任。

H 收到 SnpRespData（Resp 表示 SD），再将正确的缓存行作为 CompData 传给 B，让 B 获得 SC。该读事务使用 ExpCompAck=1，并要求 B 发送 CompAck。

<figure class="micro-diagram" style="max-width:900px;margin:1.2rem auto" markdown="1">

[![B 发 ReadShared，H 对 A 发 SnpShared；A 降为 SD，返回含 x=1 的 SnpRespData，H 向 B 提供 CompData_SC；B 接收后发 CompAck，A 仍保存脏责任。](assets/g05-chi-dirty-read.svg)](assets/g05-chi-dirty-read.svg)

<figcaption>本例取经 Home 转交的非转发探查路径，数据消息用整行聚合表示。A 为 SD、B 为 SC，L 可以仍为 0。本文省略其他可选消息、错误及链路级时序。</figcaption>
</figure>

此处 SnpRespData 携带的是 A 对本次探查的实际结果。SD 响应表示 A 保留脏数据责任；CHI 也允许在相应条件下由原持有者将脏数据责任交出。实际实现必须遵循具体 Snp 类型和状态转换表。

### H 如何知道这份数据是该交给 B 的？

B 的请求和 H 发给 A 的探查，是相关但不同的协议消息。假设 B 选用事务标识 0x21，H 为探查分配 0x52，并维护指向原请求的活动记录。

在这个经 H 供数的例子里，主要标识如下（NodeID 用十进制、事务标识用十六进制）：

| 消息 | SrcID | TgtID | TxnID | 其他关键字段 |
| --- | ---: | ---: | --- | --- |
| B → H：ReadShared | 2 | 16 | 0x21 | ExpCompAck=1 |
| H → A：SnpShared | 16 | — | 0x52 | DoNotGoToSD=0 |
| A → H：SnpRespData | 1 | 16 | 0x52 | Resp=SD |
| H → B：CompData | 16 | 2 | 0x21 | HomeNID=16，DBID=0x33，Resp=SC |
| B → H：CompAck | 2 | 16 | 0x33 | — |

注意 SNP Flit 不包含 TgtID 字段，探查的目标由互连的相应路由机制送达。图和表中的 H→A 表示逻辑目标，不表示在 SnpShared 中填入一个不存在的字段。

H 收到 A 返回的 0x52，可以查到自己的探查记录，并找到 B 的原请求 0x21。返回给 B 的数据使用 B 原来的 TxnID，使 B 找到等待填充的那条行。

但 B 发 CompAck 时不能继续使用 0x21。B 的确认需要由 H 的记录接收，因此它使用 CompData 返回的 HomeNID 作为目标、DBID 作为 CompAck 的 TxnID，即 16 和 0x33。

**请求者的事务编号、Home 发起的探查编号和 Home 的完成跟踪编号不一定相同。** 均是各自作用范围内的标识，并由接收方按规范记录关联，不需要在整个芯片中将每个 TxnID 赋成不同的数值。

这些字段的传递规则见 IHI 0050E.c §2.5.1、§3.3 和图 2-26；这里省略其他与数据路径及可选功能相关的字段。

### 收到数据的第一部分，就能释放事务记录吗？

假设本例 CHI 数据宽度选择 256 bit，即一个数据包具有 32 B 的数据载荷。读取完整 64 B 行需要两个数据包，而非两个字节或两个 CPU Load。

根据 E.c §2.8.4 表 2-15，DataID 指示数据在行中的位置。

| DataID | 行内覆盖范围 | 地址 |
| --- | --- | --- |
| 0b00 | 0～31 B | 0x1000～0x101F |
| 0b10 | 32～63 B | 0x1020～0x103F |

数据包携带事务标识和 DataID；接收方可以据此将两个部分放置到正确的位置。如果只收到了 DataID=0b00，就算 x 所在的四字节已经取得，也不能将整个 64 B 行标为完整填充。

在本文选定的时序中，RN-F 收齐两包数据、落实接收条件后发送 CompAck。HN-F 必须遵守同一地址后续探查的排序要求，包括等待相应的 CompAck。

这不是规定所有事务都必须等最后一个数据包才确认。例如 E.c §2.6.4 在相应的分离响应流程中允许先发 CompAck 再等数据；§4.11.1 还处理数据部分到达时的后续探查。确认不能代替对数据完整性的跟踪。

核心何时可以使用关键数据块、缓存行何时安装、事务记录何时回收，分别受实现和协议约束。不要把整个过程简化成第一个 DAT 到达时所有义务均已完成。

### 如果请求者需要写入呢？

当请求者没有这条行而需要部分写时，CHI 可使用 ReadUnique 取得最新数据及唯一权限。H 要根据现有副本决定需要的探查，并让冲突权限按协议撤销。

重新选择 A 为 UD、x=1、B 为 I、L=0 的分支。本次我们选择经 H 交接脏数据和责任，让 B 直接取得可写的脏唯一状态，不先更新 L。

| 消息 | 处理结果 |
| --- | --- |
| B → H：ReadUnique（REQ） | B 缺行，需要最新数据和唯一权限 |
| H → A：SnpUnique（SNP） | 要求 A 撤销原副本 |
| A → H：SnpRespData_I_PD（DAT） | A 变为 I，交出含 1 的整行及脏责任 |
| H → B：CompData_UD_PD（DAT） | B 安装 UD，取得含 1 的整行及脏责任 |
| B → H：CompAck（RSP） | 按该读事务的要求确认 |

后缀 I_PD、UD_PD 不是新的 Opcode，而是相应数据消息携带的 Resp 状态及 PassDirty 信息。本例中 Resp 分别为 0b100 和 0b110；见 E.c 表 4-31、4-26 和 4-34。

B 按协议取得数据和唯一权限后，只需在本地修改 x 的四个字节为 2，保留其他字节。若没有后续冲突探查，最终 B 为 UD、A 为 I、L 仍为 0。这里的 CompAck 是读取得权限事务的确认，不是要求等 CPU 实际执行 Store 后再返回的教学 Done。

如果 B 已有共享数据，只缺唯一权限，则可以根据相应条件使用 CleanUnique 等事务。和[多核副本协调](g03-snoop-directory-transients.md)中的 Upgrade 竞争一样，还要处理在途探查令原有数据不可用的情况。

不必将每一种教学消息仅映射到一个具体操作码；CHI 的操作类型还涉及访问属性、数据责任、部分写、返回路径和完成要求。完整允许组合见 E.c 第 4 章。

## 数据一定要经过 Home 吗？ {#dmt-dct}

重新构造一个分支：A、B 都没有这条行的有效私有副本，此前的写回已经完成，L 中现在为 1。B 向 H 发 ReadShared，H 能确认本例不需要探查，且数据来自 M 后面的存储。

在经 Home 供数的方案中，M 先将数据返回 H，H 再返回 B。但 H 是该地址的协调节点，是否必须同时作为数据搬运的中转节点？

CHI 支持 Direct Memory Transfer（DMT）。H 可以向 SN-F 发 ReadNoSnp，并指定数据直接返回 B。

<figure class="micro-diagram" style="max-width:900px;margin:1.2rem auto" markdown="1">

[![无私有副本且 L 为最新时，B 经 H 发起 ReadShared；H 向 M 发 ReadNoSnp，M 直接返回 CompData_UC 给 B；B 的 CompAck 返回 H。](assets/g05-chi-dmt.svg)](assets/g05-chi-dmt.svg)

<figcaption>对照 E.c §5.1.1 图 5-1 的 DMT 读取示例。数据可以绕过 Home 的数据中转，Home 仍负责跟踪事务。示例中 B 获得 UC，且不要求另一个 SN→H 响应。</figcaption>
</figure>

在上述条件下，ReadShared 返回 UC 是合法的，因为没有其他有效私有副本。不能看到请求叫 ReadShared，就认定返回状态必然为 SC。

我们仍使用 B=2、H=16、M=32，让 B 的原请求编号为 0x21。H 向 M 分配下游事务编号 0x40。

| 消息 | SrcID | TgtID | TxnID | 其他关键字段 |
| --- | ---: | ---: | --- | --- |
| B → H：ReadShared | 2 | 16 | 0x21 | ExpCompAck=1 |
| H → M：ReadNoSnp | 16 | 32 | 0x40 | ReturnNID=2，ReturnTxnID=0x21 |
| M → B：CompData | 32 | 2 | 0x21 | HomeNID=16，DBID=0x40，Resp=UC |
| B → H：CompAck | 2 | 16 | 0x40 | — |

ReturnNID、ReturnTxnID 告诉 SN-F 返回数据的目标与关联的原请求，HomeNID 和 DBID 让 B 知道确认该交给谁。最终数据来源是 M，事务协调者却仍是 H。

此例对应 E.c §2.5.1 图 2-23 及 §5.1.1 图 5-1。ReadNoSnp 在这里是 H 已完成相应协调后发给下游的访问，而不是允许 B 绕过必要的 CPU 缓存探查。

在相同的 64 B 读取、无探查且没有 H 本地数据命中的假设下，经 H 中转需两次 64 B 逻辑数据交付，DMT 需要一次。对 256-bit 数据宽度而言，分别为四个和两个承载 32 B 数据的数据包。

这只是跨节点的数据载荷统计。数据经过几跳、内部网络怎样封装、是否实际减少瓶颈链路压力，取决于物理设计及路由，不能直接由这张图推出。

类似地，Direct Cache Transfer（DCT）允许另一个缓存直接向请求者供数。此时供数端还要按协议向 Home 报告探查结果，某些状态路径还需额外交付数据。E.c §5.1.3 的转发探查示例说明这些消息怎样分开组织。

## 链路还能收一个 Flit，为什么请求却可能被拒绝？ {#credits}

上述图中最少需要三个位置保存状态：B 保存等待的数据和事务，H 保存一致性事务和待处理探查，A 保存自己的行及探查响应。

这些资源都是有限的。[信用流控](../03-routing-and-flow-control/c03-credit-backpressure.md)已经解释接收空间怎样限制发送。CHI 接口使用 L-Credit（Link Credit）控制通道上的 Flit 交付。

例如，某个已建立的 DAT 通道的发送端持有两个可用 L-Credit。假设接收方暂时还没有消费前两份数据。

| 事件 | 发送侧可用 L-Credit |
| --- | ---: |
| 开始观察 | 2 |
| 发送第一份 DAT Flit | 1 |
| 发送第二份 DAT Flit | 0 |
| 还有第三份独立待发送 Flit | 无额度，必须等待 |
| 接收侧归还一个 L-Credit，发送侧按规则可使用 | 1 |
| 发送第三份 | 0 |

一份 L-Credit 对应一个 Flit 的链路接收许可。CHI 使用 FLITV 表示有效 Flit、LCRDV 表达信用归还；可用额度的更新遵循链路时序要求，E.c 不允许使用当拍刚收到的信用。这不同于每次传输都需要组合的 Ready/Valid 握手。

但是，即使一个 REQ Flit 已经使用合法 L-Credit 到达 H，H 内部的一致性事务槽也可能已满。接收消息和为它建立处理状态是两种资源动作。

为防止请求一直占住接收通道，CHI 定义了事务层的 Request Retry，并用 P-Credit（Protocol Credit）保证带适当信用的重新申请能够获得接纳。

<figure class="micro-diagram" style="max-width:900px;margin:1.2rem auto" markdown="1">

[![B 首次发未带协议信用的请求，H 无事务资源时返回 RetryAck，之后授予 PCrdGrant。两种响应允许乱序到达，B 需匹配 H 和信用类型，收齐条件后重新申请。](assets/g05-chi-retry.svg)](assets/g05-chi-retry.svg)

<figcaption>这是事务层的资源重试，而非链路误码重放。L-Credit 不能代替 P-Credit；带信用重发得到接纳保证，也不代表已取得数据或权限。</figcaption>
</figure>

以 B 的读请求为例，假设第一笔请求未被接受，H 选择分配 PCrdType=3：

| 事件 | 主要消息或字段 | B 要记录什么 |
| --- | --- | --- |
| 首次申请 | REQ：AllowRetry=1，PCrdType=0 | 保留待处理请求 |
| H 暂无事务资源 | RetryAck，原请求 TxnID、PCrdType=3 | 此次请求未获接纳、需要的信用类型 |
| H 提供资源承诺 | PCrdGrant，PCrdType=3 | 来自 H 的相应类型信用 |
| B 重发 | REQ：AllowRetry=0，PCrdType=3 | 消耗一个匹配的协议信用 |

RetryAck 与 PCrdGrant 允许以不同次序到达。只收到某个 H 的 PCrdGrant，并不能立刻证明先前那个具体请求已经被拒绝或完成。信用并不固定绑定某笔事务；PCrdGrant 的 TxnID、DBID 必须为 0。要按信用授予者、类型及待重试请求正确分配。

本例在两项条件都具备后重发，选择仍用 0x21 作为请求 TxnID。规范也允许相应场景更换 TxnID。如果不再需要这次请求，可以按规定用 PCrdReturn 归还信用。

Request Retry 的这些字段和条件见 E.c §2.9，尤其图 2-37。L-Credit 的接口要求见第 14 章。二者保护的资源范围不同，不能共用一个含义不明的“剩余 Credit”计数。

## Comp、CompAck 和信用归还分别表示什么？ {#completion}

回看前面的 ReadShared。我们至少经历了请求到达、H 建立事务、探查、数据返回、B 发送完成确认等事件。

不同事务有不同的完成序列。有些响应直接携带数据，有些则分离完成及数据传送；例如写事务还可能需要供接收方关联写数据的 DBID 响应。

| CHI 消息或事件 | 本篇关心的作用 |
| --- | --- |
| L-Credit | 可发送一个 Flit 的链路额度 |
| RetryAck | 本次资源申请未获接纳 |
| PCrdGrant | 相应类型的事务层接纳承诺 |
| SnpResp / SnpRespData | 探查处理结果，可同时返回行数据 |
| CompData | 读数据和相应完成信息 |
| Comp | 独立的事务完成响应 |
| DBIDResp / CompDBIDResp | 为相关写事务返回数据关联标识，后者同时携带完成响应 |
| CompAck | 按相应事务约定返回的完成确认 |

例如采用分离响应的普通 WriteUnique，接收方可用 DBIDResp 提供写数据接收标识；请求者后续发送 NCBWrData 时以该 DBID 作为 TxnID。Comp 提供相应完成信息，两者也可用 CompDBIDResp 合并返回。

这里不是每笔事务都需要收齐上表全部消息。哪些响应必须出现、是否有独立的数据消息及 CompAck、资源何时可以回收，都要看对应事务的合法流程及属性。

例如本篇的 RN-F ReadShared 要求 CompAck，而其他事务可能有可选或不允许此确认的情况。CompAck 也不是收到每个 Flit 以后发送的通用确认，它与链路信用归还属于不同层次。

相关事务结构、完成要求及 ID 传递见 E.c §2.3、§2.5、§2.6。读者设计控制器时，应先明确当前事务还欠哪些协议条件，而不是预先假定某一消息总是最后到达。

## 四类消息都在等待，怎样保证事务能够继续？ {#progress}

[多核副本协调](g03-snoop-directory-transients.md)中有一个例子：B 等待自己的 Upgrade，同时 H 等待 B 对另一笔事务的失效确认。如果 B 因正在等待读写权限而不响应探查，就会造成循环等待。

把这个场景映射到 CHI：RN-F 有一笔自己的 REQ 正在等待处理，而 SNP 通道上又来了对该行的探查。缓存控制器仍必须按协议要求处理可服务的探查，不能一律等原请求结束才开始响应。

CHI E.c §4.11.1 规定了探查响应与在途事务的前进要求及相应例外。具体等待条件要查状态和事务类型，不能把“响应探查”简化成所有探查都可以立刻完成。

互连设计也需要为消息依赖关系提供可前进的资源组织。例如 REQ 队列被满占时，解除其等待所需的 RSP 或 DAT 仍须有合适的推进条件。

协议通道区分、虚拟网络、信用、重试和端点资源共同影响前进性。仅有四种通道或四个 FIFO 并不能自动证明一个物理网络不死锁；必须同时检查路由、消息依赖、消费条件和有限资源之间的等待关系。

具体网络分析方法见[虚拟通道](../03-routing-and-flow-control/c05-virtual-channels.md)和[前进性与死锁](../03-routing-and-flow-control/c07-forward-progress.md)。

仿真也需要区分真实协议与实现选择。[gem5 的 CHI 模型文档](https://www.gem5.org/documentation/general_docs/ruby/CHI/)列出了它对协议的简化与未实现功能，包括某些可选 CompAck 和排序属性的处理。模型的状态日志不能直接代替规范合规验证。

## 回到本专题的核心问题

从一条缓存行开始，我们逐渐引入了有效副本、独占权限、脏数据责任、探查及确认，再扩展到多个请求者、并发事务和跨地址顺序。

ACE 和 CHI 并没有改变这些基本问题，而是用实际通道、事务类型、标识与完成约束表达它们。理解一笔一致性访问，可以始终沿着五个问题观察：

- 请求需要什么数据与访问权限？
- 地址的协调者是谁，哪些端点可能持有副本？
- 最新数据由谁提供，权限及数据责任怎样交接？
- 哪些确认和数据尚未到达，资源何时可以释放？
- 软件还需要满足哪些顺序、完成和可见性条件？

在系统层面，一致性域还可能跨越裸片和设备，但不意味着一个端点只要连入网络，就自动具有任意地址的一致访问能力。

后续可按需要阅读[芯粒及封装内互连](../08-die-to-die/README.md)，了解跨裸片承载条件，或[系统级内存互连（CXL）](../10-memory-fabric/README.md)，理解主机与设备之间的缓存、内存及地址映射语义。

[返回缓存一致性与一致性互连导读](README.md)。
