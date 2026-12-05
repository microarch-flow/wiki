# 多笔 PCIe 事务同时在途时，怎样进行控制？

在[上一笔 PCIe 读取](i03-pcie-tlp-read-write-completion.md)中，主机通过 Switch 从加速卡 A 的 SRAM 读出一个 32 位整数。MRd 携带 Requester ID 与 Tag，A 返回一个带数据的 Completion，主机收到完整的 4 B 后结束事务。

现在假设主机不只需要一个整数，而需要连续读取 512 B，并希望在等待 A 的数据时继续读取加速卡 B。

如果 A 返回了第一部分数据，主机能否立即复用原来的 Tag？如果 Switch 的接收缓冲已经满了，发送方又如何知道不能继续发送？为什么一种包在等待时，有些包必须允许继续推进，有些却不能越过它？

本文继续沿用单根、双卡拓扑和 PCIe 4.0 Non-Flit Mode。先跟踪一笔大读取的分段和在途状态，再研究窗口容量、逐跳 Credit 和排序条件。

## 一笔 512 B 读取，为什么可能不仅只有一个返回包？

上一节读取的是 A BAR0 内偏移 `0x120` 的 4 B。现在为同一教学加速卡定义一段无读取副作用、支持连续访问的 SRAM 区，起始偏移为 `0x200`。

以下从具备相应能力的主机侧 PCIe Requester 的 TLP 生成边界开始观察，假设它能够合法生成所需长度的请求。不能认为普通 CPU 的多次 32 位 MMIO 读取必然会合并成一笔 512 B MRd。

| 观察位置 | 本次读取的起始地址 |
| --- | --- |
| CPU 所映射的 Host PA | `0x4_8000_0200` |
| PCIe 目标地址 | `0x8000_0200` |
| A 卡内部地址 | `0x4000_0200` |

读取范围为 `0x8000_0200`～`0x8000_03FF`，共 512 B。我们保持原例的主机 Requester ID=`0x0008`、A 的 Completer ID=`0x0300`，使用 Tag=`0x12`。这些身份取值仍是教学假设。

### MPS 和 MRRS 分别限制什么？

两个常见配置值很容易混淆：

| 参数 | 全称 | 限制 |
| --- | --- | --- |
| MPS | Max Payload Size | 带数据的 TLP 所允许的最大 Data Payload。 |
| MRRS | Max Read Request Size | Requester 发出的单个 Memory Read 所请求的数据量上限。 |

传统配置的候选值包括 128、256、512、1024、2048、4096 B。具体可设置的 MPS 受设备支持能力和系统路径配置约束；MRRS 也要符合设备与平台的实际限制。

假设本例沿途适用的 MPS 为 128 B，主机 Requester 的 MRRS 为 512 B。

MRd 本身不带数据载荷，所以它可以用一个 12 B 的 3 DW 包头请求 512 B，而不是因为 MPS=128 B 就必须发送四个读请求。这个 MRd 的 Length=128 DW，First/Last DW Byte Enable 均为 `1111`。

A 需要返回 512 B 数据，却不能把 512 B 放进一个最大载荷只有 128 B 的 CplD。这就是请求长度与返回载荷大小的区别。

如果要通过普通 Memory Write 搬运同样的连续 512 B 数据，且 MPS 仍是 128 B，则至少需要四个带数据的写 TLP。例如在本例中发出四个各包含 128 B 的 MWr。

这些分段发生在生成请求或响应的组件中。不能指望普通透明 PCIe Switch 收到一个不符合 MPS 的 TLP 后，再替设备随意拆成合规的包。

### 返回包可以在哪些位置拆分？

Completer 不能在任意字节位置切开一笔读取的正常返回。PCIe 定义了 **RCB（Read Completion Boundary，读完成边界）**，限定允许的分段地址边界。

在 PCIe 4.0 中，Root Complex 作为 Completer 时的 RCB 为 64 B 或 128 B；其他系统元素作为 Completer 时采用 128 B。本例由 Endpoint A 产生数据，因此 RCB=128 B。

若一笔读取跨越多个自然对齐的 RCB 边界，可以在允许的边界处分割返回。第一次返回从请求的起始位置开始，最后一次返回要覆盖至请求结束；中间拆分点必须符合 RCB 约束。

RCB 不是最大返回载荷。假如本例改为 MPS=256 B，目标资源允许，512 B 可以由两个 256 B CplD 返回，也可以由四个 128 B CplD 返回。不能机械地把 RCB 等同于实际分包大小。

