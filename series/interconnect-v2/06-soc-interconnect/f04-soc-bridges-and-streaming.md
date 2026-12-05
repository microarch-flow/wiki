# 接口、位宽与时钟不同的模块怎样连接？

在前面的算例中，CPU H 通过 AXI4 向计算单元 C 的 CMD 寄存器写入 1，C 再通过 AXI4 访问 SRAM 控制器 M、N。

我们一直假设接口支持相同的协议、数据位宽和时钟。然而，一个只需要读写几个控制寄存器的 IP，是否有必要实现 AXI4 的全部访问能力？如果 C 的计算数据通路变宽，而 SRAM 仍使用原来的接口，又该怎样连接？

本篇分别改变这些条件，沿着同一笔访问观察：原来的事务如何变成目标能够接收的操作，又如何将结果返回给原来的发起端。

## 为什么 SoC 不需要每个 IP 都使用完整 AXI4？

回到 [CPU 访问寄存器](f01-soc-address-and-register-access.md)的需求。H 读 STATUS（`0x6000_0004`）、写 CMD（`0x6000_0000`）和读 RESULT（`0x6000_0008`），都只需要 32 位单拍访问。

相比之下，C 读取 M 的连续数据时，[多拍 Burst 和多笔在途事务](f03-axi-burst-outstanding-ordering.md)可以减少地址交付次数，并让多个访问重叠推进。

两种接口承担的工作不同。如果控制寄存器也实现完整 AXI4 的 Burst、ID、多个独立事务状态及返回排序，可能需要为并不使用的能力付出额外逻辑成本。

所以 AMBA 提供不同的接口协议，让设计者根据访问需求选择复杂度。它们不是简单按性能从低到高排列的同一种协议。

### AXI4-Lite 能省去哪些状态？

AXI4-Lite 保留 AR、R、AW、W、B 五条通道，使用相同的独立 Valid/Ready 交付方式。但每笔事务只有一个数据拍，数据总线为 32 位或 64 位，访问大小隐含为整总线宽度。

由于不存在多拍 Burst，基本 AXI4-Lite 接口不需要 AxLEN、AxSIZE、AxBURST 或最后一拍信号，也没有通常的事务 ID 字段。写通道仍有 WSTRB，可表达字节选通；设备实际支持哪些写法由其访问契约决定。

这让只实现 CMD、STATUS 等寄存器的模块可以减少地址生成与数据拍跟踪逻辑。AW、W 仍然独立握手，不能将 Lite 接口误认为地址与数据必须同时出现。

AXI4-Lite 的事务具有非可修改、非缓冲属性，不支持独占访问。这里的非缓冲限制的是写响应来源，不是禁止实现内部暂存数据。

AXI4-Lite 并非只能有一笔事务在途。它仍允许多笔在途读写，但同方向响应须有序返回；一个简单目标可以通过 READY 将接纳能力限制为一笔。是否有多个请求槽属于具体实现选择。

### 如果改用 AHB-Lite，数据怎样推进？

AHB（Advanced High-performance Bus）采用地址/控制相位与数据/响应相位的组织方式。传统 AHB 可以采用多发起端共享总线；AHB-Lite 是单管理端接口的简化形式。多个发起端仍可经外部仲裁或总线矩阵连接多个这样的接口。

设 C 在一个 AHB-Lite 接口连续读取 M 的两个字：A0=`0x4000_0120` 得到 42，A1=`0x4000_0124` 得到 43。

AHB-Lite 可以在 A0 的数据相位同时呈现 A1 的地址和控制信息。HADDR 描述地址，HTRANS 表示传输类型；HREADY 表示当前数据相位是否结束，HRESP 表示响应状态。

<figure class="micro-diagram" style="max-width:920px; margin:1.2rem auto" markdown="1">

[![AHB-Lite 地址和数据相位可重叠：E1 接纳 A0，E2 等待，E3 A0 完成并接纳 A1，E4 A1 完成。APB 对照中每笔均单独经历 Setup 和 Access。](assets/ahb-apb-phases.svg)](assets/ahb-apb-phases.svg)

