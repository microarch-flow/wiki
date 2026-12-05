# PCIe 链路怎样建立，传输出错后又怎样恢复？

在[多笔 PCIe 事务的推进过程中](i04-pcie-ordering-and-credit.md)，主机可以向加速卡 A 发出一笔 512 B 读取。A 通过 Switch 返回四个 128 B 的 CplD；每条链路根据自己的 Credit 决定能否发送。

但这些过程有一个共同前提：链路已经能够正常工作。

现在让系统从刚上电的状态开始。加速卡 A 与 Switch 的下行端口之间有八条 Lane，为什么插入卡后不能立刻传 TLP？在已经运行的链路上，若 CplD 中的一个 bit 发生错误，哪一级负责恢复？如果链路失效，主机还能依赖原来的在途请求吗？

本文沿用双卡系统，重点观察 DSP A（`02:01.0`）与 EP A（`03:00.0`）之间的一条链路。先以 PCIe 4.0 Non-Flit Mode 为基础，再对照 PCIe 6.0 Flit Mode。

## 一条 PCIe 链路怎样从上电进入工作状态？

回顾[设备发现与枚举](i01-pcie-topology-and-enumeration.md)：主机通过已经能够传输配置请求的链路发现下游 Function，而不是先分配 BDF 再决定物理连接是否存在。

上电时，两端需要满足各自的平台电源、时钟和复位条件。八条 Lane 的电气连接存在，并不意味着双方已经确认能采用八条 Lane、同一个速率和正确的接收排列。

PCIe 使用 **LTSSM（Link Training and Status State Machine，链路训练与状态机）**组织链路建立、工作和状态变化。我们看其中与本例关系最密切的几个状态。

| 状态 | 这一步主要解决什么问题？ |
| --- | --- |
| Detect | 检测相连 Lane 的对端接收器是否存在。 |
| Polling | 在检测到的 Lane 上交换训练序列，使接收端能够识别信号及训练信息。 |
| Configuration | 确立共同的 Link、有效 Lane、编号及宽度等组织。 |
| L0 | 物理层进入正常传输状态。 |
| Recovery | 在需要时恢复接收锁定、重新训练、改变速率或执行适用的均衡流程。 |

Detect 在物理层进行接收端检测，而不是读取对方的 Vendor ID。Polling 和 Configuration 利用协议规定的训练序列建立双方一致的连接方式。

这些序列包括 TS1、TS2（Training Sequence Ordered Sets）。它们携带训练所需的信息，例如 Link/Lane 编号、支持的速率及控制信息等，不是软件发出的 Memory Read 或 Configuration TLP。

起初训练中的编号可用 PAD 表示尚未确定；后续训练确认的 Link/Lane 编号不是系统枚举所分配的 BDF。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![DSP A 与 EP A 从Detect到Polling、Configuration，在2.5GT/s建立共同Lane组织，随后经Recovery改变速率、执行适用均衡，最终假设在16GT/s x8进入L0；数据链路层仍需建立信用状态，再进入正常业务观察边界。](assets/pcie-link-training-lifecycle.svg)](assets/pcie-link-training-lifecycle.svg)

<figcaption>省略子状态和定时要求的成功训练示例。物理层训练、数据链路层初始化以及后续软件配置是不同的条件，不代表严格固定的串行时序或所有设备只能按箭头所示路径运行。</figcaption>

</figure>

普通 PCIe 4.0 链路初始训练从 2.5 GT/s 开始。若双方和平台配置允许，再通过速率变化及 Recovery 等适用流程，达到更高速率。实际可能多次经过 Recovery、回退或重新尝试。

随着速率升高，通道对信号的衰减、干扰等问题可能更加明显。训练中的均衡（Equalization）用于调整发送与接收相关参数，使接收信号满足相应要求。

在这里，我们只需要知道训练双方会交换有关信息，重新验证共同工作条件。电信号怎样恢复时钟、均衡器怎样补偿通道等电路机制，归[电信号传输与高速电链路](../16-electrical-links/README.md)专题讲解。

### 已经进入 L0，为什么还要建立数据链路状态？

假设 DSP A 与 EP A 已经完成所需物理训练，能够按选定的速率与宽度传输数据。

