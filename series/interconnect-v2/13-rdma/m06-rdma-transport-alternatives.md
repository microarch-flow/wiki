# 高性能网络为什么还在探索新的传输协议？（深化）

从前面的文章我们已经知道，RNIC 可以通过内存注册、工作队列和网络传输直接搬运数据；InfiniBand、RoCE 也都有定义好的可靠传输及完成机制。

但在大规模 AI 系统中，很多计算任务依赖跨节点的通信。即使网络具有足够的总带宽，某条路径仍可能发生拥塞，某个包的丢失也可能延长整项工作完成的时间。

能否让同一笔操作利用多条路径，在部分数据包乱序到达时仍能放置数据，并在发现缺失后只补传需要恢复的部分？

本文用同一笔 4 KiB 搬运解释这些要求为何产生，以及它们对端点可靠性、排序、资源状态和拥塞反馈提出了哪些新要求。最后对照不同传输路线，并研究 Ultra Ethernet Transport（UET）的具体设计。

## 为什么固定的一条路径可能没有利用全部网络资源？

沿用 A.src→B.slot 的 4 KiB 数据传输，载荷仍分为四个 1 KiB 数据包。为了观察多路径，只修改 S1 和 S2 之间的拓扑：增加两条并行的候选中间链路 U 和 L。

A、C 以各自的接入链路连接 S1，S2 再通过一条接入链路连接 B。假设两条中间链路及 B 的接入链路各具备 100 Gb/s 的单方向服务能力。

上一种固定路径模型中，一个流可以由连接的路径配置或通过[ECMP 散列](../12-system-networking/l03-ip-routing.md)选择某一条链路。

这可以使同一流的包经相同的路径推进，有助于维持需要的包序关系。但如果两个流恰好都选择 U，L 可能仍有未使用的带宽。

### 如果每个包都可以选择路径，会怎样？

假设 A 和 C 各有一份 4 KiB 工作，分别写向 B 中不同的合法缓冲区，已经等候通过 S1 的中间出口。只计算这两项工作在中间链路的有效载荷，不计协议头、其他流量、注入延迟与前后接入链路。

| 分配方法 | U 上的有效载荷 | L 上的有效载荷 | 最繁忙中间链路的理想服务时间 |
| --- | ---: | ---: | ---: |
| 两个流都选择 U | 8 KiB | 0 | 8192 B ÷ 12,500 B/μs = 0.65536 μs |
| 理想均匀分配 | 4 KiB | 4 KiB | 4096 B ÷ 12,500 B/μs = 0.32768 μs |

在第二种方案中，分别将每个工作的 P0、P2 分到 U，P1、P3 分到 L。这只是可以达到的一种分配，不是某个真实协议必须采用的轮询规则。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 和 C 各 4 KiB 工作经过 S1，固定流散列可能让两个流都走 U 链路；理想的包分散可让两个中间链路各承载 4 KiB，但进入 B 的共同出口仍需服务全部 8 KiB。](assets/m06-multipath.svg)](assets/m06-multipath.svg)

<figcaption>表格中的时间是中间链路的局部有效载荷服务下界。只改善中间分布，不表示端到端传输时间必然减半。</figcaption>

</figure>

S2→B 仍然是两项工作共用的 100 Gb/s 出口。因此即使成功实现中间链路均衡，8 KiB 的有效载荷经过这一共同出口也至少需要 0.65536 μs。

这就是为什么需要同时分析[多端通信中的真实流量](../05-multi-endpoint-communication/e04-collective-traffic.md)和候选路径：更多可用路径可以缓解某个局部争用，但不能绕过所有通信必经的瓶颈。

在实际 IP 网络中，Packet Spraying（包级路径分散）可以让包使用不同的路径选择信息，通过相应的网络转发机制分散到多条候选路径。它不同于整个流只使用一个固定散列值。

但包级分散不是由源网卡直接决定每台交换机的物理输出端口，也不能保证每条候选路径恰好得到相同数量的数据。

## 不同路径的延迟不一样，数据乱序到达怎么办？

现在只看 A 的一项 4 KiB 工作。假设四个数据包对应 B.slot 内四段不重叠的位置。

| 包 | 本次操作内的偏移 | 载荷 |
| --- | ---: | ---: |
| P0 | 0 B | 1024 B |
| P1 | 1024 B | 1024 B |
| P2 | 2048 B | 1024 B |
| P3 | 3072 B | 1024 B |

构造一个独立的离散时间模型：A 在 t0、t1、t2、t3 分别发出四个包，U 的固定传输延迟为两个时间单位，L 为四个时间单位。

