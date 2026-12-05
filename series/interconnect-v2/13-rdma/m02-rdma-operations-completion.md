# 一次 RDMA 读、写或消息发送什么时候真正完成？

在[网卡怎样直接访问应用程序的内存](m01-rdma-resources.md)中，主机 A 提交了一次 RDMA Write，RNIC 读取 A 的源缓冲，并将数据经网络送到主机 B。

这次操作结束后，A 的 CPU 可以通过完成队列取得一条完成记录。但是，如果 B 的 CPU 此时开始读取数据，它能读到完整的 4 KiB 吗？A 能否马上开始下一次写入，覆盖 B 的同一块缓冲？

要回答这些问题，需要区分**传输完成、内存可见、消费者完成和资源回收**。不同 RDMA 操作要求的两端资源也不同。

## 沿用同一笔 4 KiB 搬运

仍使用两台主机和上一篇的注册区域：

| 对象 | 逻辑起始地址 | 长度 |
| --- | --- | ---: |
| A 的源缓冲 src | `0x1000_0000` | 4 KiB |
| B 的注册区域 dst | `0x2000_0000` | 8 KiB |
| B 的目的缓冲 slot | `0x2000_0800` | 4 KiB |

slot 仍跨 B 的两个 4 KiB 页，每页包含 2 KiB 目标数据。

本篇各操作作为独立实验，不是对正在执行的 MR 随意改变权限。我们按操作重新准备适用的内存授权和 QP 状态，假设两端 CPU 与 RNIC 使用普通主机内存及适用的 DMA 一致性和完成契约。

除特别说明，采用传统 InfiniBand 或 RoCE 的 RC（Reliable Connection，可靠连接）传输服务。发送工作为非 inline 且请求产生完成记录（signaled）。对照 UC 和 UD 时再说明它们的不同保证。

为便于跟踪，假设连接允许每个数据包承载至多 1 KiB 的该操作载荷。于是 4 KiB 数据可拆为四个数据包。这里只核算有效数据，不规定报头长度、ACK 数量或真实硬件的 DMA 拆分。

## 普通 RDMA Write：A 的本地完成表示什么？

A 提交一项写入工作 W0。它指定从 src 取得 4 KiB 数据，并写入 B 已授权的 slot。

A 的 RNIC 在核对本地资源之后取出数据，组织四个包 P0–P3。B 的 RNIC 根据目标 QP、远端写许可、MR 及映射处理数据，把相应载荷交给本地内存写入路径。

| 数据包 | 操作内偏移（半开区间） | B 的目标区域 | 载荷 |
| --- | --- | --- | ---: |
| P0 | 0–1024 B | 第一页的后半部 | 1 KiB |
| P1 | 1024–2048 B | 第一页的后半部 | 1 KiB |
| P2 | 2048–3072 B | 第二页的前半部 | 1 KiB |
| P3 | 3072–4096 B | 第二页的前半部 | 1 KiB |

网络分包是操作内的传输粒度。这个例子恰好每两包覆盖一个目标逻辑页，但实际网络路径 MTU、MR 页边界与 PCIe 请求边界各自独立。

### 为什么收到可靠传输确认后，还不能断言 B 的 CPU 已经可以读数据？

RC 需要使发送端知道操作的可靠传输进度。对本次写入，发送端要取得并验证满足该操作结束条件的确认，才能将它报告为成功完成。

但 B 的 RNIC 接收数据、接纳数据并承担后续执行责任，与数据已经在某个内存观察点可见，不是同一个事件。

IBTA 与 SNIA 的 2021 年公开说明专门给出这种区别：对于传统 RDMA Write，远端 HCA 可靠接纳的数据可以尚未到达远端主机内存；RDMA ACK 和发起端完成不提供普遍的额外内存放置保证。[1]

