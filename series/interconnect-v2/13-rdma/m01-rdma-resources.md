# 为什么网卡可以直接访问应用程序的内存？

主机 A 的应用程序准备好一块 4 KiB 数据，希望将它放入主机 B 的应用程序缓冲区。两个应用位于不同的主机，各自使用自己的地址空间。

普通网卡已经可以通过 DMA 访问主机内存。为什么跨主机搬运数据时，还需要一种支持 RDMA 的网卡？如果让网卡直接读写应用程序的内存，网卡怎样知道该访问哪里，又怎样保证其他内存不被访问？

本文跟踪一笔 4 KiB 搬运，从两端的内存准备、访问授权、任务提交，到网卡真正产生内存读写请求。先不关心网络采用 Ethernet 还是 InfiniBand。

## 普通网卡已经能搬运数据，为什么还需要 RDMA？

在[主机之间的数据传输路径](../12-system-networking/l01-host-nic-data-path.md)中，我们观察过应用程序通过普通 Socket 发送数据的过程。CPU 并不是逐字节将数据写入网卡：网卡根据描述符，通过 DMA 读取待发送的数据，也通过 DMA 写入接收缓冲区。

如果采用典型的带拷贝 Socket 路径，A 的应用先将 4 KiB 数据交给内核，协议栈处理传输信息，再让网卡读取适当的发送缓冲区。

B 的网卡收到数据后，将它放入内核预先为网卡准备的接收缓冲区。B 的协议栈处理这些数据，再将应用需要的 4 KiB 交给应用程序的缓冲区。

因此，问题不在于网卡能否进行 DMA，而在于**网卡能否理解这一次通信操作，并直接定位应用希望读取或写入的内存**。

能否提前告诉网卡：A 的哪块内存可以作为源，B 的哪块内存允许远端写入？这样，每次通信就不必由两端 CPU 再为这 4 KiB 执行一遍中间缓冲的数据复制和相应协议处理。

RDMA（Remote Direct Memory Access，远程直接内存访问）提供了这样的通信能力。支持相应传输卸载的网卡称为 RNIC（RDMA Network Interface Card）；InfiniBand 中常称 HCA（Host Channel Adapter，主机通道适配器）。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![典型带拷贝 Socket 路径经过两端内核缓冲；RNIC 通过 DMA 读取 A 的已注册源缓冲，经网络将数据交给 B 的 RNIC，后者直接写入已授权缓冲。CPU 控制路径仍然存在。](assets/m01-host-paths.svg)](assets/m01-host-paths.svg)

<figcaption>两条路径都使用网卡 DMA。不同的是载荷存放位置以及谁负责处理传输操作。图中普通网络路径采用带拷贝的教学模型，并非所有 Socket 实现都必须复制数据。</figcaption>

</figure>

这个示例中，普通路径在两端各有一次 4 KiB 的 CPU 中转复制，共复制 8 KiB 载荷（不计协议头）。若每次复制分别读、写同样长度的数据，则涉及 16 KiB 的逻辑读写量。

RDMA 可以省去这两次中转复制，但两端 RNIC 读取和写入 4 KiB 载荷的 DMA 仍然存在。逻辑访问量不是实际 DRAM 流量：Cache、零拷贝接口、协议卸载及具体实现都会影响实际访问。[9]

CPU 也没有从系统中消失。它仍负责建立通信资源、准备数据、提交操作、处理异常以及与消费者同步。RDMA 的收益来自改变数据路径与控制分工，而非消除所有软件操作。[1][2]

## 为什么不能直接告诉网卡一个应用指针？

假设 B 的应用程序已经分配好一个 8 KiB 的内存区域，其中有一段 4 KiB 空间用于本次接收。应用程序可以使用自己的虚拟地址访问它。

如果 A 只取得 B 的一个指针，将地址发送到 B 的网卡，B 的网卡还无法确定这是哪个地址空间、背后是哪块存储、是否允许远端写入，以及内存会不会在通信期间被回收。

[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)已经说明：CPU 使用的虚拟地址、设备发出 DMA 请求时使用的地址和最终物理地址是不同层次的地址。即使数值相同，也不代表它们共享同一地址空间。

