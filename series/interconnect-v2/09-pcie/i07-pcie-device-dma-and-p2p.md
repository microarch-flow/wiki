# PCIe 设备怎样在主机内存和其他设备之间搬运数据？

此前，主机通过 PCIe Switch 访问加速卡 A 的寄存器和 SRAM。每次读取时，主机侧产生 Memory Read，A 再把数据作为 Completion 返回。

现在假设 A 要处理主机内存中的 512 B 数据。如果仍由 CPU 逐个搬运这些数据，就需要 CPU 参与大量数据访问。计算完成后把结果写回主机，也会遇到同样的问题。

更常见的方式是让 CPU 只提交一项搬运工作，A 自己产生访存请求。如果数据还需要交给另一张加速卡 B，能否直接利用两张卡之间的 Switch，而不经过主机内存？

本文沿用同一 Gen4 Non-Flit 双卡拓扑，追踪一次搬运从提交、发起 PCIe 事务、存储访问到消费者可以使用数据的过程。

## 设备主动搬运数据，谁是 Requester？

在[设备寄存器读写](i03-pcie-tlp-read-write-completion.md)的例子中，主机是 Requester，EP A 是接收请求的设备。

但 PCIe Endpoint 不只可以接收请求。如果设备具备发起事务的能力，并已获准使用相关资源，它也可以作为 Requester 发出 Memory Read 或 Memory Write。

设备内部的 DMA（Direct Memory Access，直接内存访问）引擎可以承担这样的访存工作。它根据任务的地址和长度产生读写请求，不需要 CPU 为每个数据项执行 Load/Store。

[计算微架构中的 DMA 引擎](../../microarchitecture-v2/05-data-movement/e01-dma-task-and-address-generation.md)已经讨论过地址生成、片内数据路径及搬运状态。这里重点观察这些请求进入 PCIe 接口后怎样进行系统间的交换。

还是使用两张卡：

| 组件 | BDF | 本文使用的身份与接口 |
| --- | --- | --- |
| 主机 Root Port | `00:01.0` | 经 x16 链路连接 Switch 的 USP |
| Switch DSP A / DSP B | `02:01.0` / `02:02.0` | 分别经 x8 链路连接两张卡 |
| EP A | `03:00.0` | 设备 Requester ID `0x0300` |
| EP B | `04:00.0` | 设备 Requester ID `0x0400` |

对于这类设备主动发起的普通 Memory Request，软件需要依据设备和平台的要求完成 DMA 初始化，并启用适用的 Bus Master Enable（BME）。

这与此前的 Memory Space Enable（MSE）不同：MSE 允许设备响应相应的 Memory BAR 访问，BME 则允许 Function 发起适用的请求。打开 BME 不等于自动获得所有内存的访问权限，也不表示 DMA 任务已准备好。

## 为什么不能把 CPU 指针直接放进 DMA 描述符？

假设进程准备好一块 512 B 输入数据。为了与[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)的算例衔接，采用以下教学映射。

| 区域 | CPU VA | Host PA | EP A 使用的 DMA 地址 |
| --- | --- | --- | --- |
| 源缓冲 S，512 B | `0x0040_3000` | `0x0000_1000` | `0x3000_0000` |
| 目的缓冲 D，512 B | `0x0040_4000` | `0x0000_6000` | `0x3000_1000` |

这些是不同访问者所看到的地址。两块缓冲分别由 CPU 页表映射，设备则使用系统为该 Function 建立的 DMA 映射。

本例假设 DMA 地址是 IOVA（I/O Virtual Address）。IOMMU 使用 EP A 的请求来源身份和适用的上下文，将相应 IOVA 翻译到实际主机物理地址，并检查访问权限。

源缓冲允许 EP A 读取，目的缓冲允许 EP A 写入。CPU 页表中的普通用户指针并不能直接决定这两种设备权限。

假设 S/D 使用流式 DMA 映射。在 Linux DMA API 中，S 对应 DMA_TO_DEVICE，D 对应 DMA_FROM_DEVICE：方向指数据的流动而非请求的发出方向。驱动必须确认映射成功并使用返回的 DMA 地址。

搬运期间，缓冲及其后备存储必须保持有效，例如按需固定用户页。但固定页面本身并不会产生 DMA 地址。

在其他合法平台上，DMA 地址可能具有与 Host PA 相同的数值，也可能经过不同的总线地址映射。应以系统映射接口返回的地址及长度为准，而不是假设存在某个固定的数字关系。

