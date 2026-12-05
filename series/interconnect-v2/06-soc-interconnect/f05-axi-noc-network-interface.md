# 一笔 AXI 事务怎样穿过片上 NoC？

在前面的算例中，计算单元 C 可以通过 AXI4 从 SRAM 控制器 M 的 `0x4000_0120` 读出 42。我们已经知道怎样交付读地址、返回读数据，以及在不同接口之间进行转换。

另一方面，[片上网络的路由与流控](../03-routing-and-flow-control/README.md)研究的是数据包、Flit、逐跳交接和交换资源。

但 AXI 的 AR、R、AW、W、B 并不是普通路由器处理的网络包。两者怎样连接？C 发出一个地址，经过多跳网络之后，M 怎样知道要访问哪个字节，返回的 42 又怎样交还给原来的 AXI 事务？

## AXI 接口与 NoC 在哪里相接？

沿用[已有的 Mesh 拓扑](../03-routing-and-flow-control/c01-routing.md)：4 × 4 个交换节点 R0～R15，C、D 分别连接 R0、R1，M、N 分别连接 R6、R7。

现在明确每个端点处还有一个**网络接口（Network Interface，NI）**。将 C 侧的 NI 记为 S，M 侧记为 T。C 和 M 均采用 32 位 AXI4；Mesh 内部使用此前的 128 位（16 B）Flit，节点间双向连接。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![C 经源 NI S 接入 R0，读请求沿 R0、R1、R2、R6 到达目标 NI T 和 M；42 的返回包沿 R6、R5、R4、R0 到达 S，再交给 C。](assets/axi-noc-round-trip.svg)](assets/axi-noc-round-trip.svg)

<figcaption>蓝色为请求，绿色为返回。保持 X 为列、Y 为行的 XY 路由规则；两侧 AXI 接口分别握手，内部使用教学包格式和 Flit 传输。</figcaption>

</figure>

从 C 的 AXI 接口观察，S 是接纳请求并返回响应的目标端；从 M 的 AXI 接口观察，T 又是向 M 发起访问的发起端。

中间的路由器并不直接解释 C 的 ARVALID、ARREADY，也不执行 SRAM 读取。它们接收网络传输单元，依据目的地、资源状态及路由规则转发。

| 对象 | 主要职责 |
| --- | --- |
| C、M | 提出读写操作、提供存储服务 |
| 源 NI S | 接纳 AXI 请求，确定目的地、形成网络传输对象；匹配并恢复 AXI 响应 |
| Router | 按网络路由与流控规则推进包或 Flit |
| 目标 NI T | 从网络恢复目标接口所需信息，并将响应转入返回网络 |

在实际产品中，AXI 接入端可能称 SI（Subordinate Interface），输出端称 MI（Manager Interface），NI 的名称又可能不同。这里按当前观察接口区分角色，不根据模块名称猜测信号方向。

NI 主要解决端点事务与网络传输的映射。协议桥则连接不同的接口协议，两种职责可以组合在一个模块中。连接两个独立网络域的 Gateway 还可能承担跨域转发与地址转换。

## 源 NI 怎样将读地址变成一个请求包？

先只跟踪原来的 4 B 读取。C 在 AR 上提交下面的信息。

| AXI 字段 | 值 |
| --- | --- |
| ARADDR | `0x4000_0120` |
| ARSIZE / ARLEN / ARBURST | 2 / 0 / INCR |
| ARID | 0 |

地址及其他属性已经准备好，但源 NI 必须能够接纳，AR 才能完成握手。

S 至少需要为此次请求安排在途记录，以及使其能够继续推进的资源。否则，它可以让 ARREADY 保持为 0。只有在 S 真正接纳请求之后，C 才能撤下这份有效信息。

### 地址怎样确定网络目的地？

[SoC 地址映射](f01-soc-address-and-register-access.md)已经给出三个窗口。继续沿用这份教学地址表：