在原例中，MPS 与 A 的 RCB 都为 128 B，起始地址又满足 128 B 对齐。于是正常返回为四个各包含 128 B 数据的 CplD。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同一 512 B MRd 请求 A 0x8000_0200 至 0x8000_03FF，MPS128、MRRS512、A RCB128。四个128 B CplD 的起点为0x0200、0x0280、0x0300、0x0380，Byte Count=512、384、256、128，Lower Address均为0；同一Tag0x12。](assets/pcie-request-completion-splitting.svg)](assets/pcie-request-completion-splitting.svg)

<figcaption>同一笔读请求的四段成功返回。每段分别具有自己的 TLP 包头，保持原 Requester ID 与 Tag。图中的数据地址是解释返回内容所在的位置，不表示 CplD 线上携带完整目标地址。</figcaption>

</figure>

| 返回片 | 数据起始 PCIe 地址 | Length | Byte Count | Lower Address |
| --- | --- | ---: | ---: | --- |
| C0 | `0x8000_0200` | 32 DW | 512 B | `0x00` |
| C1 | `0x8000_0280` | 32 DW | 384 B | `0x00` |
| C2 | `0x8000_0300` | 32 DW | 256 B | `0x00` |
| C3 | `0x8000_0380` | 32 DW | 128 B | `0x00` |

沿用前一篇 Completion 字段：Length 表示当前返回包的数据 DW 数；对于本例这种普通连续读取，Byte Count 表示仍需返回的字节数，**包括当前这片的数据**。

第一片的 Byte Count 为 512，并不意味着它实际携带 512 B。收下该片的 128 B 后还缺 384 B，因此下一片的 Byte Count 为 384。四片起点均按 128 B 对齐，所以 Lower Address（起始字节地址低 7 位）均为 0。

同一个 Memory Read 的成功返回片必须按照数据地址递增。这一点与不同读请求可以交错返回并不矛盾。

每一个 CplD 在此使用 12 B 包头和 128 B 数据，共 140 B。四片合计 560 B；两条物理链路上的总事务层流量为 2 × (12 + 560) = **1,144 B·hop**。

这里仍只计算基本 TLP 字节，不含链路保护、控制包和物理开销。它可用于后面交换路径的流量估算，不等于线速或业务延迟。

## 长度没有超过 MRRS，为什么还可能需要拆请求？

刚才的 512 B 读取恰好没有跨越 4 KiB 地址边界。但是，Memory Request 的目标地址和长度组合还受到另一项独立约束：单个普通 Memory Request 不得跨越自然对齐的 4 KiB 边界。

例如在同一 A BAR0 的教学 SRAM 范围内，假设要从 `0x8000_0F80` 起读取 512 B，结束于 `0x8000_117F`。MRRS 仍是 512 B。

从起点到下一个 4 KiB 边界 `0x8000_1000` 之间只有 128 B。因此需要在生成 MRd 时先分割请求。下面是一种合法分法：

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![从0x8000_0F80连续读512 B跨过0x8000_1000的4KiB边界；拆成0x8000_0F80至0x8000_0FFF的128B请求，以及0x8000_1000至0x8000_117F的384B请求，各自有独立Tag。](assets/pcie-request-4k-boundary.svg)](assets/pcie-request-4k-boundary.svg)

<figcaption>这是请求生成边界上的拆分，不是 Completer 在返回数据时进行的拆分。实际生成器也可以选择更小的请求。</figcaption>

</figure>

第一个 MRd 请求 128 B，第二个请求 384 B。两个 MRd 有各自的请求记录及 Tag；每个读请求随后再受 MPS 与 RCB 约束，形成一个或多个 Completion。

对普通写操作，生成器也必须同时满足 4 KiB 边界及 MPS 条件。

所以不能用一个参数去决定所有包的数量。先依据请求长度上限及 4 KiB 边界生成合法请求，再根据返回侧的 MPS、RCB 和实际服务条件分析数据如何返回。

## 等待 A 的过程中，为什么还能继续读 B？

现在回到第一笔从 `0x8000_0200` 读取 512 B 的请求，记为 R0。

A 可能在组织 SRAM 数据时等待了一段时间。主机如果还有另一项独立的工作要读取 B，是否必须在 R0 的四片全部返回后再发出新的请求？

与[共同基础中的并发请求](../01-foundations/a03-concurrent-transactions.md)一样，只要新的访问满足发起条件，并且有可用的在途记录、标签及接收资源，就可以提前发出它。