例如 B 的 RNIC 已经接纳本次操作所需的数据，却仍有向主机内存发出的写入在推进。A 可以根据传输规定收到 ACK 并取得完成记录，而 B 的消费者仍没有安全读取整个 slot 的依据。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 的 RNIC 发送四个 1 KiB 载荷包，B 的 RNIC 接纳数据并反馈可靠传输确认；本地成功 CQE 与 B 的内存放置、消费者同步属于不同的事件，可能没有固定的先后关系。](assets/m02-write-completion.svg)](assets/m02-write-completion.svg)

<figcaption>教学时序表示一种允许的逻辑依赖和观察边界，而不是所有设备的实际周期。ACK 不要求每包独立返回；B 的普通 Write 没有自动生成的接收 CQE。</figcaption>

</figure>

这里的 ACK 也是传输服务的确认，而不是网络每一跳的局部链路 ACK。两者分别维护不同的负责范围；可回顾[丢失与重传如何处理](../04-link-reliability/d02-ack-replay.md)。

A 取得本次非 inline 工作的成功 CQE 后，可以按契约确认 RNIC 对 src 的这一次使用已经结束。若没有其他使用者，A 可以复用 src。[2]

如果是一项支持 inline 的发送工作，载荷可以随描述符提交，软件成功提交返回后即可复用原始缓冲；本文的 4 KiB 示例不采用这种方式。

但是这不表示 A 已取得再次覆盖 B.slot 的许可，也不表示 B 已得到接收通知。普通 RDMA Write 不消耗 B 的 Receive 工作，不为这笔操作自动产生 B 的接收 CQE。

那么，B 怎样知道第 17 轮的 4 KiB 数据已经可以读取？

## Send/Recv：如果由 B 决定数据放在哪里

一种方式是让 B 提前为接收消息准备一项工作。B 的软件将 Receive 工作 R0 发布到 RQ，指定 slot 为本地接收区域，容量至少为 4 KiB。

A 不再提交普通 Write，而是提交一次 Send，数据仍来自 src，长度仍为 4 KiB。

| 端点 | 需要准备的资源 |
| --- | --- |
| A | 本地可读 src、对应的 lkey、SQ 上的 Send 工作 |
| B | 本地可写 slot、对应的 lkey、RQ 上可用的 Receive 工作 R0、关联的接收 CQ |

这次 A 不需要指定 B 的内存地址或 rkey。接收哪块缓冲的决定权在 B：B 的 RNIC 根据接收队列中适用的工作记录选择目的内存。

虽然数据同样由 RNIC 通过 DMA 写入 slot，但这次 B 的 RNIC 在完成相应 Receive 工作后产生接收 CQE。B 的应用可以识别完成的是 R0，再根据成功状态和实际长度处理完整消息。

因此，Send/Recv 不需要为 B.slot 额外授予 RDMA Write 远端写权限；B 的本地接收工作授权 RNIC 在本地写入相应缓冲。[2][3]

### 四个包需要四个 Receive 工作吗？

不需要。Send 表达的是一次消息操作，而不是四次彼此独立的 Send。对于本例的 RC 消息，一个匹配的 Receive 工作提供整个 4 KiB 的接收容量。

从接收队列的角度看，R0 被占用并最终完成，不是 P0、P1、P2、P3 分别消耗四个 Receive 工作。

如果 B 只有一个可用的 Receive 工作，第一条消息占用它后，后续消息就需要等待新的可用工作。即使 B 的主机还有大量空闲 DRAM，也不能代替尚未发布的 Receive 工作。

对于 RC，适用的 Send 到达但没有可用 Receive 工作时，接收方可以报告 RNR（Receiver Not Ready，接收端未准备好）。发起方依据已配置的 RNR 等待及重试规则继续尝试；重试耗尽时会报告错误。[2][4]

这是一种端点资源约束，并不等同于交换机队列拥塞或链路信用不足。普通 Write 没有上述 Receive 工作需求，但仍然可能等待其他接收端处理或缓冲资源。

## Write with Immediate：能否直接写到指定位置，同时通知 B？

Send 的优点是 B 能收到一次接收完成，但 A 不能通过 Send 的远端地址字段选择数据位置。

如果 A 已经知道目标布局，希望继续将 4 KiB 直接写入 slot，同时告诉 B 这是第 17 轮的数据，可以采用 RDMA Write with Immediate（带立即数的远端写）。