<figcaption>独立的相位教学示例。每列表示对应采样沿；AHB-Lite 中普通读的数据等待会阻止下一有效地址被接纳。下方 APB 对照假定无等待，不表示真实 SRAM 必须接到 APB。</figcaption>

</figure>

| 采样沿 | 地址/控制相位 | 数据相位 | HREADY | 本沿事件 |
| --- | --- | --- | :---: | --- |
| E₁ | A0 | 之前空闲 | 1 | 接纳 A0 地址 |
| E₂ | A1 | A0 等待 | 0 | A0 未完成，A1 未接纳 |
| E₃ | A1 | A0，HRDATA=42 | 1 | A0 完成，同时接纳 A1 |
| E₄ | 空闲 | A1，HRDATA=43 | 1 | A1 完成 |

在 E₃，一笔访问的数据完成与下一笔地址接纳可以发生在同一沿。这是 AHB 的流水方式，不需要 AXI 那样用独立的 ID 匹配多个任意顺序的返回。

但如果 E₂ 的 HREADY 为 0，当前数据相位被延长，下一地址也不能继续推进。它不会像 AXI 的多个逻辑通道那样分别推进。

AHB 也支持 Burst，但各次传输仍通过地址/控制及数据相位推进，不是用一次 AR 交付描述独立的数据通道。

### APB 为什么还要再简化？

APB（Advanced Peripheral Bus）面向低复杂度外设接口，常用于 UART、GPIO、定时器及控制寄存器。它不需要多笔在途、ID 匹配或 Burst。

在 APB4 中，一次访问采用两个相位：Setup（准备）和 Access（访问）。先确定目标与地址，下一周期才访问，必要时等待 PREADY。

即使目标总能立即接收，连续两次访问也必须分别经过这两个相位，不能像 AHB 那样重叠下一访问的地址相位与上一访问的数据相位。

下面归纳四种存储映射接口的基本区别：

| 接口 | 一次访问如何推进 | 典型使用需求 |
| --- | --- | --- |
| AXI4 | 五通道独立握手，支持多拍和多笔在途及 ID | 数据搬运、内存控制器、高并发主干 |
| AXI4-Lite | 五通道独立握手，单拍、有序返回 | 设备控制和状态寄存器 |
| AHB-Lite | 地址/控制与数据相位的流水，通过 HREADY 节流 | MCU、本地存储与较简单的子系统 |
| APB4 | Setup、Access，等待 PREADY | 控制和低频外设寄存器 |

具体 SoC 可以采用不同的组合。协议本身没有规定必须将哪一种存储器或外设接在某个接口上。

## AXI 的一次写入怎样变成 APB 的一次访问？

现在改变 C 的控制接口：它采用 32 位 APB4，而 H 侧仍然是 32 位 AXI4。为了单独研究协议转换，先假设两侧使用同一时钟。

两个接口的交付条件不同，无法只改变信号名称就将它们直接连接起来。需要一个**协议桥（Protocol Bridge）**：它在 AXI 侧作为目标，在 APB 侧作为发起端。

桥先接纳 AXI 的地址和数据，在内部保存事务上下文，再按 APB 的时序发出对应访问。等到目标返回读数或状态，它还要形成符合 AXI 契约的响应。

### 从 AW、W 到 Setup 和 Access

仍然写 CMD=1。本例使用普通、非缓冲设备写入（AWCACHE=0000），地址 `0x6000_0000`、AWSIZE=2、AWLEN=0、AWID=0、WDATA=1、WSTRB=1111、WLAST=1。

教学桥为本次单拍写分配一个内部槽，支持这个 32 位对齐的控制访问，并且不提前产生成功响应。这里暂不处理多拍控制寄存器访问。

桥需要向 APB4 侧提供以下信息：

| 信号 | 本例含义 |
| --- | --- |
| PADDR | `0x6000_0000`，假设本级保留系统地址 |
| PSEL | 选中 C 的控制接口 |
| PWRITE | 1，写操作 |
| PWDATA / PSTRB | 1 / 1111，写四个字节 |
| PENABLE | 0 对应 Setup，1 对应 Access（PSEL=1 时） |
| PREADY | 外设当前可完成 Access |
| PSLVERR | 本次访问的错误状态 |

