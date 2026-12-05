# 同一份数据送往多个目的端，必须发送多份吗？

在[多个计算单元协作](../../microarchitecture-v2/06-resource-cooperation/f03-multiple-compute-units.md)时，三个 Tile 可以分别计算矩阵乘法中不同的输出行。它们使用不同的 A 数据，却可能需要完全相同的一块 B 数据。

假设这块 B 数据已经在另一个 Tile 的本地存储中。三个计算 Tile 都需要收到它。最直接的办法是向每个目的端分别发送一次。

但如果这三份数据在经过网络时，有很长一段路径完全相同，能不能让这段路径只传输一份，到真正需要分开的地方再复制？

## 三个目的端分别需要收到什么？

沿用[路由文章中的 4 × 4 Mesh](../03-routing-and-flow-control/c01-routing.md)。交换节点 R0 至 R15 从左到右、从上到下编号，X 向东，Y 向南。这次改变端点用途：T0、T2、T6、T7 是分别接在 R0、R2、R6、R7 的四个 Tile。

T0 的本地存储中有一块 64 B 的数据 X，需要交给目的地集合 {T2, T6, T7}。每个目的端都需要完整的 X，而不是各收到其中的三分之一。

为便于分析，沿用前文[分组推进](../03-routing-and-flow-control/c04-packet-switching.md)的教学格式：

- 64 B 载荷加 16 B 包头，构成一个 80 B 的包，即五个 16 B Flit。
- 相邻路由器之间为全双工连接，每个方向每周期最多传输一个 Flit。
- 单播包与多播包采用等长包头，假设 16 B 已足够表达各自的控制信息；数据内容相同。
- 先只跟踪成功的去程数据，不计组配置、确认、重传、额外编码及竞争流量。

实际协议可能需要更多包头字段，或者将 X 拆成多个包。这里的格式和容量仅用于比较，不能视作某款产品的参数。

## 在源端重复发送会发生什么？

此前的点到点通信只指定一个目的端，这种通信称为**单播（Unicast）**。T0 可以生成三个单播包，它们携带相同的 X，但包头中的目的端不同。

采用前文的 XY 路由，三个包分别经过以下路径。这里以 Local 表示从路由器通往本地 Tile 的输出。

| 目的端 | 路由器间路径 | 跳数 |
| --- | --- | ---: |
| T2 | R0 → R1 → R2，再由 Local 交付 | 2 |
| T6 | R0 → R1 → R2 → R6，再由 Local 交付 | 3 |
| T7 | R0 → R1 → R2 → R3 → R7，再由 Local 交付 | 4 |

注意，三个包都要经过 R0 → R1 和 R1 → R2。如果网络只会转发单播包，每条共享链路就需要传输三次 X 对应的包。

这与程序向网络接口（NI）提交几次命令不同。即使只提交一条分发命令、只从 T0 的 SRAM 读取一次 X，NI 也可以生成三个单播包；此时网络仍要承担三次注入和上述重复传输。

## 能不能在需要分开的地方再复制？

三个单播包经过 R2 之前，所需要传输的载荷完全相同，下一跳也完全相同。

因此，可以让 T0 只注入一个包，不再只指定一个目的端，而是指定整个集合 {T2, T6, T7}。R0 和 R1 都只把这个包向东交给下一跳。

到达 R2 后，三个目的端需要沿不同的方向继续前进。此时才需要复制数据，生成三个分支：

| R2 的输出 | 该分支负责交付的目的端 |
| --- | --- |
| Local | T2 |
| S（南） | T6，下一跳为 R6 |
| E（东） | T7，下一跳为 R3 |

R3 收下东向分支后继续向南转发。R6 与 R7 最后各通过自己的 Local 输出将数据交给对应 Tile。

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" tabindex="0" aria-label="比较同一个 Mesh 中三个单播包的重复路径与一个多播包在 R2 分支的路径" markdown="1">

[![T0 向 T2、T6、T7 分发相同载荷。三个单播包分别经过共享的 R0 到 R1、R1 到 R2 链路；多播包在两条共享链路上只传一次，在 R2 分为本地、南、东三个分支。](assets/multicast-path-comparison.svg)](assets/multicast-path-comparison.svg)

<figcaption>同一 4 × 4 Mesh 的上半部分。箭头上的次数表示对应有向链路上的包传输次数，不表示实际传输时刻。多播不增加物理连接，而是改变已有连接上承载的包。</figcaption>

