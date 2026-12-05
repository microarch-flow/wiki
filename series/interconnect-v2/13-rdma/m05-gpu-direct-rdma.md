# 网卡怎样直接访问加速器中的内存？

在前面的 RDMA 算例中，主机 A 将 src 中的 4 KiB 数据送入主机 B 的 slot。无论数据经过 InfiniBand 还是 RoCE 网络，B 的 RNIC 最终都要把它写入某个已授权的内存区域。

但如果 B 收到数据后要让 GPU 或 NPU 执行计算，数据放在主机内存中还不够。GPU 可能需要再次通过 PCIe 搬运数据，才能访问自己的设备内存。

能否让 B 的网卡直接把数据写到 GPU 的内存中？

本文先将目的缓冲从主机内存移至 GPU 内存，从 PCIe 事务、地址映射、访问授权及消费者同步解释这条路径怎样建立。具体实例采用 NVIDIA 的经典 PCIe GPUDirect RDMA 路径；其他加速器必须核对自身平台契约。

## 为什么需要主机内存中转？

仍使用 A→S1→S2→B 的通信路径。固定采用前文已介绍的、支持 RC Write 的 RDMA 承载，不再重新计算网络封装。

A.src 仍在普通主机内存中，长度为 4 KiB。原来的 B.slot 不再是最终供 CPU 读取的缓冲区，而是改为 GPU 内存中的缓冲区。

假设 B 内部采用[PCIe 设备 DMA 与 P2P](../09-pcie/i07-pcie-device-dma-and-p2p.md)所讨论的双设备拓扑：

- B 的 RNIC 记作 N_B，离散 GPU 记作 G_B，两者都是 PCIe Endpoint。
- 两个设备各通过 x8 下行链路连接本地 PCIe Switch P_B。
- P_B 的上行端口经过 x16 链路连接主机 Root Port；根复合体能够访问普通主机内存。

PCIe 链路宽度只是拓扑教学取值，不对实际产品的带宽和支持能力作假设。这里的 P_B 与外部网络交换机 S1/S2 是不同互连层次。

### 如果网卡只能写主机内存，会怎样搬运？

假设 GPU 内存尚未以合法的 Peer 资源供 RNIC 使用。应用仍可完成相同通信，只需为 B 准备一块位于主机内存中的 4 KiB 中转缓冲 tmp。

1. A 的 RNIC 将 4 KiB 数据经网络发送到 B。
2. N_B 在获得目标主机内存授权后，产生 PCIe Memory Write（MWr），经过 P_B 与主机 Root Port，把数据放入 tmp。
3. B 的通信软件确认中转缓冲中完整数据已可用于后续搬运，提交从 tmp 到 GPU.slot 的 Host-to-Device 拷贝。
4. 在本例采用的 DMA 实现中，GPU 的拷贝引擎发起 PCIe Memory Read（MRd），从 tmp 取得返回数据，将其存入设备内存。
5. 当拷贝任务完成且 GPU 消费者满足依赖后，GPU 才开始处理 slot。

即使全部载荷由 DMA 引擎搬运，不需要 CPU 按字节复制数据，这仍然是经过主机内存的中转路径（Host Staging）。

CPU 负责准备通信及后续拷贝任务、协调中转缓冲的生命周期。CPU 是否实际复制载荷，与数据是否经过主机内存中转，是两个不同的问题。

## 如果 GPU 内存可以作为 PCIe Peer 资源，会有什么变化？

N_B 已经可以作为 PCIe Requester 产生 Memory Write。若 G_B 提供一段受支持的设备可访问内存资源，N_B 就可能把目的地址换成该资源对应的合法 DMA 地址。

此时 N_B 发出的 PCIe Memory Write 可以由 P_B 直接从 RNIC 的下行端口转发至 GPU 的下行端口。G_B 接收写入并将载荷交给自己的存储系统。

这个过程绕过了主机内存 tmp，不再需要把同一份载荷从 tmp 拷贝到 GPU。

