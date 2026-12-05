# 从 PCIe 到 CXL，为什么需要新的内存访问语义？

假设一台服务器的 CPU 连接了 64 GiB DRAM。现在，一个应用需要同时访问 100 GiB 数据。本地内存已经不够，可是机器还有支持高速互连的扩展端口。

如果在扩展端口上接入一块包含 64 GiB DRAM 的设备，能否让处理器使用普通的内存读写指令访问新增容量？

在[PCIe 地址窗口与 BAR](../09-pcie/i02-pcie-address-windows-bar.md)中，我们已经看到 CPU 可以读取设备中的寄存器和 SRAM。那么，为什么还需要 CXL（Compute Express Link）？

关键不在于 CPU 能不能向设备发送读取请求，而在于这部分设备内存能否按照**主机系统内存的访问契约**使用，以及谁负责协调其中的数据副本。

## 已经可以用 PCIe 读取设备，为什么还不够？ {#pcie-mmio}

先考虑一块普通 PCIe 设备。它有自己的 DRAM，还有一组用于控制访问的寄存器。驱动通过 PCIe 枚举发现设备，为其 BAR 安排地址窗口，并将控制寄存器映射到 CPU 可以访问的地址。

假设 CPU 读取其中的状态寄存器。这个访问同样可以由 Load 类指令产生，但主机的 I/O 桥会将相应 MMIO（Memory-Mapped I/O，内存映射 I/O）访问转换成 PCIe Memory Read，设备服务该请求并返回 Completion。

CPU 能够取得返回值，不表示这段地址具备普通主存的属性。例如，读取一个 MMIO 寄存器可能改变设备内部状态，CPU 不能擅自用以前缓存的值代替本次访问。

设备也可以通过 BAR 映射一段真实的 SRAM 或 DRAM，而不仅仅是控制寄存器。PCIe 还支持设备主动访问主机内存，具体过程见[设备 DMA 与 P2P](../09-pcie/i07-pcie-device-dma-and-p2p.md)。

但一个 BAR 资源被映射到 CPU 地址空间、甚至被标记为 Prefetchable，并不自动使它成为 CPU 可以按普通可缓存内存语义使用的系统 RAM。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![上方普通 PCIe 设备通过控制窗口接受 MMIO，示例中私有 DRAM 中的数据需搬至本地 DRAM 后作为普通内存读取；下方 CXL Type 3 直接提供主机可缓存的扩展内存，缓存未满足时经 CXL.mem 访问设备 DRAM。](assets/j01-mmio-vs-memory.svg)](assets/j01-mmio-vs-memory.svg)

<figcaption>这里比较两种特定的内存使用方式。普通 PCIe 设备也可以映射数据窗口，不是所有访问都需要 DMA；图中的 DMA 搬运对应所选的私有设备内存情形。</figcaption>

</figure>

如果应用需要在 100 GiB 数据中频繁进行细粒度的随机访问，仅能通过寄存器操作或显式搬运来使用剩余容量，就意味着要维护另一套分配、数据位置与交接规则。

我们希望新增的 DRAM 直接承载一部分物理页。应用仍按普通内存模型读写这些页，缓存不能满足时，由主机硬件将请求送到扩展设备。这样就不必为了每一次读取，先让 DMA 将数据复制到本地主存。

CXL 正是为这类内存访问，以及加速器与主机之间的缓存一致性需求，建立新的互连协议语义。它复用 PCIe 的高速物理连接基础，并保留相关 I/O 机制。

## CPU 可以像访问本地 DRAM 一样使用新增容量吗？ {#memory-expansion}

将这台主机记为 H，将新增的 CXL 内存扩展设备记为 M。M 内部包含 CXL 端点、内存控制器以及 64 GiB DRAM。本例使用简单的单主机、直接连接、主机负责一致性的 Type 3 内存扩展模式，不使用内存池或跨主机共享。

为了后续追踪同一笔访问，我们把[存储系统中异构内存扩展](../../storage-v2/10-system-integration/j04-heterogeneous-memory-and-expansion.md)的小地址模型扩大到 GiB 级。假设平台已经完成资源配置，操作系统也能分配这部分内存。