这里的时间仅用于解释逻辑关系，不由前文的 100 Gb/s 带宽推导，也不代表某种协议或器件的实测延迟。接入路径的共同延迟等因素在模型中省略。

按照前面的包分散方法，实际到达顺序将是：

| 包 | 发送时刻 | 路径 | 到达时刻 |
| --- | ---: | --- | ---: |
| P0 | 0 | U | 2 |
| P1 | 1 | L | 5 |
| P2 | 2 | U | 4 |
| P3 | 3 | L | 7 |

P2 比 P1 先到达。若接收端需要按照 P0、P1、P2、P3 的顺序交付包，就必须决定如何处理提前到达的 P2。

一种实现可以将 P2 暂存并等候 P1；另一种经典有序传输机制在检测到序号不符时不接纳 P2，再依靠恢复机制处理缺失。

如果应用只是希望在完整 4 KiB 数据准备好后执行下一项计算，是否有必要要求每个中间数据包都严格按照偏移顺序完成放置？

### 允许乱序放置，不等于允许不完整的消息完成

设有一种支持可靠乱序交付并允许相应数据独立放置的传输服务。

接收端在确认片段属于正确的操作和缓冲区、满足访问授权及范围条件之后，可以直接将 P2 放入从 2048 B 开始的位置，而不需要等待 P1。

这要求有足够的信息或已经建立的上下文，将每个数据包关联到正确的操作及目的数据段。不能直接采用此前普通 Write 的首包及后续包状态解释所有新的传输格式。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![四个 1 KiB 数据包经两条路径到达，P2 先于 P1 到达；允许独立数据放置的教学模型将 P2 直接写入偏移 2 KiB，最终状态在 t7 变为 1111。](assets/m06-unordered-placement.svg)](assets/m06-unordered-placement.svg)

<figcaption>从左到右的四个状态位分别对应 P0、P1、P2、P3。本图是接收端教学状态，不是实际线上 SACK 字段或规定的硬件实现。</figcaption>

</figure>

| 到达时刻 | 已接纳包 | 片段集合状态 | 已接纳载荷 | 从偏移 0 开始连续的数据 |
| --- | --- | --- | ---: | ---: |
| t2 | P0 | 1000 | 1 KiB | 1 KiB |
| t4 | P2 | 1010 | 2 KiB | 1 KiB |
| t5 | P1 | 1110 | 3 KiB | 3 KiB |
| t7 | P3 | 1111 | 4 KiB | 4 KiB |

t4 时已经接纳 2 KiB 载荷，但数据中间仍有一段缺失。即使 P2 已被写入正确的目的位置，等待完整 4 KiB 的消费者也不能因此开始使用整个 slot。

t7 是教学模型中最后一个必要数据片段到达的时刻。它不是已经生成 CQE、CPU 或 GPU 已观察到数据或消费者完成的保证。

允许数据乱序放置后，可以减少为严格包顺序而额外保留完整载荷的需求。但仍需要操作识别、接收窗口、缺失及重复包记录、数据范围验证、目标缓冲资源和消息完成状态。

这与[加速器内存的消费同步](m05-gpu-direct-rdma.md)中的原则一致：部分数据已到达、完整数据集已接纳、目标观察者可以安全使用、消费者结束，属于不同的条件。

## 如果 P1 丢失了，是否需要把后面的数据再传一遍？

考虑另一个独立的故障情形。假设 P0、P1、P2、P3 都已从发起端首次发送，其中 P1 未被接收，P0、P2、P3 到达接收端。

在前面的[InfiniBand 传输恢复](m03-infiniband-fabric.md)中，我们建立了传统 RC 接收端按照 PSN 维护预期包序号的模型。

采用不保留乱序数据的 Go-Back-N 类恢复规则时，如果 P1 缺失，则之后到达的 P2 和 P3 也不能作为正确序列的一部分被接纳。恢复从 P1 开始，需要重新发送 P1、P2、P3。

另一种接收机制可以在适用条件下分别确认 P0、P2、P3 已经被接纳，并维护还缺少 P1 的状态。

有了足以确定需要恢复 P1 的反馈或超时等依据，发送端就可以只选择 P1 进行重传，而不是一律从缺口重发后面所有在途数据。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![独立丢包实验中 P1 缺失。教学化 Go-Back-N 不保留 P2、P3 并重试三个包；支持可靠乱序放置和选择性恢复的模型保留 P2、P3，只重试经确认需要补传的 P1。](assets/m06-selective-recovery.svg)](assets/m06-selective-recovery.svg)