这一操作仍然使用 Write 的远端地址、rkey 和写权限完成直接数据放置。除此之外，它携带一个 32 bit 立即数，本例取值为 17，并需要 B 提前发布一个可用的 Receive 工作。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![Send 与 Write with Immediate 的比较。Send 的目的缓冲由 B 的 Receive 工作指定；Write with Immediate 由 A 指定 MR 中的 slot，另行消耗 B 的 Receive 工作，用于报告包含立即数 17 的接收完成。](assets/m02-send-vs-write-imm.svg)](assets/m02-send-vs-write-imm.svg)

<figcaption>两种操作是独立实验，均从一个可用 Receive 工作开始。Send 的载荷由接收工作选择存放位置；带立即数写入的载荷不写入通知所用 Receive 工作的普通数据缓冲。</figcaption>

</figure>

B 的 Receive 工作在这里承担通知相关的接收资源，而不是再提供一份用于容纳 4 KiB 载荷的缓冲。4 KiB 仍然写入 MR 中指定的 slot。

操作成功时，B 应确认匹配的 Receive 工作成功、完成类型为带立即数的 RDMA Write，并检查立即数有效，再取得值 17。立即数属于完成通知中可报告的元数据，不是被附加写入 slot 的四个字节。[3][5]

这也意味着，Write with Immediate 虽然保留单边写入的直接数据放置方式，但仍然会消耗一项 Receive 工作。它在 RC 中也受到可用 Receive 工作及 RNR 规则的约束。

| 操作 | B.slot 的位置由谁选？ | B 的可用 Receive 工作数（初始为 1） | B 的逐操作接收 CQE |
| --- | --- | --- | --- |
| 普通 Write | A | 1 → 1 | 无自动接收 CQE |
| Send | B | 1 → 0 | 有 |
| Write with Immediate | A | 1 → 0 | 有，包含有效的立即数 |

表中 CQE 均指成功完成的正常路径。实际可用 RQ 数还会受其他并发工作影响；读取 CQE 也不会自动补充 RQ。

## RDMA Read：谁发起操作，数据就一定从谁流出吗？

上述操作都由 A 发起，而且数据从 A 流向 B。假设这次 B 的应用希望主动选择什么时候取得 A 的数据。

仍然让 4 KiB 数据从 A.src 搬入 B.slot，但将发起操作的端点换成 B。B 提交的是一项 RDMA Read 工作。

为了完成这个实验，A 需要先准备稳定的数据，并为适用的目标 QP 及 source MR 授予远端读许可。B.slot 则需要允许 B 的 RNIC 本地写入。这些条件与前文普通 Write 的授权方向不同。

B 的 Read WQE 描述 A.src 的远端地址和 rkey，以及 B.slot 的本地地址、4 KiB 长度和 lkey。B 的 RNIC 先把读取请求送往 A。

A 的 RNIC 依据适用的端点状态、访问许可及映射，从 src 进行 DMA 读。然后把这 4 KiB 数据作为响应送回 B，再由 B 的 RNIC 通过 DMA 写入 slot。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![B 发起 RDMA Read 请求，A 的 RNIC 按远端读许可取得 A.src 数据，四个 1 KiB 载荷响应返回 B 的 RNIC 并写入 B.slot；B 获得本地 Read CQE，而 A 无逐操作接收 CQE。](assets/m02-rdma-read.svg)](assets/m02-rdma-read.svg)

<figcaption>读请求从 B 流向 A，4 KiB 有效数据仍从 A 流向 B。本文只示意数据响应的分段，不展开具体承载的头部和包序号。</figcaption>

</figure>

Write 的主要载荷位于请求方向；Read 的主要载荷位于响应方向。因此在分析有多笔操作的互连时，不能仅根据谁发起请求来判定哪个方向具有较大的带宽需求。

### Read 的完成与 Write 有什么不同？

对本次 Read，B 的 RNIC 既是请求者，也是返回数据的本地消费者接口。它必须处理完整的返回数据，在相应本地放置与传输条件满足后，才能报告成功的 Read 完成。