| 物理地址范围（含末端） | 目标 | 本例网络位置 |
| --- | --- | --- |
| `0x4000_0000`～`0x4000_FFFF` | M 的 SRAM | R6 |
| `0x5000_0000`～`0x5000_FFFF` | N 的 SRAM | R7 |
| `0x6000_0000`～`0x6000_0FFF` | C 的控制寄存器 | C 侧控制接口 |

S 对 `0x4000_0120` 进行地址范围译码，得到目的端 M 及窗口内偏移 `0x120`。

于是读请求具备两个不同的信息：到哪个网络端点去，以及到达端点后访问什么位置。将访问地址改为 `0x4000_0124`，网络目的端仍是 M，但它读取的是下一个字。

本例选择在包中保留目标窗口内偏移，由目标 NI 恢复本地地址。真实系统也可能保留完整系统地址、重映射后的地址或其他足以确定目标访问位置的信息。

S 只有在允许从本发起接口访问相应目标及地址时，才可以继续路由。地址翻译、访问权限与网络地址译码是不同机制；NI 必须按系统规定检查或传递相应属性，不能用命中地址代替授权。若地址无法译码，须按 AXI 契约返回相应译码错误及完整的规定响应，而不是把已接纳请求静默丢弃。

### 为什么还要给这个请求一个网络标签？

C 的 ARID=0 用于 AXI 接口上的事务关联和顺序约束。但 S 还需要关联自己的在途请求，以便从网络返回的信息中恢复原 ID 和响应位置。

假设 S 给本次读取分配一个内部标签 7（Tag）。它保存标签对应的原 AXI ID、访问大小、目标、剩余响应等信息。

按照此前[传输粒度](../01-foundations/a04-transfer-granularity.md)的教学格式，我们让请求使用一个 16 B 头 Flit，其中包含以下逻辑信息：

| 内容 | 本例取值与用途 |
| --- | --- |
| 消息类型 | Read Request |
| 目的端 | M，对应 R6 |
| 返回信息 | 源 NI S |
| 内部标签 | 7 |
| 目标访问 | 偏移 0x120，单拍 4 B，INCR |
| 必要属性 | 维持原访问语义所需的权限及控制信息 |

这是教学包所承载的信息，不是固定的比特布局，也不是 AXI 规范定义的包格式。

现在包中还没有 42。S 只知道需要从 M 取回 4 B，并记得返回时如何识别这笔事务。

## 请求怎样穿过交换节点？

S 将请求包放入注入队列。当网络能接纳该 Flit，并且所需的传输资源可用时，它才从 S 交给本地交换节点 R0。

沿用[XY 路由](../03-routing-and-flow-control/c01-routing.md)，先调整 X 坐标，再调整 Y 坐标。

从 C 旁的 R0（0,0）到 M 旁的 R6（2,1），依次经过 R0 → R1 → R2 → R6，最后由 R6 的本地端口交给 T。

每一跳仍需要等待出口资源及下游接纳条件，不能因为已经计算出路由就认为包已经向前移动。这里不再重复仲裁、缓冲和信用分配的工作机制。

当 T 收到完整请求，它从包中恢复访问所需信息。假设 M 的本地 AXI 口仍采用系统地址，T 就重新构造 ARADDR=`0x4000_0120`、ARSIZE=2、ARLEN=0。

T 也会记录原返回端 S 与网络标签 7。假设本次本地 AXI 访问分配 ARID=2；这个 ID 是 T 与 M 之间的标识，不需要等于 C 的原 ARID=0。

T 通过自己的 ARVALID 与 M 的 ARREADY 完成握手。至此，M 才接纳了实际的读取要求。

## 读到 42 后，怎样让它回到 C 的 AXI 接口？

M 通过 R 通道将 42、RID=2、RRESP=OKAY、RLAST=1 交给 T。T 根据本地事务记录，确定这份响应应该返给 S，并携带原内部标签 7。

继续采用教学包格式，一个 4 B 读响应由两个 16 B Flit 构成：第一个为头 Flit（包含返回目的端、标签、响应状态等信息），第二个容纳 4 B 数据及 12 B 填充。