假设 B BAR0 内偏移 `0x120` 也定义了一个支持读取的 4 B SRAM 字。主机发出 R1，目标 PCIe 地址为 `0x8010_0120`，使用另一个 Tag=`0x13`，预期由 B 的 Completer ID=`0x0400` 返回。

主机侧两笔读的 Requester ID 均为 `0x0008`，但 Tag 不同。这样，即使两个目标返回的数据交错抵达，也可以关联到正确的读取。

| 在途记录 | 目标 | Tag | 所需数据 |
| --- | --- | --- | ---: |
| R0 | A，`0x8000_0200` | `0x12` | 512 B |
| R1 | B，`0x8010_0120` | `0x13` | 4 B |

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![E0发R0、E1发R1；E2收R0 C0尚缺384B；E3收R1的完整4B并释放0x13；E4、E5收R0 C1和C2，分别剩256、128B；E6收R0 C3完整结束释放0x12。](assets/pcie-outstanding-read-matching.svg)](assets/pcie-outstanding-read-matching.svg)

<figcaption>两笔独立 Memory Read 的返回交错。E₀～E₆ 表示选定的观察事件，而非硬件周期或固定延迟。R0 自身的四片仍然按递增地址顺序交付。</figcaption>

</figure>

| 事件 | 主机观察到的进展 | R0 尚需 | R1 尚需 | 在途记录数 |
| --- | --- | ---: | ---: | ---: |
| E₀ | 发起 R0，使用 Tag `0x12` | 512 B | — | 1 |
| E₁ | 发起 R1，使用 Tag `0x13` | 512 B | 4 B | 2 |
| E₂ | 收到 A 的 C0 | 384 B | 4 B | 2 |
| E₃ | 收到 B 的完整成功 CplD | 384 B | 完成 | 1 |
| E₄ | 收到 A 的 C1 | 256 B | — | 1 |
| E₅ | 收到 A 的 C2 | 128 B | — | 1 |
| E₆ | 收到 A 的 C3 | 完成 | — | 0 |

这是一个允许的返回顺序。B 的访问后发先完成，并不表示 A 的片段能够任意交换先后。

主机在接到每个 CplD 时，需要结合原 Requester ID、Tag、状态、Length、Byte Count、Lower Address 等必要信息，验证返回合法、关联正确，并推进对应记录。仅凭 Tag 相同不能证明数据都已正确返回。

E₂ 时已经收到 R0 的 128 B，但 `0x12` 必须继续属于 R0。如果此时把 Tag 分给一个新的读取，后续 C1 将失去正确的关联。E₆ 收齐完整有效数据后，才满足 R0 的正常事务完成条件。

若接收错误 Completion、发生超时或链路异常，则要进入相应的错误终止与资源恢复流程。部分数据不应被当作一次成功完整的读取，也不能仅凭时间已到就默认原 Tag 可以无条件安全复用。

### Tag 的数量是否就是硬件最大并发数？

一个 Requester 对尚待返回的独立请求需要保持不同的事务身份。基本 5 位 Tag 可表示 32 个编号，支持且启用 8 位扩展 Tag 时可用编号增至 256 个。

PCIe 4.0 还引入可选 10-bit Tag 能力，需要满足 Requester、Completer 与配置条件。10-bit Tag 的高两位不同时为 0，因而有 768 个该格式的编码；混用传统标签和 10-bit Tag 另有规则。

不能仅以 Gen4 名称就假定支持。例如 AMD PG343 的特定 PCIe IP 支持 10-bit Tag 模式下管理最多 768 个 Tag。

即使标签字段能够表示很多值，Requester 的实际在途能力还受记录表、返回缓冲、提交资源及实现限制。能编码的标签数量与真正可同时等待的请求数不是同一个量。

## 在途窗口为什么可能成为带宽瓶颈？

暂时只看主机连续读取 A 的有效数据流，保持每笔读取 512 B。假设设备能够持续提供读取服务，Requester 也能持续生成合法请求。

若一笔读从发出到最后一片正确 CplD 完整接纳、请求槽可正常回收的平均时间为 T，则 T 是本例用于描述请求槽占用的完整往返时间（RTT），而不是第一片数据到达的时间。若实现提前占用请求槽，还要将发送前的等待计入实际槽位占用时间。

记稳态成功请求完成率为 λ（笔/s），平均在途请求数为 N̄，平均每笔有效数据为 S（B）。对同一个稳定统计边界，Little 定律给出：

**N̄ = λT，B = λS = N̄S / T。**

