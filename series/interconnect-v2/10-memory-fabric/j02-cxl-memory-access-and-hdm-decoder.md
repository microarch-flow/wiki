# 一次 CPU Load 怎样访问 CXL 内存扩展设备？

在[上一篇关于 CXL 访问语义的文章](j01-cxl-io-cache-mem-semantics.md)中，我们让具有 64 GiB 本地 DRAM 的主机 H，连接了另一块具有 64 GiB DRAM 的 Type 3 内存扩展设备 M。

CPU 需要读取一个 4 B 整数 x。它位于主机物理地址 `0x20_0000_1008`，初值为 42。假设主机缓存中没有该行的有效副本，需要从 M 取得数据。

可是，设备 M 的 DRAM 只有 64 GiB，而这个地址已经超过 128 GiB。设备怎样知道它实际上要访问自己的哪个位置？如果主机连接了两块内存扩展设备，又怎样决定请求应该送往哪一块？

本文先追踪一笔真实协议语义下的简单读取，再将映射扩展为两路交错。本篇使用 CXL 3.2 规范中的基本 Type 3、HDM-H（Host-only Coherent）访问模式，不讨论设备主动取得主机 Cache 权限或多主机共享。

## 一个 Load 涉及几种地址？ {#address-spaces}

CPU 并不直接使用刚才的主机物理地址。假设应用在虚拟地址 `0x0040_4008` 上读取 x，操作系统已为其建立普通可写回缓存（WB）的 4 KiB 页映射。

回顾[地址空间与页表](../../storage-v2/05-address-translation/e01-address-spaces-and-page-tables.md)，对于 4 KiB 页，页内偏移由地址的低 12 位表示。本例的页表把虚拟页 `0x0040_4000` 映射到物理页 `0x20_0000_1000`。

因此 CPU 得到 x 所在的主机物理字节地址：

**HPA = 0x20_0000_1000 + 0x008 = 0x20_0000_1008。**

CPU 指令需要其中 4 B，但在本例的 64 B 缓存行模型中，未命中时所需要的下层内存数据是从 `0x20_0000_1000` 开始的整条行。x 位于行内偏移 8。

设备又有自己的字节地址空间。假设 M 的 64 GiB DRAM 对应从 0 开始的连续设备地址。为 M 建立一个不交错的映射，主机的扩展内存窗口起点为 `0x20_0000_0000`。

在这种特定配置下，M 内部与 x 对应的设备物理地址（Device Physical Address，DPA）为：

**DPA = 0x20_0000_1008 − 0x20_0000_0000 = 0x1008。**

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![虚拟页 0x0040_4000 经 CPU 地址翻译映射到 HPA 页 0x20_0000_1000。4 B 整数 x 的 HPA 为 0x20_0000_1008，缓存行起点为 0x20_0000_1000；经路由选中 M，端点译码后行在 DPA 0x1000，x 在 DPA 0x1008。](assets/j02-address-spaces.svg)](assets/j02-address-spaces.svg)

<figcaption>三个地址空间承担不同职责。CPU 页表决定程序可访问的物理页；HPA 用于定位系统资源；DPA 用于定位被选中设备中的字节。图省略具体 DRAM 行列地址。</figcaption>

</figure>

| 地址 | 本例中 x 的地址 | 由谁解释 |
| --- | --- | --- |
| VA | `0x0040_4008` | CPU 地址翻译机制，依据页表及权限。 |
| HPA | `0x20_0000_1008` | 主机的物理地址映射，以及内存互连的路由与译码机制。 |
| DPA | `0x1008` | M 内部的内存访问及设备资源管理机制。 |

本文假设 CPU 翻译得到的系统物理地址就是 CXL 路径所使用的 HPA，不涉及某些平台的地址规范化或额外转换。

这条路径不是 PCIe 设备发起 DMA 时的 IOVA 翻译。CPU MMU 已完成应用地址翻译；主机仍须根据 HPA 确定实际存储资源。

