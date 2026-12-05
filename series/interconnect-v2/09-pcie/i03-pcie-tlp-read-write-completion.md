# 为什么 PCIe 读取需要 Completion，而普通写入通常不需要？

在[BAR 与地址路由](i02-pcie-address-windows-bar.md)中，主机 H 已经能够访问加速卡 A 的 SRAM。CPU 从 BAR0 内偏移 `0x120` 读取 4 B，经过主机桥转换，PCIe Request 的目标地址为 `0x8000_0120`，对应卡内地址 `0x4000_0120`。

假设该位置原来保存整数 42。H 先读取 42，再把同一个位置更新为 43。两笔操作经过相同的 Switch 和链路，它们的通信过程会有什么区别？

在熟悉的 [AXI4 读写事务](../06-soc-interconnect/f02-axi-five-channel-transactions.md)中，读和写分别有 R 与 B 返回通道。但是普通 PCIe Memory Write 不会收到一笔对应的事务完成包。这是否意味着写操作不可靠，或者写请求发出就已经完成？

本文沿用单根双卡系统、PCIe 4.0 Non-Flit Mode，以及已经建立的地址映射。先只观察单笔访问，不考虑并发、出错重传及性能配置。包字段、路径和数据均为教学示例。

## 需要放进 PCIe 请求中的信息是什么？

对于一笔读取，H 至少需要说明目标是什么、要读取多少数据，以及如何将取得的数据还给这次请求。对于写入，还要提供准备写入的值。

PCIe 将这类事务信息封装成**事务层包（Transaction Layer Packet，TLP）**，交给后续的路径和链路机制传输。

以传统 Non-Flit 格式为例，普通 TLP 包含 Header（包头），并根据包类型携带 Data Payload（数据载荷）。还可能包含可选前缀及端到端校验等字段。以下基本算例没有启用这些可选组成部分。

包头告诉接收方这个包是什么，后续字段应如何解释。例如，一个表示内存读取的 TLP 只有访问要求，不携带 H 尚未取得的数据。

### 怎样表示对 A 的 4 B 读取和写入？

沿用上一节的 32 位 SRAM 字。假设它支持自然对齐的 32 位读写，字节顺序及有效字节意义由设备接口约定，本例访问全部四个字节。

传统内存请求的目标地址字段有两种基本格式：PCIe 目标地址低于 4 GiB 时使用 32 位地址格式，即 3 DW 包头；更高的地址使用 64 位地址格式，即 4 DW 包头。一个 DW（Double Word）等于 4 B。

尽管本例 CPU 的 Host PA 为 `0x4_8000_0120`，主机桥转换后的 PCIe 地址却低于 4 GiB。因此，这次访问使用 3 DW（12 B）包头，不需要 4 DW。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![对照同址的 MRd 与 MWr：MRd 的 3 DW 包头携带地址 0x8000_0120、Requester ID 0x0008、Tag 0x12、Length=1、First BE=1111、Last BE=0000，但没有数据载荷；MWr 的 3 DW 包头之后携带 4 B 的 43，不等待对应事务 Completion。](assets/pcie-read-write-tlp.svg)](assets/pcie-read-write-tlp.svg)

<figcaption>两种请求的基本 TLP 组成。图为字段意义及长度示意，不是完整的逐位包头布局；未计入可选字段、链路层保护及物理传输开销。</figcaption>

</figure>

下面列出这两种类型需要理解的字段。为了把观察重点放在访问语义上，暂不讨论 Traffic Class、属性和扩展能力；假设采用普通默认属性。

| 字段 | Memory Read（MRd） | Memory Write（MWr） |
| --- | --- | --- |
| Fmt（格式，3 bit） | `000`：3 DW 头，无数据 | `010`：3 DW 头，有数据 |
| Type（类型，5 bit） | `00000` | `00000` |
| 目标 PCIe 地址 | `0x8000_0120` | `0x8000_0120` |
| Length | 1 DW | 1 DW |
| First DW Byte Enable | `1111` | `1111` |
| Last DW Byte Enable | `0000` | `0000` |
| 数据载荷 | 无 | 4 B，值为 `0x0000_002B`（43） |