NVIDIA GPUDirect RDMA（GDR）提供了受支持的第三方 Peer 设备与 GPU 内存之间的直接数据交换能力。网络中的主要数据路径可以因此延伸到 GPU 内存。[1]

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![B 的 RNIC 和 GPU 位于同一 PCIe Switch 下。主机中转时 RNIC 写入主机 tmp，GPU DMA 读取 tmp；直接路径中 RNIC 经过两条下行链路向 GPU Peer 内存写入。](assets/m05-staged-vs-direct.svg)](assets/m05-staged-vs-direct.svg)

<figcaption>两条路径采用相同的 4 KiB 网络载荷。仅在适用的同交换机 P2P 转发条件成立时，直接路径的这部分载荷无需经过 P_B 的上行链路。CPU 控制路径仍存在。</figcaption>

</figure>

### 这两种方式减少了多少搬运？

按照 PCIe P2P 算例的口径，分别计算 B 主机内部有效载荷在物理链路上传输的次数。

| 传输阶段 | 载荷经过的 PCIe 链路 | 载荷工作量 |
| --- | --- | ---: |
| N_B 写 tmp | N_B→P_B→Root Port | 4 KiB × 2 |
| G_B 读取 tmp 的数据返回 | Root Port→P_B→G_B | 4 KiB × 2 |
| 合计 | 四次链路载荷传输 | 16 KiB·hop |

G_B 为读取 tmp 发出的请求方向与返回载荷相反。这里只统计 4 KiB 载荷经过的链路次数，不计 MRd 请求头、Completion 头等开销。

直接路径中，N_B 的写载荷经过 N_B→P_B→G_B 两条链路，共 8 KiB·hop。

| B 内部的统计对象 | 主机中转 | 允许同交换机直达的 P2P |
| --- | ---: | ---: |
| PCIe 载荷工作量 | 16 KiB·hop | 8 KiB·hop |
| P_B 上行链路朝主机方向的载荷 | 4 KiB | 0 |
| P_B 上行链路离开主机方向的载荷 | 4 KiB | 0 |
| 中转缓冲的逻辑写入量 | 4 KiB | 0 |
| 中转缓冲的逻辑读取量 | 4 KiB | 0 |

CPU Cache、I/O 一致性路径等可能影响实际 DRAM 流量。因此中转缓冲 8 KiB 的逻辑读写量并不代表真实 DRAM 控制器一定服务了相同数量的数据。

以上也未统计 WQE、CQE、控制通知、注册及其他任务访问。绕过的是这份 4 KiB 载荷的中转路径，不是系统从此完全不访问主机内存。

减少路径工作量能够节约上行链路、主机缓存和内存等资源，但不能据此推出延迟必然减半。主机中转可以流水化，实际 PCIe 读写性能、GPU 存储服务、同步及可用并发都会影响结果。

## GPU 的地址怎样变成 RNIC 可访问的地址？

至此仍有一个没有解决的问题：GPU 中的 slot 由 GPU 运行时分配。A 的应用怎样指定这个位置？N_B 怎样知道该向哪个 PCIe 地址发送请求？

[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)已经区分了 CPU 虚拟地址、设备 DMA 地址与实际内存地址。GPU 内存也需要明确不同访问者所看到的地址。

### GPU 的指针能否直接当作 PCIe 地址？

GPU 的应用指针属于 CUDA 或相应加速器运行时管理的地址空间。它可以由 GPU 的内存管理机制解释，但未必可以直接作为另一 PCIe 设备的总线访问地址。

即使平台支持 Unified Virtual Addressing（统一虚拟寻址），也不能从指针的数值推断任意设备都能访问这块内存，更不能据此推断所有缓存天然一致。

在经典 PCIe GPUDirect RDMA 实现中，GPU 驱动能够通过受控的 PCIe BAR 窗口（例如 GPU 显存的 BAR1 映射）向第三方设备提供特定的内存访问路径。