## 主机怎样知道这个地址应该送往 M？ {#routing-decoders}

回到上一节中的主机 H。它具有三段意义不同的地址范围。所有地址均沿用上一篇的教学配置。

| 资源 | 主机物理地址范围 | 访问路径 |
| --- | --- | --- |
| 本地 DRAM | `0x00_0000_0000`～`0x0F_FFFF_FFFF` | 本地内存控制器 |
| M 的 HDM（64 GiB） | `0x20_0000_0000`～`0x2F_FFFF_FFFF` | CXL 内存路径 |
| M 的控制窗口（64 KiB） | `0x40_0000_0000`～`0x40_0000_FFFF` | CXL.io / MMIO 路径 |

如果 HPA 位于本地 DRAM 区域，就不需要使用 CXL。如果位于扩展区域，主机的内存系统必须知道由哪个 CXL Host Bridge（主机桥）和端口提供该区域。

如果 HPA 位于 M 的控制寄存器窗口，则按照相应的 I/O 地址映射访问设备资源。不能因为两个区域最终都到达 M，就将它们当作一套地址译码。

### 为什么需要多级地址译码？

主机桥可能连接多个 Root Port（根端口），其中一些路径还可能连接 CXL Switch。每一级路由节点都需要了解哪些内存区域由其下游提供，才能把请求送往正确的端口。

负责这一过程的机制称为 **HDM Decoder（主机管理设备内存地址解码器）**。根据位置和职责，可以区分执行路由的解码器与执行地址转换的解码器。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![ACPI CEDT 的 CFMWS 描述主机物理内存窗口并关联 Host Bridge，Linux 用 root decoder 表示；在示例单桥单根端口路径上 HPA 保持不变，Host Bridge 路由至 M；M 的 endpoint decoder 将 HPA 转换为 DPA。BAR 控制窗口走 CXL.io。](assets/j02-decoder-topology.svg)](assets/j02-decoder-topology.svg)

<figcaption>实线表示硬件访问的逻辑路径，配置描述不参与每次 Load 的软件执行。这里只有一个主机桥、一个根端口和一个内存设备，不需要物理 CXL Switch。</figcaption>

</figure>