<figcaption>两种恢复模型使用相同的初始发送和丢包情形。不是两种协议的性能实测，不计控制报文及后续反馈丢失的额外重试。</figcaption>

</figure>

| 模型 | 首次发送载荷 | 本例需要补传的载荷 | 累计发送载荷 |
| --- | ---: | ---: | ---: |
| 有序且不保留乱序数据 | 4 KiB | 3 KiB | 7 KiB |
| 允许乱序接纳与选择性重传 | 4 KiB | 1 KiB | 5 KiB |

在这个假设下，后者减少了 2 KiB 的重复发送。但接收方的空缺记录必须与相应操作、序号窗口及授权有效期对应；发送端也必须正确解释反馈。

例如 P2 已到达而 P1 暂时没有到达，并不能直接证明 P1 已经丢失。它可能只是正在经过延迟较高的路径。过早启动重传也会增加网络流量。

若反馈本身丢失、路径故障或接收端无法继续接纳数据，实际重传次数还可能增加。选择性重传不是无条件只重发一次的保证。

### 重复数据都可以再写一次吗？

多数传输服务必须考虑重复包可能造成的副作用。例如前面的普通 RDMA Write 向独立地址写入相同数据，在限定的没有冲突与生命周期改变的条件下，重复写入可能不改变最终值。

但前面介绍的 Atomic Fetch-and-Add 会修改已有状态。若一次加一因反馈未到达而被错误执行两次，远端计数器就会增加两次。

同样，一次需要消耗接收工作的 Send 不应因为包重传而无条件再次消耗新的 Receive 资源。

因此不仅需要判断数据缺在哪里，还必须按所选协议的可靠性和排序契约处理重复执行、在途反馈及资源回收。可回顾[链路确认和重放](../04-link-reliability/d02-ack-replay.md)：相似的方法在这里用于端到端传输，而不是直接等同逐跳链路恢复。

## 现有传输协议分别怎样解决这些问题？

前面讨论的是可以组合的通信机制，而不是仅为某种协议准备的现象。不同传输路线可以选择不同的网络承载、状态组织和恢复方式。

### InfiniBand 与 RoCE：相近端点语义，不同网络承载

经典 Native InfiniBand 使用专用 Fabric，由 SM 建立子网、路径和转发状态。传统数据 VL 使用逐跳 Credit 控制局部接纳，RC 则由两个 HCA 的传输状态维护可靠交付。

RoCEv2 将适用的 RDMA 传输包封装在 UDP/IP 和 Ethernet 中。网络路径可以按二、三层网络配置推进，端点仍可采用 RC 等传输服务。

两者的操作语义有相近来源，但链路流控、网络管理及拥塞反馈方式不同，不能把 Native IB 的 LID 和 VL 机制直接解释为 RoCE 的交换机制。

此前的 RC 算例采用传统有序包处理方式，不能用它概括所有现代协议扩展及产品实现。

例如 IBTA 2026 年 7 月发布的 Release 2.1 公开更新说明，已加入 MRC（Multipath Reliable Connection，多路径可靠连接）的 Annex 21。它扩展 RC RoCEv2 模型以支持显式多路径、拥塞控制、路径健康跟踪及故障恢复。[1]

这说明多路径和可靠性优化不是 UET 独有的研究方向。具体 MRC 机制需要固化协议版本、端点及功能支持条件；本篇未读取完整会员版规范，不将 UET 的字段及恢复算法直接套用到 MRC。

### iWARP：为什么使用 TCP 仍然可以减少内存复制？

TCP/IP 已经具备可靠字节流、重传及拥塞控制。另一条 RDMA 路线是复用这一承载，再在其上提供直接数据放置及远端内存操作语义。

以 IETF RFC 5040、5041、5044 所描述的常见 TCP 方案为例：

| 层次 | 主要职责 |
| --- | --- |
| Ethernet / IP | 链路承载与网络路径 |
| TCP | 可靠有序字节流、流量及拥塞控制 |
| MPA（Marker PDU Aligned Framing） | 在 TCP 上建立 DDP 所需的帧边界与相关机制 |
| DDP（Direct Data Placement） | 根据适用的 Tagged/Untagged 语义将数据放入目标内存 |
| RDMAP（RDMA Protocol） | 定义 Send、远端读写及操作语义 |

不要因为 TCP 提供有序字节流，就推断 iWARP 必须让 CPU 先在主机内存中缓存并复制所有乱序数据。

RFC 5041 的 DDP 允许在适用条件下乱序放置数据段；RFC 5044 还描述了支持这种直接放置的 MPA 接收优化。向上层交付完整 DDP 消息则仍有规定的顺序和完整性条件。[2]