实际桥可以按配置传送局部地址而不是完整系统地址，但仍必须选择同一个寄存器。本例采用支持 PSTRB 和 PSLVERR 的 APB4 接口。

APB3 引入 PREADY 等待机制及可选的 PSLVERR；APB4 又增加保护信息和写字节选通等能力。不能把所有版本都假设成具有同一组信号。

<figure class="micro-diagram" style="max-width:930px; margin:1.2rem auto" markdown="1">

[![H 侧 E1 接纳 AW、E2 接纳 W；APB 侧 E3 处于 Setup，E4 Access 等待，E5 PREADY=1 完成 CMD 写入，桥形成成功 B，E6 H 收到响应。](assets/axi-apb-bridge-trace.svg)](assets/axi-apb-bridge-trace.svg)

<figcaption>一次跨协议写入。信号表记录各采样沿上的值，而沿后更新的桥状态只会影响后续时序；图中的延迟是教学假设，不是某一产品的固定延迟。</figcaption>

</figure>

| 采样沿 | H 侧 AXI 事件 | APB 相位 | PSEL / PENABLE / PREADY | 事件 |
| --- | --- | --- | :---: | --- |
| E₁ | AW 握手 | Idle | 0 / 0 / — | 桥保存地址与 AWID |
| E₂ | W 握手 | Idle | 0 / 0 / — | 桥收齐本例写入信息，沿后进入 Setup |
| E₃ | 等待 B | Setup | 1 / 0 / 1 | 准备完成，沿后进入 Access |
| E₄ | 等待 B | Access | 1 / 1 / 0 | 等待外设，桥保持控制和写数据 |
| E₅ | 等待 B | Access | 1 / 1 / 1 | APB 成功结束，C 接受 CMD=1 |
| E₆ | B 握手 | Idle | 0 / 0 / — | H 接纳 BID=0、BRESP=OKAY |

E₃ 的 PREADY 虽然为 1，但 PENABLE=0，所以这笔访问还没完成。只有在 PSEL、PENABLE、PREADY 都为 1 的采样沿，APB 访问才结束。

E₄ 未完成时，桥必须保持地址、方向、写数据和 PSTRB 等有效信息以及选择与访问状态。E₅ 才完成实际寄存器写入，本例假设 PSLVERR=0，C 在沿后将 STATUS 更新为忙状态 1。

桥此时知道结果，沿后生成 AXI 的 BVALID、BRESP 和 BID，并在 E₆ 被 H 接纳。如果 H 暂时不能接收 B，桥还需保留响应，不能因为 APB 已完成就丢弃它。

这是增加桥之后重新设定的时序，与先前直接连接的延迟不必相同。E₆ 的 B 握手仍然只代表本次接口访问完成，C 的计算任务还可能在运行。

### 读访问和错误又怎样返回？

若 H 读取 STATUS，桥接纳 AR 后，发出一次 PWRITE=0 的 APB 读取。APB4 读访问不使用写字节选通，PSTRB 为 0。

在 APB 的完成沿，桥取得 PRDATA 和错误状态。随后由 R 通道将数据、RRESP 和对应 RID 交给 H；本例是单拍读取，RLAST=1。

PSLVERR 仅在 APB 访问完成时有意义。如果外设在该沿报告 PSLVERR=1，桥可将它映射为 AXI 的 SLVERR，仍需进行正常的 R 或 B 响应交付。

不能推断错误写入一定没有产生副作用，也不能将错误读数当成有效结果。译码错误、目标错误与任务本身的失败仍是不同层次的问题。

### 如果 AXI 有多笔在途请求呢？

AXI 可以接纳多个独立的读写地址，但同一个 APB 接口一次只有一个访问处于 Setup/Access。桥要保存等待中的事务，或者在内部槽已满时通过 READY 反压上游。

每笔 APB 访问没有 AXI 事务 ID，因此桥需要自己保存原来的 ARID/AWID、结果归属及必要的顺序信息。下游完成之后，才能形成或恢复正确的上游响应。

