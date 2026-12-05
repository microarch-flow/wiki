# 内存扩展设备怎样从专属容量变成共享资源池？

在[一次 CPU Load 的内存扩展访问](j02-cxl-memory-access-and-hdm-decoder.md)中，主机 H 连接了两块各有 64 GiB DRAM 的 CXL 内存设备 M0 和 M1。经过配置，两块设备能够为主机提供共 128 GiB 的扩展内存。

但这些容量一旦全部接给 H，即使 H 没有使用完，其他服务器也不能直接把剩余部分纳入自己的物理地址空间。

如果我们有两台服务器，它们在不同时刻需要的内存容量各不相同，是否能把内存设备从固定的服务器配置中分离出来，再按照需求分配？

这个问题会引入 CXL Switch、逻辑设备、Fabric Manager 和多主机地址映射。它们不仅改变了内存连接拓扑，也改变了内存资源的归属。

## 为什么把两个内存设备连接到两台主机，还不够灵活？ {#expansion-and-pooling}

把原来的主机 H 改称 H0，再增加一台主机 H1。它们各有 64 GiB 本地 DRAM；M0、M1 仍各提供 64 GiB 扩展容量。

假设 H0 的工作负载需要额外 96 GiB，H1 的工作负载需要额外 32 GiB。这里不计平台预留资源及内存管理开销，所有容量均为教学假设。

如果给每台主机固定接一块 64 GiB 扩展设备，就会出现如下情况。

| 主机 | 所需扩展容量 | 已接入扩展容量 | 结果 |
| --- | ---: | ---: | --- |
| H0 | 96 GiB | 64 GiB | 缺少 32 GiB |
| H1 | 32 GiB | 64 GiB | 闲置 32 GiB |
| 合计 | 128 GiB | 128 GiB | 总量足够，但分配不匹配 |

问题不在于系统缺少物理内存，而在于多出的 32 GiB 被固定在 H1 的地址和资源归属中，不能分给 H0。

一种办法是把 M0、M1 接到 CXL Switch，再将设备资源按需绑定给不同主机。这样设备不再只能服务某个固定连接的主机。

这种由多个主机按需求取得和归还内存容量的组织方式称为**内存池化（Memory Pooling）**。

不过，若这两块设备仍只能按整个 64 GiB 分配，仍然不能恰好满足 96/32 GiB 的需求。我们还需要支持更细粒度的资源划分。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![H0和H1分别需要96GiB及32GiB扩展容量，整块64GiB设备分配导致H0缺32GiB、H1闲32GiB；独立配置中M0的64GiB给H0，M1划为两个32GiB逻辑区域分别给H0和H1，合计恰好满足需求。](assets/j04-capacity-pooling.svg)](assets/j04-capacity-pooling.svg)

<figcaption>本例对比两套独立的容量配置。物理内存池总量始终为 128 GiB，逻辑分配改变了容量归属，不能增加物理容量。</figcaption>

</figure>

这与[存储系统中的异构内存与扩展](../../storage-v2/10-system-integration/j04-heterogeneous-memory-and-expansion.md)讨论的内存位置和容量组织不同：本文主要关注实际互连怎样建立这些分配关系。

## 一个 CXL Switch 怎样同时为两台主机服务？ {#vcs}

先使用 CXL 2.0 的单级交换与池化模型。主机 H0、H1 通过各自的独立链路接到同一颗 CXL Switch S 的两个上游端口。M0、M1 则连接到下游端口。

两台主机分别具有自己的 CPU、操作系统、PCIe 枚举结构及物理地址空间。我们不希望它们因为接入同一颗物理 Switch，就同时控制全部设备。

CXL 2.0 定义了 **VCS（Virtual CXL Switch，虚拟 CXL 交换机）**。一个 VCS 具有一个上游方向和一组下游虚拟桥，能够为某个主机构成独立的虚拟层级（Virtual Hierarchy，VH）。

在本例中，H0 对应 VCS0，H1 对应 VCS1。主机从自己的 Root Port 枚举所分配的虚拟 PCIe 层级，不能因为共享 Switch 就枚举和控制另一个主机的所有设备。

实际的交换数据通路仍位于同一颗硬件中。VCS 是一种资源及拓扑隔离的组织方式，不要求芯片内部复制两套完整的交换矩阵。

### 如果每块设备只提供一个逻辑设备，会发生什么？