这正是前面的区别：数据放到内存中的顺序与消息向消费者交付的顺序不必相同。

另外，TCP 早已有选择性确认（SACK）等能力，能够帮助实现更精细的恢复；不能将所有 TCP 传输概括为简单 Go-Back-N。[3]

基础 RDMAP 和经典 IB 的完成规则也不能简单互换。RFC 5040 §5.5 说明普通 Send/Write 的本地完成不保证数据已交付至远端缓冲，必须根据适用的端到端排序及通知规则判断。[2]

基础 RFC 的操作集合与后续扩展也有区别。例如 RFC 7306 定义相应的原子及立即数扩展；具体产品是否支持这些能力需要另行核对。

## Ultra Ethernet 为什么需要重新组织传输协议？

Ultra Ethernet Consortium（UEC）试图在 Ethernet 生态上定义适用于 AI、HPC 等场景的互连能力。UET（Ultra Ethernet Transport）是其中的传输协议部分；Ultra Ethernet 本身还包括软件接口、链路及其他网络增强机制。

它不是给既有 RoCE 数据包增加一个新名称。即使两个方案提供相近的远端读写接口，也不代表它们使用相同的线上包格式或端点状态。

截至 2026 年 12 月 5 日，UEC 官方历史页列出的最新版本为 2026 年 10 月 12 日发布的 UE 1.1；前一版是 2026 年 7 月的 1.0.3。[4]

本篇将基础机制固定在可核查的官方历史规范 1.0.2 条款，并依据可访问的 1.1 Release Notes 说明新增能力。完整 1.1 PDF 本次未能展开，所以不将历史版本的能力矩阵、字段定义和要求直接当作完整 1.1 实现规范。[4][5]

### 一次 4 KiB 操作经过 UET 的哪些部分？

历史 1.0.2 规范把 UET 组织为四个具有不同职责的子层。[6]

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![历史 UET 1.0.2 的语义、包交付、拥塞管理及传输安全子层，SES 将上层操作映射为数据包，PDS 维护可靠交付状态，CMS 提供发送控制与路径反馈，TSS 提供适用的安全能力。](assets/m06-uet-sublayers.svg)](assets/m06-uet-sublayers.svg)

<figcaption>逻辑职责图，不是规定的芯片物理流水线。子层、接口及可选能力受规范版本和 Profile 约束。</figcaption>

</figure>

| 子层 | 主要职责 |
| --- | --- |
| SES（Semantic Sublayer，语义子层） | 将上层操作映射为消息或包，关联操作与目标内存，处理授权、数据放置及语义完成 |
| PDS（Packet Delivery Sublayer，包交付子层） | 维护包交付所需状态，按所选模式处理可靠性、序号、反馈、排序和恢复 |
| CMS（Congestion Management Sublayer，拥塞管理子层） | 维护拥塞状态，依据适用信号控制注入及路径选择 |
| TSS（Transport Security Sublayer，传输安全子层） | 在支持并采用的条件下提供端点间保护能力，如认证、加密及密钥管理 |

例如 A 提交一项适用的远端写操作。SES 需要明确语义目标和相应的数据分段关系，再将待传输包交给 PDS。

PDS 可以根据所选交付模式维护 PDC（Packet Delivery Context，包交付上下文），跟踪序号、接收状态及反馈。其按需建立、退役的方式并不等同于经典 Verbs 中每个应用 QP 的固定映射。

一个逻辑交付上下文使用多条物理路径，也不意味着必须为每条链路配置一个独立应用任务。CMS 可用 CCC（Congestion Control Context，拥塞控制上下文）组织相关发送状态。

B 的 PDS 将适用的包交付给 SES，后者仍需按操作语义处理授权、数据放置及完成。TSS 的适用传输安全能力也不能替代本地内存保护或 GPU 可见性规则。

这里讨论的是 UET 端点职责。交换机可以执行网络转发、拥塞标记或支持的链路增强，不需要因此承担普通 RDMA 应用内存的完整语义。

### 为什么不是每项操作都选择乱序交付？

历史 1.0.2 规范 §3.5.6–3.5.7 定义四类包交付模式，这些模式有不同可靠性和排序契约。[7]