回程也执行 XY 路由。由于源、目的位置交换，这次依次经过 R6 → R5 → R4 → R0，再交给 S。

注意，回程不是去程的原路逆序。只要按照相应的路由条件找到返回端，便不需要让返回包记住去程经过的全部节点。

### 从第一次 AR 握手到最终 R 握手

为了复算一次事务，假设系统各部分同钟，Eₙ 表示上升沿。每次交接完成后，新的内容最早在下一沿继续交付。每段链路每方向每沿最多交付一个完整 Flit。

这里采用简化的逐跳传输模型，不另计交换流水及信用反馈延迟。缓冲槽充足，能够同时转发先前的 Flit 和将新 Flit 接纳到另一空槽；除 C 的最后一次停收外，没有其他竞争。

<figure class="micro-diagram" style="max-width:980px; margin:1.2rem auto" markdown="1">

[![E1 源 AXI AR 接纳，E2 至 E6 请求经过 Mesh 至目标 NI，E7 和 E8 完成本地 AXI 访问，E9 至 E14 两个返回 Flit 流水通过回程，E15 返回等待，E16 原 AXI R 握手，E17 本地结果可用。](assets/axi-noc-transaction-timeline.svg)](assets/axi-noc-transaction-timeline.svg)

<figcaption>一次独立的教学时序。Req、Hdr、Data 分别表示请求、返回头及返回数据 Flit；表中每一项是该沿实际交付的事件，而不是固定硬件周期数。</figcaption>

</figure>

| 采样沿 | 实际交付或状态变化 |
| --- | --- |
| E₀ | C 提出 AR，尚未接纳 |
| E₁ | C → S：AR 握手，S 保存标签 7 对应的事务 |
| E₂ | S → R0：请求 Flit 注入网络 |
| E₃ | R0 → R1：请求 Flit |
| E₄ | R1 → R2：请求 Flit |
| E₅ | R2 → R6：请求 Flit |
| E₆ | R6 → T：完整请求包交给目标 NI |
| E₇ | T → M：本地 AR 握手，ARID=2 |
| E₈ | M → T：本地 R 握手，RID=2、42、OKAY、RLAST=1 |
| E₉ | T → R6：返回头 Flit |
| E₁₀ | T → R6：数据 Flit；R6 → R5：返回头 |
| E₁₁ | R6 → R5：数据；R5 → R4：返回头 |
| E₁₂ | R5 → R4：数据；R4 → R0：返回头 |
| E₁₃ | R4 → R0：数据；R0 → S：返回头 |
| E₁₄ | R0 → S：数据，S 收齐返回包 |
| E₁₅ | S 的 RVALID=1，C 的 RREADY=0，保持有效信息 |
| E₁₆ | R 握手，C 收到 RID=0、42、OKAY、RLAST=1 |
| E₁₇ | 按本例微架构约定，C 的本地结果 X 可用 |

E₈ 时，M 的本地读事务已在它与 T 之间的接口完成。但是 C 尚未收到 42。

E₁₃ 时，S 已接纳返回头，可以知道标签属于哪一笔读，但数据 Flit 仍在 R0。直到 E₁₄，S 才收齐返回包，并按照原 AXI 事务形成数据与状态。

E₁₅，虽然返回信息已位于 C 旁的 AXI 接口，仍没有交付。E₁₆ 才是 C 侧事务响应完成的时刻；E₁₇ 的本地结果可用还受 C 内部的写回通路约束。

若从 C 侧 AR 握手到最终 R 握手统计延迟，本例是 **16 − 1 = 15 个周期**。它包括了源端转换、网络去程、目标访问、回程、重组以及发起端最后的等待。

### 为什么网络带宽与 AXI 数据带宽不同？

本例的 AXI 有效读取量为 4 B，但内部去程传一个 16 B Flit，回程传两个 16 B Flit。

只统计三个节点间链路上的传输，每个 Flit 经过三跳，便是 3 + 6 = 9 个 Flit-hop，即 9 × 16 = 144 Byte-hop。两端的本地注入和移出未计入。