### DMA 地址与 BAR 地址是不是同一种地址？

还记得 A 的 BAR0 吗？此前已经为其分配 PCIe 地址范围 `0x8000_0000–0x8000_FFFF`，在卡内映射至起点 `0x4000_0000`。

现在为教学设备增加一个 Doorbell 寄存器，位于 BAR0 内偏移 `0x108`。它与前面已定义的版本寄存器及 SRAM 字不重叠。

采用此前的非恒等主机桥映射，CPU 对该寄存器的访问通过 Host PA `0x4_8000_0108` 转换成 PCIe Memory Write 地址 `0x8000_0108`。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![CPU VA 0x00403000 与 EP A 的 DMA IOVA 0x30000000 经过各自翻译指向同一主机内存缓冲 PA 0x1000；CPU 对 Doorbell 的 MMIO 则经过主机桥映射至 0x80000108 和卡内 0x40000108。](assets/pcie-dma-address-views.svg)](assets/pcie-dma-address-views.svg)

<figcaption>DMA 地址及 BAR 地址承担不同职责。图中的地址与映射均为教学假设，映射不会自动复制数据。</figcaption>

</figure>

Doorbell 的目的地是设备内部控制接口，DMA 源缓冲的目的地是主机内存。这两笔访问即使都以 Memory Request 表示，方向、地址解释和资源生命周期也不同。

## CPU 怎样只提交一项搬运工作？

单有一个 DMA 地址还不足以开始工作。A 的引擎需要知道读取多少数据、将数据放到哪里，以及怎样报告完成。

为了观察 PCIe 路径，假设 A 支持一种简单的主机内存描述符队列。驱动已经配置好一个提交队列 SQ（Submission Queue）和一个完成队列 CQ（Completion Queue），两者均采用适用的一致性 DMA 映射。

| 主机内存中的队列 | EP A 可用的 DMA 地址 |
| --- | --- |
| SQ，命令记录 | `0x3000_2000` |
| CQ，完成记录 | `0x3000_3000` |

本次提交一条 32 B 的假想描述符，其中关键字段为：

| 字段 | 教学取值 |
| --- | --- |
| 操作 | Host-to-Device：H2D |
| 主机源 DMA 地址 | `0x3000_0000` |
| 卡内目的地址 | `0x4000_0200` |
| 长度 | 512 B |
| 任务标识 | `T0` |

描述符布局和 Doorbell 协议是设备设计的一部分，不是 PCIe 规范规定的统一格式。这里让卡内目的地址对应 A 的 BAR0 内偏移 `0x200` 开始的 SRAM 区，沿用此前的 512 B 连续存储区。

### 先发布描述符，再通知设备

CPU 填好源缓冲，先依照映射契约完成 CPU→设备的同步及使用权交接，再提交命令。设备拥有此载荷缓冲期间，CPU 不能擅自改写它。

CPU 将描述符写入 SQ，按照适用的共享内存及设备接口顺序发布新的队列状态，然后通过 MMIO 对 Doorbell 写入新提交位置。

设备收到 Doorbell 后，才知道有工作可以提取。它作为 Requester 向主机中的 SQ 地址发出 MRd，取得描述符的返回数据，再解析任务内容。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![主机准备映射，写入 32B 描述符并按顺序发布 SQ，写 BAR0+0x108 Doorbell；EP A 发起描述符 MRd、接收 CplD，执行 512B 搬运，发布 CQE，再由 MSI-X 提示驱动，或由驱动轮询 CQ。](assets/pcie-dma-submission-lifecycle.svg)](assets/pcie-dma-submission-lifecycle.svg)

<figcaption>命令与结果记录位于主机内存，通知经过设备 MMIO 或中断接口。图表示逻辑依赖而非规定格式或固定时序。</figcaption>

</figure>

如果描述符内容尚未对设备可见，Doorbell 就已经到达，设备可能读取到不完整的命令。即使 SQ 采用一致性 DMA 内存，仍需遵循生产者和消费者的发布顺序。

例如采用所有权位的一致性 SQ：驱动填完描述符字段，使用适用的 DMA 写屏障（如 Linux dma_wmb），再发布所有权，随后通过有序的 MMIO 访问接口写 Doorbell。

DMA 内存屏障与 MMIO 访问接口分别承担相应的顺序职责；不能把任意一次普通内存写和 MMIO 写当成天然有序。

主机发出的 Doorbell 通常是 Posted Memory Write。CPU 的写指令返回并不表示设备已经取到了描述符，更不表示 512 B 数据已经搬完。