| 模式 | 主要保证及适用边界 |
| --- | --- |
| RUD（Reliable Unordered Delivery） | 适用可靠上下文中，包按网络到达顺序交付给 SES，并按契约避免重复交付；支持乱序放置与选择性恢复 |
| ROD（Reliable Ordered Delivery） | 在适用 PDC 中按发送顺序向目标 SES 交付，历史版本采用单路径及 Go-Back-N 恢复 |
| RUDI（Reliable Unordered Delivery for Idempotent Operations） | 适用幂等操作的可靠乱序模式，可能重复向 SES 交付包 |
| UUD（Unreliable Unordered Delivery） | 不提供可靠和有序交付保证 |

前面的 1000→1010→1110→1111 模型，对应 RUD 所支持的独立片段放置的基本思路。但实际 UET 操作识别与消息映射必须满足 SES/PDS 的规定，而非直接使用本篇四位状态作为包头。

RUD 能够在适用可靠性条件下避免包在目标 SES 被重复处理，不意味着应用失败后重新发起操作也一定只有一次远端副作用。

ROD 具有不同的包交付顺序要求。按历史 1.0.2 规范，该模式的包在同一 PDC 中使用单路径；缺包后的处理方法与教学中的有序 Go-Back-N 类恢复相近。

RUDI 的适用条件是操作具有幂等性，即允许重复执行时不会产生额外的不期望副作用。不能把普通重复写相同数据的例子直接推广为可重复执行的 Atomic Fetch-and-Add。

这些模式也不等于所有应用必须选一种固定交付服务。例如历史 Libfabric 接口映射对操作种类、Send 排序及读写排序有不同的模式选择条件。[6]

### 选择性确认怎样与可靠性及完成配合？

前面的四位状态是本地的教学片段集合。如果要把状态告知发送端，协议还需要精确定义哪些包被确认及确认信息如何匹配。

1.0.2 的 PDS 包交付机制包括 PSN、ACK/NACK，以及适用的选择性确认（SACK）位图。在一些确认模式中，可以用相应位置信息报告已经接纳并处理的包。[8]

但实际 SACK 的零位不能简单解释为确定丢包。它可能只表示该确认未提供对应接收信息。源端需要综合协议定义的反馈、窗口、计时与恢复规则判断下一步动作。

序号状态、消息身份和确认资源也必须保持有效。即使能够直接向最终缓冲写入乱序片段，仍存在接收窗口及处理资源限制，不是无限制接纳数据。

### 收到全部包以后，SES 为什么还需要维护完成？

PDS 的主要职责是包交付。SES 还需要判断完整操作、相应消息语义与完成是否满足规定。

历史 1.0.2 对消息完成、数据排序及 Global Observability（全局可观测性，GO）有专门规定。这些约束依赖具体操作和所请求的完成类型；并不是每次包确认都代表所有观察者已能读取目标数据。[9]

例如采用要求 Delivery Complete 的相关语义时，还需依据规范达到所定义的可观测边界。在普通完成模式中，不能自动假设同样的 GO 保证成立。

ROD 规定的包交付顺序也不能扩大为任意两个内存位置、两个队列或 GPU/CPU 观察者之间的全局内存顺序。

因此，本文 t7 的四个片段已接纳只描述必要的数据到达条件。后续语义完成和消费者同步仍需依据对应接口、平台及应用契约处理。

## UET 怎样同时考虑路径与拥塞？

回到 A 和 C 同时通过 S1、S2 向 B 发送数据的场景。即使两个中间链路都能被使用，B 的共同出口仍可能持续过载。

首先，采用多路径的发送者需要判断哪些候选路径负担较重，从而避免把过多包集中在同一个局部热点。

历史规范中的路径分散可利用 entropy（用于路径选择的信息）及相应 ECMP，使不同包落到不同路径。实现可以采用不依赖即时拥塞状态的分散，也可以根据适用反馈调整分配；不保证得到完美均衡。[10]

其次，即使所有中间路径均衡，多个源向同一个 B 注入的总速率仍可能超过其共同瓶颈。这正是[RoCE 拥塞控制](m04-roce-congestion.md)中分析的 Incast（多入一汇聚）。

历史 1.0.2 的 CMS 为适用的 RUD/ROD 交付上下文定义了网络信号与接收端信用等拥塞管理机制。[10]

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A、C 使用两条候选路径向 B 发送，NSCC 利用网络反馈调整发送窗口；可选 RCCC 由 B 发出端到端信用，协调多个源的注入需求。两种机制都不能绕过 B 的共同出口。](assets/m06-uet-congestion.svg)](assets/m06-uet-congestion.svg)

<figcaption>图示历史 1.0.2 的逻辑控制范围。中间局部热点与接收方汇聚瓶颈是不同资源；反馈存在延迟，不能据此保证零丢包。</figcaption>

</figure>

### NSCC：源端根据网络信号调整发送窗口