这不是 144 B 的应用载荷，也不是单条链路必须连续传出的字节数。它反映的是所需的节点间传输资源；实际延迟还受链路、并发、缓冲与目标服务约束。

更多带宽口径见[一条链路每秒到底能交付多少有效数据？](../01-foundations/a05-link-metrics.md)。

## 为什么一个 AXI ID 不能直接充当全局网络标签？

现在恢复多笔在途访问。除了 C 访问 M 的 42，再让它访问 N 中的 99，原 AXI ID 为 1；源 NI S 为第二笔读分配标签 8。

另外假设 D 的网络接口 U 也能访问 M。它发起另一笔读取，原 ARID=0，目标是 `0x4000_0124` 的 43，并在自己的标签空间分配标签 7。

这里三笔都是独立的单拍读取，沿用前面已设定的存储数据。它们形成以下就近记录：

| 发起接口 | 原 ARID | 源 NI 内部标签 | 目的端 | 地址 |
| --- | :---: | :---: | --- | --- |
| C → S | 0 | 7 | M | `0x4000_0120` |
| C → S | 1 | 8 | N | `0x5000_0120` |
| D → U | 0 | 7 | M | `0x4000_0124` |

AXI ID 可以在不同发起接口重复，独立 NI 中的标签也可以重复。但网络回程必须能区分 S 的标签 7 与 U 的标签 7。本例使用源 NI 和内部标签的组合标识。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![两个原 ARID0 的请求来自不同源 NI，S 和 U 可各自分配 tag7；目标 T 用不同本地 ID 保存返向映射，S 恢复原 RID；第二笔同原ID时须按事务队列顺序交付。](assets/axi-noc-id-mapping.svg)](assets/axi-noc-id-mapping.svg)

<figcaption>网络标签用于跨域事务匹配，AXI ID 属于各观察接口的关联及顺序域，目的地决定路由。此图的 ID 分配仅为示例，实际实现可以采用队列、重映射表或其他机制。</figcaption>

</figure>

T 收到来自 S 和 U 的请求时，可以分别分配本地 ARID=2 和 3。它在本地保存 ID=2 对应（S,7），ID=3 对应（U,7）。

若 M 先返回 RID=3，T 就知道应将其送向 U，而不是 S。随后 U 根据自己的 tag7 查找原 ID，并向 D 返回 RID=0。

本例中的本地 ID 对每笔在途读是唯一的。实际实现也可以向 M 发出多个相同 ID 的访问，通过该 ID 的有序队列关联返回，而不必为每笔读分配唯一的本地 ID。

### 内部匹配成功，是否就能立即交付原 AXI 响应？

假设 N 的响应先到达 S。S 查 tag8 恢复原 RID=1；C 根据自己的在途记录将 99 交给相应的结果位置。因为两笔读的原 ID 不同，允许它先完成。

但如果 C 将两笔读都指定 ARID=0，S 仍然可以为它们分配不同 tag。现在 tag7、tag8 属于同一个原 AXI ID 的有序事务队列。

即使 tag8 的全部结果已经返回，S 也不能先在 C 的 R 通道交付它。按照[AXI 的同 ID 排序规则](f03-axi-burst-outstanding-ordering.md)，它必须先交付 tag7 对应的完整响应。

因此，源 NI 不只要找到返回数据属于谁，还要判断什么时候允许将它交给发起端。如果内部返回允许乱序，NI 可以使用重排缓冲，或者限制会造成违规返回顺序的请求提前下发。

目的地标记与内部标签也不能混用：前者决定包走向哪里，后者决定返回信息归属哪次操作。路由器通常不负责恢复完整的原 AXI 顺序。

## 如果一次 AXI Burst 对应多个网络包，怎样恢复数据拍？

在[四拍读取](f03-axi-burst-outstanding-ordering.md)中，C 从 M 读取的 42、43、44、45 共 16 B。32 位 AXI R 接口要交付四拍，而在本例的网络格式中，这 16 B 刚好容纳一个数据 Flit。