有的设备不使用主机内存 SQ，而是通过寄存器直接接收源、目的和长度。只要接口约定完整，两种方式都可以启动 DMA。具体命令提交及队列管理可阅读[驱动怎样告诉设备有一项工作需要执行？](../../compiler-runtime/05-device-driver/e03-command-submission.md)。

## 数据从主机流向设备，为什么是设备发出的 Read？

EP A 解析了描述符。它要从主机源缓冲 S 获取 512 B，放入卡内 SRAM。

这次发起 PCIe 请求的是 EP A，而不是 CPU。数据从主机到设备，Memory Read 请求却从设备向主机发送。

沿用此前的传输参数：MPS=128 B，MRRS=512 B。假设本例 RC 的 RCB 为 128 B，读请求起始地址和长度满足自然对齐及 4 KiB 边界要求。

EP A 允许发出一笔 512 B MRd。因为本例 DMA 地址低于 4 GiB，采用传统 Non-Flit 的 3 DW 请求头。

| MRd 字段 | 取值 |
| --- | --- |
| Address | `0x3000_0000` |
| Length | 128 DW（512 B） |
| Requester ID | `0x0300` |
| Tag | `0x21`（EP A 自行分配的教学 Tag） |
| First / Last DW Byte Enable | 均为 `1111b` |

该地址不属于 Switch 下行设备 BAR 窗口。根据本例已配置的桥路径及策略，请求经 DSP A、USP 到达 RP/RC。

主机侧翻译与访问保护通过后，存储系统提供有效数据。完成读取的 RC 侧产生 Completion，原 Requester ID 仍是 `0x0300`。其 Completer ID 由主机平台的实际实现决定。

假设 RC 选择将数据拆成四个 128 B CplD：

| CplD | 原读请求地址范围（IOVA） | Byte Count | Lower Address | Length |
| --- | --- | ---: | --- | ---: |
| C0 | `0x3000_0000–0x3000_007F` | 512 | `0x00` | 32 DW |
| C1 | `0x3000_0080–0x3000_00FF` | 384 | `0x00` | 32 DW |
| C2 | `0x3000_0100–0x3000_017F` | 256 | `0x00` | 32 DW |
| C3 | `0x3000_0180–0x3000_01FF` | 128 | `0x00` | 32 DW |

表中的完整地址范围是便于核对的数据位置，而非 CplD 携带的完整目的地址字段。四个 CplD 都使用原请求的 Tag `0x21` 和 Requester ID。

实际合法分段还取决于请求和完成端的能力及规则；四个 128 B CplD 是本例的明确选择，而不是任何 512 B 读都只有这一个划分方案。

Switch 根据 CplD 中的 Requester ID 将其路由到 A 分支。EP A 中保存原请求的发起记录，因此能够把 C0 至 C3 的数据与原地址及本地目的位置关联。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![EP A 主动发一笔 512B MRd，主机返回四个 128B CplD；EP A 将结果写入卡内 0x40000200。反向搬运时，EP A 从卡内取数并向主机 0x30001000 起发四个 128B MWr。](assets/pcie-dma-host-read-write.svg)](assets/pcie-dma-host-read-write.svg)

<figcaption>H2D 与 D2H 两个独立的教学搬运。读请求与读数据方向相反，普通写请求携带数据。只统计载荷事务，不计控制、链路封装及通知开销。</figcaption>

</figure>

当四个 CplD 均正确收齐，EP A 可以结束该 Memory Read 的事务记录。但搬运任务还需要保证全部 512 B 写入正确的卡内位置，并满足本地消费者的使用条件。

### 多发几个读请求有什么作用？

一笔 512 B Read 需要等待主机侧服务和返回。仅增加链路宽度，并不会消除这段往返等待。

要持续利用带宽，DMA 引擎可以对不同数据块同时保留多个未完成读请求。它需要相应的 Tag、接收空间和本地写入能力。

本例中，一个无数据 MRd 在每跳需要 1 NPH Credit。四个返回片在有限信用的 Switch 接收端累计需要 4 CplH 和 32 CplD，分片可随空间回收逐步发送。

普通 Endpoint 接收 Completion 时按传统 PCIe 规则通告无限的 Completion Credit，但物理存储并非无限。EP A 仍必须为已发出的请求保证合法 Completion 的接收能力。