NSCC（Network-Signal Congestion Control，网络信号拥塞控制）利用适用的网络拥塞信号及延迟信息，调节发送者的在途数据窗口及相应发送行为。

这和前文介绍的 DCQCN 一样属于端到端拥塞管理，但不能把 DCQCN 的 CNP 调速公式当作 UET 的统一算法。其反馈内容、状态和发送约束不同。

若某条中间路径发生拥塞，源端还可以根据支持的路径反馈，改变后续数据使用哪些路径。发送窗口和路径选择是不同控制量。

### RCCC：接收端能否主动协调多个发送者？

RCCC（Receiver-Credit Congestion Control，接收端信用拥塞控制）让接收端根据汇聚的发送需求及适用接收能力，逐步向源端发送允许继续推进数据的信用反馈。

因此 B 不仅是数据接收方，还可以按相应规则控制多个源端的汇聚需求，降低长期过载。

它是端到端信用管理，不是 Native IB 中相邻两个端口的逐 VL 信用，也不是应用线程完成计算后归还的 slot 使用许可。

历史规范还定义了 TFC（Transport Flow Control，传输流控），用于避免目标侧缓冲区溢出。它与 RCCC 的拥塞控制目标不同；保护目标缓冲并不足以消除中间网络的拥塞。[10][11]

历史规范中的 RCCC 允许相应的初始信用，因此第一轮反馈发挥作用之前仍可能发生 Incast；反馈也不能凭空提高 B 的链路容量。[10]

1.0.2 对面向 Best-Effort 网络的三个既有 Profile 规定了相应 NSCC 支持要求，RCCC 为可选能力；适用配置可以选择相应组合。

交付模式与拥塞管理机制也有明确关联，不能将上述控制方式不加区分地套到 RUDI/UUD 流量。

### 如果网络能够给出更详细的丢失信息，会怎样？

在普通丢包中，接收端可能只能从缺失的序号、反馈或计时判断某包需要恢复。

历史 UE 规范还描述了适用的 Packet Trimming（数据包裁剪）能力：支持的交换机可以在相应拥塞条件下去掉载荷并转发可辨识的头部，使端点获得更明确的拥塞或缺失信息。

此时接收端并未获得原来的数据。对于需要可靠交付的操作，缺失载荷仍要在合适的发送许可下重新传输。[8][10]

这种能力可以令端点更早获得恢复或拥塞反馈，但需要相应交换机、端点及部署支持，不能假定现有每一台普通 Ethernet 交换机都具备它。

## 为什么需要 Profile？UE 1.1 又增加了什么？

如果规范允许多种操作、交付模式及拥塞机制，所有设备是否必须实现其中的全部能力？

不一定。Profile 定义了某类符合规范的实现至少要提供哪些服务，以及软件、对端和部署环境可以依赖哪些能力。它不描述固定的芯片电路组织，也不意味着支持某个 Profile 的设备必须启用所有可选功能。

### 历史 1.0.2 中的三个 Profile

1.0.2 规范针对 AI Base、AI Full、HPC 三种 Profile 给出要求。AI Base 面向基础 AI 通信需要，AI Full 增加更丰富的消息匹配、通信及原子相关能力，HPC 关注科学计算等不同通信需求。[11]

这里也不能把 HPC 当成 AI Full 的简单严格超集；不同 Profile 对具体功能存在差异。以包交付模式为例，1.0.2 表 3-5 的最低支持要求如下：

| 历史 1.0.2 交付模式 | AI Base | AI Full | HPC |
| --- | --- | --- | --- |
| RUD | 必须支持 | 必须支持 | 必须支持 |
| ROD | 必须支持 | 必须支持 | 必须支持 |
| RUDI | 不属于该表的必需项 | 不属于该表的必需项 | 必须支持 |
| UUD | 必须支持 | 必须支持 | 必须支持 |

必须支持某个模式也不意味着一项实际通信随时使用它。应用需要根据操作、排序及其他能力选择适当模式。

同理，传输安全 TSS 的能力以及是否使用，与注册内存的授权检查属于不同责任。不能把某种传输保护能力的可选性解释为内存保护可以省略。

### 从 1.0.2 到 1.1，有哪些值得注意的变化？

截至本文核查日期，UEC 官网列出的版本演进包括：

| 版本 | 官方发布历史 |
| --- | --- |
| 1.0 | 2025-06-11，首次公开规范 |
| 1.0.1 / 1.0.2 | 后续澄清及拥塞控制算法等修订 |
| 1.0.3 | 2026-07-16，进一步修订及增强 |
| 1.1 | 2026-10-12，新增多项功能及 Profile |