</figure>

将目标集合中的各个端点连接起来的这组有向路径，构成了一棵以 T0 为根的**多播树（Multicast Tree）**。这里，先将三条 XY 单播路径合并，再在它们分开的地方产生分支。

即使底层物理拓扑是 Mesh，某次通信也可以沿树形路径推进。反过来，即使物理拓扑是一棵树，如果交换节点没有相应的复制机制，仍可能需要逐个单播。

这种合并不是任意路径都能直接完成的。构造中各目的端沿树恰好有一条路径，分支负责的目的地互不重叠。实际路由规则及资源控制还需要保证正确交付和前进性；不能把单播 XY 的无死锁论证直接套用到多播分支的共享资源上。

### 多播和广播的区别是什么？

**多播（Multicast）**描述将同一份数据分发给指定的多个目的端。**广播（Broadcast）**则描述将数据分发给一个约定范围内的全部接收者。

本例只选择 T2、T6、T7，而其他 Tile 不需要 X，因此是多播。如果通信域本来就只有这三个接收者，针对该域的广播也可以具有相同的目的地集合。

广播的范围可以是一个阵列、一组 Tile 或一个更大的网络域；发起者是否也接收，由接口约定决定，不是所有物理节点都必须接收。

单播、多播和广播描述交付目标，并不直接指定实现。一次广播操作可以由多次单播实现，也可以使用支持复制的交换网络或专用广播通路。

## 路由器究竟怎样复制数据？

在[交换节点内部](../02-switching-architecture/b02-switch-node.md)，我们已经认识了输入缓冲区、包头解析、路由计算、交换结构和输出端口。

过去，一个单播包的路由结果只需要选择一个输出。现在，R2 必须能够表达一个包同时有多个待交付出口的需求。

一种实现是给网络中的 16 个位置分配 16 位目的地掩码（Destination Mask），每一位对应一个目的端。只需将 T2、T6、T7 对应的位设为 1，便可以用同一个字段表达本例的目标集合。

在 R2 解析包头时，路由逻辑将目标集合按下一跳分成三个互不重叠的子集，并记录 Local、S、E 三个输出需求。向每个分支生成的包头只需表达该分支仍负责的目的地。

真实实现不一定携带完整掩码。也可以携带组 ID，在节点内查表获得所需输出及分支信息，或者使用坐标范围等更紧凑的编码。任意目的集合的表达能力、包头大小及配置状态都存在成本。

<figure class="micro-diagram" style="max-width:800px; margin:1.2rem auto" tabindex="0" aria-label="R2 的多播复制数据通路与三个分支资源" markdown="1">

[![R2 的西向输入接收一个 Flit；头部目的集合对应 Local、S、E 三个输出，各有一个输出缓冲槽，载荷可通过支持扇出的交换结构交给三个分支。各分支独立具有下一处的接纳条件。](assets/multicast-branch-datapath.svg)](assets/multicast-branch-datapath.svg)

<figcaption>一种教学结构。一个输入槽中保存的 Flit 可被送往多个输出，但每个输出都必须有相应的交换通路和可用资源。花括号表示与包关联的目标集合，并非每个数据 Flit 都携带该字段。箭头表示复制去向，不承诺三次交接在同一周期或能够独立完成。</figcaption>

</figure>

例如，X 的第一个数据 Flit 进入 R2 西向输入槽。若交换结构支持一个输入同时驱动三个输出，而且三个输出槽都可接纳，硬件便有可能在一次交换中让三个槽各保存一份相同的 Flit。

另一种结构只能在不同周期驱动不同输出，也能实现网络内复制。只不过它必须保留还未发送的数据及相关状态，才能让剩余分支取得数据，而不重复发送已交付的分支。

包头之后的其他 Flit 可以沿用已经建立的包关联和分支信息，不必每个 Flit 都重新携带完整目标集合。若一个分支需要等待，相应数据与控制状态不能提前丢失。

复制也不一定意味着在片上 RAM 内保存三份完整的包。采用[共享缓冲区](../02-switching-architecture/b04-switch-buffers.md)的交换芯片可以保存一份载荷，为不同输出生成多个描述符或引用，分别调度读出。每个出口真正发出时，其物理链路仍要传输对应载荷。

**多播改变的不只是包头。** 交换结构的扇出能力、输出仲裁、缓冲容量和读取带宽、分支状态及流控都需要支持该机制。普通的一对一单播交换分配不能仅靠增加一个目的地字段就自动获得这些能力。