Fmt 和 Type **组合**决定具体 TLP 类型。这里两笔事务的 Type 编码相同，Fmt 区分有无数据。不能只看 Type 就断定它是读还是写。

Length=1 表示请求涉及一个 DW。它对于 MRd 表示需要读取的范围，而不是说已经有 4 B 数据放在请求包中。

Byte Enable 指定首尾 DW 中哪些字节有效。本例只访问一个 DW，其四个字节都有效，First BE=`1111`；不存在另一个末尾 DW，Last BE=`0000`。Last BE 为 0 并不表示最后一个字节不参与访问。

真实内存请求的地址、长度和字节使能还要满足相应的协议约束。本文只使用自然对齐的 4 B 操作，之后再扩展到多 DW 及分段访问。

## 请求发出后，怎样把 42 还给原来的读取？

假设 H 通过 RC 发起这笔读取。沿用原来的配置树：

- 主机侧经过 Root Port `00:01.0`、Switch USP `01:00.0` 和 DSP A `02:01.0`。
- A 的 Endpoint Function 为 `03:00.0`。
- 本次访问只经过 RP 至 USP、DSP A 至 EP A 两条物理链路，不经过 B 的分支。

这里引入两种事务角色：

- **Requester（请求者）**发起访问，并在需要响应时等待对应的返回。
- **Completer（完成者）**处理需要返回的请求，并按协议提供 Completion。

两者描述某笔事务中的职责，不是器件的永久身份。以后 A 主动读取主机内存时，A 也可以成为 Requester。

### 为什么请求需要携带 Requester ID 和 Tag？

如果只发送目标地址，那么 Switch 知道怎样让 MRd 到达 A。然而 A 取得 42 后，还需要知道将数据送给谁、这份数据属于哪笔读取。

Requester ID 用于标识请求者。在本例的传统 BDF 编码中，假设主机侧采用 `00:01.0` 作为 Requester ID。Bus 00、Device 01、Function 0 分别占 8、5、3 位，编码得到 `0x0008`。

这是教学设定，不代表所有平台的 RC 发起请求时都使用 RP 自己的 BDF。真实主机侧请求身份由平台实现决定。

仅凭 Requester ID 仍可能无法区分同一请求者的多笔读取。因此，请求者先分配一个 **Tag（事务标签）**，本例选择 `0x12`，并保留一条在途记录。

| 记录项目 | 本例内容 |
| --- | --- |
| Requester ID | `0x0008` |
| Tag | `0x12` |
| 请求的起始 PCIe 地址 | `0x8000_0120` |
| 所需有效数据 | 4 B |
| 状态 | 等待读返回 |

这与[共同基础中的在途匹配](../01-foundations/a03-concurrent-transactions.md)相同。目标地址选择资源，而 Requester ID 与 Tag 组成事务身份，用于匹配需要返回的访问。标签并不要求在整个 PCIe 系统中全局唯一。

这里假设只发出一笔读取。虽然传统 PCIe 根据能力和配置支持不同的 Tag 位数，但 `0x12` 在基本 Tag 范围内即可表示；先不讨论能同时分配多少个标签。

## 一笔读取完整经历哪些可观察事件？

H 发送带有上述地址、长度及请求身份的 MRd。Switch 接收后按地址窗口将请求送往 A，与[上一篇的 BAR 译码](i02-pcie-address-windows-bar.md)一致。

A 判断目标地址命中 BAR0，取得窗口内偏移 `0x120`，并将其转换为卡内地址 `0x4000_0120`。卡内 SRAM 控制器读取对应内容，向 PCIe 控制器交付 42。