在[信用流控](i04-pcie-ordering-and-credit.md)算例中，A 可以在已知对端额度后发送 CplD。但上电时它并不知道 DSP A 为各种流量提供了多少接收资源。

Data Link Layer 需要建立自己的协议状态：包括必要的链路功能交换、序号和确认状态，以及 InitFC1/InitFC2 等初始 Credit 交换。后续 UpdateFC 才是在这份关系上继续更新额度。

以 AMD PCIe 4.0 Integrated Block（PG213）的状态接口为例，它区分：

| 接口报告的状态 | 能够说明什么？ |
| --- | --- |
| 未检测到接收器 | 物理接收端还未检测到。 |
| Link Training in Progress | 仍在训练。 |
| Link Up，DL 初始化进行中 | 已有物理连接条件，但尚未完成数据链路初始化。 |
| Link Up，DL 初始化完成 | 达到该 IP 定义的数据链路初始化结束条件。 |

这里的状态是具体 IP 暴露的观察接口。PCIe 的 Data Link Layer 以及 LTSSM 有各自的状态与转移规则，不能把 IP 的单个状态信号直接等同于所有层都已就绪。

尤其要区分 PHY 的 LinkUp 状态变量、L0 与数据链路层 DL_Active。LinkUp 在部分 Recovery 或低功耗状态下也可能保持为真，此时并不意味着链路可像稳定 L0 时一样继续发送业务。

本文选择的正常业务观察边界是：链路已在适用的工作状态，双方完成必要的数据链路及启用 VC 的初始化，并满足发送条件。之后主机才能按相应条件发现、配置设备。

完成设备发现及必要的枚举资源分配后，还需建立正确的 BAR 映射、驱动及设备资源状态，才能让应用真正使用这张卡。这个边界与[先前的设备配置过程](i02-pcie-address-windows-bar.md)一致。

### 标称 Gen4 x8，为什么不一定协商成 Gen4 x8？

Capability 表示硬件支持的范围，实际链路还受布线、Lane 分配、双方能力、目标配置以及训练结果影响。

假设我们在两次不同的运行记录中确认同一条 A 链路的状态如下。这是教学构造的两次记录，不是实测数据；两端的最大能力都为 Gen4 x8。

| 观察 | DSP A | EP A |
| --- | --- | --- |
| Link Capability | 16 GT/s，x8 | 16 GT/s，x8 |
| 先前的实际 Link Status | 16 GT/s，x8 | 16 GT/s，x8 |
| 一次恢复后的实际 Link Status | 8 GT/s，x4 | 8 GT/s，x4 |

速率和宽度是两个不同的参数。链路有可能只降低其中之一，也可能在支持的条件下重新组织宽度。训练失败不保证一定能自动降级并恢复为可用链路。

在传统 PCIe Gen3/Gen4 的 128b/130b 编码下，只扣除编码开销，单方向容量可这样复算：

| 实际参数 | 单方向编码后容量上界 |
| --- | ---: |
| Gen4 x8 | 16 × 8 × (128/130) / 8 ≈ 15.754 GB/s |
| Gen3 x8 | 8 × 8 × (128/130) / 8 ≈ 7.877 GB/s |
| Gen4 x4 | 16 × 4 × (128/130) / 8 ≈ 7.877 GB/s |
| Gen3 x4 | 8 × 4 × (128/130) / 8 ≈ 3.938 GB/s |

如果从 Gen4 x8 变为 Gen3 x4，同一方向的编码后容量只剩四分之一。业务是否也变成原来的四分之一，还要看事务开销、目标服务、并发和实际路径的瓶颈。

同样为约 7.877 GB/s 的两种状态，产生的原因可能完全不同。仅凭任务耗时，不能判断是速率降低、Lane 变少，还是 Credit、排队或计算资源限制。

需要时还应观察沿途的其他链路。Switch 的上行与两个下行链路各自训练；上行 x16 不代表 A 也在以 x16 工作。

真实系统还可能使用 Retimer 来延长高速电气传输路径。Retimer 是协议感知的物理层重定时组件，对普通软件枚举透明，不是另一座 PCIe 桥，也不像 Switch 那样形成新的独立数据链路层路由、Credit 或 Replay 跳。

## 一个 TLP 经过两条链路，保护信息相同吗？