以典型 ACPI 平台及 [Linux 6.16 CXL 驱动文档](https://docs.kernel.org/6.16/driver-api/cxl/linux/cxl-driver.html)中的对象为例：

| 位置或对象 | 配置的意义 |
| --- | --- |
| Root decoder（根解码器） | Linux 对固件提供的 CXL 固定内存窗口（CFMWS）的逻辑表示，目标为 Host Bridge。 |
| Host Bridge / Switch decoder | 确定 HPA 对应哪个下游端口；可依据地址范围及交错设置选择目标。 |
| Endpoint decoder（端点解码器） | 在已选中的内存设备中，将 HPA 映射成 DPA。 |

CFMWS 是 ACPI CEDT（CXL Early Discovery Table）中的一种结构。固件用它描述主机侧可供 CXL 内存使用的窗口、目标主机桥及有关约束。

在软件建立配置后，真正执行内存访问的是硬件路径，不是 CPU 在每次 Load 时调用 Linux 的 root decoder 对象。具体主机内部路由硬件由平台实现。

在本文采用的路径组织中，主机桥及中间交换节点负责路由，并保留 HPA；到达 M 后，设备端解码器才将其转换为 DPA。这也是 [Linux CXL 子系统](https://docs.kernel.org/driver-api/cxl/linux/cxl-driver.html)采用的基本假设；具有不同地址规范化机制的平台需要另行分析。

### 一个简单的端点解码器需要哪些信息？

如果端点只提供连续的 64 GiB DRAM，那么可以使用一个不交错的映射。我们选择如下逻辑配置。

| 配置项 | 本例取值 |
| --- | --- |
| HPA Base（窗口起点） | `0x20_0000_0000` |
| HPA Size（窗口长度） | 64 GiB = `0x10_0000_0000` |
| Interleave Ways（交错路数） | 1 |
| DPA Base（所映射设备区域的起点） | `0x0` |

解码器确认地址位于有效范围内，且配置已经生效后，就能得到窗口内偏移。由于本例没有与其他设备交错，这个偏移也是 DPA 相对于设备区域起点的偏移。

因此，第一行 HPA `0x20_0000_0000` 对应 DPA 0，最后一个字节 HPA `0x2F_FFFF_FFFF` 对应 DPA `0x0F_FFFF_FFFF`，正好覆盖 M 的 64 GiB 容量。

这里的 DPA Base 是为说明映射而使用的设备内区域起点，不能直接把它理解成所有设备都有一个独立且任意可编程的 DPA Base 寄存器。

[CXL 3.2 规范 §8.2.4.20.7（第 569 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=569)和[端点译码逻辑（第 576 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=576)描述了交错参数及 DPA 偏移的形成。

本例的 CFMWS 窗口基址及大小均满足 CXL 3.2 的 256 MiB（规范写作 256 MB）对齐和大小约束；参见[规范第 866 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=866)。

实际端点可以存在多个解码器、多个设备内存区域及 DPA 保留或跳过范围。不能在所有配置中机械地使用 DPA = HPA − 窗口起点。

## 请求进入 CXL 链路之后，还需要经历什么？ {#cxl-mem-read}

从最初那次 Load 继续向下观察。CPU 已完成地址翻译，主机缓存不能满足读取，假设没有其他主机缓存中的脏数据需要转发，也没有并发修改。

对于本例的被动 Type 3 HDM-H 内存区域，主机负责协调其自身的缓存副本。主机的内存一致性逻辑（以 Home Agent，HA 表示）可以在满足相应条件后，沿 CXL.mem 发出读取。

下面选择一次普通非推测性读取，用具体事务名称观察主机和设备之间的交接。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![CPU 读取 x，缓存未命中。主机 Home Agent 发出 MemRd（M2S Req），Tag 0x15，64 B 行的 HPA 0x20_0000_1000；设备端点将其映射到 DPA 0x1000，内存控制器服务，再以同一 Tag 的 MemData（S2M DRS）返回 64 B。主机匹配事务并填充 Cache，CPU 取出 x=42。](assets/j02-read-transaction.svg)](assets/j02-read-transaction.svg)

<figcaption>选定 CXL 3.2 的普通 HDM-H 成功读事务，Tag 为教学取值。图表示语义与因果关系，不是实际时钟周期、Flit 排布或全部内部控制消息。</figcaption>

</figure>

### 请求怎样标识自己需要什么？

主机为这笔下层读取分配在途记录。记录需要保存请求对应的地址及等待数据的内部使用者等信息。实际实现可以合并多个等待同一行的请求。

CXL.mem 的普通读取使用 **MemRd**，通过 M2S Req（Master-to-Subordinate Request）方向发送。传统主机—设备模型中，Master 是主机侧，Subordinate 是设备侧。

| 关注的字段或语义 | 本例 |
| --- | --- |
| 操作 | MemRd |
| 目标内存行地址（HPA） | `0x20_0000_1000` |
| 事务 Tag（16 bit） | `0x0015`（教学取值，图中简写为 0x15） |
| 所需数据 | 64 B 缓存行 |

这不是完整字段表。所选的普通 HDM-H 读取可使用 MetaField 和 SnpType 的 No-Op 设置，具体见[规范附录 C 的 Table C-6（第 1230 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=1230)。不同 Flit 模式下的字段组织也不完全相同。

与[PCIe 请求与 Completion](../09-pcie/i03-pcie-tlp-read-write-completion.md)相似，主机需要匹配在途读事务。但是，这不是一笔 PCIe Memory Read TLP，其响应也不是 PCIe CplD。

### 设备找到 DPA 之后，怎样真正读出数据？

M 的 CXL 端点接纳请求后，使用已配置的 Endpoint Decoder 确定 DPA。本例得到行起点 `0x1000`，需要读取直到 `0x103F` 的 64 B 数据。

这个地址仍然是设备内的物理字节地址，并不是 DRAM 芯片直接接受的行地址。

设备内存控制器依据自己的地址映射选择 Channel、Rank、Bank、行与列，再根据当前 DRAM 状态和时序约束安排访问。详见[内存控制器的请求路径](../../storage-v2/07-memory-controller/g01-memory-controller-request-path.md)。

如果设备内已有可合法供数的缓冲，也不必每一笔 CXL 读取都重新访问 DRAM 阵列。本文假设需要从 M 的 DRAM 取得这条行，不限定具体 DRAM 世代和调度周期。

### 返回的 64 B 怎样找到原 CPU Load？

设备取得数据后，通过 S2M DRS（Subordinate-to-Master Data Response）发送 **MemData**，其中包含对应的事务 Tag 与所需的 64 B 数据。

主机接收成功的数据响应，依据相应的事务标识匹配原来的在途记录，将数据交给等待的内存访问。在本例中，主机获得有效缓存行，CPU 取出偏移 8～11 上的 4 B 整数，得到 42。

对于这里选择的 HDM-H 普通读事务，成功返回的是 DRS 数据响应，不需要另画一笔 NDR（No Data Response）来完成读取。不同一致性模式的响应要求不同。

参阅 [CXL 3.2 规范的 M2S Req 字段及操作码（第 150～151 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=150)、[S2M DRS 操作码（第 162 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=162)及[HDM-H 读取流程（第 189 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=189)。

物理链路成功交付消息、内存设备完成读取、主机匹配响应和 CPU 取得可用数据，是不同边界上的事件。链路层信用、重放状态及主机事务记录也各有释放条件。

如果主机的有效缓存行此后没有被驱逐或失效，再读 x 不需要新的 CXL.mem 请求。这就是上一篇两次 Load 仅产生一次设备读取的原因。

## 如果再连接一块内存设备，怎样让两个设备共同提供一段地址？ {#interleave}

现在增加另一块 64 GiB 的 Type 3 设备 M1，并把原来的 M 改称 M0。假设同一个 Host Bridge 有两个合适的 Root Port，分别连接 M0、M1。

一种简单的配置是给两个设备各安排一个连续的 64 GiB HPA 区间。软件可以分别使用两段内存，但是某个连续区域内的大量请求可能集中在同一设备路径上。

如果希望一段连续的 HPA 范围内，相邻的数据块由不同设备提供，就可以使用**地址交错（Interleave）**。

我们选择另一种独立配置：同一个 Host Bridge 下两个端口，按 256 B 为一块，轮流由 M0、M1 提供。两个设备的 DPA 区域都从 0 开始。

总 HPA 窗口从 `0x20_0000_0000` 开始，大小变为 128 GiB，终点为 `0x3F_FFFF_FFFF`。这个范围仍不与原控制窗口重叠，也满足本例根窗口的对齐和大小要求。

这不是将上一节正在使用的区域在线改成两路交错。我们比较两套初始化后各自建立数据的配置，并在第二套映射下令 x 的初值仍为 42。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![HPA 窗口每 256 B 在 M0 和 M1 间轮换，偶数块映射到 M0，奇数块映射到 M1；每个端点将自己承担的块紧凑映射到 DPA。HPA 偏移 0x1008 和 0x1108 对应不同设备内相同数值的 DPA 0x808。](assets/j02-two-way-interleave.svg)](assets/j02-two-way-interleave.svg)

