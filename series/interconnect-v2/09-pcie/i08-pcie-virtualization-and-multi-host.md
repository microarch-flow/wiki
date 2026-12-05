# 一个 PCIe 设备怎样服务多个执行上下文或主机？（深化）

在[设备 DMA 与 P2P](i07-pcie-device-dma-and-p2p.md)的算例中，主机为加速卡 A 准备好数据和命令队列。A 根据任务发出 PCIe 请求，搬运 512 B 数据。

现在设想有两个互不相同的使用者，都希望借助同一张 A 卡完成这样的搬运和计算任务。一个使用者的命令、缓冲区和完成通知，不能被另一个使用者误用。

如果这两个使用者是同一主机上的不同进程、两台虚拟机，甚至两台独立的物理主机，需要解决的问题是不是完全相同？

本文在前面双卡算例的基础上增加三个独立的实验：把设备呈现为多个 Function、让同一 Function 服务不同地址空间、让不同 Root Complex 使用同一套交换硬件。仍采用 PCIe 4.0 Non-Flit Mode 的基本事务认知。

## 为什么仅仅让两项任务同时执行还不够？

假设两个使用者甲、乙，都希望将自己的 512 B 数据从主机搬到 A。它们可能分别拥有提交队列、完成队列和本地存储区域。

但是，如果设备只呈现一组共享控制寄存器，而且不能识别命令属于谁，那么即使内部有两个 DMA 通道，软件也必须负责协调这些资源的使用。

这里需要建立三种不同的边界：

| 使用场景 | 需要建立的边界 |
| --- | --- |
| 一台主机上的两个独立设备使用者 | Function 的身份、可访问资源与控制权 |
| 同一个 Function 服务两个执行地址空间 | 每个地址空间的翻译、权限、映射及任务归属 |
| 两台独立主机使用同一套 I/O 硬件 | Root、枚举树、配置和跨域访问关系 |

这些边界可以组合，但并不相互替代。设备呈现出多个 Function，不等于一定支持共享进程虚拟地址；允许两个地址空间访问，也不等于能够直接连接两台 Root Complex。

## SR-IOV 怎样让一张卡呈现为多个 Function？

还是原来的双卡系统。加速卡 A 经 DSP A 连接 Switch，使用一条 Gen4 x8 链路，原来的设备身份是 `03:00.0`。

假设卡 A 支持 SR-IOV（Single Root I/O Virtualization，单根 I/O 虚拟化）。设备可以让一个 Physical Function（PF，物理功能）管理相关虚拟化能力，并向系统呈现额外的 Virtual Function（VF，虚拟功能）。

每个启用的 VF 具有独立的 PCIe Routing ID 和可访问的配置空间，也可以有供其驱动使用的 Memory Space 与相应的设备资源。

软件就有机会将不同 VF 分别交给不同使用者，例如由两个虚拟机各自使用一个 VF，而不必让所有业务命令经过同一个来宾共享的控制队列。

### 系统怎样识别两个 VF？

在这个独立实验中，假设 A 的 PF 保留原来的 BDF，并支持两个 VF。为了便于观察，假设启用后的 VF Routing ID 相对于 PF 的初始偏移为 1，步长也为 1，且当前资源和编号允许这种组织。

| Function | BDF | Requester ID |
| --- | --- | --- |
| PF | `03:00.0` | `0x0300` |
| VF0 | `03:00.1` | `0x0301` |
| VF1 | `03:00.2` | `0x0302` |

这些 BDF 是教学分配。真实设备的 VF 数量、Routing ID 偏移、步长及编号方式由能力和实际配置决定。

在本例的传统编号方式下，两项 DMA 任务分别由 RID `0x0301` 和 `0x0302` 发出。虽然 TLP 经过同一条物理下行 Link，但它们作为不同的 Requester 参与事务。

### VF 也需要自己的 MMIO 地址吗？