现在假设 A 与 DSP A 已正常工作，并回到[512 B 读取](i04-pcie-ordering-and-credit.md)的例子。主机的 Requester ID=`0x0008`、Tag=`0x12`。A（Completer ID=`0x0300`）准备向主机返回四个 128 B CplD。

从事务层看，四个 CplD 与原请求相关，Requester ID 和 Tag 等身份保持其含义。在每条物理链路上，数据链路层还需要另外建立能检测错误、确认和重放的传输身份。

在 PCIe 4.0 Non-Flit Mode 中，每跳每个发送方向使用 **12 位 Sequence Number（链路序号）**、32 位 LCRC（Link CRC）及接收状态，并保存尚未确认的 TLP 所需的重放信息。

序号是逐跳的，按该链路方向的发送进度分配（以 4096 为模）；它与 Tag 完全不是同一个东西。

| 字段 | 作用范围 | 本例的含义 |
| --- | --- | --- |
| Requester ID、Tag | 一笔需要返回的端到端事务 | 四个 CplD 关联同一读取。 |
| Sequence Number | 某一链路的某一传输方向 | 区分该跳的新 TLP、重复 TLP 与接收进展。 |
| LCRC | 某一跳的 TLP 传输 | 检测该跳保护范围内的传输错误。 |

传统逻辑封装中，LCRC 根据链路序号相关字段和 TLP 内容计算。接收方检查 LCRC 是否正确，并根据自己的期待序号判断是否可以接纳。

TLP、序号和 LCRC 的逻辑组织不能直接当成各代际的精确物理字节布局。例如 Gen3/Gen4 的物理定界 Token 中承载相关序号等信息，计算线上开销时不能额外重复计算整套字段。

如果 A 把 CplD 交给 DSP A，Switch 接收侧去掉这条链路的保护信息并处理事务转发。随后 Switch 的 USP 发往 RP 时，按另一条链路自己的状态分配序号、组织 LCRC 和重放。

所以同一份 CplD 中的 Tag 可以保持不变，而两跳 Sequence Number 并不需要相同。第一跳成功接纳后第二跳仍可能等待或出错。

### LCRC 正确，数据就一定正确吗？

LCRC 保护的是它覆盖的传输内容。若 A 在产生 TLP 前就读到了错误值，并为错误值产生合法校验，那么此处的链路检错也可能通过。

Data Poisoning 可以在事务层标识被发现不可靠的数据；即使这样的 TLP 在链路层正确交付，也仍需按适用的事务规则处理其错误。可选的 ECRC 则服务于相应的端到端 TLP 完整性保护。

这与[存储系统的分层保护路径](../../storage-v2/11-reliability/k03-end-to-end-memory-reliability.md#protection-path)相同：检查点的位置决定能够覆盖的错误范围。不能用局部 LCRC 替代所有数据错误的处理。

## 第二个返回包损坏，为什么第三个也要暂时丢弃？

沿用四个 CplD 的返回数据，暂时只观察前三片 C0、C1、C2 从 A 发往 DSP A 的过程，C3 尚未发送，各片仍携带相同的事务 Tag=`0x12`。

为独立观察重放，假设此轮发送前三片时已有足够的接收信用和重放空间。这不是上一讲初始只有两个返回片容量的信用实验；也不存在其他夹杂的 TLP 或序号回绕。

令三片在这条链路上首次发出的序号分别为：

| 数据片 | 链路序号 | 返回数据量 |
| --- | --- | ---: |
| C0 | `0x010` | 128 B |
| C1 | `0x011` | 128 B |
| C2 | `0x012` | 128 B |

DSP A 开始时的下一期待序号是 `0x010`。A 将这三片首次发送并保留需要的重放信息。

### 链路 NAK 中的序号表示什么？

这里需要明确与[共同基础的确认重放示例](../04-link-reliability/d02-ack-replay.md)的区别。那篇教学模型中的 ACK(n) 表示下一期待序号 n；PCIe 4.0 Non-Flit 的 ACK/NAK DLLP 中，则使用最后连续正确接纳的 TLP 序号。

理解这一点，才能正确跟踪实际的重放起点。ACK/NAK DLLP 自身另有 16 位 CRC 保护，并不使用 TLP 的 LCRC。

假设 C0 成功被接收，接收端的下一期待序号变为 `0x011`。C1 在传输时发生一个可被 LCRC 检出的错误。

DSP A 丢弃损坏的 C1，期待序号仍为 `0x011`，并安排发送 NAK。其 AckNak Sequence Number 为 `0x010`，即下一期待序号减 1（按 4096 取模）。

由于反馈需要通过链路返回，假设 C2 已在 NAK 到达 A 前发出。C2 即使通过 LCRC 检查，序号仍提前于当前期待的 `0x011`；接收端不能将它作为下一新 TLP 交付。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A首发C0/0x010、C1/0x011、C2/0x012。DSP A接纳C0，丢弃错误C1并返回NAK(0x010)，再丢弃跳号C2；A重放原序号0x011、0x012，接收端依序交付，ACK(0x012)累计确认。](assets/pcie-link-replay-sequence.svg)](assets/pcie-link-replay-sequence.svg)