BAR 对应一段能够经 PCIe 寻址的资源窗口。GPU 内部根据适用的硬件及映射状态将窗口访问落实为实际的设备存储服务。[1]

这并不表示整块显存都已经暴露给所有 PCIe 设备。BAR 容量、可建立的 Peer 映射、驱动授权及需要保持有效的内存范围都可能受到限制。

### B 的目的区域重新注册，会得到什么资源？

仍让 B 的目标 slot 位于某个逻辑注册区域 dst 的偏移 2 KiB 处，大小为 4 KiB，整个 MR 长度为 8 KiB。

这些范围必须由实际 GPU 分配及映射满足。它们不表示 GPU 必须使用 4 KiB 物理页；显存分配、锁定及映射粒度由具体平台决定。

假定注册后 B 的 MR 逻辑基地址采用教学值 `0x2000_0000`。于是本次远端内存操作目标仍为 `0x2000_0800`。这些是注册接口约定的逻辑地址，不是之前的 CPU 虚拟地址，也没有规定 GPU BAR 总线地址与之相等。

| 地址或资源层次 | 谁使用 | 用途 |
| --- | --- | --- |
| GPU 虚拟地址 | GPU 程序、GPU 运行时与 GPU MMU | 在适用 GPU 地址空间中访问分配区 |
| MR 的逻辑地址及范围 | RDMA 端点 | 表示注册区域及本次操作位置 |
| N_B 可以使用的 DMA 地址及映射 | N_B 的 DMA 引擎 | 生成合法 PCIe 访存请求 |
| G_B 的 Peer BAR 或相应访问窗口 | PCIe 路由及 GPU 设备接口 | 将设备间事务落实到 GPU 资源 |
| GPU 后备存储 | GPU 内部存储系统 | 实际提供数据 |

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 发送目标 MR 逻辑地址及 rkey；B 的 RNIC 检查授权并用驱动建立的映射得到本地 DMA 地址，经过 GPU Peer 窗口访问显存。GPU 虚拟地址由 GPU 的自身地址空间解释。](assets/m05-peer-address-mapping.svg)](assets/m05-peer-address-mapping.svg)

<figcaption>图描述不同地址及资源关系，未规定设备内部表格式。GPU 虚拟地址、MR 逻辑地址、PCIe DMA 地址及实际存储位置不必数值相同。</figcaption>

</figure>

因此，A 不需要获得 B 的 GPU 物理地址或 PCIe BAR 总线基址。它仍按照[内存注册与访问授权](m01-rdma-resources.md)中的方式，使用 B 提供的目标 MR 逻辑地址及相应授权。

N_B 处理远端写操作时，必须满足 QP、PD、MR、rkey、范围及操作权限等适用条件，再利用本地注册映射产生合法的设备访存请求。

与之前一样，本次操作的 4 KiB slot 和 MR 的 8 KiB 注册范围不同；软件指定 slot 的一次使用，并不自动将整个注册授权限制到这 4 KiB。

### GPU 驱动与 RNIC 驱动怎样建立这个映射？

普通主机内存注册通常需要依据系统机制验证和保持相关页，并建立设备 DMA 映射。GPU 内存却由 GPU 运行时及驱动管理，RNIC 不一定能够用相同的主机内存注册路径处理它。

NVIDIA 官方文档描述了受支持的传统 Peer Memory 路径及采用 Linux DMA-BUF 的路径。[1][2]

| 支持路线 | 主要职责 |
| --- | --- |
| 传统 Peer Memory（如 nvidia-peermem） | GPU 与 RDMA 驱动协作，提供适用的 GPU 内存保持、访问映射和失效管理 |
| DMA-BUF | GPU 驱动导出受支持的缓冲对象，导入设备取得适用的设备 DMA 映射，再建立注册资源 |

DMA-BUF 是本地设备之间的缓冲区共享机制，不是网络传输协议。文件描述符引用共享缓冲对象，不能直接当作 RNIC 在 PCIe 上发送的目标地址。[3]