本例需要。两个驱动如果使用各自的 MMIO 控制接口，就需要将访问送到适当的 Function 资源。实际 VF 支持的 BAR 和接口由设备能力决定。

此前 PF 的 BAR0 已占用 `0x8000_0000–0x8000_FFFF`，大小为 64 KiB。DSP A 的整个非预取内存窗口则覆盖 `0x8000_0000–0x800F_FFFF`。

假设这个支持 SR-IOV 的教学实现最多有两个 VF，每个 VF 所需的 VF BAR0 地址范围同样为 64 KiB。PF 的 SR-IOV Capability 描述 VF BAR 资源；系统需要为对应资源安排适当的地址空间。

VF BAR 的基址对应首个 VF 窗口，后续按单个 VF 窗口大小递增，而不是每个 VF 独立配置普通 BAR。

本例在桥窗口剩余空间中分配一个对齐的 128 KiB VF BAR0 地址范围：

| 资源 | PCIe 地址范围 | 大小 |
| --- | --- | ---: |
| PF BAR0 | `0x8000_0000–0x8000_FFFF` | 64 KiB |
| VF0 BAR0 视图 | `0x8002_0000–0x8002_FFFF` | 64 KiB |
| VF1 BAR0 视图 | `0x8003_0000–0x8003_FFFF` | 64 KiB |
| VF BAR0 合计 | `0x8002_0000–0x8003_FFFF` | 128 KiB |

在适用的 VF Enable 与 VF Memory Space Enable 条件满足后，设备才解码相应的 VF Memory Space。

两个 VF 对应的地址范围相隔 64 KiB，而它们的 Routing ID 相隔 1。这是两种不同的分配关系，不能把 VF 的 BAR 地址步长与 Function 的 Routing ID 步长混为一谈。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![原卡 A 通过同一条 Gen4 x8 Link 呈现 PF 03:00.0 与两个 VF 03:00.1、03:00.2；各自拥有 Function 身份和分配的 MMIO 资源，PF BAR0 保持原址，另为两个 VF 分配 128KiB 的不重叠地址范围。](assets/pcie-sriov-pf-vf.svg)](assets/pcie-sriov-pf-vf.svg)

<figcaption>同一物理设备的教学资源组织。VF 对应的地址映射和硬件资源由设备能力及管理配置决定；图中没有增加物理 Link，也没有规定内部实际队列结构。</figcaption>

</figure>

这个 VF 地址范围是供系统访问的窗口，不表示设备必须有相同大小的私有 SRAM。正如此前的[BAR 地址与资源映射](i02-pcie-address-windows-bar.md)，地址窗口与窗口背后的实际控制寄存器、存储及逻辑资源并不是同一个概念。

### 两个 VF 是不是就变成了两张独立物理卡？

没有。VF 可能各自拥有队列、门铃、中断和设备状态，但数据通路仍可能使用共享的 DMA 引擎、计算资源、片内内存、调度器以及 PCIe 端口。

例如 AMD QDMA 的公开 SR-IOV 支持文档描述了针对 Function 的队列和中断资源组织。这代表一种具体的产品实现，而不是标准要求所有设备必须采用相同的引擎和队列数量。

对于本例的 x8 链路，仍只有每个方向约 15.754 GB/s 的编码后理论容量。沿用每个基本 TLP 含 128 B 数据及 12 B 头的模型，忽略其他开销时，总有效数据上界约为 14.40 GB/s。

如果两个 VF 同时希望获得同方向 8 GB/s 的有效数据带宽，总要求为 16 GB/s，已经超过该上界。

即使采用理想的等字节服务策略，两个 VF 在此负载模型下也各至多获得约 7.20 GB/s；实际服务取决于配置、仲裁、其他流量及端点资源，不能将其理解为规范保证的带宽。

因此，Function 独立性、主机内存访问隔离、设备内部资源隔离和共享资源上的性能服务，需要分别建立并检查。

## 相同的 DMA 地址，为什么可以属于不同 VF？