此前已经推导过：若完整 512 B 请求的平均 RTT 为 1 µs，目标有效吞吐为 12.8 GB/s，平均至少需要 25 笔读取在途。这是给定条件下的必要窗口，而不是有 25 个 Tag 就一定达到目标吞吐。

DMA 引擎如何维护这些任务记录及进行片内搬运，可结合[多笔请求及响应匹配](../../microarchitecture-v2/05-data-movement/e02-outstanding-requests-and-completion.md)阅读。

## 数据从设备写回主机，为什么不需要普通 Completion？

现在假设 EP A 已完成前面的工作，卡内 `0x4000_0200–0x4000_03FF` 保存准备写回的 512 B 结果。

驱动提交另一条搬运任务，将数据送至主机目的缓冲 D（DMA 地址 `0x3000_1000`）。在本例的 MPS=128 B 条件下，A 的 DMA 引擎生成四笔 Posted Memory Write：

| MWr | DMA 地址 | 数据量 |
| --- | --- | ---: |
| W0 | `0x3000_1000` | 128 B |
| W1 | `0x3000_1080` | 128 B |
| W2 | `0x3000_1100` | 128 B |
| W3 | `0x3000_1180` | 128 B |

四笔都有 3 DW 基本头和数据载荷。每笔在发送路径上需要相应的 1 PH 与 8 PD Credit，不占用需要等待正常 Memory Read Completion 的 Tag 槽。

这些写沿 DSP A 和 USP 向主机发送。经过适用的设备地址翻译及写入权限检查后，到达主机内存访问路径。

这里的关键是：普通 Memory Write 是 Posted。不存在四个面向这四笔写的普通成功 Completion。

但 DMA 引擎仍然需要处理本地取数、DMA 事务的交付和可能的错误，并按照设备定义的契约报告任务状态。

以 AMD PG195 的公开 DMA IP 为例，H2C 通道发出 PCIe 读请求并将返回数据送入片内接口；C2H 通道则读取片内数据并形成 PCIe 写请求。该产品文档还区分片内 DMA 请求交付与外部软件观察到的完成。

### 两种搬运究竟占用多少链路？

本例仅统计普通基本 TLP 的头与载荷，不包括前缀、ECRC、数据链路封装、控制包、描述符和完成通知。

| 512 B 搬运 | EP A→主机方向（每跳） | 主机→EP A 方向（每跳） | 两条外部 Link 合计 |
| --- | ---: | ---: | ---: |
| H2D（EP A 发 Read） | 12 B | 4×140=560 B | 1,144 B·hop |
| D2H（EP A 发 Write） | 4×140=560 B | 0 B | 1,120 B·hop |

两种搬运的有效载荷都为 512 B，分别沿两条外部链路到达目标。表中的 B·hop 为基本 TLP 字节数乘以实际经过的链路数之和。

这不能用来直接判断二者的实测延迟。H2D 的读取还依赖往返时间和在途窗口；D2H 的写入则受设备取数、Posted Credit、写入路径及完成契约等条件限制。

## 如何判断主机真的可以消费 DMA 写回的结果？

假设 EP A 已把四笔写请求交给 PCIe 控制器。此时主机能不能直接使用缓冲 D？

不能仅凭这一事实判断。写请求可能仍在 Switch 的队列中，也可能已经到达主机但尚未符合 CPU 的使用条件。

这就是为什么除了 PCIe 的逐跳确认，还需要设备和驱动之间的任务完成协议。

### Completion Queue 与 PCIe Completion 有什么区别？

在本例中，设备的完成队列 CQ 位于已映射的主机内存。A 按任务协议写入 Completion Queue Entry（CQE），例如本次任务标识、已完成的字节数、状态和有效标记。

CQE 是设备与软件约定的记录，通常也可以通过一笔或多笔 Posted MWr 写入主机内存。它不是 PCIe Transaction Layer 中用于回答 Memory Read 的 Cpl/CplD。

设备必须按接口规定使结果数据、完成记录及其发布状态满足相应的顺序与可见性条件。不应把任意一个内部 DMA 计数器清零当成软件可以读取结果的依据。

### MSI/MSI-X 为什么只是通知？

CPU 可以轮询 CQ，但在没有工作时不断读取会消耗处理时间。设备也可以用 MSI（Message Signaled Interrupt）或 MSI-X 通知 CPU。

操作系统配置相应的中断地址和消息数据后，设备发出一笔写向该地址的 PCIe Memory Write。平台的中断控制路径将其转化为 CPU 可处理的中断事件。