因此可以用一个头 Flit 和一个数据 Flit 返回。S 拆包后再按四个 4 B 数据拍提供 R，并随各拍恢复响应状态；只有第四拍的 RLAST=1。

这说明一个 AXI Beat 并不一定对应一个网络 Flit。网络传输粒度与端点接口数据宽度可以不同。

### 从两份返回片段恢复一笔 64 B 读取

接下来单独进行 64 B 读取实验，沿用共同基础中的算例。C 使用 32 位 AXI4，从 `0x4000_0120` 发出一笔 SIZE=2、LEN=15 的对齐 INCR 请求，预期十六个数据拍。

假设内部每个响应包最多携带 32 B 有效读数据，且本例保留一个 16 B 的独立头 Flit。T 需要生成两个响应包：

| 响应片段 | 标签 | 相对于原请求的字节偏移 | 有效数据 | Flit 数 |
| --- | :---: | ---: | ---: | :---: |
| P0 | 7 | 0 | 32 B | 3 |
| P1 | 7 | 32 | 32 B | 3 |

两包都采用一个头加两个数据 Flit。标签与偏移让 S 能确定每一份数据在同一事务内的位置。每拍的响应状态等必要信息也必须被正确传递与关联。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![一个 64 B 的 AXI 读响应拆为两个各 32 B 的内部返回包，标签相同而偏移分别为 0 和 32；先收后半段也需按偏移重组为 16 个有序 AXI 数据拍。](assets/axi-noc-response-reassembly.svg)](assets/axi-noc-response-reassembly.svg)

<figcaption>此处额外假设内部允许两段返回不同次序，例如目标 NI T 在缓冲并收齐整个 64 B 本地响应后，选择不同的封包发送次序。这不是固定 XY 路由必然使同一流乱序的结论。</figcaption>

</figure>

如果 P1 先到，S 可以先填充原请求的后半段。但不能把它的第一个字当作原 AXI Burst 的第一拍交给 C。

等 P0 到达之后，S 可以按照原先的地址序列，从偏移 0 开始逐拍提供数据。这种先完全重组再交付的方式只是一个实现，也可以在必要顺序和完整性均满足时边接收边向 AXI 交付。

即使 P0 和 P1 都有各自的包尾，也不能把它们都当成原 AXI 访问的 RLAST。对于 C 来说，仍然只有一笔读事务，RLAST 只在第十六个数据拍声明。

上述拆分只是改变网络承载方式，未规定一定要把 M 侧访问拆为多笔 AXI。若转换器因目标能力或其他约束确实要拆分下游 AXI 事务，仍须遵守访问属性、地址边界与原事务的完成语义。

错误同样需要匹配到原事务及相应数据范围，并按协议产生规定的响应。不能只因一个内部包报错，便让上游 AXI 读无故减少数据拍数。

## 写事务为什么还要处理 AW 和 W 的关联？

另做一次独立的写入实验，沿用此前的 W0：C 从 `0x4000_0140` 开始向 M 写两个整数 50、51。其 AWID=0，AWSIZE=2，AWLEN=1，AWBURST=INCR。

两次 W 交付均采用 WSTRB=1111，第二拍 WLAST=1。写地址及数据可能在不同的时间到达 S。

S 不能只看见一个 WDATA 就决定发往哪个目标，因为 W 通道没有 WID 和写地址。它需要按 AXI4 写地址发出顺序正确关联 W，并根据对应 AW 确定目的端。

假设本例有足够缓冲，S 等写地址和两拍数据全部接纳，再组成一个写请求包。教学格式用一个 16 B 头，以及一个包含 8 B 有效写数据和 8 B 填充的数据 Flit。两拍的字节选通等信息也保留。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![C 的 AW 和两个 W 数据拍经源 NI 关联成一个写请求包，目标 NI 恢复本地 AXI 写，M 返回 OKAY，源 NI 从单 Flit 写响应恢复 BID0 并交付 C。](assets/axi-noc-write-path.svg)](assets/axi-noc-write-path.svg)