此前设备 DMA 的例子中，A 使用 DMA 地址 `0x3000_0000` 读取主机的 512 B 缓冲，平台将它映射至 Host PA `0x0000_1000`。

现在假设两个 VF 都获得了自己的设备访问上下文。甲的缓冲区和乙的缓冲区彼此独立，均通过系统建立了有效的 DMA 映射。

| 使用者 | Requester ID | DMA IOVA | 映射的 Host PA |
| --- | --- | --- | --- |
| 甲（VF0） | `0x0301` | `0x3000_0000` | `0x0000_1000` |
| 乙（VF1） | `0x0302` | `0x3000_0000` | `0x0000_2000` |

假设两者都被授权读取各自的 512 B 缓冲。当两个 VF 分别向主机发出地址相同的 MRd 时，IOMMU 可以依据适用的请求者身份和映射上下文确定不同的目标页。

数值相同的 IOVA 不表示目标存储相同；IOVA 的意义需要与其所属的访问上下文一起理解。

此前的[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)解释了 IOMMU 怎样依据设备身份选择有效的映射。在虚拟机环境中，还可能涉及[两阶段地址翻译](../../storage-v2/05-address-translation/e05-nested-address-translation.md)。

这里不展开页表机制，重点是设备在 PCIe 请求上提供可区分的身份。但不同 RID 并不自动证明系统已经完成隔离，还需要实际 IOMMU、设备内部资源管理、中断路径和拓扑满足适用要求。Linux VFIO 还依据实际 IOMMU group 等隔离边界管理设备分配，而不是只看 VF 的数量。

两次读取也可以恰好各自使用数值为 `0x21` 的 Tag。返回 Completion 通过 Requester ID 和 Tag 关联对应请求，新的 Function 身份提供了不同的 Requester 事务标识范围。

但同一个 Requester 中仍不能把尚未结束的 Tag 任意重复使用。Tag 是事务标识，不是使用者身份或内存权限。

## 同一 Function 服务多个进程，为什么还需要 PASID？

现在考虑一个不同的问题。我们不再为每个进程分配一个 VF，而是假设 A 的同一个 Function 能够管理两个独立的执行上下文。

两个进程都可能使用同样的虚拟地址 `0x0040_3000`。但它们保存的不是同一份数据，也不应该因使用同一个设备而共享内存映射。

如果两个任务都由 RID `0x0300` 发出，只凭 Function 身份还不足以区分本次访问应使用哪个进程地址空间。

PASID（Process Address Space ID，进程地址空间标识）可以在相关请求中增加地址空间身份，让平台在一个 Function 下区分多个适用的请求上下文。

在 Gen4 Non-Flit Mode 中，PASID 可由适用的端到端 TLP Prefix 携带，其 PASID 字段为 20 位，实际设备支持的宽度可能更小。设备、路径中的转发组件和平台需要支持相应能力；不是每个 TLP 都需要带这个 Prefix。

PASID 不一定与操作系统中的进程 PID 数值相等，也不是对所有设备和主机都具有唯一含义的编号。

### 两个进程使用同一个虚拟地址时会发生什么？

假设系统支持 SVA（Shared Virtual Addressing，共享虚拟地址），并已经将两个进程的地址空间合法绑定至 A。

系统为这两个执行上下文安排教学 PASID 值：

| 执行上下文 | Requester ID | PASID | 进程 VA | 对应的 Host PA |
| --- | --- | --- | --- | --- |
| 甲 | `0x0300` | `0x21` | `0x0040_3000` | `0x0000_1000` |
| 乙 | `0x0300` | `0x22` | `0x0040_3000` | `0x0000_2000` |

只在本例这个受支持的绑定模型中，CPU 与设备才可以使用具有相同地址空间语义的指针引用对应数据。设备访问仍须满足平台授权和有效翻译。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![对照两种独立模型：VF0/VF1 使用 RID 0301/0302 与同一 IOVA，分别映射主机不同物理页；同一 Function RID 0300 以两个 PASID 区分同一进程 VA 的独立地址空间。](assets/pcie-function-pasid-contexts.svg)](assets/pcie-function-pasid-contexts.svg)