### 一定要通过分组交换实现吗？

如果目标经常固定，例如计算阵列中的整排 PE 都要使用相同的操作数，可以专门设置一条广播数据通路。

在[共享总线](../02-switching-architecture/b01-shared-bus-and-crossbar.md)或阵列广播线上，一个驱动端能够通过连线将同一信号传给多个接收电路，再由目标选择及接纳逻辑决定哪些端点收下数据。这与每跳解析包头、分配输出的交换方式不同。

这种方法可以避免通用包复制控制，但仍需要布线、驱动、可能的流水级及接收资源。广播范围越大，物理扇出、时序和布局的要求也可能提高。

还有一种办法是让 T2 收到 X 后，再由 T2 的 NI 或计算控制单元显式向其他 Tile 发起发送。这也可能减少某段重复传输，但复制工作落到了端点，增加端点的接收、保存、再注入和任务依赖，不同于 R2 直接复制。

所以，要判断分发操作的真实成本，不能只知道软件调用了多播或广播，还需要知道数据实际在哪里复制。

## 多播究竟减少了多少流量？

回到 80 B 包的 Mesh 算例。现在固定上述路径，比较源端三个单播包与 R2 进行网络内部复制的方式。

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" tabindex="0" aria-label="同一通信需求下逐条有向链路的数据量对比" markdown="1">

[![R0 到 R1 和 R1 到 R2 的流量由每条 240 B 变为 80 B；R2 到 R6、R2 到 R3、R3 到 R7 均为 80 B；节点间累计 720 B·hop 变为 400 B·hop，源注入 240 B 变为 80 B，三个目的端接入总计均为 240 B。](assets/multicast-link-traffic.svg)](assets/multicast-link-traffic.svg)

<figcaption>仅统计本次成功传输的包字节量，含教学包头。节点间逐方向累加与端点接入链路的计数分开，不将两者混为同一个观察边界。</figcaption>

</figure>

| 有向节点间链路 | 三次单播 | 网络内复制 |
| --- | ---: | ---: |
| R0 → R1 | 240 B | 80 B |
| R1 → R2 | 240 B | 80 B |
| R2 → R6 | 80 B | 80 B |
| R2 → R3 | 80 B | 80 B |
| R3 → R7 | 80 B | 80 B |
| 累计节点间传输量 | 720 B·hop | 400 B·hop |

三次单播共发生 2 + 3 + 4 = 9 次节点间包传输；多播树只有 5 条实际使用的节点间有向边，每条边传输一次包。

每个字节经过一条节点间链路就计一次，因此这两种方法的累计传输量分别是 80 × 9 = 720 B·hop 与 80 × 5 = 400 B·hop，相差 320 B·hop，减少约 44.4%。

这个量也称为 Byte-hop。它衡量数据经过网络各段链路所产生的累计传输工作量，并不代表某个端口传输了这么多数据，也不是带宽或完成时间。

再单独看与端点相连的注入和交付接口，假设它们都承载相同格式的包：

| 观察边界 | 三次单播 | 网络内复制 |
| --- | ---: | ---: |
| T0 → R0，源端注入 | 240 B | 80 B |
| R2/R6/R7 → 各自 Tile，目的端交付总量 | 240 B | 240 B |
| 三个 Tile 最终取得的有效载荷总量 | 192 B | 192 B |
| 不同的数据内容（X） | 64 B | 64 B |

这些量回答不同的问题。T0 只需要提供 64 B 的不同数据，但目标端需要的仍是三个各为 64 B 的副本。多播节省的是共享路径上的冗余传输，不会凭空消除目的端的接收需求。

若实际网络的端点接口不传输包头，则需要按其接口实际格式重新计算注入及交付量。类似地，专用广播线不能直接套用这个分组网络的 Byte-hop 算例。

### 流量减少，就一定更快吗？

在每方向每周期至多交付 16 B 的条件下，R0 → R1 链路发送三个 80 B 包至少需要 15 个传输周期；有了网络内复制，发送一个包至少需要 5 个传输周期。

这减少了该链路为本次操作提供服务的最低需求。对于重复分发任务，也可能释放出更多共享链路的服务机会。