若最大可用请求槽数为 N<sub>cap</sub>，则在保持相同 S 与 T 的假设下，窗口能够支持的有效数据率上界为：

**B ≤ N<sub>cap</sub>S / T。**

沿用本专题的 Gen4 x8 下行链路，假设实际运行在 16 GT/s、128b/130b 编码下，单方向仅扣除编码的容量上界约为：

**16 × 10⁹ × 8 × (128/130) / 8 = 15.754 GB/s。**

这是字节传输容量，而不是应用的有效读吞吐。若每笔读按前面的四个 128 B CplD 返回，返回方向的基本 TLP 数据比例为 512/560。仅继续扣除这部分包头后的有效上界约为 **14.40 GB/s**，仍未扣除链路层等开销。

假设目标有效吞吐为 12.8 GB/s，平均完整 RTT=1 µs（教学假设），每请求 S=512 B，则至少需要：

**N<sub>cap</sub> ≥ ⌈12.8 × 10⁹ × 10⁻⁶ / 512⌉ = 25。**

| 可用请求槽 | 在 T=1 µs、S=512 B 时的窗口上界 | 能否仅因窗口就排除目标？ |
| ---: | ---: | --- |
| 16 | 8.192 GB/s | 是。 |
| 25 | 12.800 GB/s | 达到必要的窗口容量条件。 |
| 32 | 16.384 GB/s | 窗口有余量，但高于链路本身的有效上界。 |

不能从 32 槽 × 512 B 就直接得出实际吞吐为 16.384 GB/s。链路带宽、返回开销、Credit、目标服务、排队和软件供给仍会分别限制它。

增加并发还可能改变 RTT 本身。如果把第一片在 0.5 µs 到达误当成完整 RTT，就会把同一窗口能够支持的请求速率高估一倍。

## 还有空闲 Tag，为什么不一定能发送 TLP？

到目前为止，我们关心的是 Requester 能维护多少笔待完成的事务。但是路径上的每个端口都只有有限缓冲区。例如 A 的四片 CplD 需要经过 DSP A 再到主机。

当 Switch 的 DSP A 没有空间接收第三片 CplD，A 应该暂停发送。可是什么时候可以发送，不能仅凭 A 自己的 Tag 和发送队列决定。

PCIe 采用信用流控（Credit-based Flow Control）。像[共同的信用流控模型](../03-routing-and-flow-control/c03-credit-backpressure.md)一样，接收方将承诺可用的接收容量告诉相邻发送方；发送方在发送新 TLP 前必须满足相应的信用条件。

### 为什么不是只有一种接收信用？

如果用同一份额度接纳所有类型的 TLP，普通数据写可能占满全部空间，使一个返回 Completion 都无法获得接收机会。

而 Completion 是其他请求等待的响应，它可能是释放整个事务记录和继续执行的必要条件。不同类型的包具有不同的进展依赖，因此 PCIe 将接收额度分为 Posted、Non-Posted 和 Completion 三类，每类分别管理包头和数据容量。

在本文的传统 Non-Flit、未缩放信用模式中：

| 类别 | Header Credit | Data Credit |
| --- | --- | --- |
| Posted（P） | PH | PD |
| Non-Posted（NP） | NPH | NPD |
| Completion（C） | CplH | CplD |

这里 CplD 也用于表示 Completion Data Credit 计数。下文若写“CplD 包”指带数据的 Completion TLP，若写“CplD 信用”则指数据额度。

本例不含可选前缀或额外校验字段。一个基本 TLP 需要一个对应类别的 Header Credit；一个 Data Credit 表示 16 B 载荷的接收容量，不足 16 B 也需按一个单位计。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 至 DSP A 链路在一个 VC 的单方向上管理六类信用：PH、PD、NPH、NPD、CplH、CplD。128 B MWr需1 PH加8 PD，512 B MRd无数据需1 NPH，128 B CplD需1 CplH加8 Completion Data Credit。](assets/pcie-credit-pools.svg)](assets/pcie-credit-pools.svg)

<figcaption>信用类别和容量单位。每条链路、每个方向、每个启用的 VC 分别维护相应信用。六类逻辑信用不是六个 VC，也不要求接收方采用六块物理 SRAM。</figcaption>

</figure>

| 待发送 TLP | 包头信用需求 | 数据信用需求 |
| --- | ---: | ---: |
| 普通 128 B MWr | 1 PH | 8 PD |
| 无数据的 512 B MRd | 1 NPH | 0 NPD |
| 128 B CplD | 1 CplH | 8 Completion Data Credit |
| 普通 4 B MWr | 1 PH | 1 PD |