<figcaption>传统 Non-Flit 逐跳重放示例。C2 在反馈抵达之前已首次发出，接收端丢弃其不符合期待序号的首次传输。图不规定反馈延迟、逐包确认或固定的重放周期。</figcaption>

</figure>

| 观察事件 | DSP A 的下一期待序号 | DSP A 已接纳的新片 |
| --- | --- | --- |
| C0 正确到达 | `0x011` | C0 |
| C1 损坏，安排 NAK(`0x010`) | `0x011` | C0 |
| 首发 C2 到达但跳号，丢弃 | `0x011` | C0 |
| A 收到 NAK，重放 C1，正确接收 | `0x012` | C0、C1 |
| 重放 C2，正确接收 | `0x013` | C0、C1、C2 |
| A 收到 ACK(`0x012`) | `0x013` | C0、C1、C2 |

NAK(`0x010`) 本身也确认此前连续成功接纳的 TLP。发送端可以按规则释放已确认项，并从首个尚未确认的 TLP 开始，按原发送顺序重放。

在本例中，只重放 C1、C2。若还有其他尚未确认的 TLP 已经首次发出，也必须按适用重放规则处理，而不是假设只重传那个恰好发生错误的包。

如果错误不再发生，接收方可以累计确认这两片。链路序号原来的 `0x011`、`0x012` 不变，因此恢复的是原来的传输，而不是创建新的事务。

本轮前三片原本只需 3 × 140 = 420 B 的基本 TLP 字节；实际又发送两片 280 B，共 700 B。DSP A 只接纳三个新的 128 B CplD，共 384 B 数据。

这只计算 A→DSP A 的基本 TLP 字节，不含 PHY、LCRC、DLLP 等开销，也不包括尚未发送的 C3 和后面的链路。重放会消耗实际链路时间，但不增加成功交付的业务数据量。

### 如果包已经收到，只是 ACK 丢失呢？

发送端看不到 ACK，不能直接判断接收方有没有接纳数据。当未确认的传输在适用的时间条件下没有进展，Replay Timer 到期也可以触发重放。

例如 DSP A 已经正确接纳 C1，但确认未到达 A。A 重放 C1 时，DSP A 仍保留原接收进度，能够识别该序号为已接纳的重复 TLP。

它按规则丢弃重复包并安排 ACK，而不能把同一份 TLP 再交给事务层执行一次。

这就是序号、确认与发送重放状态配合的意义。Altera P-Tile PCIe IP 的公开数据链路层模块包括序号与 LCRC 生成、接收检查、Replay Buffer、ACK/NAK 以及重放超时处理。

### 为什么重放不再消耗一次新的 Credit？

在[多笔事务的信用记账](i04-pcie-ordering-and-credit.md)中，A 在发送新 CplD 之前已经取得相应接收额度。重放属于同一已经发出的 TLP，不应将它当成新的事务重新扣一份 Credit。

至于 DSP A 是否已释放接收空间，仍由 Credit 更新规则决定。ACK 到达只会推进可靠传输确认，不自动返还接收容量，也不会直接释放主机的读 Tag。

本例的主机还需要收到包含 C3 在内的全部 512 B 数据，才能判断原读取正常完成。恢复某一跳的可靠传输，并不等于成功完成原 MRd。

## 为什么 PCIe 6.0 改成了 Flit Mode？

前面的 LCRC、TLP 序号、ACK/NAK DLLP 和重放过程以 PCIe 4.0 Non-Flit 为准。