<figcaption>不同颜色表示独立且已经授权的访问上下文。地址空间身份、Function 身份与用来匹配事务的 Tag 具有不同职责。</figcaption>

</figure>

PASID 的作用是提供相关的地址空间标识。仅支持 PASID 并不意味着设备已经支持完整的 SVA、缺页处理或任意用户地址的访问。

同样，SR-IOV 可以不依赖 PASID、ATS 和 PRI。为每个 VF 分别建立普通 DMA 映射，本身已经能够服务许多需要独立 I/O 资源的系统。

## ATS 为什么要让设备缓存地址翻译？

继续上面的 SVA 实验。A 为甲的任务访问虚拟地址 `0x0040_3000`。平台维护该地址空间的有效映射及访问权限。

如果设备能够在受支持的路径中复用已经得到的翻译，就可以减少为相同映射重复请求翻译服务的开销。

ATS（Address Translation Services，地址翻译服务）允许 PCIe 设备与系统中的 Translation Agent（TA，翻译代理）协同取得地址翻译，并将适用结果保存在设备侧。

设备中的这类缓存称为 ATC（Address Translation Cache）。它与 IOMMU 侧的 IOTLB 是不同位置的翻译缓存。

例如设备对甲的地址取得翻译服务所返回的有效映射信息及相应权限，在允许缓存和使用的条件下记录在 ATC。此单层翻译教学例对应主机物理页，实际翻译结果依平台地址空间和翻译层次而定。

后续访问可按照规范及平台采用有效的翻译结果。

这里的翻译响应不是所要读取的 512 B 业务数据；设备仍需提出相应访存事务，经过适用的检查、互连和存储服务，才取得真正的数据。

设备能够缓存翻译，并不意味着它能够自行改变系统对内存的授权。合法翻译的使用及生命周期，仍然由平台与设备共同遵循的协议决定。

### 页不存在时，为什么要引入 PRI？

普通显式 DMA 映射通常在发出任务前就准备好相应存储资源。但有些支持可分页共享虚拟地址的系统希望设备访问的页面不需要总是提前固定在内存中。

假设甲的任务此时需要一个尚未具备有效翻译、可以由系统提供页面服务的虚拟页。仅靠设备自己重复查询翻译，并不能主动完成操作系统管理的页面准备过程。

PRI（Page Request Interface，页面请求接口）提供了向系统请求页面服务并取得处理结果的机制。

操作系统及适用的 IOMMU 路径判断该请求是否能够合法处理。若页面准备成功，设备仍须取得适用的有效翻译，再继续该数据访问；若服务失败则需要处理任务异常。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![授权上下文中的 ATS 翻译请求由平台 TA/IOMMU 处理，适用结果缓存在设备 ATC；若缺页且支持 PRI，可请求页面服务，成功后重新取得翻译，失败进入错误处理；映射变化需协调缓存失效和在途访问。](assets/pcie-ats-pri-translation.svg)](assets/pcie-ats-pri-translation.svg)

<figcaption>这是适用平台支持的共享地址实验。PRI 的处理结果、ATS 的翻译响应和普通 Memory Read 的数据 Completion 是三种不同事件。</figcaption>

</figure>

例如 Linux 的 x86 SVA/ENQCMD 文档以支持 ATS 与 PRI 的 IOMMU 平台说明设备地址空间绑定及翻译失效协同。这是具体架构上的一种实现路径，不代表任意包含这些缩写的硬件都支持同样的软件模型。

### 映射变化之后，已经缓存在设备中的翻译怎么办？

如果进程的页映射发生变化，旧地址翻译可能仍存在于 IOMMU 的缓存、设备的 ATC 或相关的访问状态中。