假设这次读取成功，A 将数据与必要的请求身份、状态一起放入 **Completion with Data（CplD，带数据完成包）**。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![MRd 从主机经 Switch 进入 EP A，按 BAR 偏移访问片内 SRAM 得到42；CplD 携带 Completer ID 0x0300、Requester ID 0x0008、Tag 0x12、SC、Byte Count 4、Lower Address 0x20 和4 B数据，经 Switch 按请求者ID回到主机。](assets/pcie-read-completion-path.svg)](assets/pcie-read-completion-path.svg)

<figcaption>蓝色为 MRd 请求，绿色为 CplD 返回。去程主要按目标地址路由；返回按请求者 ID 路由。在此树状系统中路径经过相同的两条外部链路，但不要求交换机为每笔事务记录去程路径。</figcaption>

</figure>

返回的 CplD 同样是一个 TLP。这里它使用 3 DW 包头与 1 DW 数据。

| 字段 | 本例的 CplD | 作用 |
| --- | --- | --- |
| Fmt / Type | `010` / `01010` | 3 DW 包头、有数据的 Completion。 |
| Completer ID | `0x0300` | 表示本例由 A 的 Function `03:00.0` 返回。 |
| Requester ID | `0x0008` | 将返回送往原请求者。 |
| Tag | `0x12` | 关联原读取的在途记录。 |
| Completion Status | SC（Successful Completion） | 表示成功状态。 |
| Length | 1 DW | 这一个返回包的 Data Payload 长度。 |
| Byte Count | 4 B | 本例读取尚需完成的字节总数，含本次返回。 |
| Lower Address | `0x20` | 本次数据的起始字节地址低 7 位。 |
| Data | `0x0000_002A` | 取得的 4 B 数据，数值为 42。 |

Lower Address 可以从本例的读取起始字节地址复算：`0x8000_0120` 的低 7 位为 `0x20`。返回包不需要重新携带整个原始目标地址。

对于更大的读取，Completion 可能分成多个带数据的包。Byte Count 表达的是包括本次返回在内的剩余所需字节数，而 Length 描述当前包的数据 DW 数，两者并不总是等价。

这里所有 4 B 都在一个成功 CplD 中返回，暂不需要分段重组。

### 为什么返回路径不用再按 SRAM 地址寻找主机？

目标地址 `0x8000_0120` 会指向 A，而不是请求者。所以返回 Completion 主要依靠 Requester ID 选择目标路径，沿桥配置的总线编号范围转发。

Broadcom PEX 8664 的公开器件手册便给出了透明交换机的这种软件模型：Memory Request 依据 Base/Limit 窗口转发，Completion 依据配置的总线编号进行路由。

在本例唯一的树状路径上，返回沿 DSP A、USP、RP 到达主机。这种 ID 路由与原请求的地址路由是两个问题，不要求 Switch 针对每笔读保存一个端到端的返回路径表。

Requester 接收到返回后，还必须用在途记录检查身份、状态及数据完整性。只有正确匹配并取得全部所需数据，本例这笔读取才成功完成。随后主机侧接口才能把 42 交给 CPU。

例如 AMD PCIe Gen4 Integrated Block（PG213）的 Requester Completion 接口会提供返回身份、字节数、地址与终止状态，供用户逻辑处理待完成的请求。其接口 Descriptor 不是线上 TLP 的逐位布局；两者不能混用。

## 普通写入为什么不需要一个与 CplD 对应的返回？

现在假设上面的读取已经完成。H 要把 42 更新为 43，即向同一 PCIe 地址 `0x8000_0120` 写入 `0x0000_002B`。

与读取不同，H 在发送请求时已经掌握要交付的数据。A 收到请求后，命中相同的 BAR，取得相同的片内地址，将 43 写入 SRAM。

协议可以选择在每次写入之后也返回成功或失败状态。但是对通常的 Memory Write，PCIe 采用了不同的事务契约：