PCIe 6.0 在 64 GT/s 引入 PAM4，通过四种信号电平表示信息，使单个信号符号可以承载两个 bit。但更密集的信号电平也使可靠传输面临新的误码条件。

PCIe 6.0 因此引入低延迟前向纠错（FEC，Forward Error Correction）和固定大小的 Flit（Flow Control Unit），并让 CRC、链路确认和重放机制围绕该传输单位组织。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![Non-Flit在逐TLP的链路序号与LCRC上组织保护，ACK/NAK经DLLP；PCIe6.0 Flit固定256B，236B TLP区、6B DLP、8B CRC、6B FEC，接收进行FEC纠错、CRC检出残余错误及需要时的Flit级重放。](assets/pcie-nonflit-flit-protection.svg)](assets/pcie-nonflit-flit-protection.svg)

<figcaption>两种工作模式的保护粒度比较。上方为 Non-Flit 的逻辑字段示意，不代表固定的物理层包长；下方按 PCIe 6.0 的 Flit 字节组成表示，TLP 区并非全部是用户数据。</figcaption>

</figure>

PCIe 6.0 的固定 256 B Flit 包括：

| 区域 | 大小 | 作用 |
| --- | ---: | --- |
| TLP 区域 | 236 B | 放置事务层包的头、载荷及需要的填充。 |
| DLP | 6 B | 数据链路层控制信息。 |
| CRC | 8 B | 检查前 242 B（TLP 区及 DLP）。 |
| FEC | 6 B | 提供 Flit 的前向纠错保护。 |

Flit 不是一个固定大小的 TLP。一个 Flit 可容纳多个 TLP，一个 TLP 也可跨越多个 Flit。236 B 不都是有效业务载荷，所以不能把 236/256 直接当作应用的数据率。

接收方先利用 FEC 纠正能力范围内的错误，再用 CRC 检查残余错误。如果无法取得满足完整性检查的 Flit，则通过适用的链路协议进行重放等处理。FEC 并不保证所有错误都可以本地纠正。

在 Flit Mode 中，确认和重放针对 Flit 所承载的可靠交付单位，而不是在每个 TLP 后再附加旧模式的独立 LCRC。控制信息由固定的 DLP 等机制组织；不能直接沿用前面 Non-Flit 的逐 TLP 序号及 ACK/NAK 字段模型。

PCIe 6.0 还可按规则使用标准重放及选择性重放。后者在满足条件时可避免重传某些已经正确接收的后续 Flit；并非把传统模式的回退重放过程简单照搬。

| 比较维度 | PCIe 4.0 Non-Flit | PCIe 6.0 Flit Mode |
| --- | --- | --- |
| 可靠交付粒度 | TLP | Flit |
| 数据保护 | 逐跳 TLP LCRC；DLLP 另有 CRC | Flit 级 CRC 与 FEC |
| 确认及重放 | 基于 TLP 的链路序号与重放状态 | Flit 级确认、重放及适用的选择性机制 |
| 流控 | 传统独立信用类别与 DLLP 反馈 | 保留流控职责，但信用组织及反馈方式发生变化 |

PCIe 6.0 的 64 GT/s PAM4 必须使用 Flit Mode。Flit Mode 也支持较低速率；如果链路已经训练为 Flit Mode，只要 LinkUp 保持，就不会因为降速自动切回传统 Non-Flit。

因此后面的系统性能分析必须记录链路协商的模式，不能只根据设备宣传的 PCIe 代际，或者把 Non-Flit 的每包开销、Credit 编码和重放模型无条件套在 Flit Mode 上。

此处只解释模式与传输保护单位的变化。PAM4 电信号、FEC 编码的具体电路与误码预算仍归物理层专题；后续 Switch 微架构主要沿已经建立的 Gen4 Non-Flit 算例推进。

## 链路重新训练成功后，能否继续原来的事务？

回到 A 与 DSP A 的 Gen4 链路。如果偶发错误经一次可靠重放成功恢复，就不必重新建立整条链路。

但是发送端反复重放仍不能取得确认进展，或者物理层发生异常时，可能需要进一步训练。PCIe 4.0 数据链路层有重放计时和重复重放计数规则。当 2 位 REPLAY_NUM 从 11b 回绕至 00b 时，数据链路层要求物理层重新训练；不是每次 NAK 都触发重训。