系统需要按适用协议协调失效与访问生命周期。ATS 包含有关设备缓存翻译失效的机制；平台还必须处理可能已经在途的访问。

只有在系统要求的旧访问和翻译状态均已妥善处置后，相关资源才可能安全地被重新分配。仅修改软件中的页表，并不能证明设备不再使用旧的翻译。

具体失效、页表及上下文切换机制与[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)的知识相连。

到这里，可以把四种能力的职责放在一起比较：

| 能力 | 主要回答的问题 |
| --- | --- |
| SR-IOV | 设备怎样呈现多个可由软件独立管理的 Function？ |
| PASID | 同一个 Function 的相关访问怎样区分不同地址空间？ |
| ATS | 设备怎样取得和缓存可用的翻译信息？ |
| PRI | 需要时，设备怎样向系统请求页面服务？ |

这些机制的支持与启用具有各自的能力和适用条件。它们不能替代任务状态、数据可见性或驱动管理。

## 两台物理主机能不能直接使用同一颗 PCIe Switch？

回到最初的双卡拓扑。主机 H0 经 Root Port 连到 Switch 的 USP，两个 DSP 分别连接 A 和 B。

在普通透明 PCIe 层次中，软件沿由 Root Complex 管理的拓扑发现功能，分配 Bus Number 和地址窗口。若另一台独立主机 H1 也拥有自己的 Root Complex，就不能把它简单当成 H0 树中的一个普通 Endpoint。

两台主机分别管理自己的配置空间视图和资源。即使它们都使用某个 BDF 或某个 BAR 地址，这些数值也未必代表相同的物理设备或同一份映射。

### 用逻辑分区组织多个独立的枚举树

假设换用一颗支持多主机分区的 Switch。它具有足够的主机侧连接，并允许在管理配置下划分独立的虚拟交换层次。

在这个新的教学配置中，把卡 A 分配到 H0 的分区，把卡 B 分配到 H1 的分区。U0 与 U1 分别服务两个 Root。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![原单主机透明树的 U 连接 A/B；在支持多主机逻辑分区的另一个配置中，H0 的 U0 和 A 属于第一棵独立树，H1 的 U1 和 B 属于另一棵树。](assets/pcie-multi-host-partitions.svg)](assets/pcie-multi-host-partitions.svg)

<figcaption>逻辑分区是具有相应能力的 Switch 产品的配置方式，不是普通透明 Switch 的必然功能。物理芯片仍可能共享 Fabric、缓冲、管理和其他服务资源。</figcaption>

</figure>

H0 可以在自己的层次中发现与使用 A，H1 则在另一层次中发现与使用 B。它们的配置和地址分配可以分别进行，而不需要把所有端口都暴露在一棵透明树内。

但仅建立分区，并没有让 A 自动同时服务 H0 与 H1，也没有建立两个主机的内存通信路径。

真正的多主机共享需要回答另一个问题：如果 A 中的不同设备功能要分配给不同主机，谁负责发现和配置设备、建立每个主机可见的 Function 和资源，以及保证请求送往正确的域？

支持这一功能的特定 PCIe Fabric 产品可以通过设备虚拟化和管理机制组织这些关系。例如 Microchip 的多主机资源共享白皮书公开描述了将 NVMe 或 GPU Function 分配到不同主机视图的产品方案。

SR-IOV 单独解决的是单根层次中的 Function 虚拟化，不自动提供这种跨主机组织。PCI-SIG 也曾发布面向多根拓扑的 MR-IOV 规范，但不能据此推断所有现代多主机交换产品采用相同实现。

## NTB 怎样让两个主机交换内存数据？

还是独立的 H0 与 H1。现在希望 H0 将 512 B 数据送入 H1 为这次通信准备好的缓冲区，而不把 H1 的整棵 PCIe 树暴露给 H0。

一种常用的机制是 NTB（Non-Transparent Bridge，非透明桥）。它允许独立的主机内存体系在受配置和管理的条件下交换数据及通知。