- **Non-Posted（NP）请求**需要对应的事务 Completion。例如普通 Memory Read。
- **Posted（P）请求**不要求为该请求返回常规的事务 Completion。例如普通 Memory Write。

Posted Write 因而不需要在 Requester 端为每笔写保留等待 Completion 的读式事务记录。其包头仍具有相应字段位置，普通写的 Tag 字段不提供这类待返回事务的匹配语义。

这减少了返回流量与等待端到端响应所需的状态。在满足缓冲资源、流控和排序条件时，源端可以继续提交后续访问，不必先等待这次写得到逐笔事务应答。

可以只按事务层的基本包头和有效载荷复算上述两个成功操作的传输量：

| 操作 | 去程 TLP | 回程事务 TLP | 两条链路的合计 TLP 字节·跳 |
| --- | ---: | ---: | ---: |
| 读 4 B | MRd：12 B | CplD：16 B | 2 × (12 + 16) = 56 B·hop |
| 写 4 B | MWr：16 B | 无对应 Cpl | 2 × 16 = 32 B·hop |

两次地址路由都经过两条外部链路。表中只计基本 TLP 字节，不含链路 ACK、LCRC、序号、定界、编码、空闲或重传等开销，因此不能直接用它计算实际链路带宽或事务时间。

普通写没有 Completion 是 PCIe 选择的协议语义，而不是写入数据不需要目标正确服务。下一步要理解的是：没有这类返回，可靠传输和软件观察怎样成立？

## 没有事务 Completion，就意味着没有确认吗？

这里需要回到[链路层确认与重放](../04-link-reliability/d02-ack-replay.md)的共同机制。事务从主机到 A 要经过两个独立的物理链路，每条链路都要把数据可靠地交给下一跳。

在本例的传统 PCIe Non-Flit Mode，Data Link Layer 使用链路序号、LCRC、ACK/NAK 以及重放机制。合法的 ACK 通过 DLLP（Data Link Layer Packet，数据链路层包）传递。

ACK 作用于相邻的发送和接收端口。收到某一跳的 ACK 表明对应传输已在该链路得到确认，可以按链路规则推进重放状态；这不是目标的事务完成响应。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![一次 Posted MWr：主机发出写43的TLP，Switch 接收、确认、继续转发，EP A 接收、确认并进行片内写入，SRAM 更新为43。两条链路分别有局部 ACK，但没有对应写事务的 Completion。](assets/pcie-posted-write-events.svg)](assets/pcie-posted-write-events.svg)

<figcaption>这是一个无错情况下的事件顺序示例，不规定 ACK 的发送时刻、时延或与目标服务的固定先后。ACK 可能累计确认多个 TLP；最后更新 SRAM 仍取决于设备内部的服务。</figcaption>

</figure>

例如沿一次写入观察以下事件：

| 观察点 | 此时能确认什么？ |
| --- | --- |
| RC 接纳 CPU 的写访问 | 请求进入主机侧的继续处理路径。 |
| RP 收到 RP–USP 链路对 MWr 的 ACK | Switch 已在相邻链路确认接收该包，不保证 A 已收到。 |
| DSP A 收到 DSP A–EP A 链路对 MWr 的 ACK | A 已在该链路确认接收该包，不保证 SRAM 已更新。 |
| A 内部的写操作按本例契约提交 | SRAM 中的值变为 43。 |

最后一个事件并不会令 A 为这次普通 MWr 生成一个 Completion TLP。

若这张卡使用 AXI 访存接口，PCIe Controller 可以发出片内 AXI Write，并取得 B 响应来处理本地服务及错误。片内 B 响应属于 AXI 事务，不意味着必须把它转换成一个返回给主机的 PCIe 写 Completion。

类似地，对于读操作，主机侧收到第一跳 ACK 时仍需保留等待 CplD 的在途记录。只有完成所需的事务返回，才满足读的成功完成条件。