注意，MSI/MSI-X 的事务形式是 Memory Write，并非 Message TLP。在 MSI-X 中，设备可以使用多个独立配置的中断向量，便于将不同队列的通知分配给不同处理路径。

本例假设设备在结果写之后按约定发布 CQE，再发送 MSI-X，相关写采用适用的默认 PCIe 排序条件（同一 Requester、TC0，未放宽相关排序）。

在这些条件下，通知不能越过受排序约束的先前写入。但这不是消息携带了任务结果，也不保证其他无关设备的所有数据已经可见。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![EP A 发结果 MWr、按任务契约发布 CQE 再发 MSI-X；链路 ACK 只确认本跳。软件通过中断或轮询取得完成记录，核对状态，完成适用 DMA 映射同步与所有权交接后才消费输出。](assets/pcie-dma-completion-boundaries.svg)](assets/pcie-dma-completion-boundaries.svg)

<figcaption>任务完成与数据可消费存在设备契约、PCIe 排序和共享内存同步三个层次。图不是适用于任意设备的固定时序。</figcaption>

</figure>

驱动收到中断后仍需读取完成队列、确认任务身份及状态；中断可能合并多个任务，也可能由其他事件触发。轮询同样必须观察正确的队列发布状态。

驱动观察到新的有效记录时，需要按照队列契约执行适用的读取顺序（如 Linux dma_rmb）后再读取其他字段；消费后公布归还位置，设备才能复用该 CQ 槽。

对本例流式映射的载荷缓冲，要在设备不再访问且任务状态满足契约后，按 DMA API 进行 CPU 同步或解除映射，再交给 CPU 使用；不代表每个平台都需要软件手工维护 Cache。

一致性的完成队列不会自动使另一个载荷缓冲获得一致性。DMA 缓冲的具体缓存维护规则由存储及驱动接口确定，可阅读[内存顺序与 I/O 一致性](../07-coherent-interconnect/g04-coherence-ordering-and-io.md)和[完成与异常处理](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md)。

| 观察事件 | 该事件足以说明什么 |
| --- | --- |
| 某一链路收到 ACK | 该跳对应的可靠传输得到确认 |
| MRd 收齐有效 CplD | 这笔 PCIe 读获得全部返回数据 |
| 设备发布成功 CQE | 满足设备定义的任务完成条件 |
| CPU 收到 MSI-X | 有需要检查的通知事件 |
| 任务成功、可见性及所有权条件满足 | 相应 CPU 或设备消费者可以使用数据 |

这些条件可能紧密衔接，但不应互相替代。

## 两张加速卡能否不经过主机内存直接交换数据？

假设 EP A 的 512 B 结果不仅需要主机使用，还需要交给 EP B。

一条可行的系统路径是先让 A 通过 DMA 写入主机目的缓冲 D，再由 B 从同一物理缓冲读取。但由此前的[Switch 转发原理](i06-pcie-switch-architecture.md)，两张卡通过同一个 Switch 也可能直接通信。

这类访问称为 Peer-to-Peer（P2P），即由 PCIe 设备主动访问另一设备向系统提供的可用资源。P2P 不意味着引擎采用全新的 TLP 类型，而是改变了 Requester 与目标资源之间的路径。

### 首先确定什么是可访问的 Peer 内存

我们为教学卡 B 增加一段支持 P2P 的 512 B SRAM 区，位于 BAR0 偏移 `0x200–0x3FF`。对应 PCIe 总线地址为：

`0x8010_0200–0x8010_03FF`

A 的相同偏移区域也假设由设备明确导出，可作为另一轮 P2P 读取的源。

这些是设备允许用于数据交换的区域，不意味着整个 BAR 都是可以任意读写的普通内存。BAR 可能包含控制寄存器及具有副作用的地址。

假设驱动与平台已经为相应发起设备建立合法的 Peer 访问映射，其 DMA 地址在本例中恰好等于上述 PCIe 总线地址。实际映射需由平台和驱动接口确认，不能直接复用 CPU 的 MMIO 地址或主机 RAM 的 IOVA。

### Push：A 主动写入 B

EP A 已有 512 B 数据。它根据搬运命令从本地 SRAM 取数，以 Requester ID `0x0300` 发出四笔 128 B MWr。

这四笔写的目的地址依次为 `0x8010_0200`、`0x8010_0280`、`0x8010_0300`、`0x8010_0380`。