若上游是完整 AXI4，桥也必须明确支持哪些访问类型。允许转换的 Burst 可以拆成多笔下游单次访问，并汇总响应；不支持的操作须按协议和设备契约处理，不能让已接纳事务永久悬挂。

实际产品会将这种职责划分为多个适配单元。例如 AMD 的 PG073 AXI to APB Bridge 使用 32 位 AXI4-Lite 连接 APB3/APB4，要求 1:1 同步时钟。完整 AXI4 需要先进行适当的协议转换。

例如 PG059 的 AXI4-Lite 协议转换器默认可将 Burst 转换为多个单拍访问，并保存原事务 ID 以形成正确响应；此实现一次只允许一笔上游事务处于活动状态。它并不代表 AXI4-Lite 协议本身只能有一笔在途。

这说明桥接是有状态的事务转换边界，而不是一种通用的零成本连线。

## 同为 AXI4，位宽不同的两个接口怎样连接？

回到数据搬运。此前 C 以 32 位接口读取 M 中从 `0x4000_0120` 开始的四个整数 42、43、44、45，共 16 B。

现在让 C 的 AXI4 数据接口变成 64 位，M 仍然是 32 位。两侧需要的操作仍是取得这 16 B 数据，协议也没有改变，但可在一次数据握手中承载的位数不同。

为了观察这种转换，假设访问的是普通 SRAM，采用对齐的 INCR Burst，事务属性允许相应转换（Modifiable），没有其他端点修改这些位置。

### 一笔两拍读取怎样变成四拍？

位宽转换器（Width Converter）可以把较宽的传输拆成较窄的传输。对这笔读取，上游 C 侧使用两拍，每拍 8 B；下游 M 侧使用四拍，每拍 4 B。

| 观察接口 | ARADDR | ARSIZE | ARLEN | 数据拍数 |
| --- | --- | :---: | :---: | ---: |
| C 侧 64 位 | `0x4000_0120` | 3 | 1 | 2 |
| M 侧 32 位 | `0x4000_0120` | 2 | 3 | 4 |

这两个地址描述覆盖同一段 16 B 存储区，且均符合 AXI 的对齐和 4 KiB 约束。本例只需一个下游 Burst。

<figure class="micro-diagram" style="max-width:930px; margin:1.2rem auto" markdown="1">

[![C 侧一次 64 位两拍读被转换成 M 侧 32 位四拍读，M 返回 42、43、44、45，桥依地址拼成两个 64 位数据拍，并重新产生上游最后一拍标志。](assets/axi-width-downsize.svg)](assets/axi-width-downsize.svg)

<figcaption>假设采用小端数据解释和对齐完整字访问。低地址字放在较低的 32 位通道；两侧 RLAST 分别描述各自接口的最后一拍，而非直接传递同一个信号。</figcaption>

</figure>

假设 M 依次返回四个 32 位字。转换器需要收下前两个字，再形成 C 侧的第一个 64 位数据拍；后两个字组成第二个。

| M 侧起始地址 | M 侧 RDATA | M 侧 RLAST | 对应 C 侧数据拍（小端解释） |
| --- | --- | :---: | --- |
| `0x4000_0120` | 42 | 0 | 第 1 拍：`0x0000002B_0000002A` |
| `0x4000_0124` | 43 | 0 | 同第 1 拍 |
| `0x4000_0128` | 44 | 0 | 第 2 拍：`0x0000002D_0000002C` |
| `0x4000_012C` | 45 | 1 | 同第 2 拍 |

C 侧只有两次 R 握手，第一拍 RLAST=0，第二拍 RLAST=1。转换器不能直接将每个较窄的 R 拍送到较宽接口，也不能仅因为下游最后一拍已交付就认为 C 已收到全部数据。

尚未拼齐的数据必须留在转换器内部。如果 C 的 RREADY 暂时为 0，已经拼好的宽拍也必须保持；有限的拼接槽占满后，反压可能继续传向 M。

### 写数据的字节选通怎么办？

在反方向的写入过程中，64 位 WDATA 可以被拆成两个 32 位 WDATA。8 位 WSTRB 也要按照地址映射拆分，而不是把同一个掩码复制到每个下游数据拍。