512 B MRd 请求要取得的是未来的 512 B 数据，并没有在当前 TLP 携带这 512 B。因此不能按 512 / 16 = 32 计算该 MRd 的 NPD。

相反，Requester 还要另外确认未来可能返回的数据和包头能够被接收。NP 请求信用充足并不代表本地已经拥有足够的 Completion 接收资源。

对应的 Header 和 Data Credit 均须满足条件。这里的单位描述协议承诺的缓冲容量，不能直接把一个 Header Credit 当成固定 12 B 的真实 SRAM，也不是线上字节数。

## 一个 Completion Credit 怎样从接收端归还？

为了追踪真实的等待原因，我们重新观察 R0 的四个 128 B CplD。暂时不考虑 B 的并发请求，采用独立的一组教学事件。

观察方向为 A → Switch DSP A。这是返回路径的第一条外部链路。假设 Switch 支持的最大 MPS 为 128 B，该 VC 已完成信用初始化，并向 A 通告有限 CplH=2、Completion Data Credit=16。每片需要 (1, 8) 个额度。

接收方会按信用初始化协议建立额度，随后通过 **UpdateFC DLLP** 通知额度进展。以下采用未缩放、没有计数回绕的简化记账；真实实现必须处理协议定义的计数及更新时机。

对这个有限 Completion 池，定义三个观察量：

- L：A 已收到的信用累计上限（Credit Limit）。
- U：A 已发送新 TLP 所累计消耗的信用（Credit Consumed）。
- L − U：A 当前能够使用的额度。

H/D 各有一份这样的计数，下面将二者分别写在一对括号中。初始 L=(2,16)，U=(0,0)。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 向 DSP A 发C0/C1后累计消耗2/16、可用0/0；ACK不改变额度，Switch释放C0后发送累计UpdateFC 3/24，到达A才恢复1/8，允许发C2；C1释放后累计4/32允许发C3。](assets/pcie-credit-update-lifecycle.svg)](assets/pcie-credit-update-lifecycle.svg)

<figcaption>R0 四片返回在一条链路上的信用状态。L 和 U 是头/数据的累计值，不是当前物理缓冲占用；UpdateFC 在到达并生效之前，发送方不能使用新增许可。</figcaption>

</figure>

| 事件 | A 已掌握的 L（H,D） | A 的 U（H,D） | A 可用 L−U |
| --- | --- | --- | --- |
| 完成初始化 | (2,16) | (0,0) | (2,16) |
| 发送 C0、C1 | (2,16) | (2,16) | (0,0) |
| 链路 ACK 已到达 | (2,16) | (2,16) | (0,0) |
| Switch 释放 C0 对应接收空间，更新尚未到达 | (2,16) | (2,16) | (0,0) |
| 累计 UpdateFC=(3,24) 到达 A | (3,24) | (2,16) | (1,8) |
| A 发送 C2 | (3,24) | (3,24) | (0,0) |
| C1 空间释放且 UpdateFC=(4,32) 生效 | (4,32) | (3,24) | (1,8) |
| A 发送 C3 | (4,32) | (4,32) | (0,0) |

假设 Switch 将 C0 交给后续路径或内部存储后，其接收容量真实地可以再次承诺给 A，那么才有条件归还相应信用。若它仍占用这部分空间，则不能提前宣告空间已释放。

注意 UpdateFC 更新的是累计额度：第一次归还 (1,8) 后，接收方报告累计 (3,24)，而不是在每个反馈包里仅报告 (1,8)。发送方依据累计上限和自己累计消耗的差值决定能否发送新包。

真实反馈可以按规则合并、延迟或重发；传统未缩放信用的累计 Header/Data 字段分别为 8/12 位，需要处理计数回绕；PCIe 4.0 还有可选信用缩放机制。上表只是无回绕的记账算例，不把无界整数当成实际线上字段尺寸。

### 为什么 ACK 不能释放信用？

A 收到 ACK 时，只知道 DSP A 对对应的链路传输进行了确认。此刻 C0、C1 仍可能在 Switch 的接收队列中等待，空间没有释放。

这与[链路确认和重放](../04-link-reliability/d02-ack-replay.md)的模型完全一致：重放副本保存到适用的链路确认，接收缓冲保存到空间真正可复用，主机读取记录保存到整笔读取达到完成条件。