与普通透明桥不同，NTB 两侧分别向所在主机呈现本地可发现的 PCIe 功能。两台主机各自枚举和映射本侧接口，并通过专门的窗口访问对端指定的资源。

### 一个窗口怎样对应另一台主机的缓冲区？

假设 H1 已准备好一个适合本次通信的 64 KiB 区域，依据平台映射得到供 NTB 使用的合法目标基址 `0x3100_0000`。

H0 在本地 PCIe 地址空间为 NTB 的一个窗口分配同样大小的地址范围：

`0x9000_0000–0x9000_FFFF`

这是一组独立的教学地址，不是 H0 或 H1 的 CPU 虚拟地址，也不假定远端目标地址就是 H1 的主机物理地址。

假设双方已完成支持的窗口配置，此时可建立以下对应关系：

| 访问位置 | H0 的本地 PCIe 窗口地址 | H1 的映射目标地址 |
| --- | --- | --- |
| 窗口起点 | `0x9000_0000` | `0x3100_0000` |
| 512 B 数据起点 | `0x9000_0200` | `0x3100_0200` |
| 512 B 数据终点 | `0x9000_03FF` | `0x3100_03FF` |

在本例中，窗口起点与映射目标基址适当对齐，偏移 `0x200` 至 `0x3FF` 都属于已授权的范围。

H0 向本地窗口的指定区域发出适用写访问，NTB 按已建立的窗口关系在对端域交付数据。跨域的事务处理及 ID 组织由对应产品的桥接能力决定，不能假设与普通透明 Switch 完全相同。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![H0 和 H1 分别映射 NTB 自己一侧的 Function；H0 合法窗口 0x90000000 至 0x9000FFFF 对应 H1 为 NTB 准备的映射基址 0x31000000，偏移 0x200 处传输 512B，再通过独立通知交接。](assets/pcie-ntb-memory-window.svg)](assets/pcie-ntb-memory-window.svg)

<figcaption>NTB 的内存窗口、通知与小量状态交换解决不同问题。64 KiB 是本例假设，实际支持的窗口数量、大小、对齐及映射机制取决于硬件和平台。</figcaption>

</figure>

这类窗口允许双方交换指定缓冲区中的数据，但没有把两台主机自动合并为一个统一的地址空间，也不代表 CPU Cache 之间已经具有一致性。

### 数据已经经过 NTB，另一台主机怎样知道可以读取？

NTB 通常还提供 Doorbell，使一侧能够向另一侧发送通知。某些设备还提供 Scratchpad 或 Message 寄存器，用于交换少量协商信息。

例如 H0 与 H1 约定一个缓冲区的所有权和有效状态。H0 发布数据及完成状态后，按该平台支持的顺序与可见性要求发送 Doorbell；H1 接到通知后，仍需检查状态及完成必要的使用权交接。

与此前讨论的 DMA 完成类似，Doorbell 不是数据本身，也不是对所有存储和消费者都成立的自动可见性保证。

这里没有要求主机通过 NTB 共享普通 CPU 指针。双方只共享经过协作建立的资源关系和通信契约。

Linux NTB 文档将内存翻译窗口和 Doorbell 作为常见功能，并将 Scratchpad/Message 描述为取决于具体硬件的能力。

### 真实交换产品怎样支持多主机？

| 产品公开资料 | 可以用于理解的能力 |
| --- | --- |
| Microchip Switchtec PFX/PSX Gen4 | 系列资料描述虚拟 Switch 分区、NTB 与端口 Hotplug；具体数量与支持能力按型号和配置。 |
| Microchip Switchtec PAX Gen4 | 厂商公开介绍通过受管理 PCIe Fabric 将 NVMe、GPU 等资源按 Function 向主机组织，支持特定多主机共享方案。 |
| Broadcom PEX88000 系列 | 公开介绍受管理 PCIe Fabric、多主机 I/O 共享与 Non-Transparent Bridging 能力。 |