rdma-core 的 DMA-BUF MR 注册接口允许以适用的文件描述符、偏移、长度及逻辑 I/O 地址建立 MR，并关联 PD 与访问权限。它仍然具有 RDMA 注册资源的授权及生命周期。[4]

实际支持这条路径需要 GPU、驱动、Linux 内核、RNIC 驱动及通信软件共同支持对应接口。NVIDIA GPU Operator 文档以具体部署条件列出不同注册路线；不能因为系统存在一个 GPU 或同名接口就认为所有条件已满足。[2]

这些软件准备主要建立访问契约。准备完成后，可以由 N_B 自主发起相应的数据 DMA，而不必由 CPU 为每段载荷执行复制。

## 物理上连接了 PCIe，为什么还不一定能够直接访问？

如果 N_B 和 G_B 是同一交换机上的两个设备，拓扑图看起来已有一条连接路径。但数据必须沿实际地址路由、资源窗口及平台支持的访问契约到达对端。

[PCIe 设备之间的 P2P 访问](../09-pcie/i07-pcie-device-dma-and-p2p.md)已经说明：设备连通和合法设备内存资源只是前提，实际转发还取决于桥窗口、地址映射和系统策略。

### 三种拓扑意味着三种路径条件

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同一 PCIe Switch 下的两个 Endpoint 在支持情况下可局部直达；同根复合体不同分支可能需要经 Root Port 和根复合体转发；不同 Host Bridge 或 CPU Socket 的访问取决于平台能力。](assets/m05-p2p-topologies.svg)](assets/m05-p2p-topologies.svg)

<figcaption>三种拓扑只是路径候选，不是无条件可通信的判断。必须结合具体 Peer 资源、驱动、平台安全策略及地址转发验证。</figcaption>

</figure>

第一种是本文的教学路径：两个设备位于同一 PCIe Switch 下，且被允许在该交换机中局部转发。载荷不需要经过 Root Port。

第二种是两个设备位于同一适用根复合体的不同分支，或本地交换机没有直接转发。此时可能需要经上行链路、Root Port 和平台内部 I/O 路径转发。

第三种是两个设备属于不同 Host Bridge 或 CPU Socket，需要平台支持相应跨域路由。仅仅双方都是 PCIe 设备，不能假定该路径合法或达到同交换机路径的性能。

NVIDIA 的传统 GPUDirect RDMA 支持系统说明和 Linux PCI P2PDMA 文档分别描述了这些条件。同一适用 Root Complex 是 NVIDIA 所述典型 PCIe 路径的重要条件，但并不保证任意设备组合都可用。[1][5]

### 是否经过 CPU 就表示在 CPU 中复制了数据？

不一定。PCIe 事务可能经过主机根复合体或 CPU SoC 内部互连后到达另一设备，但它仍可是一笔设备发起的直接访存事务。

需要区分两个问题：

- 数据有没有经过主机芯片及其 I/O 路由资源？
- 数据有没有先写入主机内存的中转缓冲，再被另一设备读取？

第二项才决定是否存在本文讨论的 Host Staging。即使不写入主机内存，经根复合体的 P2P 路径也可能比同交换机局部转发消耗更多链路及共享 I/O 资源。

### 为什么还需要检查 IOMMU 和 ACS？

IOMMU 负责在适用的设备访问路径上进行地址翻译及访问保护。PCIe ACS（Access Control Services，访问控制服务）等机制也可能影响设备间事务是否允许、是否须转向上游。

例如某些平台中的 Peer 事务可以在交换机内部完成，而另一些平台的策略会将访问交给上游处理或限制访问。

交换机内部转发的事务未必经过主机侧 IOMMU，因此不能仅凭主机内存的 IOMMU 映射判断 Peer 访问已正确授权。仍需检查设备端资源、映射与实际路径的访问约束。