Recovery 可以用来恢复接收状态、改变速率及执行适用训练。此时要问的不是仅仅能否再次收到 bit，而是[原可靠交付关系是否仍有效](../04-link-reliability/d03-link-lifecycle.md)。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![三个独立结果：链路错误由原状态重放恢复；Recovery且保持LinkUp及数据链路状态后恢复L0、按规则继续原有未确认TLP；LinkUp失效或隔离、DLL进入Inactive后重新初始化并处置原在途事务。主机仅收128B时仍缺384B，原Tag不能视为成功。](assets/pcie-link-recovery-boundaries.svg)](assets/pcie-link-recovery-boundaries.svg)

<figcaption>沿同一笔读取观察恢复边界，而非完整 LTSSM 状态图；图中省略 Switch 内部通路及 USP 到 RP 的链路。链路状态保持、链路重新初始化、端到端事务正常结束分别具有自己的条件。</figcaption>

</figure>

### 情形一：Recovery 保持原链路关系

如果重训期间 PHY LinkUp 保持，数据链路层也保持原有可靠传输状态，则恢复后可按协议继续相应的未确认传输。

不能因为进入过 Recovery 就无条件清零链路序号、重放记录与 Credit；这可能使接收端无法正确识别旧传输。

但保留链路状态不意味着端到端请求的等待时间不会受到影响。若上层超时或出现其他错误，仍需要按相应事务规则处理。

### 情形二：链路失效，原可靠传输关系不能继续

如果物理 LinkUp 失效，数据链路层进入 DL_Inactive 并报告链路失效，原来的序号与接收容量关系便不能继续作为有效的传输承诺。

即使物理连接之后重新训练成功，也必须建立新的链路协议状态。不能直接继续使用旧的未确认 TLP 或旧 Credit，而不处理原来尚未结束的传输及事务。

对于错误时仍在途的请求，经过的端口和请求者需要按照具体情况处理。某些尚未转发的 NP 请求可在适用条件下产生错误 Completion；某些已经发出的请求可能只能由请求者的超时或错误恢复机制终止。

不能统一假设每个请求都会立即收到 CA，也不能认为所有 Tag 在一条链路失效的时刻就已安全释放。

### 如果主机只收到了第一片数据呢？

假设这是另一次独立的读取实验。主机已收到 R0 的 C0（128 B），其余三个 CplD 尚未到达，之后 A 所在链路失效。

原请求仍然缺少 384 B。即使主机的前 128 B 已经写进临时返回缓冲，也不能把这次访问标记为成功。若请求被终止，相关的数据、状态和资源要按一致的错误契约处置。

另一方面，普通 Posted Write 并没有逐笔事务 Completion。假设在失效前已经发出写 43 的请求，主机可能不知道它是否已到达 A、是否已经写入目标。

对于这个 SRAM 赋值，本例可以在满足设备的规定条件时检查其状态。但真实设备的写入可能触发门铃、向 FIFO 插入队列项或执行其他具有副作用的操作，不能把它们一律当成无风险的重复写。

所以，恢复原事务或重新提交软件工作不是物理链路训练的职责。需要区分原操作是否执行、是否可安全重试、旧请求是否已经停止，以及相关缓冲区何时可重新使用。

这与[设备异常时的恢复与资源回收](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md#reset-and-recovery)是同一类问题。

## 检测到不能纠正的错误时，系统怎样限制影响范围？

正常的链路重放与严重故障的处置需要不同机制。PCIe 提供 **AER（Advanced Error Reporting，高级错误报告）**，在组件支持及适用配置下扩展错误记录、严重性判断及报告能力。

| 类别 | 主要含义 |
| --- | --- |
| Correctable | 适用机制能够纠正的错误，通常不需要软件执行错误恢复。 |
| Uncorrectable Non-Fatal | 无法由相应硬件机制纠正，特定事务可能失败，但链路仍可继续使用。 |
| Uncorrectable Fatal | 错误使链路或相关通信无法再被正常信赖，需要进一步恢复。 |

错误类别与报告位置要依据规范、硬件能力、严重性及配置判定。不是每个链路重放都对应一次可见 AER 日志，也不能把某条日志直接换算成某个 TLP 的重放次数。

报错的端口是错误被观察或报告的位置，不必然是最初产生错误的电路。还要对照链路状态、原始事务、控制器计数及设备状态，才能缩小故障位置。

### DPC 为什么不是简单的链路重训？

若错误可能影响其他事务，仅记录错误还不够。**DPC（Downstream Port Containment，下游端口隔离）**用于在支持且启用的 Root Port 或 Switch Downstream Port 上，在满足规定的触发条件时，自动禁用其下游链路。

隔离后阻止相应下游层次中的后续 TLP 跨越该边界，限制潜在错误的传播，为后续恢复提供条件。它并不是直接修复错误数据或保证原事务继续完成。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![双卡PCIe树中若DSP A触发DPC，隔离边界位于DSP A到EP A的下游链路，阻止对应后续TLP双向通过；DSP B和EP B不属于该隔离子树。若Root Port触发隔离则可能影响整个Switch下的双卡层次。](assets/pcie-dpc-containment-tree.svg)](assets/pcie-dpc-containment-tree.svg)