在允许本地直接转发的条件下，DSP A 接收这些 TLP，Switch 依据 B 的桥窗口选择 DSP B，EP B 接纳对应的写入。RP–USP 的上行链路无需承载这部分载荷。

### Pull：B 主动读取 A

同一块数据也可以由 B 主动获取。假设 B 获得合法的 A 资源映射，使用地址 `0x8000_0200` 发出一笔 512 B MRd。

此时请求者改为 EP B（Requester ID `0x0400`），例如使用自己的 Tag `0x31`。读请求沿 B 分支转向 A 分支。

A 读取自身的 SRAM，假设应答为四个 128 B CplD，返回时携带 B 的 Requester ID 和原 Tag。Switch 依 ID 路由发回 B，再由 B 写入本地目的区域。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![两卡 P2P 的两种任务：Push 由 A 以四个 128B MWr 写到 B 导出的 BAR 内存窗口；Pull 则由 B 发 512B MRd 读取 A 的导出窗口，A 回四个 CplD 给 B。两者有效数据都从 A 到 B，但请求者不同。](assets/pcie-p2p-push-pull.svg)](assets/pcie-p2p-push-pull.svg)

<figcaption>假设设备、资源映射、路由政策与平台均支持直接 P2P。两种机制中的数据方向相同，控制职责、发起方向及完成条件却不同。</figcaption>

</figure>

在 Push 情形中，A 不能因收到本跳 ACK 就认定 B 的计算单元可消费数据。B 必须依据设备定义的同步和可见性机制获知输入已经就绪。

在 Pull 情形中，B 可以观察自己发出的 Read 是否收齐全部数据，但仍需满足本地存储写入及计算任务的依赖关系。两种方式都需要明确生产者与消费者的交接协议。

例如 NVIDIA 的 GPUDirect RDMA 文档指出，外部设备与 GPU 内存直接交换数据时，GPU 消费者看到数据的条件还取决于相应软件及设备同步契约。直接到达 PCIe 目标并不自动建立对所有执行单元的可见性保证。

## 为什么连接在同一个 Switch 下仍不一定能做 P2P？

前面的本地转发模型只说明存在可行的交换路径。真实平台需要满足多个独立条件。

| 条件 | 需要确认的问题 |
| --- | --- |
| 设备与资源 | 目标设备是否导出可供对端使用的内存，发起设备是否具备适用 DMA 能力？ |
| 地址与权限 | 发起设备是否获得合法的资源映射和访问许可？ |
| PCIe 路由 | 两端是否在支持的层次与路径中，桥窗口及访问控制是否允许预期转发？ |
| 生命周期 | 在还有请求或消费者引用时，缓冲是否一直有效？ |
| 可见性 | 数据到达后，消费者能否按照相应契约观察完整的新数据？ |

例如 ACS（Access Control Services）可以按平台配置对访问进行隔离和重定向。即使两个 Endpoint 在同一颗 Switch 下，也可能不允许在下行端口之间进行直接交换。

如果事务被重定向至 Root Complex，平台还需要支持相应的向下转发。PCIe 并未给跨独立 PCIe 层次域的任意事务规定一种总能工作的转发路径。

这也是 Linux PCI P2PDMA 文档强调拓扑评估和驱动协作的原因。物理连通只是前提之一，并不替代平台授权和资源管理。

另外，如果直接转发路径不经过位于主机侧的 IOMMU，不能假设普通主机内存地址翻译和权限检查必然作用在该路径上。Peer 资源的映射和隔离必须符合系统的实际组织。

某些平台和设备支持 ATS（Address Translation Services）等扩展，可以在受管理的条件下利用地址翻译服务。它并不自动赋予对任意资源的访问权；多上下文和这些扩展后续再讨论。

## 直接 P2P 一定比经主机内存中转快两倍吗？

我们用同一 512 B 数据块比较两条路径。仍假设 Gen4 Non-Flit、MPS=128 B、MRRS=512 B、低于 4 GiB 的合法 DMA 地址，以及读返回分成四个 128 B CplD。

第一种路径是 A Push 到 B。有效数据经过 A–DSP A 和 DSP B–B 两条外部链路。

第二种路径是 A 先向主机缓冲 D 写入 512 B，在正确的完成与所有权交接之后，B 向主机发一笔 512 B MRd。B 也要获得对 D 的读权限，其独立 DMA 映射可用 0x3100_1000 指向同一主机 PA 0x0000_6000。

回到实际通过的链路，逐条统计数据量：