因此，在允许 RNIC 直接访问内存之前，软件需要为通信建立明确的访问范围、映射关系和权限。

### 内存注册：把应用缓冲区变成可供 RNIC 访问的资源

Memory Registration（内存注册）是应用及驱动建立这种关系的过程。注册成功后，应用获得一个 MR（Memory Region，内存区域）资源和对应的访问密钥。MR 不是另一份数据副本。

在典型的预注册主机内存实现中，驱动验证所请求的内存与权限，保持相关页在需要访问时有效（例如固定页面），为 RNIC 建立 DMA 映射，并设置设备能够使用的区域描述与地址翻译信息。[1][3][4]

注册的目标是使 RNIC 在后续操作中能够访问这些内存，而不是要求每次搬运再由 CPU 逐页解析应用程序的指针。

这里采用传统非 ODP（On-Demand Paging，按需分页）的注册模型。支持 ODP 等机制时，可以在访问过程中按需建立映射，具体驻留、缺页处理及失效条件不同；不能把注册等同于所有页面永久固定。

本次示例中的注册资源如下。为了简化，选择应用虚拟地址也是相应 MR 的逻辑访问地址的情形（真实注册接口还允许不同的 I/O 虚拟地址或基于偏移的表示）。

| 资源 | MR 的逻辑范围 | 本次用途 |
| --- | --- | --- |
| A 的源 MR `src` | `0x1000_0000` 开始，4 KiB | 允许本地 RNIC 读取 |
| B 的目的 MR `dst` | `0x2000_0000` 开始，8 KiB | 允许本地写入及远端写入 |
| B 的目的缓冲 `slot` | `dst` 内偏移 2 KiB，4 KiB | 本次交付的载荷位置 |

两端逻辑地址的数值只是教学假设，彼此不属于同一个地址空间。

### RNIC 怎样找到真正的目标位置？

假设 B 使用 4 KiB 页。注册区域由两个连续的逻辑页构成，但它们背后的物理页不必连续。

B 的目的缓冲从 `0x2000_0800` 起，长度是 `0x1000` B，结束边界（不含）为 `0x2000_1800`。起始位置位于第一页的后半部分，末尾位于第二页的前半部分。

| 目的 MR 中的偏移（半开区间） | 所属逻辑页 | 本次写入 |
| --- | --- | ---: |
| `0x0800`–`0x1000` | 第一个 4 KiB 页 | 2 KiB |
| `0x1000`–`0x1800` | 第二个 4 KiB 页 | 2 KiB |

RNIC 可以利用注册的映射信息，将一段逻辑连续的传输落实为不同实际内存位置的访问。若平台使用 IOMMU，还需要按设备自己的 DMA 地址和上下文完成进一步翻译与保护。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![B 的 8 KiB MR 包含两个逻辑页，4 KiB slot 从偏移 2 KiB 开始跨页；RNIC 检查区域和访问权限，再依据授权映射将两段各 2 KiB 写入对应的后备页。](assets/m01-memory-registration.svg)](assets/m01-memory-registration.svg)

<figcaption>MR 描述逻辑范围与访问契约。两个页可以映射到不相邻的后备存储；图中翻译过程与检查模块是逻辑示意，不表示硅片中固定的表结构或检查顺序。</figcaption>

</figure>

注意，这不是两次固定大小的 PCIe 请求。网络分包、RNIC 内部缓冲和 PCIe 请求拆分属于不同层次，各自有独立的大小、对齐及在途约束。

## RNIC 怎样判断谁可以访问这个区域？

一个 RNIC 可能同时为多个进程、多个连接和多个缓冲区工作。只知道一个地址，并不足以证明一个操作有权访问它。

常见的 IB Verbs 资源模型使用 PD（Protection Domain，保护域）组织相关资源，限制哪些本地通信端点能够使用哪些内存区域。QP 和 MR 均与 PD 关联。[2][4][5]

MR 注册时还会产生访问密钥。软件通过这些密钥引用注册资源，RNIC 在处理访问时据此检查适用的授权和映射。