CXL 中的 SLD（Single Logical Device，单逻辑设备）是指一个组件对相关主机接口呈现一个逻辑设备。

采用 CXL 2.0 的 SLD 绑定方式时，一个物理下游 SLD 端口只能在同一时刻绑定到一个 VCS。若 M0 绑定给 H0，H1 不会因此获得对 M0 内存的访问路径。

将 M0 从一个 VH 转交给另一个 VH，需要先满足旧访问者退出和资源归还条件，再解除旧绑定并建立新绑定，不能直接同时映射给两台主机。

参见 [CXL 2.0 规范 §7.1（第 201 页）](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-2.0-Specification.pdf#page=201)及[§7.2.3.1（第 209 页）](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-2.0-Specification.pdf#page=209)。

这种方法使整块设备可以被重新分配，适合分配粒度就是一个设备的需求。但是，它仍不能把一个忙碌设备中剩余的 32 GiB 分给其他主机。

## 一块物理内存设备，怎样为不同主机提供独立容量？ {#mld}

现在使用第二套独立配置：M0 保持 64 GiB SLD；M1 仍包含 64 GiB 物理 DRAM，但假设 M1 实现 **MLD（Multi-Logical Device，多逻辑设备）**，支持划分两个 32 GiB 的业务逻辑设备 LD0 和 LD1。

这样就有三份可分配的资源：

| 物理设备 | 逻辑资源 | 容量 | 归属 |
| --- | --- | ---: | --- |
| M0（SLD） | 整块 | 64 GiB | H0 |
| M1（MLD） | LD0 | 32 GiB | H0 |
| M1（MLD） | LD1 | 32 GiB | H1 |

H0 得到 96 GiB，H1 得到 32 GiB，恰好使用全部 128 GiB 扩展容量。

实际 MLD 支持的逻辑设备数量、容量分配粒度及可用区域由设备能力和系统配置决定。CXL 2.0 的 Get LD Allocations 可报告 256 MiB、512 MiB 或 1 GiB 的分配粒度；参见[规范第 247～248 页](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-2.0-Specification.pdf#page=247)。

本例选择能满足 32 GiB 划分的设备，而不是认为任意 Type 3 设备都能这样拆分。

### 同一根物理链路，怎样区分两个逻辑设备？

M1 对 S 的连接仍只有一条物理链路。但 VCS0 的一个下游虚拟 PCI-to-PCI Bridge（vPPB）可以绑定到 M1 的 LD0，而 VCS1 的下游 vPPB 则绑定到 M1 的 LD1。

这样，从 H0 看过去，M1.LD0 是自己的设备；从 H1 看过去，M1.LD1 是另一个独立设备。每台主机都通过本地层级发现、配置对应资源。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![H0和H1分别经独立上游端口连接VCS0和VCS1。VCS0的vPPB绑定M0 SLD与M1 LD0，VCS1的vPPB绑定M1 LD1；M1两个LD共用同一物理下游端口、由LD-ID区分；Fabric Manager经管理路径配置绑定和逻辑资源。](assets/j04-vcs-and-mld.svg)](assets/j04-vcs-and-mld.svg)

<figcaption>选定的 CXL 2.0 单级池化拓扑。虚拟桥和逻辑设备描述了隔离与路由关系，物理端口和交换数据通路才实际承载通信。虚线为管理路径。</figcaption>

</figure>

当 Switch 将 CXL.io 或 CXL.mem 事务转发到 MLD 端口时，相关消息带有 LD-ID（Logical Device ID），用于区分实际访问的逻辑设备。

CXL 2.0 的 MLD 链路上，CXL.mem 携带低 4 位 LD-ID（最多 16 个业务 LD）；CXL.io 可携 16 位 LD-ID，其中 0xFFFF 为 FM 专用标识。

返回事务也携带相应 LD-ID。Switch 结合原有绑定关系，找到正确的 VCS 及上游端口。这与[普通 PCIe Switch 中使用地址、ID 及消息规则进行转发](../09-pcie/i06-pcie-switch-architecture.md)有相似之处，但多了逻辑设备的相关隔离和路由语义。

[CXL 2.0 规范 §2.4.1（第 45 页）](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-2.0-Specification.pdf#page=45)定义 LD-ID。[§7.2.3.2（第 211～213 页）](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-2.0-Specification.pdf#page=211)说明 MLD 与多个虚拟下游桥的绑定及设备分配。

这里要区分两种粒度：解绑一个 LD 不等于复位整个 MLD 物理链路。规范要求相关 LD 管理不应通过复位或干扰同一物理链路上的其他 VH 来完成。

### 为什么两个主机使用相同的 HPA，也可能读到不同的数据？

继续使用[内存地址解码](j02-cxl-memory-access-and-hdm-decoder.md)的模型。现在每台主机各自安排符合其平台配置的 HPA 窗口。

假设无需交错，且每个所选逻辑设备的 DPA 区域都从 0 开始。

| 主机域 | 扩展 HPA 区间 | 对应资源 | 容量 |
| --- | --- | --- | ---: |
| H0 | `0x20_0000_0000`～`0x2F_FFFF_FFFF` | M0 | 64 GiB |
| H0 | `0x30_0000_0000`～`0x37_FFFF_FFFF` | M1.LD0 | 32 GiB |
| H1 | `0x20_0000_0000`～`0x27_FFFF_FFFF` | M1.LD1 | 32 GiB |

让 H0 中原来的整数 x 保持初值 42，HPA 为 `0x20_0000_1008`。再令 H1 的相同 HPA 上保存另一个整数 z，值为 77。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![H0的HPA 0x20_0000_1008经VCS0访问M0的DPA0x1008得到42；H1的同数值HPA经VCS1和LD-ID1访问M1.LD1的DPA0x1008得到77；同数值地址处在不同的主机域与设备地址空间。](assets/j04-address-domains.svg)](assets/j04-address-domains.svg)

<figcaption>相同 HPA 数值并不代表同一物理资源；相同 DPA 数值也必须结合设备或逻辑设备来解释。本例的两个整数分别位于不同存储区域。</figcaption>

</figure>

表述的是整数的字节地址；若采用 64 B 缓存行缺失读取，实际 MemRd 使用对齐后的行地址。假设两个 Load 都需要从设备内存取数，H0 的请求会经 VCS0 路由到 M0，而 H1 的请求会经 VCS1 路由到 M1.LD1。

两个端点都可以解出 DPA `0x1008`，但它们不是同一个物理位置。H0 的另一个 HPA `0x30_0000_1008` 也可以映射到 M1.LD0 的 DPA `0x1008`，与 M1.LD1 的相同 DPA 数值仍不是同一位置。

MLD 中不同 LD 具有独立的 DPA 空间，逻辑划分背后的实际存储资源不能与其他专属 LD 的容量重复分配。

因此，在池化模型中，主机 H0 拥有 96 GiB、H1 拥有 32 GiB，并不意味着双方可以随意读取和缓存对方分配到的数据。

### 多个主机共用一个物理设备，会不会影响性能？

会共享部分实际硬件资源。即使 VCS 和 LD 使主机在资源访问意义上相互隔离，M1 的物理端口、内存控制器、实际 DRAM 带宽及交换节点内部资源仍可能被同时使用。

假设 M1 链路在某个教学负载下能够提供 20 GB/s 的单方向有效数据交付能力，而 H0、H1 分别希望读取 15 GB/s。那么两个需求之和 30 GB/s 超过 20 GB/s。

此时不能因为两台主机各有独立 LD，就认为它们都能取得 15 GB/s，实际服务还取决于调度、在途请求及其他瓶颈。相关机制见[拥塞与 QoS](../03-routing-and-flow-control/c06-congestion-and-qos.md)。

容量的归属、访问的隔离和带宽服务承诺是不同的资源管理问题。

## 谁决定哪块容量分配给哪台主机？ {#fabric-manager}

前面的算例中，我们直接规定了 M0、LD0、LD1 的归属。但设备本身不会仅根据 CPU 执行某个 Load，就把未分配的内存自动转交给该主机。

这需要管理实体建立资源关系，称为 **Fabric Manager（FM，互连资源管理器）**。

FM 是负责系统组合与资源分配的管理逻辑，可以根据产品设计运行在 Switch 固件、管理主机、BMC 等位置。它通过相应管理接口发现组件、查询能力、配置资源并管理端口或逻辑设备的绑定。

CXL 2.0 支持标准化的 Fabric Management 接口。以所选 MLD 为例：

1. FM 发现 Switch 和 MLD 的管理接口，查询可用逻辑设备与可分配资源。
2. FM 配置或选择 M1 中 LD0、LD1 的资源划分，分别绑定到对应 VCS 的下游 vPPB。
3. 主机在相应枚举或受支持的热添加流程中发现已分配的资源。
4. 主机配置可用 HPA 窗口、解码器及软件接入方式，使已分配容量可被合法访问。

这是一种简化的资源配置顺序，不是要求所有设备都采用完全相同的热添加过程。固件预配置、运行时接入方式及允许的绑定条件需要分别核查。

联盟的[Fabric Management 技术介绍](https://computeexpresslink.org/blog/cxl-fabric-management-1089/)给出了 MLD 资源查询、LD-ID 绑定、主机发现的实际配置例子。

FM 使用 CCI（Component Command Interface）等管理接口；不同实现可以通过 MMIO 或 MCTP 等承载提供管理访问。

协议为 MLD 还定义了 FM 专用逻辑设备及相应管理空间；FM 的权限作用于管理接口和可管理资源，不意味着它可以对已分配主机的业务地址发出普通 CXL.mem/cache 访问。

### 每次 CPU Load 都需要请 FM 分配地址吗？

不需要。FM 的任务是建立或改变资源配置，不是逐笔处理业务访存。

例如，H0 得到 M0 后，CPU 对 x 的普通 Load 在缓存未满足时，由内存系统形成 CXL.mem 请求，经硬件路由到 M0，再返回数据。FM 不需要参与这笔读事务的执行。

所以需要分别观察两条路径：

| 路径 | 负责什么 |
| --- | --- |
| 管理面 | 发现组件，配置资源归属、设备映射及绑定，协调资源分配和撤销。 |
| 数据面 | 在已经建立的地址和访问关系内，实际传输请求、响应及数据。 |

管理操作完成不等于操作系统已经将所有新增内存上线，更不等于应用已经取得对应物理页。它们需要遵守各自的状态和完成边界。

## 能否在不更换整个逻辑设备的情况下改变容量？ {#dynamic-capacity}

前面的 32 GiB/32 GiB 分配用到了 MLD，但如果运行过程中 H0 又需要更多空间，能否在保持设备连接的同时改变它所获的容量？

CXL 3.0 定义了 **DCD（Dynamic Capacity Device，动态容量设备）**，用于在适用系统中管理动态授予或收回的内存容量。它可以让主机保留一段可映射窗口，却不必一开始就为整个窗口分配可访问的物理容量。

考虑另一套独立的 DCD 配置。假设主机 H0 预留 64 GiB 的动态容量区域，对应设备 DPA 从 0 开始，初始只获得前 32 GiB。

假设设备报告的 Region Block Size 为 256 MiB，先用一个连续的已分配 Extent 表示这 32 GiB。Extent 描述一段连续的设备容量范围，具有起始 DPA 和长度。其起点与长度需要满足设备报告的块大小约束，参见[规范 Table 8-180（第 752 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=752)。

之后 H0 需要增加 16 GiB。假设设备还能授予紧接着原先 32 GiB 的 16 GiB Extent，主机也接受这个容量提议。

原 Extent 的起点是 `0x0`，包含 128 个 256 MiB 块。新增 Extent 从 DPA `0x8_0000_0000` 开始，包含 64 块；合计 192 块、48 GiB，仍有 64 块未授予。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![DCD预配置64GiB地址窗口，初始只授予前32GiB的extent；设备通知新增16GiB范围，主机接受并完成接入，已授予容量变为48GiB，最后16GiB仍未授予。](assets/j04-dynamic-capacity.svg)](assets/j04-dynamic-capacity.svg)

<figcaption>预配置的地址窗口大小、有效的容量 Extent 以及应用可分配页数并非同一个量。图中只展示成功接入的增容过程，缩容及异常留到后续讨论。</figcaption>

</figure>

| 状态 | 预留地址窗口 | 已分配容量 | 尚未授予 |
| --- | ---: | ---: | ---: |
| 初始 | 64 GiB | 32 GiB | 32 GiB |
| H0 接受新增 Extent | 64 GiB | 48 GiB | 16 GiB |

原本的解码器可以覆盖最大潜在容量，但 DCD 另有实际分配与访问检查。两个层次分别回答“地址可能去哪里”和“这一段设备容量当前是否授予该主机”。

在本例中，最后 16 GiB 并不是因为它位于有效 decoder 的 HPA 窗口内，就自动成为主机可以正常访问的 RAM。

### DCD 新增容量怎样通知主机？

以 CXL 3.2 所定义的 LD-FAM DCD 增容流程为例，设备通过动态容量事件通知主机，说明所提供的 Extent；主机软件读取事件，并用 Add Dynamic Capacity Response 表示实际接受的范围。

主机可以根据其配置和需求接受全部、部分，甚至不接受此次新增容量。后续还须建立相应的软件可用性，例如使支持的内存区域能够提供给适用消费者。

[CXL 3.2 §9.13.3（第 844 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=844)及[增容与释放流程（第 847 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=847)给出了设备容量区域、Extent 和事件处理要求。

设备端支持 DCD 不等于部署环境中的内核、驱动和管理程序已完成全部功能。[Linux 设备类型文档](https://docs.kernel.org/driver-api/cxl/devices/device-types.html)记录了截至 v6.14 的管理接口限制；[当前驱动说明](https://docs.kernel.org/driver-api/cxl/linux/cxl-driver.html)还会进一步描述具体实现支持的动态区域和配置约束。

动态容量与多主机共享是两个不同维度：Extent 可以专属，也可在支持能力的系统中共享。本例仅采用专属 Extent，研究正常增容。释放容量涉及旧映射、仍在使用的页面及在途事务，不能仅在 FM 中把容量数字减小就认为资源已经归还。

## 如果内存设备分布在多个交换节点之后，怎样定位它们？ {#fabric-routing}

到这里，设备与两台主机都连接在同一层 Switch 上。随着服务器和内存设备增加，单颗交换芯片的端口数量会成为约束。

与[多级交换网络](../02-switching-architecture/b05-multistage-fabrics.md)类似，可以把多个 Switch 连接起来，建立具有更大连接规模的互连结构。

CXL 2.0 定义了单级交换及跨 VH 内存池化。CXL 3.0 扩展到多级交换和更灵活的 Fabric，支持新的跨域访问与内存共享能力。

参见 [CXL 3.2 §1.4.1（第 63 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=63)对各代能力的概括，以及[第 7 章的交换架构](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=412)。

在复杂拓扑中，需要区分两类路由方式：

- HBR（Hierarchy Based Routing）：基于层级及相应资源映射进行路由。
- PBR（Port Based Routing）：使用端口标识定位 Fabric 中的目标，并支持更灵活的多级结构。

CXL 3.x 并不意味着所有多级路径都必须使用 PBR。实际路径可以包含 HBR、PBR 或相应的衔接，具体取决于系统拓扑和支持的模式。

### 为什么仅凭 HPA 还不足以在 Fabric 中确定目标？

在前面的独立 VH 中，不同主机可以具有相同 HPA，却指向不同内存。进入更大的 Fabric 后，仍需保留访问者的上下文，才能正确识别访问目标及权限。

在本例选择的 CXL 3.2 G-FAM 路径中，Requester Edge（请求者边缘端口）根据配置的地址及访问关系找到相应目的端口标识 DPID（Destination PID）。

请求经过内部 PBR 交换节点时，可根据 DPID 进行路由，而请求者身份由相关源端口标识 SPID（Source PID）表示。图中为便于追踪，给 H0、H1 的请求者边缘分别使用教学 SPID 0x10、0x11，目标 GFD 使用 DPID 0x30。

G-FAM 的目标 GFD（Global FAM Device）结合请求者身份与 HPA，查找相应的设备地址转换配置，形成 DPA。这样就不必让所有主机共用一套 HPA 编号。

[CXL 3.2 §7.7.2.1（第 394 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=394)及[第 401～402 页的地址翻译流程](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=401)描述了这一类访问。

不同 PBR 消息、Flit 和路径具有相应的格式及标识要求。这里仅追踪本例的 GFD 请求，不能把 SPID、DPID 的组合推广为所有 CXL 消息的统一头部格式。

## 内存池化和多个主机共享同一份数据，究竟有什么不同？ {#shared-memory}

从资源分配角度来看，前面 H0 和 H1 虽然使用同一个物理 Switch 及 MLD，却分别获得独立的容量。这个系统没有要求它们同时访问同一份数据。

CXL 联盟的 [2.0 Memory Pooling 问答](https://computeexpresslink.org/blog/cxl-2-0-specification-memory-pooling-questions-from-the-webinar-part-2-2391/)明确指出，该版本不允许同一设备物理内存位置同时映射到多个主机的 HDM。

CXL 3.x 定义更复杂的 Fabric-Attached Memory（FAM）组织，其中可以分别建立专属区域与多个主机同时访问的共享区域。

| 概念 | 关注的资源关系 |
| --- | --- |
| Memory Expansion（内存扩展） | 一个主机通过互连接入更多可访问内存。 |
| Pooled FAM（池化内存） | 不同容量区域分别分配给一个主机接口，可按适用机制重新分配。 |
| Shared FAM（共享内存） | 多个主机接口同时具有对同一个 HDM 区域的访问映射。 |

[CXL 3.2 §2.4.3（第 79 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=79)定义这些 FAM 组织，同时区分经逻辑设备提供的 LD-FAM 和使用 PBR 的 G-FAM。

G-FAM 并不是 Shared FAM 的另一个名称：同一 GFD 的不同区域也可以专属分配给不同主机。

### 两个不同的 HPA 怎样指向同一物理位置？

让我们构造另一套独立的 G-FAM 配置。假设一块支持 G-FAM 的设备具有可共享的 32 GiB DPA 区域，两个主机被授予同时访问这部分内存的合法映射。

H0 将 HPA `0x30_0000_0000` 开始的 32 GiB 地址范围映射到它；H1 则将 HPA `0x20_0000_0000` 开始的 32 GiB 范围映射到同一设备区域。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![两个主机经各自的Requester Edge与多个PBR交换节点访问GFD。H0的HPA 0x30_0000_1008与H1的HPA 0x20_0000_1008经不同请求者地址配置译码至共同的GFD DPA 0x1008；两者共享同一个32GiB区域。](assets/j04-gfam-sharing.svg)](assets/j04-gfam-sharing.svg)

<figcaption>独立的 G-FAM 共享配置。PBR 路由使用端口标识，GFD 内使用请求者相关的地址映射，让不同 HPA 指向同一 DPA；共享 32 GiB 的物理容量只计一次。</figcaption>

</figure>

在该 GFD 中，DPA 空间由各请求者共同使用，而不是像传统 MLD 那样为每个 LD 提供独立的 DPA 空间。

| 请求者 | HPA | GFD DPA | 物理对象 |
| --- | --- | --- | --- |
| H0 | `0x30_0000_1008` | `0x1008` | 同一共享整数 |
| H1 | `0x20_0000_1008` | `0x1008` | 同一共享整数 |

表中仍是共享整数的字节地址，实际缓存行请求按相应粒度对齐。GFD 通过针对不同请求者配置的译码信息实现这样的映射，并在相关边缘端口和设备侧执行访问约束。

如果两个主机都曾通过 Cache 持有这个共享整数的副本，当某个主机修改它时，其他主机怎样取得最新值？这就是资源池化本身没有解决、共享内存进一步提出的一致性问题。

### 共享一定意味着跨主机硬件缓存一致性吗？

不一定。CXL 规范允许根据系统配置采用不同的共享一致性模型。

在软件管理一致性的方式中，各主机可以访问同一后备区域，但软件或平台机制需要负责跨主机的缓存副本交接。各主机不能未经协调就继续使用可能已陈旧的缓存数据。

根据 FM 的共享一致性配置，HDM-H 共享只能采用软件管理一致性；HDM-DB 共享则可采用软件或适用的硬件一致性模式。

软件方案需要满足所有权交接、Cache 写回与失效、顺序等条件；例如不应让未修改的旧 Cache 行回写覆盖其他主机的更新。规范第 80 页说明了相关 No Clean Writebacks 能力。

在多主机硬件一致性方式中，适用的共享区域采用 HDM-DB，并由设备跟踪相关主机的缓存状态，利用 CXL.mem 的 Back-Invalidate Snoop 等机制协调副本。共享硬件一致性区域的写入还需按规范先取得相关权限再执行写入，这与普通单主机 HDM-H 不同。

回顾[设备缓存的一致性机制](j03-cxl-cache-and-coherence.md)，如果另一个主机仍持有旧的可用副本，不能直接把冲突写权限授予新的写入者。

GFD 需要执行反向地址转换，才能将探查发送给实际持有副本的主机，并让它处理自己 HPA 下的正确缓存行。

CXL 3.2 的[Shared FAM 一致性模型（第 79～80 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=79)以及[GFD 地址转换（第 394 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=394)及[探查反向转换（第 402 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=402)区分软件管理和硬件协调，并描述相关地址关系。

即使硬件提供跨主机一致性，也不代表两个软件实例可以把同一共享区当作各自完全独占的物理页池。软件必须定义数据所有权、同步范围、分配、原子操作适用条件及故障恢复方式。

## 在真实产品中，怎样区分已实现能力和规范能力？ {#products}

实际的内存池化系统需要硬件、固件、管理软件和主机共同工作。不能只检查产品标注的 CXL 版本，就推断它支持所有拓扑和共享方式。

例如 Marvell Structera S 20256（XC50256_3）的[公开产品资料](https://www.marvell.com/content/dam/marvell/en/public-collateral/switching/marvell-structera-s-20256-cxl-switch-product-brief.pdf)描述一颗 256 Lane 的 CXL 2.0 Switch，支持可配置的 x16 或 x8 端口、虚拟交换及 Fabric Manager 兼容能力。

该产品的内部交换资源、端口组织及管理接口正好对应前面的物理数据通路与资源绑定问题。厂商资料中的扩展功能、级联和共享表述仍需结合具体实现核实，不能视为 CXL 2.0 规范本身已允许任意标准多级 Fabric 或多主机同址共享。

Astera Labs 的 [Leo P-Series 内存控制器资料（2025 年 5 月）](https://www.asteralabs.com/wp-content/uploads/2025/05/Leo_CXL_Smart_Memory_Controllers_Portfolio_Brief.pdf#page=3)则提供了实际定位于内存池化的 CXL 1.1/2.0 x16、双通道 DDR5 控制器的产品例子。

联盟还公开了 Montage 基于 MXC GEN3 芯片的[多主机 DCD 实际演示](https://computeexpresslink.org/blog/cxl-dynamic-capacity-device-technology-demo-with-live-multi-host-system-using-mxc-gen3-silicon-4527/)。演示说明特定设备和系统可进行容量管理，不能据此推断任意操作系统、主机或交换路径都支持相同功能。

工程上需要逐项确认：主机可用的地址窗口、Switch 模式与路由、逻辑设备划分或 DCD 区域、FM 支持、共享一致性模式，以及操作系统与实际负载的访问条件。

## 回到最初的问题 {#summary}

把扩展内存从一台服务器的固定配置变成资源池，需要建立三类能力：灵活连接设备、划分和分配真实容量，以及将相应资源映射到正确主机的地址空间。

CXL 2.0 的 VCS、SLD、MLD 及 FM 提供了一种单级池化方式；CXL 3.x 进一步扩展动态容量、多级路由及共享 FAM 能力。

资源池中的容量可以分别由不同主机拥有，也可以在满足规范和系统条件时建立同一区域的共享映射。两者对地址、权限、数据副本协调和同步的要求并不相同。

最后还剩一个问题：如果某段内存发生错误，或者需要从 H0 收回并交给 H1，怎样保证 H0 不再使用旧映射，也不会有旧的请求或缓存副本影响新的使用者？

下一篇将讨论[内存发生错误或者容量被回收时，系统怎样保持正确？](j05-cxl-ras-and-resource-lifecycle.md)

[上一篇：设备缓存主机内存时，怎样保证数据副本一致？](j03-cxl-cache-and-coherence.md) · [返回系统级内存互连导读](README.md)

## 参考资料

- [CXL 2.0 Specification](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-2.0-Specification.pdf)，§2.4、§7.1、§7.2.3、§7.3.3：逻辑设备、交换及绑定。
- [CXL 3.0 Specification](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-3.0-Specification.pdf)，系统架构、Fabric、共享及动态容量。
- [CXL 3.2 Specification](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf)，§2.4.3、§7.7、§9.13.3：FAM、PBR、GFD、DCD。
- [CXL 2.0：Memory Pooling 问答](https://computeexpresslink.org/blog/cxl-2-0-specification-memory-pooling-questions-from-the-webinar-part-2-2391/)；[CXL Fabric Management](https://computeexpresslink.org/blog/cxl-fabric-management-1089/)。
- [Linux：CXL Devices and Protocols](https://docs.kernel.org/driver-api/cxl/devices/device-types.html)及[Driver Operation](https://docs.kernel.org/driver-api/cxl/linux/cxl-driver.html)。
- [既有 Wiki：内存扩展、池化与共享](../../interconnect/COHERENCE/04-cxl/cxl-pooling-sharing-fabric.md)。
