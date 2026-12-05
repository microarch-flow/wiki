# CPU 怎样把一次寄存器访问送到目标 IP？

之前的[一次读取](../01-foundations/a01-one-transaction.md)中，我们跟踪了计算单元 C 从控制器 M 连接的 SRAM 取得操作数 42，再计算 42 + 1 的过程。

现在沿用这个计算任务，为系统增加一个 CPU，记为 H。H 想控制 C：先检查它是否空闲，再告诉它开始计算。可是 H 与 C 是两个独立的硬件模块，H 怎样知道 C 当前的状态，又怎样让一条启动命令进入 C？

## CPU 为什么可以通过读取地址来查询设备状态？

给 C 增加一个控制接口。接口内有三个软件可访问的控制寄存器。这里先确定它们的含义，不指定采用哪一种片上协议。

| 寄存器 | 相对偏移（字节） | 访问方式 | 本例约定 |
| --- | --- | --- | --- |
| CMD | `0x000` | 写 | 空闲时写 1，启动一次计算。 |
| STATUS | `0x004` | 读 | 0：空闲；1：忙；2：完成。 |
| RESULT | `0x008` | 读 | STATUS 为 2 时，本次计算结果有效。 |

三个寄存器均支持 32 位自然对齐访问，每个寄存器占 4 B。初始 STATUS 为 0，RESULT 尚不可用。为便于观察，本例只有 H 控制 C，并且没有其他访问者改变例中的数据。

假设 H 与 C 的控制接口直接相连。H 要取得 C 的状态，可以发出一个读取请求，给出 STATUS 的位置和读取大小。C 收下请求后，取出当前状态，再返回读数。

H 不需要直接连接 C 内部每个寄存器的输出信号。只要双方约定了地址和访问行为，便可以共用一组请求与返回接口。

但一个 SoC 中通常不止一个 IP（可集成的硬件功能模块）。H 可能还要读 SRAM、配置 DMA 或访问其他外设。怎样让同一种读写操作到达不同的模块？

## 一个地址怎样同时确定目标 IP 和目标内部的位置？

把原来的 SRAM 控制器 M、N 和计算单元 C 的控制接口接入一条片上互连。为 H 定义下表中的物理地址映射（Address Map）。

| 物理字节地址范围（含首尾） | 窗口大小 | 目标端 |
| --- | --- | --- |
| `0x4000_0000` ～ `0x4000_FFFF` | 64 KiB | M：SRAM 控制器 |
| `0x5000_0000` ～ `0x5000_FFFF` | 64 KiB | N：SRAM 控制器 |
| `0x6000_0000` ～ `0x6000_0FFF` | 4 KiB | C：控制寄存器接口 |

这是一份教学 SoC 的局部地址映射，不是真实芯片的规格。M 的 `0x4000_0120` 仍保存 42，N 的 `0x5000_0120` 仍保存 99。控制窗口有 4 KiB 地址范围，但并不表示其中每个位置都实现了寄存器。

现在 H 需要读取 STATUS。软件看到的 STATUS 的物理地址由窗口基址和寄存器偏移共同确定：

**0x6000_0000 + 0x004 = 0x6000_0004。**

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" markdown="1">

[![CPU H 读取 0x6000_0004，互连选择 C 的控制接口，目标根据偏移 0x004 选择 STATUS，返回 0；另两个地址窗口分别通向 SRAM M 与 N。](assets/soc-address-decode.svg)](assets/soc-address-decode.svg)

<figcaption>从系统地址到寄存器位置。蓝色表示请求，绿色表示响应；箭头指逻辑信息流，不限定互连内部采用总线、Crossbar 还是网络。</figcaption>

</figure>

首先，互连检查地址落在哪个范围内。这一步称为**地址译码（Address Decode）**。地址 `0x6000_0004` 命中 C 的窗口，因此请求将被送往 C 的控制接口，而不是 M 或 N。

其次，到达 C 的控制接口后，需要进一步确定访问哪个寄存器。以窗口起始地址为基准，目标内部的相对位置为：

**0x6000_0004 − 0x6000_0000 = 0x004。**

C 的寄存器译码逻辑据此选择 STATUS。如果读的是 `0x6000_0008`，同一个通信端口仍被选中，但目标内部要选择 RESULT。

这里的减法是描述地址关系，不要求硬件真的使用减法器，也不要求互连一定把完整地址改成偏移。对于本例按 4 KiB 对齐的控制窗口，窗口内偏移正好是地址低 12 位。