这些资料说明，一颗 PCIe Switch 可以成为组织多主机 I/O 资源的系统部件。它仍需要管理软件、设备资源能力及适用平台支持，而不是只需扩大交换矩阵的端口数量。

此前的[PCIe Switch 数据通路](i06-pcie-switch-architecture.md)已经讨论过端口、队列、流控和并发服务。面对多主机组织，还需要在此基础上明确配置视图、资源归属、故障边界与管理状态。

这些是架构设计问题。未公开的厂商内部实现不能当成已知事实。

## 为什么重新分配 Function 或设备之前需要处理旧任务？

假设甲已经结束工作。现在希望把原来分给它的 VF 交给新使用者丙，或者将某张卡从 H0 的分区调整至 H1。

不能只改变一张资源分配表，就认定新使用者能够安全使用原来的硬件。旧队列可能仍有未完成的命令，链路上可能存在事务，设备也可能保留已经缓存的翻译。

在有计划的交接中，需要依据设备与平台接口共同协调这些状态：

1. 停止向旧上下文提交新任务。
2. 结束、排空或按异常规则终止相关访问，确定设备及消费者的引用状态。
3. 根据实际契约协调映射撤销、翻译失效、队列及通知资源回收。
4. 在适用的复位、重新配置和资源建立完成后，再向新上下文发布可用状态。

这些是需要满足的逻辑条件，不是所有平台上固定不变的操作顺序。复位、撤销映射和处理在途访问的时机要符合实际设备的恢复契约。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![资源有计划交接时，旧上下文停止提交、退役任务和访问、协调映射与缓存失效及资源回收，再复位或重新配置并向新上下文发布；意外移除则进入故障隔离与受管理恢复。](assets/pcie-context-resource-lifecycle.svg)](assets/pcie-context-resource-lifecycle.svg)

<figcaption>控制权改变不是事务成功的标志。只有满足受支持的旧资源处置和新资源建立条件，才能进行重新分配。</figcaption>

</figure>

### 只复位一个 Function，会不会影响其他使用者？

PCIe 的 Function Level Reset（FLR，Function 级复位）意图提供比整个设备或链路复位更小的复位作用范围。SR-IOV 要求 PF 与 VF 支持 FLR，并规定相应复位行为。

例如 VF FLR 不应使 PF 的 VF BAR 和 VF Memory Space Enable 配置发生改变，也不使该 VF 因此从原存在的 Function 关系中消失。

PF FLR 的范围则不同：按 Gen4 SR-IOV 规则会清除 VF Enable，关联 VF 不再存在。设备级或链路级恢复也可能影响多个 Function。

因此，不能把 PF、VF、物理设备及端口的复位视为同一种操作，也不能因采用较小作用范围的复位，就假设任何共享服务都不会受到影响。

### Hotplug 与突然掉线有什么区别？

如果系统支持 Hotplug（热插拔），有计划的拔出可以在平台支持的条件下提前与驱动协同，完成必要的停止访问和资源释放。

但突然掉线或 surprise removal 不能保证旧任务已经正常排空。此时[链路错误与 DPC](i05-pcie-link-lifecycle-and-reliability.md)等机制可能帮助隔离故障，驱动和上层任务仍需按异常规则处置未完成状态。

重新建立链路、再次发现 Function 和重新建立设备可用状态，是不同的恢复阶段。旧工作不能因为链路重新进入 L0 就自动被视作成功。

具体任务引用与缓冲生命周期，可以继续阅读[运行时缓冲区管理](../../compiler-runtime/06-execution-runtime/f03-runtime-buffer-management.md)和[驱动完成与异常处理](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md)。

## 回到一台完整的 PCIe 系统

从系统上电，到一项设备计算任务成功获得输入、执行并交付输出，需要多个层次的契约共同成立。

设备枚举确定有哪些 Function；BAR 和配置窗口确定资源位置；事务、信用、排序、链路保护和交换结构让请求能够按规则推进。