例如对齐的 8 B 写拍，其 WSTRB[7:0]=`00000100`。低地址 4 B 对应的掩码为 `0100`，高地址 4 B 对应 `0000`。这仍然只选择原来的字节通道 2，不能扩大实际写入范围。

如何处理没有任何字节被选中的下游传输，由具体转换规则决定；若仍属于发出的下游 Burst，就不能跳过规定的数据交付。

如果 C 的接口虽然是 64 位，但某笔访问的 SIZE=2，即每拍只需要 4 B，那么 32 位 M 侧已经能容纳这次传输，不需要机械地把每拍都拆成两拍。

反过来，窄侧接宽侧也不一定要合并每笔访问。允许合并的数据传输可以打包以提高利用率；不能合并的访问则要保留地址和粒度，并在宽接口中选择相应字节通道。

对于有读取或写入副作用的 MMIO，任意扩大、合并或拆分访问范围可能改变设备行为。例如本来只读取 STATUS，却额外访问了邻近的寄存器。因此转换必须遵守事务属性及目标的访问契约。

### 多次下游访问的结果怎样合成？

在本例的读拼接中，一个上游 R 拍对应两个下游 R 拍。倘若其中一个返回 SLVERR，就不能将拼接后的宽拍报告为普通成功。转换器需要按转换规则合成对应的 RRESP。

AMD PG059 的 AXI Downsizer 会将拼接所用的下游响应中的最严重错误映射到上游读数据拍。具体错误合并策略取决于适用的转换规定，不能简单推广到所有桥。

若因长度、地址类型或下游能力，一笔上游访问需要拆成多笔合法的下游事务，也要保存这些子事务的归属、数据及状态；下游各事务有自己的结束标志，上游仍按原来约定的拍数与响应结束。

对于写事务，转换器可能需要收集多个下游 B 响应，之后形成一个上游 B。错误不能被后续的成功响应覆盖；拆分也不意味着这些下游访问具有整体原子性。

这进一步解释了为什么位宽转换不仅是拼线或拆线，还会改变传输节奏、状态数量、错误处理与完成条件。

## 如果两个接口使用不同的时钟，握手还能直接连接吗？

前面的例子都假设两侧共享时钟。但 C 和 M 可能处于不同的时钟域。例如计算电路运行较快，存储控制器使用另一个时钟。

在同一 AXI4 接口上，VALID 与 READY 是在同一个时钟上升沿采样的。如果两边使用没有确定相位关系的时钟，接收方不能直接按自己的采样沿解释对方的 VALID、READY 或数据。

跨时钟域（Clock Domain Crossing，CDC）还涉及亚稳态风险。多位地址或数据不能简单地按位使用独立的同步器，然后假定所有位属于同一份事务。