| 密钥 | 在什么位置使用 | 本例中的作用 |
| --- | --- | --- |
| `lkey`（Local Key，本地密钥） | 本地工作描述符中的内存段 | A 的 RNIC 根据它检查源缓冲并取得映射 |
| `rkey`（Remote Key，远端密钥） | 发起适用的远端内存操作时 | B 的 RNIC 根据远端操作携带的信息检查目标 MR |

在本例中，B 的应用有意允许 A 向 `slot` 搬运数据，通过应用自己的控制路径交换相应通信和授权信息。实际应用必须维护授权范围、连接身份以及授权的生命周期，而不是将整个进程地址空间暴露给对端。

本例注册的是 8 KiB，而本次工作只指定其中的 4 KiB。工作指定的子区间不等于硬件授权范围；实际授权范围应与应用所需的隔离边界匹配。

对于普通远端写入，目标 QP 需要处于能处理请求的状态，传输服务支持该操作，QP 和 MR 均满足适用的远端写许可、区域范围及保护关系。注册 B 的区域时也必须允许所需的本地写权限。RNIC 不能仅凭地址或密钥中的任意一项就决定访问合法。[2][4][5]

PD 是 RNIC 通信资源的保护关系，不是 IOMMU 保护域或网络 ACL；MR 的权限检查也不能替代 IOMMU 的设备 DMA 保护。两者从不同位置约束同一次内存访问。

访问密钥不是密码学意义上的认证或加密机制。它应作为授权资源的一部分被管理，不能把拥有密钥等同于完成了网络身份认证。

## CPU 怎样让 RNIC 开始一次搬运？

内存注册只说明哪些内存可以访问，尚未告诉网卡何时通信、执行什么操作或者使用哪个远端端点。

[计算微架构中的 DMA 引擎](../../microarchitecture-v2/05-data-movement/e01-dma-task-and-address-generation.md)已经说明，CPU 可以提交描述符，让设备根据描述符自行产生访存请求。

RDMA 延续这一思路，但 RNIC 除了本地访存，还要维护网络传输所需的端点状态。

### QP：通信操作在哪个端点执行？

在常见的 Verbs 模型中，QP（Queue Pair，队列对）是一个通信工作端点。它关联发送队列 SQ（Send Queue）、接收队列 RQ（Receive Queue），以及执行相应传输所需的状态。

发送队列不只承载向外发送数据的操作，也可承载读取远端内存的操作。队列的名称描述的是从哪一侧提交工作，而不是每个操作中所有数据的流动方向。

| 资源 | 工作内容 |
| --- | --- |
| SQ | 本地软件提交主动发起的通信操作 |
| RQ | 本地软件提供用于接收适用消息的缓冲区及相关工作记录 |
| QP 的传输状态 | 标识、连接及对应的传输进度；具体字段依传输服务而定 |
| CQ（Completion Queue，完成队列） | 软件取得工作完成记录的位置 |

CQ 与工作队列关联，可以由多个队列共享；RQ 也可能采用共享接收队列 SRQ（Shared Receive Queue）。因此，不能把一个 QP 理解为硬件中固定分配的两个 FIFO 加两个专属 CQ。[2][5]

QP 与物理网口也不是一一对应的：一个 RNIC 可以有大量逻辑通信端点，由硬件在有限的 DMA、传输及缓存资源之间调度。

### WQE：这一次通信到底要做什么？

软件通过 Work Request（WR，工作请求）描述通信任务。RNIC 能够消费的相应工作队列记录称为 WQE（Work Queue Element）。WR 是软件接口的表达，实际 WQE 布局由设备实现决定。

为了跟踪真实数据路径，以下假定两端已经建立 RC（Reliable Connection，可靠连接）QP，执行一次普通 RDMA Write，采用已注册的非 inline 源数据，并要求本次发送工作产生完成记录（signaled）。