<figcaption>单层两路、256 B、标准模运算交错的教学配置。每种颜色表示一个目标设备；同样的 DPA 数字只有结合目标设备才具有唯一含义。</figcaption>

</figure>

### 先选择设备，再计算设备内地址

设窗口起始地址为 B，HPA 为 h，窗口内偏移为 o：

**o = h − B。**

交错粒度（Interleave Granularity）G 为 256 B，即 `0x100`；交错路数（Interleave Ways）N 为 2。

先把偏移拆成块号 q 和块内偏移 r：

**q = ⌊o / G⌋，r = o mod G。**

在本例采用的标准模运算下，目标设备编号为：

**target = q mod N。**

M0 承担偶数块，M1 承担奇数块。而对于某个设备而言，其本地连续地址空间不需要为另一个设备承担的块预留位置。

两个端点映射的 DPA 区域都从 0 开始，所以设备内地址为：

**DPA = ⌊q / N⌋ × G + r。**

逐个检查以下地址。表中的 o 是相对于 HPA 窗口起点的偏移，不是完整 HPA。

| 窗口内偏移 o | 块号 q | 目标设备 | DPA |
| --- | ---: | --- | --- |
| `0x0000` | 0 | M0 | `0x0000` |
| `0x00C0` | 0 | M0 | `0x00C0` |
| `0x0100` | 1 | M1 | `0x0000` |
| `0x0200` | 2 | M0 | `0x0100` |
| `0x0340` | 3 | M1 | `0x0140` |
| `0x1008` | 16 | M0 | `0x0808` |
| `0x1108` | 17 | M1 | `0x0808` |