如果仅收到前 3 KiB，此次 4 KiB Read 尚未完成，应用不能把 slot 当作完整的新数据。

在本文的普通主机内存及 DMA 完成契约下，B 的软件取得匹配的成功 Read CQE，并满足适用的同步条件后，才可以读取整个 slot。

反过来，A 的应用不会因为 B 的这次 Read 自动获得逐操作的 CQE。A 若想复用 src，就需要另行取得读取方已经不再访问它的确认。B 的读完成与 A 对源缓冲生命周期的判断是两件事。[3][6]

### 不消耗 RQ，为什么读取仍需要在途资源？

读取请求由设备处理，并不等于它没有占用接收端资源。RNIC 必须记录在途 Read 的身份、响应进度及适用的重传状态；响应方也要有相应资源来处理读操作。

经典 RC QP 存在对 Read/Atomic 在途操作和响应方资源的配置，例如在 Verbs 中分别表示为 `max_rd_atomic` 与 `max_dest_rd_atomic`。具体上限还取决于设备能力。[4][7]

假设 B 的发起资源允许两项未完成的 Read/Atomic，而 A 在对应连接中只提供一个响应方资源。按该教学约束，B→A 方向至多可以为一项此类未完成操作保留所需的两端资源。

即使 B 的 SQ 还有足够空间提交第二项工作，也不能由此推断它能同时发出第二项操作。队列中已提交的工作数与实际在途的 Read/Atomic 数是不同指标。

## Atomic：如果需要先修改远端的一个计数器

不仅数据传输，有时两个通信端点还需要更新共享的控制状态。例如 B 维护一个计数器，A 希望把它加一，并取得更新前的值。

为此另设一个满足 8 B 自然对齐的计数器 C，与前面的 4 KiB slot 不重叠。本例初值为 10，B 为它建立允许远端 Atomic 与本地写的适用 MR，并配置 QP 访问许可。A 准备已注册且可本地写入的 8 B 对齐返回值缓冲。

A 的工作记录指定 C 的远端地址与 rkey、操作数和本地返回值缓冲的地址、长度及 lkey。

传统 RDMA Atomic 操作中的 Fetch-and-Add（取旧值并相加）请求 B 的 RNIC 对这个位置执行受支持的原子读改写：读取旧值 10，将新值 11 写回，并把旧值 10 返回给 A。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![B 的独立 64 位计数器 C 初值为 10；A 发起 Fetch-and-Add 加 1，目标端原子更新为 11，原值 10 作为结果返回 A 的 8 B 本地缓冲，A 获得成功完成。](assets/m02-atomic.svg)](assets/m02-atomic.svg)

<figcaption>原子性只作用于指定的受支持目标位置及保证范围，并非整个 4 KiB 缓冲的一次不可分割提交。</figcaption>

</figure>

另一种常见操作 Compare-and-Swap（比较并交换）先检查旧值是否等于期望值。假设 C 当前为 11，A 请求仅当它等于 10 时才改为 20，那么这次不修改 C，返回旧值 11。

比较不匹配不是传输失败。操作依照语义完成，应用可以从返回的旧值判断是否进行了替换。

Read 与 Atomic 的完成均涉及返回信息，本例的 Atomic 返回的是 8 B 旧值，而不是 4 KiB 数据。普通 Atomic 也不依赖 B 的 Receive 工作或自动产生 B 的接收 CQE。[2][5]

原子性有明确的作用范围。传统设备的原子保证不能直接扩展到由 CPU、其他 RNIC 或加速器并发访问的所有路径；必须核对设备的 Atomic 能力与系统支持范围。[5][7]

不能用一次计数器的原子更新，未经验证就推断另一个地址上的 4 KiB 数据也已经作为整体可见。

## 一条本地完成记录究竟证明了什么？

到目前为止，我们一直假定传统 RC 以及支持相应操作的端点。它不等同于所有 RDMA 传输服务。

### 传输服务不同，同样叫 Send 的工作也不同