DMA 将这些事务组织成数据搬运任务。虚拟化与多主机组织进一步确定哪一组资源归谁管理、哪一个地址空间有访问权，以及资源怎样在生命周期中交接。

理解这些层次后，就可以根据具体的服务器设备组织、工作负载和管理需求分析 PCIe 系统，而不必把协议支持、芯片架构能力和实际业务性能混为一谈。

## 相关阅读与参考资料

- [上一篇：PCIe 设备怎样在主机内存和其他设备之间搬运数据？](i07-pcie-device-dma-and-p2p.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)（SR-IOV、FLR、ATS/PASID/PRI 相关机制）；历史规范 [SR-IOV 1.1](https://pcisig.com/PCIExpress/Specs/IOV/SingleRootIOVirtualizationandSharing_1.1)、[ATS 1.0](https://pcisig.com/PCIExpress/Specs/Base/AddressTranslationServices_1.0)、[PASID Translation ECN](https://pcisig.com/PCIExpress/ECN/Base/PASIDTranslation)、[MR-IOV 1.0](https://pcisig.com/PCIExpress/Specs/IOV/Multi-RootIOVirtualizationandSharing_1.0)。历史扩展资料用于理解机制由来，本文事务模式以 Gen4 Non-Flit 为基础。
- Linux，[PCI Express I/O Virtualization Howto](https://docs.kernel.org/PCI/pci-iov-howto.html)、[PCI SR-IOV kernel resource management](https://github.com/torvalds/linux/blob/master/drivers/pci/iov.c)、[VFIO](https://docs.kernel.org/driver-api/vfio.html)：PF/VF 身份、VF BAR 资源组织及实际设备隔离边界。
- AMD，[PG302 QDMA SR-IOV Support](https://docs.amd.com/r/en-US/pg302-qdma/SR-IOV-Support)、[PG213 SRIOV BARs Tab](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/SRIOV-BARs-Tab)：公开的 Function/队列资源及 VF BAR 实例。
- Linux，[Shared Virtual Addressing (SVA) with ENQCMD](https://docs.kernel.org/arch/x86/sva.html)：具体 x86 平台上的 SVA、ATS、PRI 与失效协同；Intel，[Virtualization Technology for Directed I/O Architecture Specification](https://cdrdv2-public.intel.com/831418/vt-directed-io-spec.pdf)：地址空间身份、翻译与失效机制的体系结构实例。
- Linux，[NTB Drivers](https://docs.kernel.org/driver-api/ntb.html)、[PCI NTB Function](https://docs.kernel.org/PCI/endpoint/pci-ntb-function.html)、[PCI Error Recovery](https://docs.kernel.org/PCI/pci-error-recovery.html)：独立主机内存窗口、通知和设备故障恢复。
- Microchip，[PCIe Switch 产品族](https://www.microchip.com/en-us/products/interface-networking-connectivity/pcie/pcie-switches)、[Multi-Host Sharing of NVMe Drives and GPUs Using PCIe Fabrics](https://ww1.microchip.com/downloads/en/DeviceDoc/Multi-Host-Sharing-of-NVMe-Drives-and-GPUs-Using-PCIe-Fabrics-DS00003702A.pdf#page=9)；Broadcom，[PEX88000 Gen4 Product Brief](https://docs.broadcom.com/doc/BC-0484EN)：特定产品的多主机分区、共享与桥接能力。
- 既有 Wiki：[SR-IOV、ATS、PASID、PRI](../../interconnect/PCIE/07-advanced-topics/sriov-ats-pasid-pri-overview.md)、[IOMMU 地址翻译与隔离](../../interconnect/PCIE/03-configuration-enumeration-addressing/iommu-address-translation-device-isolation.md)。后续在[系统级内存互连（CXL）](../10-memory-fabric/README.md)专题中继续讨论不同的内存访问与一致性契约。