| 等待的资源 | 恢复条件 |
| --- | --- |
| A 的发送重放资源 | 对应链路的确认推进。 |
| A 所见的接收信用 | Switch 释放接收容量，并且更新已到达 A。 |
| R0 的 Requester Tag（在主机） | 所有需要的返回数据完整正确接收，或按协议进行错误终止和恢复。 |

这三者可能在不同的时间恢复。不能因为某个 ACK 返回，便释放整笔读的 Tag，或者把所消耗的 Credit 立即加回。链路重放再次传输同一个已获信用的 TLP，不重复消费新事务层信用。

### 为什么实际设备有时报告无限 Completion Credit？

传统 PCIe 规范对收到 Completion 的某些组件有特殊规定。例如 Endpoint 必须向其链路对端宣告无限的 Completion Credit；不支持跨 Root Port P2P 转发的 Root Complex 也有相应的无限通告要求。

无限通告在初始化时用对应信用字段的全零编码表示，不是零信用，也不是实际存储空间无限。后续累计计数回绕到零是另一回事。正因对端不能依靠该方向有限 Completion Credit 限制返回，Requester 必须在发出新的 Non-Posted Request 之前，为其可能返回的 Completion 预留足够的本地接收能力。

除了数据量，还要考虑合法的最坏分段及对应包头。此处的 512 B 读取可能产生四个返回头，不能只为一个包头准备空间。

所以我们把有限 Completion Credit 算例放在 A → DSP A：接收者是 Switch，而不是必须宣告无限 Completion Credit 的普通端点。主机侧另一条链路的接收额度和 A 所看到的 DSP A 额度是各自独立的。

## 多条链路为什么仍然会互相传递反压？

回到完整的双卡拓扑。假设 Switch 的上行输出此时受其他流量影响，暂时无法继续向主机转发 A 的 Completion。

如果 DSP A 已接收的数据无法推进到后续可用资源，其接收容量就不能归还给 A。随后 A 看见信用不足，暂停新的 CplD。这个局部阻塞由下一跳逐级影响上游，形成反压。

一条物理路径上的每个链路方向维护自己的信用，Switch 可以在两条链路之间缓冲并转发。发起方不能拿第一跳的信用代表最终目标有空间，也不能把两个端口的信用相加，当成整条路径的全局额度。

B 的返回能否继续通过 Switch，还取决于具体入口/出口缓冲组织、内部交换能力、仲裁以及事务排序。后面研究 Switch 微架构时再把这些资源落实为队列与交换结构。

### TC 和 VC 又在这里承担什么职责？

PCIe TLP 中的 TC（Traffic Class，流量类别）为服务及相关排序提供分类标识。链路可以将 TC 映射到 VC（Virtual Channel，虚通道），使不同逻辑流量在同一物理链路上获得独立的流控资源。

TC0 与 VC0 是基本支持，TC0 固定映射到 VC0；其他 TC/VC 能力取决于设备及配置。本文一直使用 TC0/VC0。

多个 TC 可以映射到同一个 VC，但在一条链路上同一个 TC 只能映射到一个 VC。链路两端必须按相应映射进行通信，每个启用 VC 分别维护 P/NP/C 的头和数据信用；Completion 保持原 Request 的 TC。

这与[共同的虚通道机制](../03-routing-and-flow-control/c05-virtual-channels.md)不同层次的职责相衔接：VC 分离逻辑资源，P/NP/C 表示事务依赖所需的信用类型。多 VC 不意味着增加物理 Lane，也不自动保证各类流量的延迟。

## 资源有空位，为什么仍不能随意改变事务顺序？

Credit 回答的是：接收端能否容纳这个包。但并不是所有拥有足够信用的包此刻都可以发送。

例如 H 要先写入 A 的一个值，再读取它。在[上一笔写入](i03-pcie-tlp-read-write-completion.md)中，普通 Memory Write 没有对应的事务 Completion。如果后来的读在网络中越过尚未到达目标的写，软件可能在本应看到新值时读到旧值。

另一方面，如果所有类型的 TLP 都必须沿一个严格 FIFO 按到达次序处理，头部的 NP 请求一旦等待，后续的 Posted 请求和 Completion 也可能被堵住，破坏事务的前进条件。

因此 PCIe 的排序规则既要维持必要的先后关系，也要让某些不同类型的包能够绕过阻塞，避免不必要的循环依赖。

### 用两个对照场景理解必须保序与必须能绕过