<figcaption>DPC 的影响范围随触发的下游端口而定。A 分支被隔离并不保证 B 完全不受共享资源或系统恢复措施影响；错误报告与后续驱动恢复也有独立条件。</figcaption>

</figure>

这在交换芯片设计中很重要。一个端口面对的异常、链路隔离范围和上游的在途事务处置，并不一定等于整个 Switch 都必须复位，也不能假定其他端口完全不受影响。

AER 提供错误观察与报告信息，DPC 限制故障范围，重新训练恢复物理连接，驱动及设备恢复逻辑负责重新建立可用的配置和工作状态。它们拥有不同的职责。

### 重训与设备复位为什么要区别？

以 PCIe 设备为例，一次 Recovery 中的重训未必清除 Function 配置。而 PCIe 还定义了不同作用范围的复位机制。

| 操作 | 主要作用边界 |
| --- | --- |
| Link Retraining | 恢复或调整物理链路；数据链路状态是否保留取决于实际恢复过程。 |
| Fundamental Reset | 冷复位或不移除电源的硬件复位，使相应硬件重新初始化。板级常使用相应的侧带复位信号。 |
| Hot Reset | 通过链路带内机制向下游传播复位。 |
| Function-Level Reset（FLR） | 在 Function 支持 FLR 时复位相应 Function，不等同于整个物理链路重新训练。 |

设备恢复还可能需要重新建立配置、地址映射、队列、权限及软件资源状态。采用哪种复位和恢复动作，应遵循设备和平台的具体接口与错误契约，而不是将表中的动作当作固定恢复脚本。

Linux 的 PCI 错误恢复机制就是一个实现例子：对不同错误层次，内核及驱动可以协调是否冻结访问、是否重置相关层次，以及何时恢复操作。致命错误与非致命错误的恢复条件并不相同。

## 三种超时分别在等待什么？

现在可以把观察点放在同一条 PCIe 路径上：

| 等待对象 | 观察的条件 | 不代表 |
| --- | --- | --- |
| Replay Timer（Non-Flit 示例） | 某跳尚未确认的 TLP 传输没有按期取得进展。 | 整笔读取已失败或设备任务已失败。 |
| Completion Timeout | Requester 未在规定时间内取得所需事务 Completion。 | 链路一定存在物理误码。 |
| 软件任务超时 | 驱动没有观察到任务接口规定的完成状态。 | 每一笔承载该任务的 PCIe 事务都失败。 |

分析性能下降也一样。若 A 的链路实际速率降低，可以根据新参数计算容量上界；若速率未变，但重放持续增加，则要分析新增传输流量和等待。两种现象都不能仅由一条应用耗时记录区分。

从系统观察出发，可以对齐四组信息：目标两端的物理状态与协商参数、链路 ACK/重放记录、事务返回及 AER 状态、驱动与设备任务记录。保留异常前后的可比观察比仅仅看某一个“恢复成功”的信号更有意义。

## 接下来怎么读

回到开始的问题：PCIe 要先通过物理训练建立共同连接条件，再通过数据链路协议建立可靠传输和接收容量关系。运行中的传输错误可以通过逐跳确认与重放处理；物理重训、链路重新初始化、故障隔离和任务恢复有不同的边界。

现在我们已经能够说明一笔 TLP 在相邻端口何时可以发送、如何可靠接纳，以及何时不能再依赖原链路状态。下一步从这条链路进入 Switch 芯片内部。