AMD 的 AXI Interconnect（PG059）就是一种公开实现：Crossbar 根据足以区分目标端口的高位做译码，将完整地址继续传给目标。目标再根据自己需要的地址位选择内部位置。[AMD PG059：Address Decode](https://docs.amd.com/r/en-US/pg059-axi-interconnect/Address-Decode?contentId=gmybHqXaQdWB44g59YlNoQ)

这种按范围译码的方案与[交换节点选择输出端口](../02-switching-architecture/b02-switch-node.md)衔接起来：这里的输入是访存地址，输出是后续通信需要到达的目标。是否经多级交换、是否还有网络目的端编号，是具体互连的实现选择。

### CPU 指令中使用的地址就是图中的地址吗？

图中从已经进入片上事务接口的请求开始观察。假设 H 启用了 MMU，程序使用的虚拟地址需要先经过地址翻译和访问权限检查，才能得到这里用于译码的物理地址。没有这些转换的简单系统也可以直接使用物理地址。

地址翻译解决「当前访问对应哪个地址空间中的位置」，地址译码解决「这个系统地址对应哪个硬件目标」。翻译成功并不意味着该物理地址一定存在可访问的设备。

一个系统也可能存在多个地址视图或地址转换边界。这里假设 H 使用上表所示的统一物理地址视图。地址空间与映射机制见[地址空间与页表](../../storage-v2/05-address-translation/e01-address-spaces-and-page-tables.md)。

## 为什么读 SRAM 和读 STATUS 看起来一样，含义却不同？

比较 H 在同一地址空间中的两个访问：

| 请求内容 | 选中的目标 | 返回的数据从哪里产生？ |
| --- | --- | --- |
| Read，`0x4000_0120`，4 B | M | 控制器访问 SRAM 中偏移 `0x120` 的 4 B，取得 42。 |
| Read，`0x6000_0004`，4 B | C | 控制接口取得 C 当前的 STATUS，例如 0。 |

互连不需要知道 42 是操作数，0 是设备状态。它要正确传递访问请求和返回信息。如何解释数据、是否需要更新其他状态，由目标的访问契约决定。

第二种访问称为**内存映射 I/O（Memory-Mapped I/O，MMIO）**。它把设备的访问入口分配到处理器可寻址的空间中，让软件能够通过访存形式的操作配置和查询设备，而不是为每个 IP 新建一套指令。

但 MMIO 不是普通内存。对一个寄存器写入 1，可能不是把 1 长期保存下来，而是触发一次设备操作；读取 FIFO 寄存器可能取走一个数据项。即使重复读取同一地址，也不一定得到相同的值。

因此，软硬件必须共同遵守设备规定的访问宽度、对齐、读写权限与副作用。一些 CPU 架构还提供专门的设备内存属性，限制对设备的推测性访问、聚合或重排。普通内存设为不可缓存，并不自动取得全部设备内存语义。

普通内存读取可能在 CPU 的 Cache 中命中，根本不进入图中的互连。本文的 MMIO 读写假设为正确映射的设备访问，且没有在上游被错误合并或被缓存满足。软件如何建立这些映射和调用访问接口见[设备内存映射](../../compiler-runtime/05-device-driver/e02-device-memory-mapping.md)。

## 一笔寄存器读取怎样完成？

站在这笔访问的边界，H 是**发起端（Initiator）**，C 的控制接口是**目标端（Target）**。跨到另一笔事务时，角色可能改变：例如 C 从 M 取数时，C 又是发起端，M 是目标端。

先不引入 AXI 的具体信号，将一次读取抽象为请求和响应。H 提出 `Read, 0x6000_0004, 4 B`，目标按约定返回数据和成功状态。

为了能够逐个观察事件，假设接口同钟，只考虑这一笔事务，中间有有限的缓冲槽。E₀、E₁ 等是时钟上升沿。读请求和完整响应各自能够一次交付；这些时刻均为教学假设。

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" markdown="1">

[![E0 CPU H 提出读请求、E1 入口接纳、E3 C 控制接口接纳、E4 返回 STATUS=0、E5 响应在 H 处等待、E6 H 收下响应、E7 结果可用。](assets/mmio-read-timeline.svg)](assets/mmio-read-timeline.svg)

<figcaption>一次寄存器读取的往返过程。图中的两类交付是抽象的请求和响应，不是 AXI 五通道的波形，也不代表具体硬件的固定周期数。</figcaption>

</figure>

| 采样沿 | 事件 | 此时的保证 |
| --- | --- | --- |
| E₀ | H 提出读请求 | 请求信息已准备好，尚未交付。 |
| E₁ | 互连入口接纳请求 | 入口负责继续传递。C 尚未收到。 |
| E₃ | C 的控制接口接纳 | 目标取得访问要求。 |
| E₄ | C 将已读取的 STATUS=0 及成功状态交给回程 | 读数已形成，但 H 尚未收到。 |
| E₅ | 响应呈现在 H 接口，H 暂时不能接收 | 返回侧需要保持信息。 |
| E₆ | H 接纳完整成功响应 | 本例的接口读事务成功完成。 |
| E₇ | 读数写入 H 内部的结果存放位置 | 按本例规定，后续使用者可读取 0。 |

E₃ 才到目标，E₄ 才有数据；E₂ 仍在传递途中。E₅ 和 E₆ 的区别与[之前的接口握手](../01-foundations/a02-handshake-and-ownership.md)相同：接口上有数据，不等于接收方已经收下。

即使 CPU 收下成功响应，也不必然等于一条指令已经退休。结果如何写回、怎样被下一条指令使用，取决于 CPU 微架构。这里在 E₇ 明确选定一个结果可用边界，不假设所有处理器都有这一个周期的写回延迟。

## 写入启动寄存器成功，为什么还不能读取计算结果？

现在 H 已经读到 STATUS=0。它准备通过 CMD 寄存器启动 C。写请求的地址是 `0x6000_0000`，大小仍为 4 B，但需要提供要写入的值 1。

互连依然根据地址选择 C。与读不同，C 不需要向 H 返回一个寄存器读数，而需要按照访问约定处理写入，并告知 H 这笔写访问能否成功。

本例约定写响应由最终目标产生，不允许中间组件提前响应。一个有效的启动写入使 C 进入忙状态；这次写访问随即可以成功结束，无须等加法完成。

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" markdown="1">

[![H 写 CMD=1，C 接纳后设置 STATUS=1；H 接收成功写响应时任务仍在运行；随后 C 取数计算 42+1，生成 RESULT=43 并设置 STATUS=2。](assets/mmio-write-task-timeline.svg)](assets/mmio-write-task-timeline.svg)

<figcaption>一笔写事务和它所触发的设备任务有不同的结束条件。各采样沿只用于展示事件先后，并不规定真实设备的计算延迟。</figcaption>

</figure>

这是另一笔独立的时序示例，重新从 E₀ 计时：E₁ 互连接纳写请求，E₃ C 接纳，E₄ C 识别启动命令并把 STATUS 置为 1，E₅ 目标产生并交付成功写响应，E₆ H 收下响应。

C 在忙状态期间，通过自己的发起接口读取 M 的 `0x4000_0120`，取得 42，再计算 42 + 1。假设在 E₁₂ 写入 RESULT=43，并使 STATUS 变成 2。本例约定状态变成 2 时，结果已对控制接口可用。

因此，H 可以在写响应回来后继续做其他事情，但还不能立即把 RESULT 当作本次任务的结果。它随后成功读到 STATUS=2，再按约定读取 RESULT 才能得到 43。真实设备也可以用中断通知任务结束。

需要同时观察三种事件：

| 事件 | 能够说明什么？ |
| --- | --- |
| 互连接纳 CMD 写请求 | 请求已经交给互连继续推进。 |
| H 接纳成功写响应 | 本例中 C 已接受启动写入，访问成功结束。 |
| H 查询到 STATUS=2 | 按本例设备契约，任务结束，结果已经可以读取。 |

真实协议可能更复杂。以 Arm AMBA AXI4 的设备写事务为例，Device Non-bufferable 的写响应必须来自最终目的地；Device Bufferable 则允许中间组件在规定条件下提前响应，并承担后续可见性等责任。

不能仅凭一次成功响应断定最终寄存器已更新，更不能断定设备任务已结束。[Arm IHI 0022H §A4.4.1](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf)

这里关注的只是片上事务的观察边界。任务调度、门铃、完成通知与输出数据的管理见[命令提交](../../compiler-runtime/05-device-driver/e03-command-submission.md#doorbell-and-publication)和[完成与错误处理](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md#output-visibility)。

## 如果 CPU 给出一个不存在的地址呢？

假设 H 读取 `0x6000_1000`。这个地址已越过 C 的窗口末尾，在本例中也没有命中其他目标。互连不能把它简单地交给 C，再由低位选择 CMD。

还可能出现另一种情况：H 读取 `0x6000_000C`。这个地址命中了 C 的窗口，但 C 没有定义偏移 `0x00C` 的寄存器。互连的目标选择没有问题，是否返回错误以及其他行为应由目标设备的契约规定。

两种失败分别发生在系统地址译码和目标内部访问这两个层面。对 AXI4，互连无法译码时必须返回 DECERR；目标报告访问异常可以使用 SLVERR。但未定义寄存器的行为不能一概推断为 SLVERR。

公开的 PULP AXI Crossbar 包含一个专门的译码错误响应模块。未命中地址规则且没有默认目标端口时，请求由它接收，并按 AXI 事务要求返回错误响应（包括规定的数据拍数）。

即使访问失败，也要让已经被接纳的事务在协议规定的边界结束。若只是扔掉请求，发起端可能一直等待不存在的返回，无法释放用于等待这次响应的资源。

## 在真实 SoC 中看一次外设访问

AMD Zynq 7000 SoC 的 UART 控制器提供了一个具体的对应关系。UG585 将 UART0、UART1 分别映射到基址 `0xE000_0000`、`0xE000_1000`，通过 32 位 APB 外设总线访问寄存器。

两者都有相同的 FIFO 寄存器偏移 `0x30`。于是 UART0 的 FIFO 地址为 `0xE000_0030`，UART1 的则为 `0xE000_1030`。

这与教学 SoC 的两层选择一致：不同基址选择不同的控制器，相同的偏移选择同类功能。UART 的 FIFO 寄存器是设备数据入口，而不是一块普通 SRAM。

假设 UART 已配置好、发送 FIFO 有空间，向该 32 位寄存器写入 `0x0000_0041`（低 8 位为字符 A），是将字符交给 UART 的发送机制。软件寄存器写访问成功，并不表示字符已经通过串行线路发送完毕。

该实例还有一个值得注意的事实：CPU 侧的系统互连与 UART 的 APB 接口并不需要是同一种协议。协议桥接可以把前者的访问转换为后者接受的访问，但仍需保留正确的读写语义和完成条件。之后再深入桥接机制。

## 接下来怎么读

回到一开始的问题，H 怎样将寄存器访问送到目标 IP？H 用地址、大小和操作说明需求；互连通过地址映射选择目标，目标再选择内部位置并执行相应操作，最终按接口约定返回数据或执行状态。

这篇先明确访问的含义和外部可观察事件，没有规定请求在哪些信号上传送。如何让同一个接口真正承载读地址、写地址、读写数据和状态，并允许它们分别等待？下一篇[《一次 AXI 读写为什么需要五条通道？》](f02-axi-five-channel-transactions.md)将把上述抽象请求和响应落实到真实接口上。

- [回到片上事务与 SoC 互连](README.md) · [新版系列导读](../README.md)。
- 对照[存储访问请求](../../storage-v2/01-foundations/a01-storage-request.md)与[SRAM 宏的访问接口](../../storage-v2/02-sram/b03-sram-macro-interface.md)，理解存储目标内部的服务机制。
- 对照[任务控制与同步](../../microarchitecture-v2/06-resource-cooperation/f02-task-control-and-synchronization.md)，区分通信事件与计算任务的完成。

## 参考资料

- Arm, [AMBA AXI and ACE Protocol Specification, IHI 0022H (2020)](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf)，§A3.4.5、§A4.4.1、§A6.7：响应类型、设备写事务的响应来源与可见性约束。
- Arm, [AArch64 memory attributes and properties, §6.1 Sub-types of Device](https://documentation-service.arm.com/static/63a43e333f28e5456434e18b#page=16)：普通内存与设备内存的属性和适用条件。
- AMD, [AXI Interconnect LogiCORE IP Product Guide, PG059](https://docs.amd.com/r/en-US/pg059-axi-interconnect/Address-Decode?contentId=gmybHqXaQdWB44g59YlNoQ)：实际 Crossbar 的地址译码和目标地址传递。
- PULP Platform, [AXI Crossbar](https://pulp-platform.github.io/axi/xbar_parameters/module.axi_xbar.html)，Address Map、Decode Errors and Default Slave Port：公开实现中的地址范围和译码错误处理。
- AMD, Zynq 7000 SoC Technical Reference Manual, UG585 v1.15：[PS I/O Peripherals](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/PS-I/O-Peripherals?contentId=9FVh__0EaSFhqW9Of~8slw)、[UART FIFO Register](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/Register-UART-XUARTPS_FIFO_OFFSET?contentId=ZpLDHjW54btuTSI8bGoidw)、[FIFO Register Details](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/Register-XUARTPS_FIFO_OFFSET-Details?contentId=1up5mhju9MIXJjenb8aeSg)、[UART System Viewpoint](https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM/System-Viewpoint?tocId=dWlSytPWx1DzprSjedzyvw)：实际寄存器地址、外设接口与收发 FIFO。
- 既有 Wiki：[地址已经收下，数据为什么还没回来？](../../interconnect/BUS/02-fundamentals/transaction-address-data-response.md)、[MMIO 与普通内存的区别](../../interconnect/BUS/04-microarchitecture-integration/mmio-cache-interrupt-view.md)、[地址映射与路由](../../interconnect/NOC/05-system-integration/address-map-and-routing-table.md)。