以下只考察 PCIe 4.0 普通 Memory Request 与 Completion，在同一 TC、默认无放宽排序属性（RO=IDO=0）的情形中，比较相关转发顺序。假设链路正常工作，并满足其余适用条件。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![默认排序下的两组独立场景：先到Posted写尚未推进，后来Non-Posted读不能越过该写；另一情形先到Non-Posted因自身资源等待，具有发送资格的后到Posted和Completion必须能够绕过它，以维持前进性。](assets/pcie-ordering-and-progress.svg)](assets/pcie-ordering-and-progress.svg)

<figcaption>这里描述的是必须提供或禁止的超越能力，不是固定的包优先级。实际发送还必须符合对应信用、仲裁及其他顺序条件。</figcaption>

</figure>

第一种情形：Posted 写 W0 先到达需要经过的转发边界，普通非放宽的 NP 读 R0 后到。即使 R0 有足够的 NPH，也不应在适用的默认排序规则下超越 W0。

第二种情形：独立的 NP 请求 R1 先到达，因相应的 NP 资源暂不可用而阻塞。后来的 P 或 C 若满足自身的发送及依赖条件，应具有继续推进的机会，不能因为一个被堵住的 NP 而永远等待。

这样可以避免一类循环依赖：某个 NP 请求需要等待其他事务结束才能推进，而解除这些等待所需的事务又被堵在 NP 后面。

仅在本文选定的普通内存事务、同一 TC 且无相关放宽属性等条件下，可以从传统排序表中提取如下关系。行表示后到包，列表示先到包。

| 后到包能否超越先到包？ | P | NP | C |
| --- | --- | --- | --- |
| P | 不允许 | 必须能超越 | 可允许 |
| NP | 不允许 | 可允许 | 可允许 |
| C | 不允许 | 必须能超越 | 同一事务不允许；不同事务可允许 |

“必须能超越”表示当前序 NP 被阻塞、后到 P/C 满足自身条件时，不能把前序 NP 解除阻塞作为其继续推进的必要条件。实现须切实允许绕行，并按适用规则防止饥饿。

这不表示每次仲裁都强制选择后到包。“可允许”也不表示一定会发生超越。实际必须遵守规范的完整适用条件；这个简化表不覆盖其他事务类型及所有属性组合。

这解释了为什么对于 Switch，单纯在输出口前建立一个不允许越过队头的 FIFO，可能无法满足协议要求。但 PCIe 不规定内部一定采用某种物理队列数目或 Fabric，如何实现将在下一阶段分析。

### 哪些顺序可以放宽？

此前的例子假设普通默认属性。实际 PCIe 还提供在适用条件下放宽排序的属性，例如 **Relaxed Ordering（RO）** 和 **ID-Based Ordering（IDO）**。

RO 在规定的事务组合中允许某些包超越原本需要等待的包。例：满足适用条件且带 RO 的 Completion 可以越过较早的 Posted 请求。不能仅因普通 MRd 自己设置 RO，就认定它可以越过任何旧写。

IDO 是可选特性，在相应能力、配置及身份比较条件满足时，允许不同请求者或完成者等不相关流量放宽部分顺序限制。

同一 TC 是这里选用的顺序域；不同 TC 之间没有由这张表提供的相同排序保证，即使它们被映射到同一个 VC。软件仍需满足自身的访问及同步依赖。

这些能力有利于减少不必要的等待，但不能成为任意乱序的理由。依赖数据必须在规定的条件下发布给消费者，不能用更大的队列或更多 Tag 替代正确性约束。

例如在满足设备及平台的访问契约时，同设备的合适读回能够帮助确认前序 posted MMIO 写的交付。它仍不是任意 CPU 内存屏障、缓存维护或设备任务完成的替代品。

## 接下来怎么读

现在我们能够分别回答四个问题：单笔数据应怎样形成合法的 TLP？需要保存多少个未完成请求？下一跳是否还有空间？具备发送条件的多个包之间有哪些必须保留或允许绕过的顺序关系？

MPS、MRRS 与 RCB 确定请求/返回的分段约束；Requester ID 和 Tag、返回记录控制端到端请求窗口；Credit 控制逐跳接收容量；排序规则则约束哪些候选包可以继续推进。

在此基础上，还需知道 TLP 如何在每条链路建立可靠传输关系、遇到错误怎样重放，以及链路异常时哪些状态可以保持或必须恢复。下一篇[《PCIe 链路怎样建立，传输出错后又怎样恢复？》](i05-pcie-link-lifecycle-and-reliability.md)将沿同一双卡拓扑追踪链路的生命周期。