当 A、B 和主机同时发起请求，Switch 的多个端口怎样共享 Fabric、缓冲、路由与仲裁资源？怎样维持协议要求的信用和排序、减少队头阻塞，并在故障时处置有关资源？这些将是下一篇[《PCIe Switch 怎样同时接收和转发多个端口的 TLP？》](i06-pcie-switch-architecture.md)的核心问题。

- [上一篇：多笔 PCIe 事务同时在途时，怎样进行控制？](i04-pcie-ordering-and-credit.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- 对比[接收端怎样判断数据的边界和内容是否正确？](../04-link-reliability/d01-framing-and-error-detection.md)、[链路重置或降级时，在途事务怎么办？](../04-link-reliability/d03-link-lifecycle.md)中的共同机制。
- [PCIe 链路训练案例](../../interconnect/SERDES/06-link-operation/pcie-training-case.md)及[电信号传输与高速电链路](../16-electrical-links/README.md)提供进一步的物理层背景。

## 参考资料

- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0（2017）](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)：§3.2 数据链路状态，§3.6 Non-Flit 序号、LCRC、ACK/NAK 与重放，§4.2 PHY 与 LTSSM，§2.9 链路失效下事务处理。本文主要使用 4.0 Non-Flit 普通事务示例。
- PCI-SIG，[PCIe 5.0 Protocol and Electrical Compliance Testing Q&A](https://pcisig.com/blog/pcie%C2%AE-50-protocol-and-electrical-compliance-testing-deep-dive-webinar-qa)：初始训练速率及高速互通验证；[Retimers Webinar](https://pcisig.com/sites/default/files/files/PCI-SIG_Webinar_Retimers_final.pdf#page=13)：PHY Retimer 与软件透明的连接。
- AMD，[PG213：Configuration Status Interface](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Configuration-Status-Interface)、[Resets](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Resets)：Gen4 IP 的 LinkUp、DL 初始化状态及不同复位事件。AMD，[PG239：Applications](https://docs.amd.com/r/en-US/pcie_phy/Applications)：Gen3/4 速率与编码方式。
- Altera，[P-Tile PCIe Data Link Layer Overview](https://docs.altera.com/r/docs/683059/25.3/p-tile-avalon-streaming-ip-for-pci-express-user-guide/data-link-layer-overview?contentId=J5UuDi292_eViu_XAD~UDw)：序号、LCRC、DLLP CRC、重放缓冲及反馈逻辑的具体实现。
- PCI-SIG，[PCI Express Base Specification Revision 6.0 Version 1.0](https://pcisig.com/PCIExpress/Specs/Base/_6.0_1.0)、[The Evolution of the PCI Express Specification](https://pcisig.com/blog/evolution-pci-express-specification-its-sixth-generation-third-decade-and-still-going-strong)、[What is Flit Mode?](https://pcisig.com/what-flit-mode-and-why-did-pci-sig-move-unit-data-exchange)：256 B Flit 组织、PAM4、FEC、CRC 及模式协商。Cadence，[Flit Sequence Numbers and Selective NAK Explained](https://community.cadence.com/cadence_blogs_8/b/fv/posts/enhancing-pcie6-0-performance-flit-sequence-numbers-and-selective-nak-explained)：Flit 重放与选择性 NAK。
- PCI-SIG，[Downstream Port Containment ECN](https://pcisig.com/PCIExpress/ECN/Base/DownstreamPortContainment)：下游端口的链路隔离及软件恢复边界。Linux，[PCIe AER Driver Guide](https://docs.kernel.org/PCI/pcieaer-howto.html)、[PCI Error Recovery](https://docs.kernel.org/PCI/pci-error-recovery.html)：错误分类、报告及恢复协调。
- 既有 Wiki：[PCIe 信用流控与重放](../../interconnect/PCIE/02-link-transaction-basics/credit-flow-control-and-replay.md)、[AER 与链路计数器](../../interconnect/PCIE/05-performance-debug/aer-counters-link-debug.md)、[链路降速或降宽](../../interconnect/PCIE/06-workloads-case-studies/link-downgrade-case-card.md)、[UR、CA 与 Timeout](../../interconnect/PCIE/05-performance-debug/common-failures-ur-ca-timeout.md)。