关于[跨时钟域交接](../../microarchitecture-v2/01-foundations/a07-handshake-and-backpressure.md#clock-domain-crossing)，已介绍安全跨域的基本契约。本篇只观察一笔 AXI 请求经过异步 FIFO 后的状态变化。

### 在一个时钟域接纳，在另一个时钟域重新交付

重新使用 32 位 C 侧和 M 侧接口，把原来的 R0 四拍读取的 AR 交给跨域转换器。AR 信息包括地址、大小、长度、Burst 方式及 ID 等。

跨域转换器可以使用异步 FIFO（Asynchronous FIFO）：写侧在本地时钟下完成入队，读侧在自己的时钟下取出同一份完整信息。两侧分别根据本地可见的队列状态生成 READY 或 VALID。

<figure class="micro-diagram" style="max-width:930px; margin:1.2rem auto" markdown="1">

[![C 时钟域在 6 ns 将 R0 的 AR 信息写入异步 FIFO，M 时钟域在 11 ns、21 ns 逐级观察写入进度，21 ns 沿后可见非空，31 ns M 侧完成 AR 握手。返回 R 经过反向跨域队列。](assets/axi-clock-domain-fifo.svg)](assets/axi-clock-domain-fifo.svg)

<figcaption>示意两个独立的本地握手和跨域进度反馈。图中采用特定时钟相位、两级同步及读侧数据准备条件，仅用于解释事件先后，不代表 FIFO 的固定实际延迟。</figcaption>

</figure>

为了便于观察，假设写时钟的上升沿为 0、6、12……ns，读时钟的上升沿为 1、11、21、31……ns。FIFO 初始为空，本次写入及指针更新远离读侧采样沿，按教学模型在下一读沿之前稳定。

选择一种教学 FIFO：读侧通过两级同步取得写入进度，组合判断非空；假设非空后队首数据已经稳定可供交付，M 端一直可以接纳。

| 时刻 | 观察点 | 发生的事件 |
| ---: | --- | --- |
| 6 ns | C 写时钟域 | C 侧 AR 握手，完整请求写入 FIFO |
| 11 ns | M 读时钟域 | 第一级同步器观察到新的写入进度 |
| 21 ns | M 读时钟域 | 第二级取得该进度，沿后可见非空 |
| 31 ns | M 读时钟域 | M 侧 AR 握手，FIFO 弹出请求 |

6 ns 时 C 已经把请求交给跨域转换器，但 M 直到 31 ns 才接纳这个访问。C 的在途事务仍须等待最终 R 响应。

典型异步 FIFO 使用双时钟存储及安全跨域的读、写指针信息，在各自时钟域判断满和空。Gray 编码指针与同步器是常用实现，但仍需电路及时序约束，不能保证信号绝对不会出现亚稳态。

上述时刻只对应一种抽象实现。实际可见非空、输出数据准备时间及可重新使用空间的时刻，取决于时钟相位、同步级数、标志及读出模式。

由于指针状态的同步有延迟，读侧刚取走一项时，写侧可能还不知道已经腾出了空间。短时间内 READY 因此可能保持为 0；FIFO 只提供有限弹性，不能消除下游长期更慢的限制。

### 五条通道都跨域时，需要保存什么？

完整 AXI 时钟转换器可以分别对不同方向的通道使用异步 FIFO。例如 AR 由 C 域向 M 域传输，R 则通过反向队列返回；AW、W、B 也各自具有正确方向及本地握手。

每条通道传递的不只是一根 VALID，而是对应有效载荷和控制位。地址和写数据即使经过不同队列，仍须维持原事务的关联、写数据顺序及响应依赖。

AMD PG059 的 Clock Conversion 即支持通过各通道的异步 FIFO 做异步时钟转换。它也支持满足同步边沿及整数频率比条件的同步时钟转换，不能将所有异频接口都一律当成异步 FIFO。

时钟域不同常伴随不同复位控制。如果桥的一侧复位但另一侧仍认为已接纳的事务必须返回，就不能仅清空队列而让对方永久等待。系统需要定义相应的复位协调、事务结束或恢复机制。

例如 AMD PG059 要求其互连各接口的复位时间存在重叠，不支持单侧接口独立复位。这是该实现的集成约束，不是所有 AXI 系统统一的复位时序。

## 如果模块只需要收到数据，而不需要访问地址呢？

回到 M 中的四个数。假设 C 已经将 42、43、44、45 读回，现在要按照这个顺序交给下一级处理模块 S。

S 不需要知道这些数据原先保存在哪个 SRAM 地址。它只需要在自己能够接收的时候取得下一个数，并在约定的数据块末尾知道边界。

这种需求适合**AXI4-Stream**：它是面向数据流的接口，而 AXI4 和 AXI4-Lite 是面向地址访问的接口。

### AXI4-Stream 怎样交付四个数？

本例使用 32 位 AXI4-Stream 数据接口，双方约定四个数为一组。可选的 TKEEP 和 TLAST 信号用于表达字节有效组织和包边界。

| 信号 | 本例作用 |
| --- | --- |
| TDATA | 当前的 32 位数据 |
| TVALID / TREADY | 发送方声明有效、接收方声明就绪 |
| TKEEP | 本例为 1111，四个字节均保留 |
| TLAST | 最后一份数据为 1，表示本组的结束边界 |

<figure class="micro-diagram" style="max-width:920px; margin:1.2rem auto" markdown="1">

[![C 通过 AXI4-Stream 交付四个数给 S；E1 收下 42，E2 等待 43，E3 收下 43，E4 收下 44，E5 收下带 TLAST=1 的 45。](assets/axi-stream-transfer.svg)](assets/axi-stream-transfer.svg)

<figcaption>一组流式数据采用独立的教学时序。流接口以 TVALID 与 TREADY 的共同采样沿判断每次交付，TLAST 表示约定的块结束而不是内存事务响应。</figcaption>

</figure>

| 采样沿 | TVALID / TREADY | TDATA | TLAST | 交付情况 |
| --- | :---: | ---: | :---: | --- |
| E₁ | 1 / 1 | 42 | 0 | 收下第一个数 |
| E₂ | 1 / 0 | 43 | 0 | 暂不交付 |
| E₃ | 1 / 1 | 43 | 0 | 收下第二个数 |
| E₄ | 1 / 1 | 44 | 0 | 收下第三个数 |
| E₅ | 1 / 1 | 45 | 1 | 收下最后一个数 |

和原先的数据通道一样，TVALID=1 但 TREADY=0 时必须保持数据及相关有效信息。E₂ 没有交付，所以 43 在 E₃ 仍然是当前的有效数据。

实际 AXI4-Stream 不一定使用 TLAST 或 TKEEP。TKEEP 可标示可从流中移除的 null byte，不能把它等同于对某个内存地址的 WSTRB 写掩码。TID/TDEST 等可选信息也不是普通访存地址。

E₅ 接收了 TLAST=1，只表示本例约定的流数据边界已交付。S 内部可能仍有后续流水计算；流接口本身也没有 AXI 访存中的 RRESP 或 BRESP 响应通道。

### 谁负责从存储器读取，或把流数据写入存储器？

如果 S 接收的是一段待写入 SRAM 的流数据，它仍需知道目的地址和写入范围。这些信息可以由任务配置或描述符提供给负责访问内存的 DMA。

DMA 的存储映射接口发起 AXI 读写，流接口则负责与计算模块交付数据。源地址、目的地址、长度、状态等需要在 DMA 内部建立关联，而不是由 AXI4-Stream 自动产生访存语义。

例如 AMD AXI DMA（PG021）可以通过 AXI4-Lite 配置寄存器，通过 AXI4 访问内存，并在 Memory-Mapped to Stream（MM2S）或 Stream to Memory-Mapped（S2MM）方向与流式端点交换数据。

若任务要求将流数据写回内存，还要等待对应 AXI 写事务及设备契约规定的完成。DMA 的完成状态或中断不是由 TLAST 本身定义的。

关于地址生成、任务与搬运状态的管理，可继续阅读[一块数据从内存搬到计算单元，DMA 要做哪些工作？](../../microarchitecture-v2/05-data-movement/e01-dma-task-and-address-generation.md)和[第一笔请求还没有返回，为什么 DMA 能发出第二笔请求？](../../microarchitecture-v2/05-data-movement/e02-outstanding-requests-and-completion.md)。

## 回到整个 SoC 的访问路径

不同的接口、位宽和时钟不是三套必须独立出现的硬件。有些桥只做其中一种转换，有些会把协议、位宽及跨域缓冲结合在一起。

无论怎样组织，分析一笔穿过适配器的事务时，都应明确以下边界：

| 边界 | 要确认什么 |
| --- | --- |
| 上游接纳 | 原请求哪些部分已交付？谁保存地址、数据及事务记录？ |
| 转换过程 | 是否拆分或重组？哪些字段、状态和顺序需要保留？ |
| 下游执行 | 每个访问何时被接纳、何时结束、返回什么状态？ |
| 上游响应 | 是否满足原协议的拍数、匹配、排序与结束条件？ |
| 任务及消费者 | 数据何时可用、设备操作何时完成？ |

协议桥降低某个 IP 的接口复杂度，却将一部分状态转换工作移到中间。位宽和 CDC 适配可以让不同模块分别选择合适的数据通路与时钟，代价是缓冲、延迟、资源占用和更复杂的边界验证。

## 接下来怎么读

到这里，已经能够在相邻接口之间追踪一笔事务，同时判断跨界后保留了哪些语义。

但如果 C 和 M、N 之间不是一条直接的路径，而是一个多端点 NoC 呢？AXI 地址、数据、ID 和响应怎样变成片上网络可以传输的数据包，再在目标和发起端恢复正确的接口事务？下一篇[《一笔 AXI 事务怎样穿过片上 NoC？》](f05-axi-noc-network-interface.md)将研究网络接口及 NoC 对 AXI 事务的承载。

- [上一篇：多笔 AXI 事务怎样同时在途并正确完成？](f03-axi-burst-outstanding-ordering.md)
- [返回片上事务与 SoC 互连](README.md) · [新版系列导读](../README.md)。
- 对照[SRAM 在哪一拍接纳请求，数据又在哪一拍可用？](../../storage-v2/02-sram/b03-sram-macro-interface.md)和[设备完成任务或发生错误后，驱动怎样归还资源？](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md)。

## 参考资料

- Arm, [AMBA AXI and ACE Protocol Specification, IHI 0022H (2020)](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf)，§A3–A6、§B1：AXI4 与 AXI4-Lite、事务属性、顺序及协议转换。
- Arm, [AMBA AHB Protocol Specification, IHI 0033C (2021)](https://documentation-service.arm.com/static/6141bf0d674a052ae36ca811)，§3.1、§4.1：AHB 流水阶段、HREADY 与互连组织。
- Arm, [AMBA APB Protocol Specification, IHI 0024E (2023)](https://documentation-service.arm.com/static/63fe2c1356ea36189d4e79f3)，§3–4：Setup/Access、等待、PSTRB 与错误响应。
- Arm, [AMBA AXI-Stream Protocol Specification, IHI 0051B (2021)](https://documentation-service.arm.com/static/64819f1516f0f201aa6b963c)，§2：握手、字节分类、包边界与流标识。
- AMD, [AXI to APB Bridge Product Guide, PG073 v3.0](https://docs.amd.com/r/en-US/pg073-axi-apb-bridge/Feature-Summary)：AXI4-Lite、APB3/APB4 及同步时钟条件。
- AMD, AXI Interconnect Product Guide, PG059 v2.1：[Conversion to AXI4-Lite](https://docs.amd.com/r/en-US/axi_interconnect/Conversion-to-AXI4-Lite?contentId=mMSk~B4w4OOUl7xpI1Qy6Q)、[AXI Downsizer](https://docs.amd.com/r/en-US/pg059-axi-interconnect/AXI-Downsizer)、[AXI Upsizer](https://docs.amd.com/r/en-US/pg059-axi-interconnect/AXI-Upsizer)、[Clock Conversion](https://docs.amd.com/r/en-US/axi_interconnect/Clock-Conversion?contentId=nkqQYZ91FefPBeHu9Ie3Rw)、[Resets](https://docs.amd.com/r/en-US/pg059-axi-interconnect/Resets)：真实转换器的支持条件、数据重组、同步与异步时钟转换及复位要求。
- Clifford E. Cummings, [Simulation and Synthesis Techniques for Asynchronous FIFO Design, SNUG (2002)](https://www-inst.eecs.berkeley.edu/~cs150/fa10/Collections/Papers/CummingsSNUG2002SJ_FIFO1.pdf)，§5–7：异步 FIFO 指针与满空判断的经典实现。
- AMD, [AXI DMA Product Guide, PG021 v7.1: Core Overview](https://docs.amd.com/r/en-US/pg021_axi_dma/Core-Overview?contentId=_Z2xHyugj8rFONIeaHuSqw)：内存映射、配置与流接口的实际组织。
- 既有 Wiki：[AXI / AHB / APB 对照](../../interconnect/BUS/03-on-chip-protocol-families/axi-ahb-apb-comparison.md)、[AHB-Lite 与 APB 深化](../../interconnect/BUS/03-on-chip-protocol-families/ahb-lite-and-apb-deep-dive.md)、[Bridge、CDC 与 Width Adapter](../../interconnect/BUS/04-microarchitecture-integration/bridge-cdc-width-adaptation.md)。