- [上一篇：为什么 PCIe 读取需要 Completion，而普通写入通常不需要？](i03-pcie-tlp-read-write-completion.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- [一条链路每秒到底能交付多少有效数据？](../01-foundations/a05-link-metrics.md)解释容量、方向和有效吞吐；[每个节点都在等待，为什么网络可能永远无法继续？](../03-routing-and-flow-control/c07-forward-progress.md)解释资源依赖与前进性。
- [一笔 AXI 事务怎样穿过片上 NoC？](../06-soc-interconnect/f05-axi-noc-network-interface.md)可对照不同层次的请求身份、缓冲、排序和局部资源。

## 参考资料

- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0（2017）](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)：§2.2 请求、标签与长度，§2.3 Completion 规则，§2.4 排序，§2.5 TC/VC，§2.6 信用流控，§7.5.3 Device Control 等配置字段。本文限定 PCIe 4.0 Non-Flit、未缩放信用教学例。
- AMD，[PG213：Read Completion Boundary](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Read-Completion-Boundary)、[Completer Completion Descriptor Format](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Completer-Completion-Descriptor-Format)、[Requester Completion Descriptor Format](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Requester-Completion-Descriptor-Format)：返回分段、Byte Count/Lower Address、正常与异常终止的接口实例。
- AMD，[PG195：PCIe Max Read Request Size](https://docs.amd.com/r/en-US/pg195-pcie-dma/Config-Block-PCIE-Max-Read-Request-Size-0x0C)、[PG213：Capabilities Tab](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/Capabilities-Tab)、[PG343：10-bit Tag](https://docs.amd.com/r/en-US/pg343-pcie-versal/New-Features)：请求长度、MPS 能力和不同 Tag 配置的实际 IP 示例。
- Altera，[Transaction Layer Errors](https://docs.altera.com/r/docs/683514/current/transaction-layer-errors)：请求 4 KiB 边界及 MPS 检查等约束。AMD，[PG239：Applications](https://docs.amd.com/r/en-US/pcie_phy/Applications)：Gen4 16 GT/s 与 128b/130b 编码。John D. C. Little，[A Proof for the Queuing Formula: L = λW（1961）](https://doi.org/10.1287/opre.9.3.383)：稳态在途数量与完成率的关系。
- AMD，[PG054：Flow Control Credit Information](https://docs.amd.com/r/en-US/pg054-7series-pcie/Flow-Control-Credit-Information)、[PG346：Configuration Flow Control Interface](https://docs.amd.com/r/en-US/pg346-cpm-pcie/Configuration-Flow-Control-Interface)：六类额度、累计状态、VC 和缩放信用的实现接口。
- Altera，[Throughput Optimization：Flow Control Update Loop](https://docs.altera.com/r/docs/683093/current/throughput-optimization)：信用初始化、累计 Limit/Consumed/Allocated 与更新环。AMD，[PG054：Managing Receive-Buffer Space for Inbound Completions](https://docs.amd.com/r/en-US/pg054-7series-pcie/Managing-Receive-Buffer-Space-for-Inbound-Completions)：端点无限 Completion 通告及返回容量预算。
- PCI-SIG，[Unordered I/O for Improving Performance（2024，第 9–10 页）](https://pcisig.com/sites/default/files/2026-01/PCI-SIG%20Unordered%20IO%20Webinar_Rev4_FINAL.pdf#page=10)、[ID-Based Ordering ECN](https://pcisig.com/PCIExpress/ECN/Base/ID-BasedOrdering)：传统事务排序、前进性与选择性放宽；后续 UIO 新事务不属于本文算例。AMD，[PG343：Receive Transaction Ordering](https://docs.amd.com/r/en-US/pg343-pcie-versal/Receive-Transaction-Ordering)：具体 IP 的选择性 NP 交付与排序实现，不能将其内部接口行为直接推广为所有 PCIe 组件的实现。
- 既有 Wiki：[PCIe 信用流控与重放](../../interconnect/PCIE/02-link-transaction-basics/credit-flow-control-and-replay.md)、[Posted、Non-Posted 与排序](../../interconnect/PCIE/02-link-transaction-basics/posted-nonposted-completion-ordering.md)、[PCIe 读取的完整 RTT 与 Tag 窗口](../../interconnect/PCIE/04-data-path-dma-interrupts/pcie-read-completion-latency.md)、[带宽、Credit、MPS 与 MRRS](../../interconnect/PCIE/05-performance-debug/bandwidth-latency-credit-mps-mrrs.md)。