链路确认、接收空间许可和事务返回具有独立的状态和资源。后面的多笔事务及链路恢复文章会逐步展开 Credit、Replay 和资源回收，以及 Non-Flit 与 Flit Mode 的差异。

### 如果软件想确认写已经到达设备怎么办？

Posted 写可能在主机或网络中继续推进，因此软件看到 MMIO 写调用返回，并不一定表示设备内部的目标已经更新。

例如 Linux 的设备 I/O 文档说明，在确实需要确认 posted 写到达设备的场景，可以按平台规定读取同一设备的合适寄存器，以便利用适用的写后读排序关系。

在本例，如果软件使用正确的 I/O 访问接口、读写处于适用的排序条件、A 按规定提供 SRAM 访问语义，且没有其他写入者，则后续读取相同位置可以观察到 43。

但这个读回自身是一笔新的 Non-Posted 事务。它不能为原来的 MWr 生成一个本来没有的 Completion，也不能保证任何设备内部异步任务已经结束。并非任意读地址或任意顺序都能充当通用屏障。

## 哪些 PCIe 操作属于不同的请求类别？

到这里，读写的比较已经给出了 P、NP 和 Completion 的区别。可以用前两篇的配置访问进一步检验这个分类。

还记得为设备设置 BAR 时，主机发出的是 Configuration Write，而不是普通 Memory Write。它同样携带写入数据，却需要事务 Completion。

因此，是否携带 Data Payload 并不能独立决定一个请求是 Posted 还是 Non-Posted。类别由 PCIe 定义的操作语义决定。

| PCIe 4.0 传统事务 | 类别 | 成功时的事务返回 |
| --- | --- | --- |
| 普通 Memory Write（MWr） | P | 无对应 Completion。 |
| 普通 Memory Read（MRd） | NP | 带数据的 CplD，可分成多个返回。 |
| Configuration Read | NP | CplD，携带配置读取结果。 |
| Configuration Write | NP | 无数据的 Completion，即 Cpl。 |
| I/O Read / I/O Write（若平台支持传统 I/O 空间） | NP | 读有数据，写无数据。 |
| AtomicOp（若相应能力与路径支持） | NP | 带数据的完成响应，语义不同于普通写。 |
| Message / Message with Data（Msg / MsgD） | P | 无对应常规事务 Completion；具体消息协议可能约定其他响应。 |

Completion 本身是 NP 请求的返回，属于单独的 C 类，不是第三种业务请求。三类在后续流控中还各自拥有相应的资源约束。

Message TLP 可携带事件、管理或错误等信息，并按具体消息定义选择路由形式。例如一些错误报告消息会送往 Root Complex。

需要特别注意，MSI 和 MSI-X 虽然名称里含有 Message，但其在 PCIe 链路上的通知使用向特定地址发起的 Memory Write，并不等于 Msg 类型的 TLP。

这部分只建立事务类别的基本认知；中断与 DMA 的完整路径留到设备数据搬运的文章。

## 如果读请求不能成功完成，Requester 会看到什么？

在 BAR 路由的算例中，一个 PCIe 地址可能进入 A 分支的桥窗口，却不属于 A 的 BAR。即便物理链路送到了包，接收方也可能无法提供请求所需的服务。

对于需要 Completion 的请求，协议定义了完成状态。下面区分三种常见的返回结果及配置访问的暂态情况。

| 状态或观察 | 含义 |
| --- | --- |
| SC（Successful Completion） | 该完成包报告成功；整笔读仍需收齐所需数据。 |
| UR（Unsupported Request） | 请求在相应条件下不被支持，例如无法由合法目标处理。 |
| CA（Completer Abort） | Completer 按协议报告无法完成该请求并中止。 |
| CRS（Configuration Request Retry Status） | 配置访问特有的暂时未就绪状态，可由主机按相应机制处理；不是普通 Memory Read 的状态。 |
| Completion Timeout | 请求者在适用的时间窗口内未获得所需的完成响应，并非收到某个 Completion Status。 |