| 指标 | A Push 直接 P2P | A 写主机、B 读主机 |
| --- | ---: | ---: |
| 有效载荷 B·hop | 512×2=1,024 | 512×4=2,048 |
| 基本 TLP B·hop | 2×560=1,120 | 2×560+2×572=2,264 |
| RP–USP 上行基本 TLP | 0 B | 572 B（560 B 写+12 B 读请求） |
| RP–USP 下行基本 TLP | 0 B | 560 B（读返回） |
| 主机内存的载荷访问 | 无 | 512 B 写、512 B 读 |

主机中转需要软件明确选择两段搬运与交接；Switch 不会自动把一笔不支持的 P2P 事务改写成这种路径。

表中不统计任何命令、完成通知、链路层或其他控制流量。主机仍可能参与两种路径的资源准备与任务调度；直接 P2P 只是减少了指定载荷的数据搬运路径。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![直接 Push 的载荷经过两段外部链路，1,024 B·hop、1,120 基本 TLP B·hop；主机中转先写再读，经过四段链路，2,048 B·hop、2,264 基本 TLP B·hop，上行链路承载两方向的不同流量。](assets/pcie-p2p-direct-vs-staged.svg)](assets/pcie-p2p-direct-vs-staged.svg)

<figcaption>这是系统内部路径和载荷移动成本的对照，不是延迟或性能实测。基础拓扑及包长相同，只改变搬运路径和请求发起方式。</figcaption>

</figure>

如果改用 B Pull 直接读取 A，基本 TLP 流量变为 2×(12+560)=1,144 B·hop，载荷移动量仍是 1,024 B·hop。

直接路径减少了主机内存访问和上行链路载荷，但不能由此断言实际搬运时间必然减半。两条物理链路是全双工的，分块中转也可能流水推进；端点存储带宽、在途请求、内部 Fabric 及同步开销都会影响性能。

回顾[Switch 容量模型](i06-pcie-switch-architecture.md)，本例 x8 每个方向仅扣编码的上限约为 15.754 GB/s；按 128 B 数据和 12 B 头折算，忽略其余开销的数据上界约为 14.40 GB/s。

这个上界对于本地直连分支同样适用。P2P 的收益在于去除某些路径和资源竞争，而不是改变每条链路的物理线速。

### 载荷经过的链路少了一半，哪一段先空出来？ {#p2p-bounds}