<figcaption>本例选择先收齐再封包，且成功响应来自最终目标，不采用提前写响应。也可以实现流式封包，但必须保留事务关联及数据顺序。</figcaption>

</figure>

T 收到写请求之后，在本地 AXI 接口提供相应 AW 和两个 W。虽然这些信息来自同一个包，两个通道仍按各自的握手推进。

M 完成相应访问后产生 B 响应。T 将状态与返回标签形成一个写响应 Flit，送回 S；S 查找原 AWID=0，然后以 BID=0 把结果交给 C。

S 接纳最后一个 W 并不是写事务结束，M 侧 B 被接纳也不等于 C 侧 B 已交付。在本例约定的最终目标响应条件下，C 仍要等自己的 B 握手。

若桥或 NI 将一个写事务拆分为多个下游写事务，则需按相应转换规则汇总响应，再返回原事务的一份 B。允许提前响应的访问属性及其保证仍应按照 AXI 契约理解。

## NI 的哪些资源会限制事务继续推进？

回到单拍读取的时间轴。E₂ 之后，请求 Flit 已经离开 S 的注入缓冲，但标签 7 对应的事务还在等待响应。

网络每跳转发后可以按各自的流控规则释放缓冲空间，这与 S 是否已经完成整个 AXI 事务不是同一件事。

| 资源 | 本例中的占用与释放边界 |
| --- | --- |
| S 的注入缓冲 | E₂ 请求交付后，若不再需保留该副本，可复用 |
| 网络中的 Flit 槽 | 向下一级完成相应交付后，按实际流控契约回收 |
| T 的目标事务记录 | E₆ 保存返回信息，E₇ 到 E₈ 跟踪本地访问，待返回信息安全移交后可释放 |
| S 的返回及重组空间 | 收到响应 Flit 后，保存尚未交付的有效信息 |
| S 的原事务记录和 tag7 | 本例保留到 E₁₆ 原 R 握手，之后不再需要才释放 |

正如[在途事务](f03-axi-burst-outstanding-ordering.md)中所见，若 C 的 RREADY 长期为 0，返回空间会逐渐占满。S 即使有空闲请求注入槽，也可能因没有地方保存后续结果而停止接纳新的 AR。

因此，一个实现可以在接受新的读事务之前检查对应记录、返回容量及其他必要资源，或者采用能够保证后续消费的流控策略。不能只按网络链路是否空闲来决定是否接受任意数量的事务。