NVIDIA GPUDirect RDMA 文档对所述传统 PCIe 路径提出相关设备地址视图需要匹配，并说明非恒等 IOMMU 翻译存在不兼容限制。[1]

但这不能推广为所有平台、现代 DMA-BUF 实现或其他加速器的 P2P 都不能与 IOMMU 共存。也不能为了获得直达路径就随意改变系统的访问隔离及安全策略。

正确的判断依据是设备与驱动明确支持的合法映射及路由方式，而不是某条线缆看起来更短，或某个安全功能的状态发生变化。

如果平台不支持直接设备间访问，通信软件可以选择受支持的中转路径。不会因为发出一笔无法到达对端的 PCIe 事务，就自动产生一份正确的主机内存中转拷贝。

## 网卡报告完成后，GPU 为什么还不能立即读取？

假设本文的地址及拓扑条件已经满足，N_B 接收来自 A 的数据，并把它作为 PCIe Memory Write 发送给 G_B。

PCIe 普通 Memory Write 是 Posted 事务，不能期望每笔写都返回一个普通事务层 Completion，以此得知 GPU 上的计算消费者已经可以安全读取数据。

GPU 还具有自己的设备缓存、存储系统与执行任务。当 RNIC 写入显存时，GPU 上可能有其他计算活动正在访问相关数据。

NVIDIA GPUDirect RDMA 的内存顺序文档明确提醒：一个正在运行、与第三方设备写入没有正确同步的 GPU 任务，可能看到旧数据、部分更新或不符合预期顺序的数据。[1]

这意味着直接访问 GPU 内存，并不等于网络和 GPU 自动形成了具有所有访问者之间一致性及顺序保证的共享内存系统。可回顾[一致性、内存顺序与 I/O](../07-coherent-interconnect/g04-coherence-ordering-and-io.md)。

### B 怎样知道第 17 轮数据已可以使用？

沿用[RDMA 的操作及完成语义](m02-rdma-operations-completion.md)中的通知方式，选择支持的 RC Write with Immediate 工作 W0，立即数取值 17。

与普通 Write 相比，4 KiB 仍写入指定 slot，但 B 还提供一项可用 Receive 工作 R0，并在相应操作成功时取得含立即数的接收完成记录。

这里假设 B 的应用通过合适的完成队列及控制路径观察通知。R0 用于适用的接收通知，4 KiB 数据没有改写到 R0 的普通接收缓冲中。

A 获得自己的发送方成功 CQE，可以按照前篇规则确认本次 RNIC 已结束对 A.src 的相应访问。B 则必须独立观察匹配的成功接收完成。

对于 GPU 存储，还需要依据通信提供者确认目标数据放置条件，并满足 GPU 平台所要求的可见性与排序契约。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 完成 RC Write with Immediate 后可按契约回收自身 src；B 取得匹配的成功接收 CQE，再完成适用 GPU 写入可见性及同步，提交依赖 GPU 消费任务，消费者结束后才归还 slot 许可。](assets/m05-gpu-consumer-timeline.svg)](assets/m05-gpu-consumer-timeline.svg)

<figcaption>发送端和接收端各自观察的 CQE 不存在必须固定先后的总顺序。数据在 GPU 内存中的可见性，与 GPU 消费任务真正结束，也是不同事件。</figcaption>

</figure>

一种经典的主机介导教学流程是：

1. B 的通信线程取得匹配的成功接收 CQE，并根据所用通信接口确认适用的 GPU 目标写入条件已满足。
2. B 的线程根据平台与运行时契约完成必要的 GPU 内存可见性及顺序处理。
3. 在满足依赖后，B 提交读取 slot 的 GPU 计算任务，使该任务在适用的同步关系之后开始访问数据。
4. B 等待实际消费者结束，并按应用协议归还 slot 的使用许可。

如果 B 使用普通 RDMA Write 而不是带立即数操作，则没有自动生成的远端接收 CQE。它需要通过符合传输排序与可见性要求的通知方式建立上述依赖，而不能凭 A 的本地 CQE 猜测 GPU 可以开始执行。