1.1 的正式发行说明和官方公告确认了以下变化。[4][5]

- **Unified Local Profile**：面向本地 Scale-up 需求，支持相应写、读、原子访问；发行说明增加 RODL（Reliable Ordered Delivery for Local Networks，本地可靠有序交付）模式。
- **UE Verbs 映射与 Sync Group**：增加 Verbs 接口相关映射，以及对一组写事务的同步和相应完成或触发机制。
- **CSIG 与 PCM**：新增 Congestion Signaling（拥塞信号）和 Programmable Congestion Management（可编程拥塞管理）相关能力；官方说明 NSCC、RCCC 可以使用 CSIG 的网络遥测。
- **Unified Forwarding Header（UFH）及链路效率增强**：针对网络头部和小包等开销进行优化，属于相应的承载或链路增强。
- **In-Network Collectives（INC，网内集合通信）**：增加网内集合通信相关能力。

这些变化不能直接从旧版 PDS 表推导出来。1.1 的新 Profile 具有自己的最低要求，而其他增强具有各自的支持及启用条件。

例如 Sync Group 提供一组写事务的相应同步及完成契约；不能仅根据名称推断它自动为任意内存访问、跨设备缓存或应用任务提供全局屏障。

CSIG 的具体携带与更新需要路径设备支持，也不能认为网络中的所有既有交换机已能报告该遥测信息。

网内集合通信则涉及交换节点怎样协助归约或其他通信任务。可以利用既有的[网内计算资源](../05-multi-endpoint-communication/e05-collective-offload.md)理解相应资源及失败边界，但本篇不将其与所有 UET 包交付模式混为同一种功能。

本次核查未能展开完整 1.1 PDF，因此不能据此列出完整的四 Profile 强制能力矩阵、所有新报文头字段和算法参数；正式的 1.1 实现需要以最新规范及其适用条款为准。

## 怎样在同一个层次比较这些方案？

以下比较以经典 Native IB、传统 RC RoCEv2、RFC 5040/5041/5044 的基础 TCP iWARP 和已核查的 UET 历史机制为主要观察模型，不代表各家现行可选扩展的全部能力。

| 方案 | 基本承载与路径 | 可靠性及排序 | 局部流控与拥塞管理 |
| --- | --- | --- | --- |
| Native InfiniBand | 专用 IB Fabric，子网地址与转发配置 | 所选 IB 服务；经典 RC 的有序包状态及确认恢复 | 经典逐 VL 信用；适用设备和版本的拥塞管理 |
| RoCEv1 / RoCEv2 | v1 Ethernet 二层；v2 UDP/IP 可三层转发 | 所选 RDMA 传输服务；传统 RC 与现代扩展需要区分 | Ethernet 的适用 PFC；v2 可采用 ECN/CNP 及端到端算法 |
| iWARP（MPA/TCP） | Ethernet/IP 上的 TCP 字节流及 MPA | TCP 流可靠性，DDP 可在条件满足时乱序放置，RDMAP 决定操作语义 | TCP 流控与拥塞控制；设备卸载实现需核对 |
| UET（1.0.2 机制） | 适用的 Ethernet/IP 网络路径及相应包分散方式 | SES 语义与 PDS 所选交付模式配合，RUD 可乱序放置和选择性恢复 | CMS 的相应网络信号、接收端信用及路径控制 |

这个对照不等于在一个系统中可以随意互换连接的两端。RoCEv1/v2 需要匹配端口模式；iWARP 和 UET 也需要双方具有兼容的协议、功能与接口。

Verbs 或 Libfabric 等上层接口可以提供相似的操作意图，但实际 provider 必须据此选择受支持的传输模式和资源。接口相似不是线上互通或完成语义完全一致的证据。

### 从架构探索角度，应该验证哪些条件？

新的传输设计往往希望提高路径利用率、减少多余重传及降低等待时间。这些目标也会引入新的资源和控制成本。

| 设计选择 | 必须同时验证的代价或条件 |
| --- | --- |
| 逐包多路径 | 候选路径的实际容量、共同瓶颈、乱序范围、转发和端点能力 |
| 乱序直接放置 | 消息及片段身份、目标范围、缓冲区所有权、接收状态及数据可见性 |
| 选择性恢复 | 确认精度、反馈延迟、在途窗口、去重及失败状态 |
| 多种传输服务 | 操作、排序和完成契约是否匹配，Profile 和可选特性是否互通 |
| 端到端拥塞控制 | 信号有效性、反馈时延、源端和接收端状态，以及长期前进性 |