| 工作请求的逻辑字段 | 教学取值 |
| --- | --- |
| 操作 | RDMA Write |
| 本地数据段 | `src` 的逻辑起始地址、4 KiB、该 MR 的 `lkey` |
| 远端目标 | B 中 `slot` 的逻辑起始地址、目标 MR 的 `rkey` |
| 工作标识 | `W0`（用于匹配后续完成） |
| 完成通知 | 请求发送工作完成记录 |

源数据段常使用 SGE（Scatter/Gather Element，分散/聚集元素）表达。多个 SGE 可以描述不同本地位置的数据，不要求软件先把它们拼成一个连续副本。本例只用一个 SGE。

WQE 记录的是要完成的工作，不是整个 4 KiB 载荷。因为本例是非 inline 操作，RNIC 取得 WQE 后仍需要读取 `src` 中的实际数据。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 的软件将工作请求发布到 SQ，通知 RNIC；RNIC 消费 WQE、查询 QP 状态和注册区映射、访问载荷，并向关联的 CQ 写完成记录。RQ 用于接收适用消息。](assets/m01-rnic-resources.svg)](assets/m01-rnic-resources.svg)

<figcaption>命令、载荷及完成记录是不同对象。队列可能位于主机内存或设备可访问的其他位置；实际硬件会采用不同的队列缓存、通知及调度实现。</figcaption>

</figure>

### Doorbell：描述符已经写好，设备知道了吗？

在典型的主机内存工作队列实现中，软件先准备数据、写好 WQE，根据内存与设备接口的契约发布队列状态，再通过 Doorbell 通知 RNIC 有新工作需要处理。

这与[驱动怎样告诉设备有一项工作需要执行](../../compiler-runtime/05-device-driver/e03-command-submission.md)中的提交过程一致。描述符及源数据必须在适当的顺序下对设备可用，不能先通知而后随意修改它们。

Linux 的用户态 Verbs 快速路径通常允许应用通过映射后的设备接口提交工作或轮询完成，无需每笔操作都经过系统调用。资源创建、销毁和内存授权仍由内核和驱动管理。[1]

不同设备可能将 WQE 写入设备的提交接口，或使用批量通知、Doorbell Record 等机制，不能要求每一笔工作都有独立的 MMIO 写操作。[10]

无论采用哪种实现，软件成功提交只表明工作已经进入提交契约；Doorbell 被设备观察、WQE 被接纳、实际 DMA 发起及操作完成，是不同事件。

## 4 KiB 数据怎样从 A 到达 B？

现在两端的 MR、QP 及队列已经建立，A 的 `W0` 已发布。我们从 RNIC 的视角跟踪它的执行过程。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![一次普通 RDMA Write：A 的 RNIC 取 WQE、检查本地数据段、DMA 读 4 KiB，构成网络传输单元；B 的 RNIC 依据适用授权与映射 DMA 写入 slot；A 在满足传输完成条件后报告 CQE，B 的应用仍需独立同步。](assets/m01-write-path.svg)](assets/m01-write-path.svg)

<figcaption>图中展示操作的逻辑依赖而非固定周期或流水线。数据传输可以与后续数据读取、接收写入重叠。普通 Write 不以 B 的接收工作队列来选择目的缓冲。</figcaption>

</figure>

### 在 A：从工作记录到网络载荷

1. RNIC 取得 WQE，并根据 QP 的状态及可用资源调度工作。
2. RNIC 根据本地数据段的地址、长度、`lkey` 和适用资源上下文检查访问并取得映射。
3. RNIC 发起 DMA 读，获得 `src` 中的 4 KiB 数据，并维护该操作的处理进度。
4. RNIC 的传输逻辑按照所采用的承载及传输服务，将操作和载荷组织为网络传输单元，再交给发送路径。

如果 RNIC 通过 PCIe 访问主机内存，数据从 A 的内存流向 RNIC，发起的访存请求却是 RNIC 向主机发送的 Memory Read。读数据经 Completion 返回。这一方向关系与 [PCIe 设备 DMA](../09-pcie/i07-pcie-device-dma-and-p2p.md) 相同。

### 在 B：从网络载荷到内存位置