这种流程与[异步执行](../../compiler-runtime/06-execution-runtime/f02-asynchronous-execution.md)的基本思想相同：一个任务的完成记录只证明其定义的结束条件，后续消费者需要明确的依赖及资源交接。

### GPU 的 Flush 究竟保证了什么？

以 NVIDIA CUDA Driver API 的 `cuFlushGPUDirectRDMAWrites` 为例，它在支持的条件下阻塞等待目标 Context 的相关 GPUDirect RDMA 写入对所要求的 Scope 可见。[6]

这个接口针对平台定义的 GPU 数据可见范围，例如拥有数据的相关 CUDA Context 或适用的全部 CUDA device contexts，而不是任意网络连接上的全部操作。

如果设备的原生写入顺序已满足请求的 Scope，文档允许调用成为空操作。不同平台的支持能力需要按接口契约查询。

对于支持多种硬件访问路径的平台，CUDA 文档还要求将某些不同路径视为不同的顺序域，不能从对一条路径的保证自动推断其他路径的更新顺序。[6]

Flush 不会等待尚未到达的网络数据，也不表示 GPU 消费任务已经执行完毕。它不是 RDMA 传输端到端的应用确认，也不是所有设备使用的通用 Cache Flush。

本文采用主机线程建立后续 GPU 任务依赖的经典模型。若某个平台支持 GPU 发起网络工作、设备侧等待与同步等机制，需要按具体接口建立等价的正确性关系，而不是要求所有现代系统都由 CPU 逐条提交任务。

### GPU 消费者还没有结束，MR 能注销吗？

仍需要区分三个资源状态：GPU 数据已对消费者可见，消费者已使用完毕，以及注册映射已不再被任何在途访问引用。

A 即使已重用自己的源数据，也不表示 B.slot 可以被下一轮覆盖。B 的 GPU 若仍在读取 slot，下一轮写入就可能破坏正在消费的数据。

如果相关网络访问和 RNIC 对该区域的引用均已停止并退役，且平台契约允许，就可以撤销 MR 与相应映射，而保留仍供本地 GPU 计算使用的分配区。

真正释放 GPU 分配区则需要 GPU 消费者也结束使用。应用、通信及设备驱动必须先停止相关的新访问，处置在途操作，再按注册及分配的生命周期回收资源。

具体驱动还可能提供 Peer 映射失效及相应回调机制。错误、设备复位或释放分配不能简单地以一个地址不再使用来代替对实际 DMA 生命周期的管理。[1][3][5]

这与[Buffer 生命周期](../../compiler-runtime/06-execution-runtime/f03-runtime-buffer-management.md)的责任边界一致。注册资源、局部映射、通信任务和加速器计算有不同的使用终点。

## 如果发送端的数据也位于 GPU 内存中呢？

前面仅改变了 B.slot，A.src 仍在主机内存中。现在将 A.src 也迁移到 A 的 GPU G_A 内，并让 A 的 RNIC N_A 与它建立受支持的 Peer 映射。

A 仍通过 RDMA Write 将 4 KiB 数据送到 B，只是源数据读取路径也变成了设备间访问。

N_A 并不会因为远端操作名称叫 RDMA Write，就对源 GPU 产生 PCIe Memory Write。为了取得要发送的数据，N_A 作为 PCIe Requester 向 G_A 的适用 Peer 内存地址发出 Memory Read。

G_A 提供返回载荷，N_A 接收对应的 Completion with Data，再由 RDMA 传输逻辑将数据送入网络。在 B，N_B 仍发起本地 PCIe Memory Write，将载荷送到 G_B。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![两端 GPU 内存直接通信时，A 的 RNIC 发出 PCIe Memory Read，数据以响应从 G_A 流往 N_A，经过外部网络到 N_B；N_B 通过适用 P2P Memory Write 写入 G_B。](assets/m05-gpu-source-read.svg)](assets/m05-gpu-source-read.svg)