如果网络流量需要跨越多台交换机，实际系统还必须验证路由、缓冲、资源依赖和消费者是否能够持续推进。详见[路由与前进性](../03-routing-and-flow-control/c07-forward-progress.md)。

对于 AI 集群，可以进一步将通信需求映射为每张网卡、每条链路和各级共享出口的真实流量，再比较这些机制在实际负载下的吞吐、延迟及恢复行为。

不应把本篇理想化的 7 KiB 与 5 KiB 对照，直接写成某个协议或真实产品在任意负载下的性能倍数。

## 回到最初的问题

高性能网络仍然探索新的传输机制，是因为数据搬运不仅需要可靠和可达，还需要在大量并行操作之间合理分配路径与缓冲、处理乱序、减少不必要的恢复，并适时控制注入。

RDMA 的共同问题没有改变：合法资源、实际的数据路径、适用的传输完成、内存可见性以及消费者交接必须分别成立。

从应用到端点再到网络观察这些机制，才能理解为什么两种支持相似操作的传输方案具有不同的硬件资源组织、完成边界和适用条件。

## 参考资料

1. [IBTA: What's New in Vol. 1 and 2 Release 2.1, 2026-07-31](https://infinibandta.org/wp-content/uploads/2026/08/Whats-New-in-Vol.-1-and-2-Release-2.1-2026-07-31.pdf)、[IBTA: RDMA Networking Powers the June 2026 TOP500](https://infinibandta.org/rdma-networking-powers-the-june-2026-top500-while-ibta-advances-new-specifications/)（Release 2.1 新增 MRC、显式多路径及故障恢复范围；完整规范会员可访问）。
2. IETF：[RFC 5040 — RDMAP](https://www.rfc-editor.org/rfc/rfc5040.html#section-5.5)、[RFC 5041 — DDP](https://www.rfc-editor.org/rfc/rfc5041.html#section-5.3)、[RFC 5044 — MPA](https://www.rfc-editor.org/rfc/rfc5044.html#appendix-B.1.4)、[RFC 7306 — RDMAP Extensions](https://www.rfc-editor.org/rfc/rfc7306.html)（分层、放置与交付顺序、完成和扩展）。
3. [IETF RFC 2018: TCP Selective Acknowledgment Options](https://www.rfc-editor.org/rfc/rfc2018.html)（TCP 的选择性确认）。
4. [UEC: Specification History](https://ultraethernet.org/specification-history/)（2026-12-05 核查，1.1 为最新发布版本，含规范下载入口与历史版本）。
5. [UEC: UE Specification 1.1 Release Notes, 2026-10-12](https://ultraethernet.org/wp-content/uploads/sites/20/2026/10/20261026-3711-UE-Specification-1.1-release-notes.pdf)、[UEC: Ultra Ethernet Consortium Releases Specification 1.1](https://ultraethernet.org/ultra-ethernet-consortium-releases-specification-1-1-advancing-ai-and-hpc-networking/)（Unified Local/RODL、Verbs、Sync Group、INC、CSIG、PCM、UFH 等；未声称已读取完整 1.1 规范）。
6. [UEC: UE Specification 1.0.2，§3.2.6](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=130)、[§2.2.5，模式选择](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=107)、[§3.5](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=222)（历史规范的子层、PDC 及接口关系）。
7. [UE Specification 1.0.2，§3.5.6–3.5.7](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=231)、[§3.5.7 各交付模式](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=232)（RUD、ROD、RUDI、UUD 的排序与恢复边界）。
8. [UE Specification 1.0.2，§3.5.12.3–4](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=278)、[§3.5 包恢复](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=294)（SACK、确认及恢复）。
9. [UE Specification 1.0.2，§3.4.8](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=210)（历史规范的完成及数据排序、GO 相关条件）。
10. [UE Specification 1.0.2，§3.6.11–3.6.12](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=371)、[§3.6.14](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=391)、[§3.6.16](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=405)（TFC、CMS、接收端信用及多路径）。
11. [UE Specification 1.0.2，§1.1.2](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=22)、[§3.3.6 Table 3-5](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=134)、[§3.3.7 Table 3-6](https://ultraethernet.org/wp-content/uploads/sites/20/2026/01/UE-Specification-1.0.2-1.pdf#page=135)（历史 Profile、PDS 与 CMS 能力要求；不作为完整 1.1 要求矩阵）。

上一篇：[网卡怎样直接访问加速器中的内存？](m05-gpu-direct-rdma.md)

返回 [RDMA 与高性能网络传输](README.md)。