例如普通 MRd 正常取得 42 时是带数据的 CplD。如果该请求被以 UR 或 CA 终止，返回的是无数据载荷的错误 Cpl，而不是 CplD。不能把它当作一个值为 0 或全 1 的成功 SRAM 读取。

一个错误状态无法单独证明故障发生在物理链路、地址窗口或设备内部。若没有完整返回，更需要检查请求及返回路径、设备状态与适用的超时条件。

普通 posted Memory Write 发生错误时，也不因为它没有对应 Cpl 就意味着错误消失。PCIe 提供适用的错误记录及报告路径；具体行为取决于错误类别、协议状态与平台配置。链路异常恢复将在后面单独讨论。

## 设备报告软件任务完成，是不是也是一个 PCIe Completion？

回到更接近加速卡用途的场景。软件可能通过 MMIO 写一个 Doorbell（门铃）寄存器，通知设备有一份已经准备好的任务。

假设设备接口约定这项任务执行后产生结果，并在一条软件可观察的完成队列中发布完成记录 CQE（Completion Queue Entry）。

门铃写是普通 Posted MMIO Write。主机可以提交它，而无需等待一个对应的事务 Completion。即使这个写请求已经可靠到达设备，也只能说明相关通知已进入设备规定的控制路径。

设备还可能需要读取描述符、获取输入、执行计算、写回结果。做完这些工作之后，设备才能按任务接口约定发布完成记录。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![门铃 MWr、链路 ACK、设备实际执行、发布CQE与主机观察任务完成是不同的阶段；若设备使用 Posted MWr 写回 CQE，该TLP也没有对应常规事务Completion。读事务则以完整成功CplD完成。](assets/pcie-completion-boundaries.svg)](assets/pcie-completion-boundaries.svg)

<figcaption>设备任务的教学流程。链路 ACK、PCIe Completion 和设备定义的完成记录关注不同对象；并不要求每种设备均使用完成队列或通过同一种方式通知主机。</figcaption>

</figure>

| 观察层次 | 对应对象 | 需要等待的条件 |
| --- | --- | --- |
| 链路层 ACK | 一跳传输 | 相邻接收端确认接收对应传输。 |
| PCIe 事务 Completion | 一笔 Non-Posted 请求 | 取得对应的完整返回，且检查成功或规定的结束状态。 |
| 设备任务完成 | 一项软件提交的工作 | 设备实际执行到约定完成点，并按接口发布状态。 |
| 结果可用 | 后续消费者 | 确认正确的完成状态，并满足数据可见性与资源交接条件。 |

CQE 是软件与设备约定的数据结构，不是 PCIe 的 Cpl 或 CplD。设备可能正是用一笔或多笔普通 Memory Write 把 CQE 写入主机内存。