但 15 和 5 都不是最后一个 Tile 收齐数据所需的总时间。包要经过多个节点，链路可以流水并行，复制结构还可能需要不同的排队、读出和分支等待时间。如[固定路由与传输时间](../03-routing-and-flow-control/c08-deterministic-service.md)所示，树的路径可以固定，而实际服务时刻并不由此固定。

如果各单播包的节点间路径原本就没有共享链路，即使源端注入量能够减少，节点间载荷传输量也未必有所降低。应当按实际路径和实现分别计算，而不是用目的端数量直接当作加速比。

## 真实芯片和交换网络怎样实现多播？

Tenstorrent 的 Wormhole B0 是一个真实的 AI 加速器 NoC 实例。其公开[路由路径文档](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/RoutingPaths.md)描述了广播包的静态树，由所选 NoC、源 Tile、矩形目的范围以及主轴标志决定。文档还说明非 Tensix Tile 不接收这种广播。

其 [TT-Metalium 多播写入接口](https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tt_metal/apis/kernel_apis/data_movement/noc_async_write_multicast.html) 可从一个 Tensix 的 L1 向矩形目标集合分发数据，各目标采用相同的本地 L1 地址。是否写入源端由接口变体决定。

这个例子说明实际硬件可能用坐标区间而非任意位掩码来表达目标集合。Wormhole B0 的物理路由及包格式也与本文的教学 Mesh 不同，不能根据此接口推断一次写只生成一个包。

在更大的交换网络中，Cisco Catalyst 9500X 的 Silicon One Q200 架构资料展示了另一种复制方式：由共享存储保存包载荷，多播转发时复制包描述符，经过队列与交换结构，之后为出口读取并发送载荷。

NVIDIA 也在支持的 NVSwitch Fabric 中提供 NVLink Multicast 能力，将数据从一颗 GPU 分发给多颗对端 GPU。具体支持范围受设备和配置限制，例如 NVIDIA 的 vGPU 文档明确要求支持的 NVSwitch 平台、配置和统一内存条件。

上述案例对应不同规模与结构的网络，不能用其中一个产品的接口和时序推导所有多播实现。尤其是相关资料表明支持某种分发，不等于所有目的端必然在同一个时刻收到数据。

## 接下来怎么读

现在 R2 从多播包头取得整个目标集合，后续 Flit 需要向 Local、S、E 三个方向继续交付。

假设 T6 所在分支暂时不能接收数据，而 T2、T7 仍有可用空间。那么 R2 能不能先向另外两个方向发送？其中一个 Tile 收到完整的 X 后，是否要等其他 Tile 都收到才能开始计算？

这取决于复制与缓冲结构、控制状态、接纳规则以及计算任务实际依赖什么。[通信事务的完成](../01-foundations/a01-one-transaction.md)与某处局部交接本来就是不同事件，多目的端通信同样需要分别定义这些边界。

下一篇[《一个多播分支被阻塞，其他分支还能继续吗？》](e02-multicast-progress.md)将继续追踪 R2 的三个分支，并区分局部可用、全组完成、同步屏障和资源释放。

- [返回多端通信与网内计算](README.md) · [新版系列导读](../README.md)

## 参考资料

- Tenstorrent, [Wormhole B0 NoC Routing Paths](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/RoutingPaths.md)、[NoC Overview](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/README.md)：广播树、目的地范围、静态路由、分组及物理结构。
- Tenstorrent, [TT-Metalium: noc_async_write_multicast](https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tt_metal/apis/kernel_apis/data_movement/noc_async_write_multicast.html)：目标 Tensix 矩形范围、相同局部地址与源端环回的接口约定。具体行为以使用的软件版本为准。
- Cisco, [Catalyst 9500 Series Architecture White Paper (2025), Figure 30](https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9500-series-switches/nb-06-cat9500-architecture-cte-en.pdf#page=36)：Silicon One Q200 的共享载荷存储和多播描述符复制。
- NVIDIA, [NVIDIA AI Enterprise 9: NVLink Multicast on NVSwitch](https://docs.nvidia.com/ai-enterprise/release-9/latest/infra-software/vgpu/features/nvswitch.html#nvlink-multicast-on-nvswitch)：NVSwitch 平台上的多播及 vGPU 支持条件。
- 既有 Wiki：[广播、多播与复制](../../interconnect/NOC/06-ai-noc-specifics/broadcast-multicast-tree.md)、[MAC 与计算阵列数据通路](../../microarchitecture-v2/04-compute-arrays/d01-macs-and-array-data-paths.md#broadcast)。