再次检查 x。其窗口内偏移是 `0x1008`，即第 16 块内偏移 8，所以目标是 M0，设备内偏移为第 8 个本地块的偏移 8，即 `0x808`。

下一块数据中的另一个整数若位于 HPA `0x20_0000_1108`，则落在 M1 的 DPA `0x808`。两处 DPA 数字相同，却是两个不同的存储位置。

从二进制角度观察，这个算例中偏移的位 8 决定目标设备，低 8 位保留块内偏移。设备端译码时去掉选择设备的那一位，把更高位压缩下来。这与刚才的除法和取模计算等价。

### 一条 64 B 缓存行会被拆分到两块设备吗？

不会因为采用两路交错就自动拆分。本例每个交错块是 256 B，包含四条按 64 B 对齐的缓存行。每条行完全属于同一块，因此一次行读取只需要访问其中一个设备。

若 CPU 同时访问由 M0、M1 分别承担的多条行，两个设备可能并行服务。但实际收益取决于地址访问模式、在途请求数、主机侧共享资源、链路容量和设备服务能力。

例如，连续访问相邻的 256 B 块能够轮流选择两个设备；如果应用每次跨越 512 B，则可能始终访问同一个交错位置。增加设备并不意味着每种负载都获得两倍带宽。

### 每一级解码器都应该配置为两路吗？

不应该。前面的交错发生在同一个 Host Bridge 的两个下游 Root Port 之间。Root decoder 的目标仍然只是一个 Host Bridge。

| 位置 | 本例交错设置 | 理由 |
| --- | --- | --- |
| Root decoder | 1 路，256 B | 只有一个 Host Bridge 目标，不实际交错。 |
| Host Bridge routing decoder | 2 路，256 B | 在 RP0 与 RP1 之间选择目标。 |
| M0 和 M1 的 endpoint decoder | 2 路，256 B，覆盖整个 128 GiB HPA 区域 | 每个端点需要依据整个交错集合，将属于自己的块压缩到 64 GiB DPA。 |

端点的 HPA 范围长度与其实际贡献的 DPA 容量不同。两个设备分别承担一半的数据块，所以每块设备只需要 64 GiB 实际内存，而不是各自保存完整 128 GiB。

[CXL 3.2 规范第 569 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=569)定义了此例所选的 256 B 粒度、1 路与 2 路设置；[第 575～576 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=575)说明了路由目标和 DPA 的形成。

实际多级路径可能在 Host Bridge、Switch 或多个层次交错。每一级根据其直接目标配置路由，端点则依据整体映射转换地址。存在多层交错、XOR 算法或 DPA 偏移时，不能直接套用本节的单层公式。