| 资源 | 主机物理地址范围（HPA） | 容量或窗口大小 |
| --- | --- | --- |
| H 的本地 DRAM | `0x00_0000_0000`～`0x0F_FFFF_FFFF` | 64 GiB |
| M 提供的扩展 DRAM | `0x20_0000_0000`～`0x2F_FFFF_FFFF` | 64 GiB |
| M 的控制寄存器窗口（MMIO） | `0x40_0000_0000`～`0x40_0000_FFFF` | 64 KiB |

所有地址和容量均为教学假设，不是某款产品的配置。实际地址空间还要为平台资源保留位置；64 KiB 控制窗口不计入新增的 DRAM 容量。

此时系统有 128 GiB 的物理内存容量可供管理，未扣除保留空间或其他用途。100 GiB 应用的数据可以分布在两种内存中。虚拟地址连续，不要求所有物理页都在同一块 DRAM 中。

假设操作系统把一个普通可写回缓存（Write-back，WB）的内存页映射到扩展区域。页中有一个 4 B 整数 x，HPA 为 `0x20_0000_1008`，初值为 42。假设主机缓存行大小为 64 B。

当 CPU 读取 x，先进行必要的地址翻译和 Cache 查找。如果主机缓存层级内没有可用副本，主机的内存路径根据 HPA 选择 M，使用 **CXL.mem** 请求设备内存。

在这次简化读取中，M 返回包含 x 的整条 64 B 数据，主机缓存得到一个有效副本，CPU 从中取得 42。紧接着第二次读取 x，若缓存副本仍有效且具备读取权限，就可以在主机内部完成。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![主机对 HPA 0x20_0000_1008 的首次读取未命中，CXL.mem 将对应的 64 B 行从设备 M 读入主机 Cache，整数 x 等于 42；第二次读取从有效 Cache 副本取得 42，不产生新的 CXL.mem 读取。](assets/j01-cache-fill.svg)](assets/j01-cache-fill.svg)

<figcaption>两次 4 B 的程序读取，在所选的 64 B 缓存行模型中仅有第一次需要跨链路取得数据。不计预取、驱逐及其他事务，图中不展示线路分包开销和实际时延。</figcaption>

</figure>

第二次读取并不是由于设备 M 新增了一个专门的读缓存协议，而是因为主机已经有这条内存行的合法副本。若后续取得写权限，数据也可能先在主机 Cache 中修改，之后才写回 M。

这类由设备侧提供、映射到主机一致性系统地址空间的内存称为 **HDM（Host-managed Device Memory，主机管理的设备内存）**。其主要位置仍在设备中，而不是因为 CPU 缓存它就变成了本地 DRAM。