经典 IB Verbs 中有以下三种常见服务。表格只比较这三种服务，不列其他类型和扩展；具体操作仍受设备能力与权限限制。[2][3][8]

| 操作或属性 | RC（可靠连接） | UC（不可靠连接） | UD（不可靠数据报） |
| --- | --- | --- | --- |
| Send / Send with Immediate | 支持 | 支持 | 支持 |
| Write / Write with Immediate | 支持 | 支持 | 不支持 |
| Read | 支持 | 不支持 | 不支持 |
| 传统 Fetch-and-Add / Compare-and-Swap | 支持时可用 | 不支持 | 不支持 |
| 传输服务保证 | 连接上的可靠有序传输 | 有连接，不保证可靠交付 | 数据报，不保证交付或顺序 |
| 发送成功完成的边界 | 满足相应可靠传输操作的完成条件 | 本地发送工作按服务契约完成，不证明对端交付 | 本地发送工作按服务契约完成，不证明对端交付 |

RC 需要对应的可靠传输反馈。如果重试条件无法满足，RC 也会产生错误，而不是无条件保证操作最终成功。

UC 和 UD 的发送完成不能证明远端已收到消息。UD 的单条消息还需要满足其数据报的路径 MTU 容量；不能直接把本例四个传输单元组成的 4 KiB RC 消息当成一条同配置的 UD 消息。

后面讨论 InfiniBand、RoCE 时再分析它们如何实际传递这些操作。其他 RDMA 承载的完成和排序保证也必须按自身规范解释。例如 iWARP 的 RDMAP 由 RFC 5040 定义，其普通 Send/Write 在发起端完成并不保证数据已交付到远端缓冲。[9]

### CQE 是什么事件，而不是哪一种通用保证？

对端点软件来说，CQE 提供适用工作的操作标识与状态。中断、CQ 事件或主动轮询只是取得完成信息的不同路径，不能用单独一次唤醒代替匹配的成功完成记录。[5][10]

本例所有 SQ 发送工作均请求报告成功完成。实际设备还支持 unsignaled 工作；软件不能把 CQE 数量当作已提交操作总数，也不能仅凭缺少某项单独的 CQE 判断它未完成。

在适用的同一 QP 有序退役契约下，后续成功的 signaled 完成可以帮助软件确认此前 unsignaled 工作的退役，并且仍需检查错误。另一条 QP 的完成不能作为这种依据。

错误 CQE 同样需要处理：失败时不能把长度、立即数等字段当作有效结果。取得错误记录不表示产生了正确数据，也不能证明远端完全没有产生副作用。例如 RC 操作的反馈超时之前，远端可能已经接纳或放置部分或全部数据。

应用不能直接把任何失败的 Read 缓冲当作新数据使用，也不能无条件重发一次可能已经改变远端状态的 Atomic。应该根据错误类别、队列状态和应用契约处理恢复，待资源确实停止被设备使用后再回收。

## B 什么时候才可以读取 slot，又什么时候可以交还？

现在使用前文 B 能获得接收通知的 Write with Immediate，将第 17 轮数据写入 slot。A 的发送完成和 B 的接收完成各自对应不同的工作。

假设 B 使用普通 CPU 可访问的主机内存，平台及 provider 对此缓冲提供适用的 DMA 一致性、排序与接收完成契约。

B 在取得匹配的成功接收 CQE、识别本轮的通知，并履行这些契约后才能使用完整的 slot。如果负责轮询的线程与实际消费的线程不同，还需要在两者之间进行适当的同步及所有权交接。

这样可以分离两条彼此独立的资源生命周期：

- 对 A.src：本地成功发送完成以及其他使用者结束后，可以复用源缓冲。
- 对 B.slot：B 首先确认交付与可见性，再使用数据，最后把可覆盖的权限交回 A。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![一次带立即数写入之后，A 根据本地成功 CQE 释放源数据，而 B 根据相应接收 CQE 与可见性同步开始消费，消费完毕后另行归还 slot 的应用级使用许可。](assets/m02-buffer-lifecycle.svg)](assets/m02-buffer-lifecycle.svg)