1. B 的 RNIC 依据收到的传输单元和对应端点状态处理远端写操作。
2. B 的 RNIC 按适用的访问契约检查目标并获取相应的地址翻译信息。
3. B 的 RNIC 将载荷通过 DMA 写入 `slot` 对应的后备存储。本教学算例覆盖第一页后 2 KiB 和第二页前 2 KiB。
4. 接收端和发送端的传输逻辑继续推进该操作需要的状态、反馈及完成处理。

采用 PCIe 时，B 的 RNIC 可通过 Memory Write 将载荷写向主机内存。PCIe 普通 Posted Write 没有对应的事务层 Completion，因此不能将某条写请求的发出直接等同于整个 RDMA 操作完成或应用已经看到数据。

需要强调：这只是功能依赖。实际 RNIC 可能流水处理多个网络包和 DMA 请求，对区域映射及 QP 状态使用缓存，并维护重传、缓冲及调度资源；不要求先将整块 4 KiB 全部收集到网卡再发出或写入。[2][6]

网络中转发一笔 RDMA 操作也不同于 B 的 CPU 执行一次普通 Store。经过网络的是远端内存操作的信息及载荷，最终本地内存请求由 B 的 RNIC 发出。

### 为什么远端不需要事先提交一次 Receive？

当前执行的是普通 RDMA Write。目的位置已经通过远端内存操作指定，并由 B 的 RNIC 按注册范围与访问权限解释，因此不使用 B 的 RQ 选择接收缓冲，也不会为该普通 Write 自动产生一个远端接收 CQE。

相反，一次 Send/Recv 的目的缓冲由接收方提前提交的 Receive 工作指定。这两种通信需要的端点资源不同。Read、Atomic 及 Write with Immediate 又有各自的资源与完成要求。[2]

它们共享许多注册资源和通信端点，但不能用一种操作的完成条件来解释全部 RDMA 操作。下一篇将重点解释这些区别。

## 网卡报告完成后，哪些资源可以回收？

通信不是提交后由硬件瞬间执行的操作。RNIC 需要容纳尚未完成的工作，以及这些工作产生的网络包、DMA 请求和反馈状态。

假设 A 的 SQ 在教学模型中最多允许 2 项未退役工作。A 连续提交 `W0` 和另一个独立工作 `W1`，两项均采用非 inline 且请求成功完成记录。

| 事件 | 已提交且软件尚未确认退役的工作数 | 可以据此知道什么 |
| --- | ---: | --- |
| 初始 | 0 | 两项提交额度可用 |
| 提交 `W0` | 1 | `W0` 尚可能等待 RNIC 取走 |
| 提交 `W1` | 2 | 按示例额度已无空位 |
| RNIC 取到 `W0` | 2 | 数据可能尚未搬完；不能仅凭取走回收其载荷 |
| 软件取得 `W0` 的成功完成记录并按契约更新额度 | 1 | 一项工作退役；仅该工作占用且满足复用条件的源数据可回收 |

该表只追踪软件管理的未退役工作额度，不代表设备的 WQE 存储槽、在途网络包或 DMA 请求数。真实实现应按其能力和队列管理契约获得可用容量，而非按这个示例假定所有槽位在相同事件释放。[5][7]

当满足操作及传输服务定义的完成条件，RNIC 可以向关联的 CQ 发布 CQE（Completion Queue Entry，完成队列项）；软件根据其中的工作身份与完成状态确认结果。轮询会消费 CQE，也可以使用适当的完成事件唤醒软件后再取记录。[8]

本例选择 signaled 工作。真实 SQ 可支持 unsignaled 工作，不必每项成功工作都生成独立 CQE；错误也可能通过完成状态报告。CQ 的容量同样有限，如果软件长期不读取完成记录，可能遇到 CQ 溢出错误。[5][8]

对于本例的非 inline 源缓冲，获得适用的成功完成后，A 才能确认 `W0` 对该源数据的使用结束。若还有其他工作或消费者使用同一区域，仍然不能回收这块内存。Inline 等提交方式具有不同的源数据生命周期。[7]