[CXL 3.2 规范第 2 章](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=71)定义了 HDM 与设备类型；[Linux 的 CXL 地址翻译说明](https://docs.kernel.org/driver-api/cxl/conventions/cxl-atl.html)明确了 HDM 对主机一致性系统地址空间及标准 WB 访问的支持。

本地和扩展内存可以具有相同的程序访问方式，但不能据此推断二者的延迟、带宽、错误行为或者数据保持能力相同。

## 新增内存之外，为什么还需要让设备缓存主机内存？ {#device-cache}

现在保持主机 H 不变，另考虑一块加速器 A。A 需要频繁读取、修改主机 DRAM 中的小对象。例如，主机本地地址 `0x1008` 保存一个 4 B 整数 y，初值为 7。

普通 PCIe DMA 可以让 A 取得 y。但假设 A 还希望把取得的数据保存在自己的 Cache 中，以避免每次重复访问主机。

如果 CPU 随后把 y 改为 8，A 还能继续使用缓存中的 7 吗？如果 A 先持有并修改了副本，CPU 又应该从哪里获得最新数据？

回顾[不同核心的缓存副本](../07-coherent-interconnect/g01-coherence-invariants.md)，问题的本质仍是同一内存位置的多个副本：持有读写权限的端点发生变化时，系统必须能定位副本、处理冲突、转移权限并保存最新值。

对非一致性设备访问，通常需要通过软件所有权交接、Cache 维护等机制确保数据正确。部分平台已经提供 I/O 一致性 DMA，但这也不能自动说明设备可以长期持有一个参与主机一致性协议的私有 Cache 副本。

CXL 为具有这种需求的设备定义了 **CXL.cache**。设备可以作为一致性访问的参与者，访问并缓存主机内存；主机也有相应的探查机制处理设备副本。

例如，在适用的协议权限和同步条件下，若 A 持有 y 的可读副本且 CPU 随后获得冲突的写权限，A 的旧读权限必须经过相应协调。A 不能永远把原先的副本当作可用的 7。

这里还没有解决具体消息怎样流动的问题。重要的是认清数据所在的位置：M 的扩展 DRAM 由主机访问、主机保存副本；A 的 Cache 则可以保存主机 DRAM 中的数据。这是两个不同的需求。

## CXL.io、CXL.cache 和 CXL.mem 各自承担什么职责？ {#protocols}

主机如何发现 M？怎样配置设备寄存器，又怎样让设备报告状态？这些仍然是 I/O 问题。CXL 不需要为了支持新的内存行为重新设计所有已有设备管理机制。

因此，CXL 的体系中有三类逻辑协议。下面以传统主机与设备之间的访问模型来区分它们。

| 协议 | 典型操作的发起者与目标 | 主要职责 |
| --- | --- | --- |
| CXL.io | 主机 → 设备配置空间或 I/O 资源；设备也可 → 主机内存等 | 延续 PCIe 的发现、配置、MMIO、DMA 和中断等 I/O 能力。 |
| CXL.cache | 设备 → 主机内存（一致性访问） | 让设备访问并缓存主机数据，协调权限和副本。 |
| CXL.mem | 主机 → 设备提供的 HDM | 让主机按内存语义访问设备内存，并支持相应缓存与一致性机制。 |

如果把前面的加速器 A 进一步扩展为同时具有可供主机访问的设备 DRAM，就可能在同一设备上同时看到这三类协议。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![同一主机 H 与具备三个协议能力的加速器 A：CXL.io 承载配置、MMIO、DMA 和中断，CXL.cache 的典型访问由设备发向主机内存并允许主机反向探查，CXL.mem 的典型访问由主机发向设备 HDM。三个逻辑协议使用同一物理连接。](assets/j01-protocol-directions.svg)](assets/j01-protocol-directions.svg)

<figcaption>箭头表示典型请求和相应响应或探查的逻辑方向；图中为说明职责而分行绘制，不表示三条独立的物理链路，也不是完整的消息类型表。</figcaption>

</figure>

CXL.cache 的名字不表示“所有 Cache 访问都走 CXL.cache”。例如，CPU 对 Type 3 内存的缓存未命中由 CXL.mem 路径服务；Type 3 设备甚至不需要实现 CXL.cache。

同样，设备访问主机 DRAM 也不一定使用 CXL.cache：普通 DMA 可以走 CXL.io。要区分它们，需观察端点是否按缓存一致性契约发起访问，而不是仅看数据流向。

CXL.mem 与 CXL.cache 是独立的协议语义，不是分别只允许单向传输的数据通道。读取需要返回数据，缓存协调也涉及反向探查、响应及供数。更高版本还扩展了协议可用场景。