## 配置了这些解码器，操作系统就可以分配内存了吗？ {#region}

还需要区分硬件配置和软件资源管理。前面的 Load 能正确执行，是因为相应地址范围已有效映射，并且程序具有合法的内存访问映射。

对于本文关注的 Linux CXL 子系统，固件提供根窗口；驱动发现端口和设备，配置必要解码器或验证固件已配置的解码器，并将相应端点所提供的容量组织成一个 **CXL Region（CXL 内存区域）**。

一个 Region 描述由这些端点共同提供的 HPA 地址范围，以及该范围的交错等关系。在相应解码及资源配置建立后，系统根据内存介质和软件策略提供 Device DAX 或将适用的容量接入 System RAM。

[Linux 6.16 CXL 驱动文档](https://docs.kernel.org/6.16/driver-api/cxl/linux/cxl-driver.html)具体说明了 root、switch、endpoint decoder 及 Region 的关系。[DAX 驱动说明](https://docs.kernel.org/driver-api/cxl/linux/dax-driver.html)则介绍了容量如何提供给应用。

这些都是为访问建立前提的配置过程。业务 Load 不会为了每一次取数重建 Region，也不需要驱动重新计算一次 DPA 再向内存设备提交任务。

如果要改变正在使用的映射，必须考虑仍在使用旧地址的消费者、缓存及在途请求。池化中的容量分配和回收将在后续文章讨论，不应把任意地址重编程当作普通访问路径的一部分。

## 回到最初的问题 {#summary}

现在我们可以沿一笔读取，连续回答三个问题：

1. **访问谁的数据？** CPU 地址翻译把程序的 VA 映射成 HPA，并确定访问权限。
2. **数据在哪里？** 硬件依据 HPA 地址范围及交错设置逐级选择目标，经设备端译码得到 DPA。
3. **值怎样回来？** 设备内存系统服务 CXL.mem 请求，返回相应数据；主机匹配在途事务，在恰当的缓存与权限条件下交付给 CPU。

HPA 与 DPA 不是两个不同说法下的同一地址。不同 HPA 可以经不同路由落到不同设备的相同 DPA 数值；同一物理内存设备也可以承接一个交错区域中离散的 HPA 块。

这就是 CXL 内存扩展和普通 MMIO 窗口之间的另一个关键差异：扩展内存不仅要能被找到，还要被正确纳入主机的内存地址空间、缓存契约和资源管理体系。

如果希望继续理解另一条访问方向，下一篇将讨论[设备缓存主机内存时，怎样保证数据副本一致？](j03-cxl-cache-and-coherence.md) 如果关注扩展到多主机的容量组织，则可以随后进入[内存扩展设备怎样从专属容量变成共享资源池？](j04-cxl-memory-pooling-and-fabric.md)

[上一篇：从 PCIe 到 CXL，为什么需要新的内存访问语义？](j01-cxl-io-cache-mem-semantics.md) · [返回系统级内存互连导读](README.md)

## 参考资料

- [CXL Consortium：Compute Express Link Specification, Revision 3.2](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf)，第 3 章（CXL.mem 事务、响应及 HDM-H 读流程），第 8 章（HDM Decoder），第 9 章（CFMWS 等平台配置）。
- [Linux 6.16：CXL Driver Operation](https://docs.kernel.org/6.16/driver-api/cxl/linux/cxl-driver.html)，根、交换及端点解码器的职责与交错配置。
- [Linux：ACPI PRM CXL Address Translation](https://docs.kernel.org/driver-api/cxl/conventions/cxl-atl.html)，HPA、DPA、HDM 及地址转换。
- [既有 Wiki：Type 3 内存访问](../../interconnect/COHERENCE/04-cxl/cxl-type3-address-path.md)、[Linux CXL 内存区域](../../interconnect/COHERENCE/04-cxl/cxl-linux-regions-and-memory.md)，作为本篇的既有知识来源。