<figcaption>发送方和接收方各自观察自己的完成事件，不要求两条 CQE 被软件观察的先后顺序固定。应用层 slot 使用许可与硬件的 Receive 工作供给是两个独立状态。</figcaption>

</figure>

假设 B 仅提供一个 slot。A 得到它的使用许可后开始第 17 轮，应用层可用目标缓冲数由 1 变成 0。

即使 A 已取得成功 CQE、自己的 src 可以准备第 18 轮，B.slot 的可用数仍然是 0。只有 B 消费结束，经过应用定义的交接把许可归还 A，目标缓冲才重新可用。

类似地，B 重新提交 Receive 工作，就可以补充通知队列容量，但不等于当前 slot 已被消费完毕。正常的下一轮 Write with Immediate 同时需要适用的 Receive 工作和应用级目标缓冲许可。

这与[运行时怎样管理 Buffer 生命周期](../../compiler-runtime/06-execution-runtime/f03-runtime-buffer-management.md#ownership-and-last-use)中的结论一致：谁最后使用资源，必须依据实际依赖和完成契约确定，而不是根据提交位置或单个通知推测。

### 能否先普通 Write，再发送一个通知？

可以采用符合传输服务排序规则的通知协议。例如传统 RC 中，在同一适用 QP 上按规定先执行 Write，再执行 Send，B 依据后续 Send 的成功接收完成及相应内存可见性契约来判断之前的数据可用。[1][6]

但把数据操作和通知随意放在两个独立 QP 上，就不能直接使用同一队列的顺序保证。例如通知可能先被 B 观察到，而此前数据操作仍在另一个 QP 上推进。

同样，队列提交顺序、完成顺序和所有访存请求的实际发生顺序不是同一个概念。应用需要等待相应工作完成，或者使用传输服务明确提供的依赖机制。

例如传统 RC 的发送 Fence 约束适用工作与同一 SQ 中此前 Read/Atomic 的完成关系；它并不是跨 QP 的全局屏障，也不能替代 CPU 的内存屏障或设备缓存同步。[2][5]

### 内存可见性还取决于什么？

平台支持 DMA 一致性，并不表示任意多地址访问都有相同的可见顺序。如[一致性、内存顺序与 I/O](../07-coherent-interconnect/g04-coherence-ordering-and-io.md)所述，缓存一致性、顺序及完成是不同的契约。

有些 MR 允许放宽网络写到内存的顺序。例如 Verbs 的 Relaxed Ordering 属性允许写入较早或较晚到达内存，重叠的连续远端写不能再依赖常规写后写顺序。

该属性不应改变相应完成契约所定义的数据可见性，但不能把这种保证扩大为任意观察者都已看到数据，也不能将其视为持久化完成。[11]

如果 slot 位于加速器内存，CPU 取得 RNIC 的 CQE 不足以证明另一个正在运行的设备消费者可以安全访问。还要检查设备互连路径、DMA 写的可见范围以及平台定义的同步方式。[12]

后续会专门分析加速器内存与 RNIC 之间的真实数据通路。这里也不讨论持久内存的特殊 Flush 操作；它们需要适用的能力、权限和明确的放置保证，不能从普通 Write 的 CQE 推导。

## 回到最初的问题

| 操作 | 主要数据方向（本例） | 远端是否需要逐操作 Receive 工作？ | 成功时谁获得逐操作完成？ |
| --- | --- | --- | --- |
| Send | A → B，4 KiB | 是 | A：发送 CQE；B：接收 CQE |
| Write | A → B，4 KiB | 否 | A：写入 CQE |
| Write with Immediate | A → B，4 KiB | 是，用于通知 | A：写入 CQE；B：带立即数接收 CQE |
| Read（B 发起） | A → B，4 KiB | 否 | B：读取 CQE |
| Atomic（A 发起） | B → A，8 B 旧值；B 更新计数器 | 否 | A：Atomic CQE |

表格以本文 signaled 的传统 RC 正常路径为前提。资源授权、操作支持、完整传输、完成状态以及内存可见性仍需按具体条件验证。

RDMA 的工作完成有明确的观察者和保证范围。要从一次成功通信推进到整个应用任务，仍需要回答：哪一端确认了什么，哪个消费者可以使用数据，何时可以将资源交给下一次工作？

掌握这些边界后，接下来才能分析 InfiniBand 专用 Fabric 怎样转发 RDMA 操作，以及端点、交换机和链路资源怎样共同维持传输进度。

## 参考资料

1. [IBTA: InfiniBand Architecture Specification](https://infinibandta.org/ibta-specification/)（规范入口，完整现行规范访问条件有限）；[IBTA/SNIA: InfiniBand-RoCE RDMA Specification Update, SDC 2021](https://www.snia.org/sites/default/files/2025-05/SNIA-SDC21-Douglas-InfiniBand-RoCE%2520RDMA%2520Specification%2520Update.pdf#page=9)（第 9 页讨论传统 Write ACK 与远端内存放置的边界）。
2. [rdma-core: ibv_post_send(3)](https://man7.org/linux/man-pages/man3/ibv_post_send.3.html)、[ibv_post_recv(3)](https://man7.org/linux/man-pages/man3/ibv_post_recv.3.html)（操作支持矩阵、工作提交及缓冲生命周期）。
3. [NVIDIA RDMA Aware Networks Programming User Manual, v1.7](https://docs.nvidia.com/rdma-aware-networks-programming-user-manual-1-7.pdf)，第 3 章（消息操作、Read/Write、传输模式、CQ 与接收请求）。
4. [rdma-core: ibv_modify_qp(3)](https://man7.org/linux/man-pages/man3/ibv_modify_qp.3.html)（访问许可、QP 状态、Read/Atomic 资源及 RNR 配置）。
5. [rdma-core: ibv_wr_flush(3)](https://man7.org/linux/man-pages/man3/ibv_wr_flush.3.html)、[ibv_poll_cq(3)](https://man7.org/linux/man-pages/man3/ibv_poll_cq.3.html)（操作、原子范围、完成字段与失败状态）。
6. 经典 InfiniBand 传输与应用同步参考：IBTA Vol. 1 Release 1.2.1，§9.5、§9.7（历史版；本文采用传统 RC 概念，现行协议及可选扩展需按具体版本核查）；[IETF RFC 8166, §2.3.2](https://www.rfc-editor.org/rfc/rfc8166.html#section-2.3.2)（RPC-over-RDMA 中适用的 RDMA 操作和排序契约）。
7. [rdma-core: ibv_query_device(3)](https://man7.org/linux/man-pages/man3/ibv_query_device.3.html)（设备能力与 Read/Atomic 资源上限）。
8. [IETF RFC 4392: IP over InfiniBand (IPoIB) Architecture](https://www.rfc-editor.org/rfc/rfc4392.html)（InfiniBand 服务类型及差异）。
9. [IETF RFC 5040: A Remote Direct Memory Access Protocol Specification, §5.5](https://www.rfc-editor.org/rfc/rfc5040.html#section-5.5)（iWARP 的 RDMAP 顺序及完成）。
10. [rdma-core: ibv_req_notify_cq(3)](https://man7.org/linux/man-pages/man3/ibv_req_notify_cq.3.html)（完成事件与队列通知）。
11. [rdma-core: ibv_reg_mr(3)](https://man7.org/linux/man-pages/man3/ibv_reg_mr.3.html)（MR 许可、Relaxed Ordering 与可选 Flush 权限）。
12. [NVIDIA CUDA: GPUDirect RDMA — Synchronization and Memory Ordering](https://docs.nvidia.com/cuda/gpudirect-rdma/index.html#synchronization-and-memory-ordering)（加速器内存路径与消费者同步边界）。

上一篇：[为什么网卡可以直接访问应用程序的内存？](m01-rdma-resources.md)

下一篇：[InfiniBand 怎样通过专用 Fabric 传输 RDMA 操作？](m03-infiniband-fabric.md)

返回 [RDMA 与高性能网络传输](README.md)。