例如从 CXL 3.0 开始，设备管理一致性的 HDM-DB 模式可利用 CXL.mem 上的 Back-Invalidate Snoop；CXL 3.1 进一步支持 Direct P2P.mem。详见[3.2 规范第 2.2.1 节](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=73)及[CXL 3.1 官方问答](https://computeexpresslink.org/blog/introducing-the-cxl-3-1-specification-webinar-qa-recap-2307/)。

本专题先使用表中的基本方向建立模型，再在具体设备一致性和 Fabric 场景中讨论这些扩展；不能把表中的典型发起方向当作所有版本下的永久限制。

## 为什么 CXL 设备分为 Type 1、Type 2 和 Type 3？ {#device-types}

既然所有设备不一定具有相同的访问需求，就没有必要要求每个设备实现全部协议。

例如，A 可能只是希望缓存 H 中的数据，并不打算向 H 提供大容量设备内存；M 则希望向 H 提供内存，但自己不缓存 H 的数据。二者所需的协议能力不同。

按 [CXL 3.2 规范第 2 章及设备类型图](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=71)，传统三种类型的协议能力如下。

| 设备类型 | CXL.io | CXL.cache | CXL.mem | 典型需求 |
| --- | --- | --- | --- | --- |
| Type 1 | 支持 | 支持 | — | 一致地访问和缓存主机内存，不提供 HDM。 |
| Type 2 | 支持 | 支持 | 支持 | 兼顾计算设备的一致性访问以及主机对设备内存的访问。 |
| Type 3 | 支持 | — | 支持 | 将设备中的内存容量提供给主机，也可支持更复杂的内存设备功能。 |

表中“—”表示传统设备类型不实现该协议。这里描述的是类型及协议能力，不能据此判断某一设备所有功能已经开启。

Type 1 可以有设备私有 SRAM 或其他私有内存。“不提供 HDM”不等于物理上没有内存。

Type 2 典型地具有自己的 DDR 或 HBM。其设备内存可以按支持的模式暴露为 HDM，也可以保留私有设备内存。需要检查实际地址范围与一致性模式，而不是认为整个设备都自动处于同一个缓存一致性域。

本篇的 M 是最简单的 Type 3 情形：没有独立计算单元与主机竞争 x 的修改权限，由主机处理自身 CPU Cache 的一致性。Type 3 也可以提供易失性或持久性内存，具体取决于实现。

一种实际的内存扩展硬件是 Astera Labs Leo E-Series CXL 内存控制器。其 [2025 年 5 月产品资料](https://www.asteralabs.com/wp-content/uploads/2025/05/Leo_CXL_Smart_Memory_Controllers_Portfolio_Brief.pdf#page=3)列出 CXL 1.1/2.0 x16 型号 CM51652LA0ER，连接两条 DDR5 通道，支持内存扩展。

这类控制器正是上述 M 中连接 CXL 访问与设备 DRAM 的真实硬件实例。示例不把其接口速率、容量上限或其他功能推广到所有 CXL 设备。

## 插入支持 CXL 的设备，内存就已经可以使用了吗？ {#configuration}

CXL 建立在 PCIe 的物理连接基础上，但普通 PCIe 端口及只处理 PCIe I/O 事务的 Switch 并不会因连接器相同而凭空具备 CXL.cache 和 CXL.mem 的处理能力。

[CXL 3.2 规范第 1 章](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf)描述了 Flex Bus：链路初始化时协商适用模式。只有主机、设备及中间路径具备并启用了相应能力，才能使用所需的 CXL 访问协议。

即使模式已经协商成功，设备 M 成为应用可用的扩展内存之前仍存在几个不同的状态。

| 状态 | 已经建立什么 | 尚不能因此推断什么 |
| --- | --- | --- |
| 链路工作 | 两端可在协商模式下通信 | 已经配置好应用可访问的内存。 |
| 设备发现与配置可达 | 可以识别功能及访问相应配置和管理资源 | 64 GiB 设备内存已经对应主机物理地址。 |
| 内存区域及译码生效 | 合适的 HPA 能经对应路径到达设备内存 | 该区域已经被操作系统作为普通 RAM 分配。 |
| 软件建立可使用映射 | 相应权限、地址属性和生命周期允许程序访问 | 不同主机或任意设备可以自由共享这些地址。 |

在 Linux 中，配置好的 CXL 内存区域可通过 Device DAX 提供给应用显式映射，也可以在适当配置下经内存热插拔机制纳入内核的物理页分配器。参见 [DAX Driver](https://docs.kernel.org/driver-api/cxl/linux/dax-driver.html)及[Memory Hotplug](https://docs.kernel.org/driver-api/cxl/linux/memory-hotplug.html)。

本文假设 M 已经作为普通可缓存 RAM 接入，不是对任意 CXL 设备插入后行为的保证。

### 同样叫 CXL，版本不同会带来什么区别？

直接接入一个扩展内存设备与把多台主机、多级 Switch 和多个内存设备组成 Fabric，并非同一个配置问题。后者还涉及资源划分、路由、访问权限和一致性模式。

- CXL 1.x 可以用于理解主机直接连接设备的基本内存访问。
- CXL 2.0 引入交换及内存池化能力。根据[联盟的 2.0 内存池化问答](https://computeexpresslink.org/blog/cxl-2-0-specification-memory-pooling-questions-from-the-webinar-part-2-2391/)，同一设备物理内存位置不能同时映射给多个主机使用；容量的分配不等于同一数据的共享。
- [CXL 3.0](https://computeexpresslink.org/wp-content/uploads/2023/12/CXL_3.0-Specification-Release_FINAL.pdf) 扩展多级交换、内存共享和一致性机制，后续 3.x 规范继续扩展功能。具体的多主机访问和协议条件留到池化、共享与一致性文章讨论。
- [CXL 4.0](https://computeexpresslink.org/about-cxl/)进一步定义 128 GT/s、适用设备的 Bundled Ports（端口聚合）及增强的内存 RAS 等能力。

规范定义了构建相应系统的条件。不应把规范版本号直接当作已经部署的拓扑、实际带宽、可共享地址或者设备功能清单。

## 回到最初的问题 {#summary}

PCIe 已经可以让 CPU 和设备在适当条件下访问对方的资源。CXL 仍然重要，是因为它将新需求落实为不同的访问契约：

- 发现设备或访问控制窗口，使用 CXL.io。
- 设备需要一致地访问、缓存主机内存，使用 CXL.cache。
- 主机需要把设备内存纳入自己的内存访问路径，使用 CXL.mem。

这三类协议并不意味着整条互连上的所有端点都自动共享一个一致性域。即使某个区域提供一致性访问，[内存顺序、同步与数据交接](../07-coherent-interconnect/g04-coherence-ordering-and-io.md)仍需遵守相应契约。

读响应到达、Load 取得值、其他消费者可以使用数据、脏数据写回后备介质以及持久化，也分别是不同事件。不能仅凭支持 CXL 或发生一次事务，推断所有事件已经完成。

接下来有两条可以分别阅读的路线：

- [一次 CPU Load 怎样访问 CXL 内存扩展设备？](j02-cxl-memory-access-and-hdm-decoder.md) 继续追踪 M 与 x，从主机物理地址进入 HDM Decoder、设备地址译码与内存控制器。
- [设备缓存主机内存时，怎样保证数据副本一致？](j03-cxl-cache-and-coherence.md) 继续观察 A 与 y，理解设备怎样取得、保存并交接缓存行的权限。

不必先掌握复杂的 CXL.cache 一致性事务，才开始理解 Type 3 内存扩展。

返回[系统级内存互连（CXL）导读](README.md)。

## 参考资料

- [CXL Consortium：Compute Express Link Specification, Revision 3.2](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf)，第 1、2 章及第 3.3 节。
- [Linux Kernel：CXL Devices and Protocols](https://docs.kernel.org/driver-api/cxl/devices/device-types.html)，协议和设备类型。
- [Linux Kernel：CXL Address Translation](https://docs.kernel.org/driver-api/cxl/conventions/cxl-atl.html)，一致性系统地址空间、HPA、HDM 与 WB 语义。
- [CXL Consortium：CXL 2.0 Memory Pooling](https://computeexpresslink.org/blog/cxl-2-0-specification-memory-pooling-questions-from-the-webinar-part-2-2391/)；[CXL 3.1 规范问答](https://computeexpresslink.org/blog/introducing-the-cxl-3-1-specification-webinar-qa-recap-2307/)。
- [Astera Labs：Leo CXL Smart Memory Controllers，May 2025](https://www.asteralabs.com/wp-content/uploads/2025/05/Leo_CXL_Smart_Memory_Controllers_Portfolio_Brief.pdf)，控制器产品能力。