<figcaption>RDMA 操作名称描述网络端点语义，它在本地可能产生不同方向的 PCIe 访存事务。源 GPU 生产者与目的 GPU 消费者都需要相应同步契约。</figcaption>

</figure>

例如假设 PCIe 最大载荷为 128 B、目标地址满足相应边界条件，1 KiB 网络载荷可以对应八笔 128 B PCIe Memory Write。

这是独立的教学拆分。网络包、设备内部缓存、PCIe 事务及 GPU 存储控制器不是同一种传输粒度，实际 RNIC 可以选择不同的拆分及流水方式。

### GPU 源缓冲的复用有什么条件？

如果 G_A 正在执行产生 src 的 kernel，A 的 RNIC 不能因为内存已注册，就开始读尚未生成完整的数据。

A 的运行时应先等待适用的生产者完成，并根据所用 GPU 及 GDR 映射契约建立 RNIC 能够读取正确数据的顺序关系，再发布通信工作。

A 的软件取得本次非 inline 发送工作的适用成功完成后，才能确认 RNIC 对 src 的该次访问结束；A 还需等待其他任务结束，才能让 GPU 生产者复用该缓冲。

如果选择由 B 发起 RDMA Read，仍可能形成相同方向的有效载荷 DMA 路径，但发起端成功完成与 A 源缓冲引用结束的观察者发生变化，仍需采用前篇建立的相应通知契约。

### 双端的总载荷工作量如何变化？

对称地假设 A 内部也采用与 B 相同的两设备、同结构 PCIe Switch 拓扑，并且支持局部 Peer 转发。

| 4 KiB 数据流 | A 的 PCIe 载荷工作量 | B 的 PCIe 载荷工作量 | 两端合计 |
| --- | ---: | ---: | ---: |
| 双端主机中转 | 16 KiB·hop | 16 KiB·hop | 32 KiB·hop |
| 双端同交换机 Peer 直达 | 8 KiB·hop | 8 KiB·hop | 16 KiB·hop |

双端中转的载荷还分别引起一次 tmp 逻辑写入及读取，合计 16 KiB 的主机中转内存逻辑访问量；双端直达则没有这部分中转访问。

外部网络仍传送同一 4 KiB 有效载荷。变化减少的是主机内部搬运工作量，并未增加网络物理带宽，也未消除端点的 PCIe 读请求、回应、写请求或控制消息。

对多卡系统，通信库还需要选择实际 GPU/NIC 路径。NCCL 等具体软件根据平台能力与设备距离选择 GDR 等路径；某些设备方向的读性能也可能使合适的中转路径更高效。[7]

## 如果设备不是 NVIDIA GPU，是否也可以直接 DMA？

GPUDirect RDMA 是 NVIDIA 特定的技术与软硬件支持体系，不能将这些 CUDA 接口和实际设备支持条件直接套到所有 NPU 上。

但是一般性的架构问题相同：RNIC 要访问加速器中一块确定的存储，需要由加速器、平台及软件共同定义有效的访问契约。

例如某款 NPU 通过 PCIe 连接主机，它内部具有 DDR/HBM、共享 SRAM 和若干核心的局部 Scratchpad。若设备显式提供了可由其他设备访问的 DDR/HBM 区域，并支持驱动导出及 RNIC 注册，就可能建立类似的设备间 DMA 路径。

RNIC 发出的请求进入 NPU 的设备接口后，NPU 内部仍需完成地址译码、访问保护、片上互连转发与存储服务。不会因为网络包使用 RDMA 就绕过目标芯片内部的访存机制。

CPU 或其他设备可能可以访问某个 NPU 控制寄存器，但这不等于计算核心的局部 SRAM、TCM 或任意 Scratchpad 都可作为 RDMA 目标。必须检查真实设备暴露的资源及可见性边界。