驱动怎样提交命令及判断队列完成，见[设备命令提交](../../compiler-runtime/05-device-driver/e03-command-submission.md#doorbell-and-publication)和[完成与错误处理](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md#output-visibility)。此处只说明它们与底层 PCIe 事务的关系。

## 接下来怎么读

回到开始的问题：MRd 只携带读取要求，所以请求者需要等待对应的数据返回。普通 MWr 的数据随请求去程，PCIe 为其定义了 Posted 语义，不返回逐笔的事务 Completion。两种操作仍然需要正确转发、链路交付和目标服务。

读的 Requester ID 和 Tag 关联返回与在途记录，写的 Posted 语义减少等待事务回复的资源，却需要后续的顺序及可观察状态来建立正确使用数据的条件。

下一篇[《多笔 PCIe 事务同时在途时，怎样进行控制？》](i04-pcie-ordering-and-credit.md)将重新初始化教学算例，把这次 4 B 读取扩展成多笔同时在途的访问。请求和响应可能变大、拆分或等待：系统怎样限制未完成请求数量、匹配多个 Completion，并在有限资源下保持正确推进？

- [上一篇：CPU 访问一个 BAR 地址时，请求怎样找到设备？](i02-pcie-address-windows-bar.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- [一笔事务为什么要拆成多个传输单元？](../01-foundations/a04-transfer-granularity.md)与[下一跳没有空间时，发送方怎样知道？](../03-routing-and-flow-control/c03-credit-backpressure.md)为之后的分段及流控提供共同机制。
- [一笔 AXI 事务怎样穿过片上 NoC？](../06-soc-interconnect/f05-axi-noc-network-interface.md)可对照不同局部接口标识及网络承载。

## 参考资料

- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0（2017）](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)：第 2 章 Transaction Layer，基本 TLP、Fmt/Type、Request/Completion 及事务身份。本文限定传统 Non-Flit 与普通内存读写。
- PCI-SIG，[Unordered I/O for Improving Performance（2024）](https://pcisig.com/sites/default/files/2026-01/PCI-SIG%20Unordered%20IO%20Webinar_Rev4_FINAL.pdf#page=9)：第 9–10 页回顾传统 P/NP/C 分类、写入观察和顺序问题；后续 UIO 新事务不属于本文的 PCIe 4.0 算例。
- AMD，[PG054：Basic TLP Transmit Operation](https://docs.amd.com/r/en-US/pcie_7x/Basic-TLP-Transmit-Operation)：传统 TLP 的 3 DW / 4 DW 及有无载荷实例。
- AMD，PCIe Gen4 Integrated Block（PG213）：[Requester Request Descriptor Formats](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Requester-Request-Descriptor-Formats)、[Completer Completion Descriptor Format](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Completer-Completion-Descriptor-Format)、[Requester Completion Descriptor Format](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Requester-Completion-Descriptor-Format)、[Completions with Error Status](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Completions-with-Error-Status-UR-and-CA)：请求身份、字节数、Lower Address、Tag、完成状态及错误返回的具体 IP 实现；接口 Descriptor 不等同于协议线上的字段布局。
- AMD，[UG1085：Configuration Request Retry Status](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Configuration-Request-Retry-Status)：配置访问暂未就绪及主机侧处理实例。
- Broadcom / PLX，[PEX 8664-AA Data Book v1.5 §4.7（2013）](https://docs.broadcom.com/doc/PEX_8664-AA_Data_Book_v1.5_25Jan13.pdf#page=121)：透明交换机的地址及 Completion ID 路由实例，产品为 Gen2。
- Altera，[P-Tile Avalon Streaming IP：Data Link Layer Overview](https://docs.altera.com/r/docs/683059/25.3/p-tile-avalon-streaming-ip-for-pci-express-user-guide/data-link-layer-overview?contentId=J5UuDi292_eViu_XAD~UDw)：传统数据链路层确认、序号和重放。
- Linux，[Bus-Independent Device Accesses](https://docs.kernel.org/driver-api/device-io.html)、[PCI Host Controller Drivers](https://docs.kernel.org/PCI/controller/pci-controller-drivers.html)、[PCIe AER](https://docs.kernel.org/PCI/pcieaer-howto.html)：posted MMIO 写入观察边界、MSI/MSI-X 的写通知及错误报告。
- 既有 Wiki：[一次 PCIe 读取：TLP、链路确认与 Completion](../../interconnect/PCIE/02-link-transaction-basics/tlp-dllp-completion-basics.md)、[Posted、Non-Posted 与排序](../../interconnect/PCIE/02-link-transaction-basics/posted-nonposted-completion-ordering.md)、[UR、CA 与 Timeout](../../interconnect/PCIE/05-performance-debug/common-failures-ur-ca-timeout.md)、[PCIe 到 AXI/NoC 的事务边界](../../interconnect/PCIE/06-workloads-case-studies/pcie-vs-axi-noc-boundary.md)。