先只问连续传送许多独立的 512 B 数据块时，能否排除某个吞吐目标。沿用前表的包长，允许不同块流水推进。假设 A 和 B 都用 Gen4 x8，Switch 连主机用 x16，且已确认[平台允许本地 P2P 转发](https://docs.kernel.org/driver-api/pci/p2pdma.html)。

每秒送 2,500 万块，相当于 12.8 GB/s 有效载荷。每个方向分别乘以它为一块数据承载的基本 TLP 字节数，就得到下表。GB 取十进制。

| 链路方向 | 本地 Push | 主机中转 |
| --- | ---: | ---: |
| A 发往 Switch | 14.0 GB/s | 14.0 GB/s |
| Switch 发往 B | 14.0 GB/s | 14.0 GB/s |
| B 发往 Switch 的读请求 | 0 | 0.3 GB/s |
| Switch 发往主机 | 0 | 14.3 GB/s |
| 主机发往 Switch | 0 | 14.0 GB/s |

例如中转时，A 的 560 B 写入和 B 的 12 B 读请求都要向主机走。每秒就是 572 B × 2,500 万 = 14.3 GB。反向的 560 B 读返回另占一个方向。x16 的单向编码后容量约 31.51 GB/s，当前表中两种做法都先接近卡侧 x8 的上限。

现在只把主机链路降到 Gen4 x4。每方向只剩约 7.88 GB/s。中转路径每交付 512 B，往主机方向至少要送 572 B，载荷速率因此至多约 **7.05 GB/s**。本地 Push 的这批载荷仍不走主机链路。此时两条路径才出现了明显不同的带宽上界。

真实链路还有其他开销。这项计算可以排除降宽后中转达到 12.8 GB/s 的可能，却不能证明直接传输就能达到目标。更不能用持续吞吐代替单块延迟。验证时应分别记录每个端口的收发量、协商宽度和 B 真正可用数据的时刻。

## 为什么任务结束前不能解除 DMA 映射？

只要设备仍可能发出新的请求、收到尚在途的返回或写入目的缓冲，涉及的地址映射和存储就必须有效。

对 MRd 而言，UR、CA 或 Completion Timeout 可能使请求进入异常处理而不是获得成功数据。对于 Posted Write，途中失败也不会自动产生一个与每笔写对应的错误返回。

有了[AER、链路隔离与重放](i05-pcie-link-lifecycle-and-reliability.md)，仍需要由设备和驱动协作，确认任务状态、停止或隔离相关访问，并处置未完成记录。不能在超时之时立即假定再无请求到达。

尤其是 P2P，一个缓冲还可能被另一个设备或其后续任务引用。提供资源的设备被移除或地址发生改变之前，需要依据平台和驱动的契约结束这些引用，并完成必要的映射撤销。

具体怎样管理命令、缓冲引用和异步消费者，属于[运行时缓冲区管理](../../compiler-runtime/06-execution-runtime/f03-runtime-buffer-management.md)的范围。

## 回到整个 PCIe 系统

现在我们已经能够从主机初始化设备，经过 BAR 下发控制，再让设备自主发起数据事务。

一个 DMA 任务不是 PCIe 的一种特殊包。它可能对应描述符读取、若干 Memory Read 与 Completion、Posted Memory Write，以及完成队列更新和中断通知。

一颗 Switch 对这些 TLP 仍按目的地址、ID 或相应消息规则转发。它并不需要知道这是神经网络权重加载、NVMe 访问还是其他搬运任务；但多笔业务的流量、排序与资源竞争决定了任务实际如何推进。

当一张卡还需要同时服务多个进程、虚拟机或主机时，只按一个 Function 的 Requester ID 建立资源关系已经不能描述所有情况。下一篇[《一个 PCIe 设备怎样服务多个执行上下文或主机？》](i08-pcie-virtualization-and-multi-host.md)将继续讨论多执行上下文和多主机组织。

## 相关阅读与参考资料

- [上一篇：PCIe Switch 怎样同时接收和转发多个端口的 TLP？](i06-pcie-switch-architecture.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)：事务格式、Completion、排序、流控、ACS 与中断相关规范。
- Linux，[Dynamic DMA Mapping Guide](https://docs.kernel.org/core-api/dma-api-howto.html)、[PCI Support Library](https://docs.kernel.org/PCI/pci.html)：DMA 地址、映射方向、同步及 Bus Master 初始化；[Memory Barriers](https://docs.kernel.org/core-api/wrappers/memory-barriers.html)、[Device I/O](https://docs.kernel.org/driver-api/device-io.html)：共享数据发布、MMIO 和顺序边界。
- Linux，[The MSI Driver Guide HOWTO](https://docs.kernel.org/PCI/msi-howto.html)：MSI/MSI-X 的写入通知、排序和向量；[PCI Peer-to-Peer DMA Support](https://docs.kernel.org/driver-api/pci/p2pdma.html)：资源提供者、合法映射、拓扑及生命周期。
- AMD，[DMA/Bridge Subsystem for PCI Express：Descriptors](https://docs.amd.com/r/en-US/pg195-pcie-dma/Descriptors)、[H2C Channel](https://docs.amd.com/r/en-US/pg195-pcie-dma/H2C-Channel)、[C2H Channel](https://docs.amd.com/r/en-US/pg195-pcie-dma/C2H-Channel)：实际 DMA IP 的描述符、读请求、返回数据和写请求通道。[PG347：Completion Queue](https://docs.amd.com/r/3.0-English/pg347-cpm-dma-bridge/Completion-Queue?contentId=cVdNDUh0vFqpLEc5lWoypA) 是具体的主机完成队列实现。另见 [PG213：Read Completion Boundary](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Read-Completion-Boundary)。
- NVIDIA，[GPUDirect RDMA Documentation](https://docs.nvidia.com/cuda/gpudirect-rdma/index.html)：特定 GPU 与 Peer 设备直接数据交换的条件、地址映射及同步约束；产品限制不应推广为所有 PCIe 平台的统一要求。
- 既有 Wiki：[设备 DMA 读写路径](../../interconnect/PCIE/04-data-path-dma-interrupts/device-dma-read-write-flow.md)、[主机缓冲与可见性](../../interconnect/PCIE/04-data-path-dma-interrupts/host-memory-pinned-buffer-visibility.md)、[提交队列、Doorbell 与完成通知](../../interconnect/PCIE/04-data-path-dma-interrupts/queues-doorbells-completions-msix.md)、[P2P 与拓扑条件](../../interconnect/PCIE/07-advanced-topics/p2p-switch-topology-constraints.md)。