但 A 看到自己的 CQE，并不等于 B 的应用已经被唤醒、看到数据或消费完毕。普通 Write 的远端数据交付、可见性、消费者同步和目的缓冲交还需要各自满足条件。

如果 B 还在读取 `slot`，A 也不能只凭自己上一笔工作的 CQE 就覆盖它。硬件完成与应用的缓冲区协议解决的是不同问题。

在取消注册或释放内存前，软件需要协调所有可能继续使用它的操作与对端，按相应机制停止访问并等待必要的资源退役，再撤销授权、解除映射和回收存储。这与[运行时 Buffer 生命周期](../../compiler-runtime/06-execution-runtime/f03-runtime-buffer-management.md)的责任边界一致。

## 回到最初的问题

网卡能够直接访问应用程序的内存，不是因为它取得了 CPU 的全部内存访问能力，而是因为系统为它建立了可访问的资源和传输契约。

- **内存注册**建立适用的地址映射、范围与访问权限，MR、PD 和密钥帮助 RNIC 判断哪些通信资源可以参与访问。
- **端点队列**将软件意图转化为网卡可以执行的工作，QP 承载相关传输状态，CQ 提供完成观察边界。
- **硬件数据通路**根据这些工作和授权执行 DMA、网络传输和目的数据放置，减少 CPU 参与的载荷复制与逐笔软件协议处理。

这些机制在不同 RDMA 承载中可以采用不同的具体形式。理解它们之后，我们就能继续讨论：为什么本地发送完成不等于远端消费完成？以及 Send、Read、Write 和 Atomic 的完成到底表示什么？

## 参考资料

1. [Linux Kernel Documentation: Userspace verbs access](https://docs.kernel.org/infiniband/user_verbs.html)（资源管理、用户态快速路径及普通内存固定）。
2. [NVIDIA RDMA Aware Networks Programming User Manual, v1.7](https://docs.nvidia.com/rdma-aware-networks-programming-user-manual-1-7.pdf)，第 3 章（RDMA 操作、传输模式和端点资源；具体硬件能力仍以所用设备为准）。
3. [Linux Kernel Documentation: Dynamic DMA mapping Guide](https://docs.kernel.org/core-api/dma-api-howto.html)（CPU 地址、DMA 地址及映射与同步）。
4. [rdma-core: ibv_reg_mr(3)](https://man7.org/linux/man-pages/man3/ibv_reg_mr.3.html)（MR、访问属性、`lkey`/`rkey`、ODP 及地址选项）。
5. [rdma-core: ibv_create_qp(3)](https://man7.org/linux/man-pages/man3/ibv_create_qp.3.html)、[ibv_modify_qp(3)](https://man7.org/linux/man-pages/man3/ibv_modify_qp.3.html)（QP 关联资源、队列容量、状态与访问许可）。
6. [IBTA: InfiniBand Architecture Specification](https://infinibandta.org/ibta-specification/)（通信传输服务与 Verbs 的规范入口；本文使用共同资源模型，不展开承载字段）。
7. [rdma-core: ibv_post_send(3)](https://man7.org/linux/man-pages/man3/ibv_post_send.3.html)、[ibv_post_recv(3)](https://man7.org/linux/man-pages/man3/ibv_post_recv.3.html)（提交语义、源缓冲使用条件及接收工作）。
8. [rdma-core: ibv_poll_cq(3)](https://man7.org/linux/man-pages/man3/ibv_poll_cq.3.html)（完成记录、状态和 CQ 容量错误）。

9. [Linux Kernel Documentation: MSG_ZEROCOPY](https://docs.kernel.org/networking/msg_zerocopy.html)（普通 Socket 发送避免复制的条件与完成通知）。
10. [NVIDIA DOCA DPA Subsystem Programming Guide, v2.2.1](https://docs.nvidia.com/doca/archive/doca-v2.2.1/dpa-subsystem-programming-guide/index.html)（具体设备中 WQE 可见性与 Doorbell 的实现例子）。

下一篇：[一次 RDMA 读、写或消息发送什么时候真正完成？](m02-rdma-operations-completion.md)

返回 [RDMA 与高性能网络传输](README.md)。