这是 NI 中不同资源的使用期限。对 DMA 来说，[返回空间的预留](../../microarchitecture-v2/05-data-movement/e02-outstanding-requests-and-completion.md#buffer-reservation)也有相同的约束。

### 为什么实际 NoC 常区分请求与响应资源？

若请求和响应共享有限的接收槽，而入站请求又要等待响应被接纳之后才释放槽，就可能形成[协议层面的循环等待](../03-routing-and-flow-control/c07-forward-progress.md)。

一种解决途径是让响应具有独立的接收与推进资源，或者为事务提前保留足够的处理及返回空间，使响应不依赖被它堵住的请求槽。

例如可以利用不同虚拟网络或不同物理通道承载某些消息类型。关键是这些类别需要真正映射到能够独立推进的资源，不只是为包头设置不同类型。

这能够解除特定的协议依赖环，但不自动保证整个 SoC 的前进性。仍须检查路由依赖、NI 申请资源的顺序、目标服务与发起端实际消费响应的条件。

若发生传输错误、超时或复位，也不能以一个内部标签已释放作为充分的恢复条件。是否仍有迟到的响应，以及原事务怎样结束，需要遵守相应的[链路和事务恢复契约](../04-link-reliability/d03-link-lifecycle.md)。

## NoC 在真实 SoC 中如何连接控制路径和数据路径？

现在把这些机制放回最初的 H、C、M、N 系统。

对于 H 启动 C 的寄存器访问，`0x6000_0000` 的地址映射指向 C 的控制目标端。数据搬运则由 C 或 DMA 的发起端接口提出新的内存访问。

这些是不同的事务路径，并非 CPU 写一次 CMD 后，原写事务就一直穿越所有计算和存储模块直到任务结束。

| 访问需求 | 可能的实际路径 | 观察的完成边界 |
| --- | --- | --- |
| CPU 配置 C 的 CMD 或查询 STATUS | H → 源 NI → NoC → 目标 NI → 控制接口桥 → C 的寄存器 | 原 CPU 访问的响应；任务另有状态 |
| C 从片上 SRAM 取数 | C → S → NoC → T → M | 原 AXI 读响应及 C 内部数据可用 |
| DMA 访问外部 DRAM | DMA 发起口 → NI → NoC → 存储控制器 | 访问响应、搬运任务完成与结果可见性 |
| DMA 把数据交给计算通路 | 内存映射读 → DMA 缓冲 → 流接口 | 所需数据交付与任务依赖满足 |

这里没有规定 H 或 DMA 的具体 Mesh 坐标，它们可以按系统设计连接在其他端口或其他层级的互连上。

一个控制目标可以位于 AXI4-Lite 或 APB 子系统，因此目标 NI 后还可能有[协议、位宽与时钟转换器](f04-soc-bridges-and-streaming.md)。

DMA 则可能同时是控制路径上的目标和数据路径上的发起端。软件使用的地址、设备可用的 DMA 地址以及 NoC 的目标标记，不一定属于同一个地址空间。

关于设备访问的地址翻译和权限，见[为什么不能总是将 CPU 使用的地址直接交给计算设备？](../../storage-v2/05-address-translation/e04-device-address-translation.md)。关于描述符与任务通知，见[驱动怎样告诉设备有一项工作需要执行？](../../compiler-runtime/05-device-driver/e03-command-submission.md)。

当 DMA 或 C 完成任务时，它可以更新 STATUS 或发出中断等通知。只有满足该设备规定的数据可见性及结果可用条件，消费者才可以使用输出。

## 在真实 NoC 中对照这些职责

### AMD Versal：从 AXI 接入到 NoC Packet Protocol

AMD Versal 的 PG313 将 AXI 接入点称为 NMU（NoC Master Unit），将通向目标的接出点称为 NSU（NoC Slave Unit），中间由 NPS（NoC Packet Switch）推进内部网络包。

这里的 Master、Slave 名称对应连接的端点角色。对发起 AXI 访问的外部 IP 而言，NMU 实际承担接纳其请求的接口职责。

NMU 可以进行目的端查找、地址与协议转换、时钟域适配、读请求拆分、内部标签分配及封包。NSU 再转换回目标接口或相应内存服务接口。

PG313 还描述了内部读重排缓冲（RROB）：根据可用记录分配内部排序标签，按原 AXI ID 维护关联和顺序，再从已返回的数据中选择能合法交付的响应。

写响应跟踪器则可以收集拆分后的多个子写响应，再形成原写事务的一份 B；其 Single Slave per ID（SSID）检查还会限制未完成的同 ID 写跨向不同目标。

这些分别对应本篇的 S、T、网络转发以及按 ID 恢复响应，但产品的内部状态和编码与教学示例不同。

例如 Versal 包域数据通路为 128 位。PG313 所示读请求占一个头 Flit，而读返回使用若干数据 Flit；没有要求额外的独立读返回头 Flit。对齐 64 B 写入的示例则需要一个头和四个数据 Flit。

因此本篇 4 B 读取的两个返回 Flit 只是这套教学网络的格式，不是 AXI 或 Versal 的固定开销。

### FlooNoC：将 AXI 顺序处理放在网络接口

开源 FlooNoC 提供称为 Chimney 的 NI，将 AXI 接口转换为其内部链路协议，路由器主要处理网络资源与转发。

论文与公开实现说明给出了采用重排缓冲的端点方案，也给出了通过约束并发及目的地来维持顺序的方案。后者减少部分重排资源，但依赖其具体注入限制和保序条件。

例如其采用重排缓冲的方案可以在注入前预留响应存放空间；论文还使用分开的物理传输资源组织不同类型的流量，以减少特定的依赖与争用。

这种设计思路与本篇同 ID 返回的两种处理方式相对应。不同实现对内部标签、消息类型、物理链路和缓冲的组织可以有很大差异，不能从支持 AXI4 就推断它们采用同一套 NoC 包格式。

## 回到最初的问题

一次 AXI 事务穿过 NoC，并不是将五条通道的信号原样复制到每条网络链路。

源 NI 需要理解访问要求和接纳契约，将地址映射为目标、记录事务并形成网络传输对象；路由器负责逐跳推进；目标 NI 恢复目标操作，再将响应沿相应路径送回。

源端还需要根据内部标签、返回数据位置及原 AXI 排序规则恢复响应。最终只有在原接口满足相应握手与结束条件时，才能宣布该事务的接口响应完成。

至此，我们已经沿着同一算例，从寄存器地址访问、五通道握手、多笔在途、桥接，一直走到一个多跳 NoC 上的完整事务。

前面的例子没有引入多个缓存副本对同一地址的协作。如果 CPU 或设备保存了同一数据的缓存副本，单纯的 AXI 读写和响应顺序是否就能保证读取到正确数据？接下来可以进入[缓存一致性与一致性互连](../07-coherent-interconnect/README.md)。

- [上一篇：接口、位宽与时钟不同的模块怎样连接？](f04-soc-bridges-and-streaming.md)
- [返回片上事务与 SoC 互连](README.md) · [新版系列导读](../README.md)。
- 对照[交换节点内部](../02-switching-architecture/b02-switch-node.md)、[分组推进](../03-routing-and-flow-control/c04-packet-switching.md)和[互连性能分析、建模与设计权衡](../18-performance/README.md)。

## 参考资料

- Arm, [AMBA AXI and ACE Protocol Specification, IHI 0022H (2020)](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf)，§A3–A6：AXI4 事务、错误响应、访问属性、标识及顺序约束。
- AMD, Versal Adaptive SoC Programmable NoC and Integrated Memory Controller, PG313 v1.1：[NoC Communication](https://docs.amd.com/r/en-US/pg313-network-on-chip/NoC-Communication)、[Addressing](https://docs.amd.com/r/en-US/pg313-network-on-chip/Addressing)、[Read Transactions](https://docs.amd.com/r/en-US/pg313-network-on-chip/Read-Transactions?contentId=m1XdimEA6OVj8nzhHnt8qw)、[NoC Slave Unit](https://docs.amd.com/r/en-US/pg313-network-on-chip/NoC-Slave-Unit)：实际端点、路由及事务转换职责。
- AMD, PG313：[Read Reorder Buffer](https://docs.amd.com/r/en-US/pg313-network-on-chip/Read-Reorder-Buffer)、[Write Response Tracker (Single Slave per AXI-ID)](https://docs.amd.com/r/en-US/pg313-network-on-chip/Write-Response-Tracker-Single-Slave-per-AXI-ID)、[Packetization Overhead](https://docs.amd.com/r/en-US/pg313-network-on-chip/Packetization-Overhead)：实际 ID、顺序维护、响应聚合与封包开销。
- Tim Fischer et al., [FlooNoC: A 645 Gbps/link 0.15 pJ/B/hop Open-Source NoC with Wide Physical Links and End-to-End AXI4 Parallel Multi-Stream Support, IEEE TVLSI (2025)](https://arxiv.org/html/2409.17606v2)，§III：端点 NI、物理链路与 AXI 顺序维护。
- PULP Platform, [FlooNoC Network Interfaces (Chimneys)](https://pulp-platform.github.io/FlooNoC/floonoc/chimneys/)：地址映射、事务标识配置及重排缓冲。
- 既有 Wiki：[一次读取怎样变成 NoC 里的请求包和返回包？](../../interconnect/NOC/05-system-integration/ni-network-interface-design.md)、[地址映射与路由](../../interconnect/NOC/05-system-integration/address-map-and-routing-table.md)、[事务拆分、顺序与完成](../../interconnect/NOC/05-system-integration/transaction-ordering-and-completion.md)。