对于异步执行的计算核心，还需要定义何时停止生产、何时接受第三方写入、怎样同步消费者以及何时归还缓冲区。没有统一缓存一致性域时，这些契约同样不可省略。

### 三种容易混淆的直接通信

| 能力 | 主要对象 | 需要确认的条件 |
| --- | --- | --- |
| GPU P2P | 一个 GPU 直接访问其他 GPU 的内存 | 加速器互连路径、Peer 资源及计算依赖 |
| GPUDirect RDMA | RNIC 等第三方设备与 GPU 内存直接交换数据 | 注册映射、设备路径、网络完成和 GPU 可见性 |
| GPU 发起通信 | GPU 工作自身提交或推进某类通信 | 发起接口、端点进度资源和同步语义 |

它们不是同一个能力。本文的网络操作由主机软件提交，载荷可以绕过主机内存，并不因此成为由 GPU 发起的网络通信。

更进一步的 GPU 发起与集合通信编排可参考[旧版加速器通信发起机制](../../interconnect/SCALEUP/04-software-and-collectives/gpu-initiated-communication.md)及[分布式执行中的通信任务](../../compiler-runtime/09-distributed-execution/README.md)。这里不再展开。

## 回到最初的问题

RNIC 能直接访问加速器内存，是因为系统在具备适用设备支持的情况下，为设备间事务建立了明确的地址资源、权限和物理路径。

需要分别回答四个问题：

1. 加速器中哪块内存可以被其他设备合法访问？
2. RNIC 怎样获得并使用与该资源对应的 DMA 映射？
3. PCIe 或相应系统互连能否将这些事务正确地送达目标？
4. 通信完成后，哪个加速器消费者可以安全使用数据，并在使用完成后交还资源？

减少主机内存中转只是提高效率的一种方法；正确性仍由端点授权、数据放置、平台可见性和实际任务依赖共同决定。

接下来将比较 InfiniBand、RoCE、iWARP 与新的高性能传输机制，进一步研究可靠性、多路径和拥塞管理的区别。

## 参考资料

1. [NVIDIA GPUDirect RDMA Documentation, CUDA 13.5](https://docs.nvidia.com/cuda/gpudirect-rdma/)，§1、§3（经典 PCIe Peer 访问、内存保持及映射、支持系统、IOMMU 条件与内存可见性；特定实现不代表所有平台）。
2. [NVIDIA GPU Operator: GPUDirect RDMA and GPUDirect Storage](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/gpu-operator-rdma.html)（DMA-BUF、传统 nvidia-peermem 及相应运行环境支持）。
3. [Linux Kernel: Buffer Sharing and Synchronization — DMA-BUF](https://docs.kernel.org/driver-api/dma-buf.html)（缓冲共享、导出与导入、DMA 映射及同步机制）。
4. [rdma-core: ibv_reg_mr(3)](https://man7.org/linux/man-pages/man3/ibv_reg_mr.3.html)（MR、权限及 DMA-BUF 注册接口）。
5. [Linux Kernel: PCI Peer-to-Peer DMA Support](https://docs.kernel.org/driver-api/pci/p2pdma.html)（PCIe 层级、ACS、设备间路由及资源生命周期）。
6. [CUDA Driver API Reference 13.5: Device Management](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/group__CUDA__DEVICE.html)（GPUDirect RDMA Writes Flush 的可见范围及多个顺序域）；[Data Types](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/group__CUDA__TYPES.html)（相应 Target、Scope 和设备能力定义）。
7. [NVIDIA NCCL: Environment Variables — Network](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/env.html)（通信库实际路径距离、GDR Read 及平台相关路径选择，本文只借此说明硬件路径取舍，不提供配置教程）。

上一篇：[RDMA 怎样运行在以太网上，遇到拥塞怎么办？](m04-roce-congestion.md)

下一篇：[高性能网络为什么还在探索新的传输协议？（深化）](m06-rdma-transport-alternatives.md)

返回 [RDMA 与高性能网络传输](README.md)。
