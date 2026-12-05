# 一台服务器中的计算单元怎样连接跨节点网络？

两台服务器正在共同执行一个模型。服务器 A 中的一张加速卡 A1 刚算出 4 MiB 的中间结果，这些数据还在 A1 的本地内存中。服务器 B 中的加速卡 B0 需要这批数据才能继续计算。

我们知道，网卡可以把数据发送到另一台服务器。但网卡不在加速器内部，也不一定连接在它附近。A1 算出的结果怎样到达 A 的网卡？B 收到数据后，又怎样把它交给 B0？

本文沿这批数据走完整条路径。看清一台机器内部有哪些通信资源之后，再讨论由很多这样的机器构成的集群。

## 先看没有加速卡的两台服务器 {#host-path}

一台普通服务器最基本的计算资源是 CPU 和主机内存。CPU 执行应用程序，程序使用的输入、输出缓冲区在主机内存地址空间中。为了与其他机器通信，服务器还配备网卡（Network Interface Card，NIC）。

网卡通常是一种 I/O 设备。例如，离散 PCIe 网卡通过 PCIe 链路接入 CPU 中的根复合体（Root Complex），能够在平台允许的范围内访问主机内存。

假设 A 和 B 各有一张 NIC，连接到同一台外部网络交换机。先让 A 的 CPU 产生一块数据，将它交给 B 的 CPU 使用。

<figure class="micro-diagram" style="max-width:920px; margin:1.2rem auto" tabindex="0" aria-label="普通服务器之间的通信路径" markdown="1">

[![两台服务器各有 CPU、主机内存和 PCIe NIC；发送 NIC DMA 读取内存，接收 NIC DMA 写入内存，交换机连接两个网络端口。](assets/n01-host-path.svg)](assets/n01-host-path.svg)

<figcaption>绿色表示应用载荷的方向，蓝色表示控制关系。图省略协议封装、读请求的反向路径等细节；NIC 的 PCIe 接口与外部网络接口是不同的接口。</figcaption>

</figure>

1. A 的软件准备待发的缓冲区，提交网络发送工作。NIC 取得工作信息。
2. A 的 NIC 使用 DMA 读取本地已映射的发送缓冲区，组织网络报文，由网络端口发送。
3. 外部交换机将报文转发到 B 的 NIC。接收 NIC 按接收资源和协议契约，将数据写入 B 的缓冲区。
4. B 的软件依据完成状态及内存同步条件，将收到的数据交给 CPU 上的消费者。

这里关注的是硬件路径。普通 socket 通信还可能经过内核缓冲及协议栈，由软件完成应用缓冲间的拷贝。具体例子见[主机到网线的数据路径](../12-system-networking/l01-host-nic-data-path.md)。

为什么需要 NIC？因为它既是本机内存访问系统中的设备，又是网络中的一个通信端点。它使主机内部的内存操作和外部的报文传输发生交接，而不是让外部交换机直接使用 CPU 的内存地址。

控制命令、载荷和完成状态不必沿同一个方向运动。例如，NIC 向内存发出读请求，数据却从内存返回 NIC。CPU 可以负责提交命令和检查完成状态，而不必执行每一次载荷传送。

## 加入两张加速卡之后，多了哪些路径？ {#node-fabric}

现在把两台普通服务器各扩展为一台双加速卡服务器。A 中有 A0、A1，B 中有 B0、B1。每张卡都连接自己的本地内存（例如 HBM 或 DDR），能够独立执行计算。

每台机器仍有一个主机 CPU 和一张 NIC。为方便比较，假设各加速卡和 NIC 是同一颗 PCIe Switch 下的三个 Endpoint，Switch 上行连接主机 Root Complex。

除此之外，同机的两个加速器还拥有一条独立的专用互连。系统能够利用这条链路直接在两张卡之间交换数据。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="两台双加速卡服务器的机内互连及跨节点网络" markdown="1">

[![A0、A1 及 NIC A 连接 A 的 PCIe Switch，B0、B1 及 NIC B 连接 B 的 PCIe Switch，两机各有独立的 Scale-up 连接；从 A1 经 PCIe Switch、NIC A、网络交换机、NIC B 和 PCIe Switch 到 B0。](assets/n01-two-node-fabric.svg)](assets/n01-two-node-fabric.svg)

<figcaption>贯穿本专题的教学系统。数值是各有向链路假定可提供的有效载荷带宽，不是某款产品的标称速率。每台机器上的两张卡共用 NIC 的 PCIe 分支及网络端口。</figcaption>

</figure>

| 连接或资源 | 本例假定的单方向有效载荷带宽 |
| --- | ---: |
| 同机两卡之间的专用 Scale-up 链路 | 100 GiB/s |
| 每张加速卡连接 PCIe Switch 的分支 | 50 GiB/s |
| 每张 NIC 连接 PCIe Switch 的分支 | 50 GiB/s（同机两卡共享） |
| 每张 NIC 至外部交换机的网络链路 | 25 GiB/s（同机两卡共享） |

上述链路全双工，两个方向各有标出的容量。为后面的简单计算，假定交换节点内部、端点存储服务及在途事务窗口都有足够能力，无其他业务竞争。

这里的两种通信路径承担着不同职责。

- A0 需要 A1 中的数据时，可以采用机内加速器互连，不占用 NIC 的网络端口。
- B0 需要 A1 中的数据时，本例没有 A1 至 B0 的专用加速器链路，必须使用两台机器的 NIC 及外部网络。

前一种专用互连服务于紧密协作的加速器域，称为 Scale-up Fabric。后一种将多个计算节点或协作域连接起来，以扩展整个系统规模，称为 Scale-out Fabric。

这不是按机箱划分的定义。同一个 Scale-up 域可以跨多个计算托盘，Scale-out 交换机也可以位于同一个机架。两者的区别在于系统组织、通信需求和提供的访问契约，而不是网线材质或协议名称。

相关的机内对端访问及交换机制见[加速器之间的内存访问](../11-scale-up/k01-peer-memory-access.md)和[多加速器互连的交换结构](../11-scale-up/k02-scale-up-fabric.md)。

## A1 的结果怎样经过 NIC 到达 B0？ {#gpu-path}

回到最初的 4 MiB 数据。它已经保存在 A1 的本地缓冲区 src 中。B0 分配了同样大小的目的缓冲区 dst。

为了固定端点的行为，这里假设网络两端采用支持可靠连接写操作的 RDMA 网卡（RNIC），网络连接已准备好。每种实现分别为 NIC 实际读取的源缓冲、网络写入的目标缓冲建立合法的 DMA 映射与 RDMA 注册授权。比较两种实现同一通信任务的方法。

### 第一种：先搬进主机内存，再发到远端

如果 RNIC 不能直接访问 GPU 的设备内存，我们可以在两台机器的主机内存中分别准备一个 4 MiB 的中转缓冲。

A1 的 DMA 引擎先把 src 写入 A 的中转缓冲。通信软件等待这份数据可被 NIC 读取后，安排发送。NIC A DMA 读取该缓冲，经过外部网络发送数据。

NIC B 将数据写入 B 的中转缓冲。确认这块缓冲可供后续搬运后，B 的软件再提交主机到 B0 的拷贝。B0 的拷贝引擎读取中转数据，写入 dst。

这是主机内存中转（Host Staging）。即使 CPU 没有逐字节搬运载荷，数据依然经过了主机内存、PCIe Switch 上行及主机的 I/O 访问路径。

### 第二种：让网卡直接读写加速器内存

如果 A1 和 B0 都能够为各自的 RNIC 提供合法的 PCIe 对端内存资源，那么 NIC 可以直接访问这些缓冲区。

A 的软件向 NIC A 提交写操作。NIC A 发出 PCIe Memory Read 请求，经 PCIe Switch 读取 A1 的 src。A1 按对应的 PCIe 访问契约返回带数据的 Completion，载荷由 Switch 转发到 NIC A。

NIC A 把读取到的数据组织为网络报文。NIC B 收到属于本次操作的数据，完成适用的协议与权限检查，再产生 PCIe Memory Write，将数据经本地 Switch 写入 B0 的目标内存。

PCIe 读请求、读返回、网络报文及远端 PCIe 写事务不是在不同网络中原样转发同一个包。它们分别属于各自的接口和协议，NIC 在其中建立数据及操作状态的对应关系。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="主机中转与直接访问加速器内存的路径对照" markdown="1">

[![在主机中转中两端载荷都经过主机缓冲；在直接路径中，源 NIC 经本地 PCIe Switch 读取源加速器，远端 NIC 经本地 PCIe Switch 写目标加速器。](assets/n01-staged-vs-direct.svg)](assets/n01-staged-vs-direct.svg)

<figcaption>同一份 4 MiB 网络载荷的两种路径。箭头跟踪载荷而不是所有请求；直接路径假设允许 PCIe Switch 的本地 P2P 转发。</figcaption>

</figure>

可以对两条路径逐段记账。只统计这 4 MiB 应用载荷，不统计报头、读请求、描述符、完成通知及其他流量。

| 统计对象 | 双端主机中转 | 双端 PCIe P2P 直达 |
| --- | ---: | ---: |
| A 端 PCIe 链路载荷工作量 | 4 MiB × 4 跳 = 16 MiB·hop | 4 MiB × 2 跳 = 8 MiB·hop |
| B 端 PCIe 链路载荷工作量 | 16 MiB·hop | 8 MiB·hop |
| 每台主机 PCIe Switch 上行：朝主机方向／离开主机方向 | 各 4 MiB | 各 0 |
| 每台主机中转缓冲的逻辑写入／读取 | 各 4 MiB | 各 0 |
| 两段外部网络链路 | 各 4 MiB，合计 8 MiB·hop | 相同 |

其中 hop 是一段物理连接上的载荷传输。把 4 MiB 通过两段网络链路并不意味着 A 向 B 发送了 8 MiB 的业务数据，而是产生了 8 MiB·hop 的链路工作量。

中转缓冲的逻辑读写量也不等于 DRAM 控制器实测流量。主机 Cache、I/O 一致性机制等可能改变实际访存路径。

直接路径节省了本例中的主机内存中转和 PCIe 上行载荷。它并不提高网络口的线速，也不能仅凭减少的搬运次数推出实际通信时间减半。

### 连线存在，为什么还不能直接使用这条路径？

NIC 能够在 PCIe 上发出读写事务，但必须知道目标设备的合法 DMA 地址。GPU 程序中的 src 指针本身不一定是 NIC 可使用的地址。

实现直接访问至少需要下列条件：

| 条件 | 在本例中意味着什么 |
| --- | --- |
| 设备能力 | GPU 提供受支持的对端内存资源，NIC 能对其 DMA 读写 |
| 平台路径 | PCIe 桥窗口、P2P 转发及访问控制策略允许对应事务 |
| 内存授权 | 两端驱动建立合法的设备访问映射，RDMA 内存注册及权限有效 |
| 生命周期 | 从任务提交至相关访问全部结束，缓冲及映射保持有效 |
| 同步 | NIC 读取前源数据已可见；GPU 消费前收到的目标数据已可见 |

NVIDIA GPUDirect RDMA 是这一机制的一个实际实现。它在受支持的 PCIe 平台上提供第三方设备与 GPU 内存之间的数据交换。对于其他 NPU，同样需要核对设备和驱动提供的对端访存能力。

具体的 BAR、DMA 地址、RDMA 注册和平台限制，参见[网卡怎样直接访问加速器中的内存？](../13-rdma/m05-gpu-direct-rdma.md)及[设备 DMA 和 P2P](../09-pcie/i07-pcie-device-dma-and-p2p.md)。

注意，如果设备直达路径不成立，软件才可能选择主存中转等其他实现。PCIe Switch 不会自行把不支持的对端访问变成主存拷贝任务。

## 数据到达网卡，意味着计算任务可以继续吗？ {#completion}

本例是一笔从 A1.src 到 B0.dst 的跨节点写操作。CPU 或相应的通信运行时负责准备缓冲、连接、队列及权限。NIC 负责网络传输及相应的数据搬运。

但是，对发送端和接收端而言，完成有不同含义。

| 观察到的事件 | 本例为什么需要它 |
| --- | --- |
| A1 的计算生产者完成，满足 NIC 访问的可见性条件 | NIC A 才能读取完整的源数据 |
| 发送端成功提交 RDMA 工作 | NIC 可以接受并执行该工作，尚不表示数据交付 |
| A 的成功发送完成记录 | 按发送操作契约回收相应资源、复用源缓冲 |
| B 的目标更新及接收侧交接完成 | 根据采用的机制获知本次数据已经交付 |
| B0 的消费者获得依赖满足与设备内存可见性保证 | B0 才能用 dst 继续计算 |

普通 RDMA Write 不必在目标侧产生接收 CQE（Completion Queue Entry，完成队列记录）。若 B0 要依赖这批数据启动计算，软件需要选用适用的通知及内存同步机制，例如支持的 Write with Immediate 配合预置接收资源，再完成 GPU 的消费者交接。

网络确认、源端操作完成、目标端可观察的数据及目标计算完成不能互相替代。即使网络上的数据已可靠交付，也不等于某个正在运行的 GPU kernel 可以无条件观察全部新值。

参见[RDMA 操作、完成与可见性](../13-rdma/m02-rdma-operations-completion.md)和 [GPUDirect RDMA 的同步与内存顺序说明](https://docs.nvidia.com/cuda/gpudirect-rdma/)。主机控制工作并不会随着载荷绕过主存而消失。

## 网卡装在哪里，为什么会影响传输？ {#numa-affinity}

刚才的服务器只有一个 CPU，一张 NIC 可通过共同的 PCIe Switch 服务两张加速卡。现在考虑一台双路服务器：有两个 CPU Socket，各自连接一组内存和 PCIe 根复合体。

假设每个 CPU 附近各有一张 GPU 和一张 NIC。观察 GPU0 的一块数据在选择 NIC0 或 NIC1 时，候选物理路径有何不同。

<figure class="micro-diagram" style="max-width:920px; margin:1.2rem auto" tabindex="0" aria-label="双路服务器中的 NUMA 和 NIC 位置" markdown="1">

[![两颗 CPU 各有本地内存和 PCIe 根复合体，分别连接 GPU0/NIC0 和 GPU1/NIC1。GPU0 到 NIC0 的近端候选路径与跨两颗 CPU I/O 域到 NIC1 的候选路径不同。](assets/n01-numa-affinity.svg)](assets/n01-numa-affinity.svg)

<figcaption>同一机器内也可能存在不同的局部性。本图假设每个 Socket 对应一个 NUMA 节点，表示候选连接关系；跨根复合体 P2P 是否可用、具体怎样转发以及性能，均需平台验证。</figcaption>

</figure>

如果 GPU0 和 NIC0 能在同一个 PCIe Switch 中转发对端事务，数据可以在两条设备分支间交换。GPU0 与 NIC1 分属不同 I/O 域时，它们之间就没有这样的局部转发路径。

即使平台支持跨域直接访问，载荷也可能需要经过额外的主机桥及 CPU 间互连，和其他访问竞争。如果不支持，则需要重新选择 NIC、显式中转等方案。

经 Root Complex 转发并不表示 CPU 核心执行了一次复制，也不表示载荷一定经过主机 DRAM。只有实际把载荷写到主机缓冲再读出，才是前面所说的主存中转。

双路服务器通常具有非均匀内存访问（Non-Uniform Memory Access，NUMA）架构。CPU 访问近端和远端内存所经过的物理资源不同，访问性能也可能不同。操作系统还可以把局部性进一步划分为多个 NUMA 节点，不能简单假定一个 Socket 就是一个 NUMA 节点。

当通信需要主存中转时，缓冲的物理页位于哪个 NUMA 节点也很重要。如果 GPU0 先写入远端内存，搬运可能会使用 CPU 间互连。将通信线程绑定到近端 CPU，并不会自动迁移已经分配的物理页。

参见[多通道与 NUMA 内存系统](../../storage-v2/10-system-integration/j02-multichannel-and-numa.md)。

因此设备亲和性（Affinity）不是单纯让 CPU 线程和 GPU 的编号一致。实际需要同时选择并检查以下关系：

| 放置对象 | 为什么需要考虑 |
| --- | --- |
| 通信线程、提交及完成处理 CPU | 会影响队列操作、软件进度和控制流量 |
| 实际的主机缓冲及描述符所在内存 | 影响主机访存及中转时的载荷路径 |
| 加速器与 NIC 的 PCIe 拓扑 | 决定可能使用的直接数据路径和共享上行资源 |
| NIC 的具体网络端口及外部连接 | 决定接入哪张交换机或网络平面 |

GPU0 使用 NIC0 也不一定总是最优。如果 NIC0 已很忙，而 NIC1 有可用出口，运行时可能选择另一条路径。但必须把改变后的机内流量和网络流量一同计算，不能只看网口是否空闲。

## 两种 Fabric 能不能协同搬运同一份数据？ {#fabric-cooperation}

考虑另一种系统：GPU0 的网络目标更适合通过 NIC1 到达，但 GPU0 与 NIC1 之间的直接 PCIe 路径代价较高或不可用。

如果 GPU0 能经独立的 Scale-up 互连把数据交给 GPU1，且 GPU1 能直接与 NIC1 交换数据，软件可以建立另一条数据路径。

1. GPU0 经 Scale-up Fabric 把数据搬到 GPU1 的合法中转缓冲。
2. 满足缓冲的生产者与消费者交接条件后，由 NIC1 读取 GPU1 中的数据。
3. NIC1 通过 Scale-out Fabric 把数据发送到远端。

这不是让 Scale-up 交换机自动理解外部网络地址。软件或设备侧的通信机制必须安排两段操作及中间的数据交接。

NVIDIA NCCL 2.12 的 PXN（PCI × NVLink）已经采用类似机制，通过 NVLink 将数据送至靠近候选 NIC 的中转 GPU，再经 PCIe 使用该 NIC。这可以绕开某些跨 CPU 的 I/O 路径，或帮助匹配外部网络路径。

代价是占用了额外的 GPU 缓冲、存储带宽、Scale-up 链路和同步资源。选择这条路径的收益取决于原路径的瓶颈与实际并发需求，而不是凭空增加了节点的网络带宽。

参见 NVIDIA [NCCL 2.12 的 PXN 机制](https://developer.nvidia.com/blog/doubling-all2all-performance-with-nvidia-collective-communication-library-2-12/)。

## 两张卡一起发，节点出口能提供多少带宽？ {#shared-egress}

回到最初的双加速卡服务器 A，其 A0 和 A1 各有一条 50 GiB/s 的 PCIe 分支，能够通过本地 Switch 到达同一张 NIC。

如果只看 GPU 侧，似乎有 50 + 50 = 100 GiB/s 的传送能力。但是两个流都必须再经过同一条 NIC 的 PCIe 分支和同一网络发送口。

假设采用允许本地 P2P 转发的直接路径，比较两种网络发送任务：

| 发送任务 | 两张 GPU 的分支（分别） | NIC PCIe 分支朝 NIC 方向 | NIC 网络发送口 |
| --- | --- | ---: | ---: |
| 只有 A1 向 B0 发送 4 MiB | 0、4 MiB | 4 MiB | 4 MiB |
| A0 向 B1、A1 向 B0 各发送 4 MiB | 4、4 MiB | 8 MiB | 8 MiB |

第二种任务并没有增加物理出口。假定两个流都向 A 的网络发送口注入数据，NIC 必须在共享的发送资源上调度它们。

按照此前给定的带宽，第二种任务的共享 NIC PCIe 分支至少需要 8 MiB ÷ 50 GiB/s = 156.25 µs 的业务载荷占用；而外部网络发送口至少需要：

**8 MiB ÷ 25 GiB/s = 312.5 µs**

只有一张卡发送时，网络发送口的下界为 4 MiB ÷ 25 GiB/s = 156.25 µs。这里 1 GiB = 1024 MiB；两种数据量的占用时间可以直接复算。

在第二种任务中，两张卡可以同时提交工作，也可能同时传送部分数据，但它们仍共用同一方向的 25 GiB/s 出口。若同时均分且没有其他瓶颈，每张卡的平均有效带宽才是 12.5 GiB/s。

如果 B 同时向 A 返回另一批数据，全双工链路允许反向具有自己的容量。不能把两条方向的带宽相加，作为 A 向 B 的发送能力。

312.5 µs 只是这批数据占用最紧资源推出的理想完成时间下界。实际时间还包括启动、队列、协议处理、分块推进和消费同步等开销；这些过程也可能相互重叠，不能把各段占用时间简单相加。

特别注意，表中的 GiB/s 是教学假设的有效载荷带宽。真实 200 Gb/s 网络口的十进制速率换算为 25 GB/s，约 23.28 GiB/s，实际应用载荷吞吐还要扣除相应协议开销。见[链路速率与有效吞吐](../01-foundations/a05-link-metrics.md)。

如果希望提高节点对外的总带宽，可以增加独立 NIC 及网络出口。但还要确认新 NIC 不会被同一个 PCIe 上行、外部交换机上行口或存储服务能力所限制。仅增加网络端口的标称速率并不能解决其他位置的瓶颈。

## 真实的服务器怎样组织这些连接？ {#real-systems}

[NVIDIA DGX H100/H200 的官方用户指南](https://docs.nvidia.com/dgx/dgxh100-user-guide/introduction-to-dgxh100.html)给出了具体的服务器连接组成、系统拓扑和 GPU 到网络端口的亲和性关系。

| DGX H100/H200 的组件 | 系统中的职责 |
| --- | --- |
| 两颗 Intel Xeon 8480C CPU 与主机内存 | 主机计算以及设备与系统资源管理 |
| 八颗 H100/H200 GPU 和四颗 NVSwitch | 八颗 GPU 的紧耦合通信 |
| PCIe 交换结构与八个单端口 ConnectX-7 集群网卡 | GPU 至网络的节点内访问及节点间通信 |
| 额外的存储、带内管理网卡及带外 BMC 管理接口 | 系统服务与管理，不等同于 GPU 集群通信出口 |

这里采用了很多 NIC，而不是让八颗 GPU 全部通过一张卡通信。集群网络的八个 400 Gb/s 链路使用四个 OSFP 连接器。物理连接器的数量不必等于独立网络链路的数量。

假设八个集群链路全部以 400 Gb/s 工作，从每个链路只取同一个方向的标称网络速率，八个出口合计为：

**8 × 400 Gb/s = 3.2 Tb/s = 400 GB/s。**

这是该网络边界的同向名义容量，不是八颗 GPU 的应用通信吞吐，更不是将 GPU 内存带宽、NVLink 带宽及集群网卡带宽相加的结果。

还必须检查 GPU 到各 NIC 的 PCIe 连接。官方指南的 GPU 与 OSFP 端口映射表显示了实际的 GPU、NIC 和 CPU 位置关系。例如 GPU0 对应 OSFP4P2、CPU0，GPU7 对应 OSFP1P1、CPU1。不能凭机箱外部端口的排列顺序推断实际设备亲和性。

另一种系统是 DGX GB200 NVL72。[官方网络说明](https://docs.nvidia.com/dgx/dgxgb200-user-guide/networking.html)将机架内的 72 GPU 组织为 NVLink Scale-up 域，并使用 InfiniBand 连接不同机架的计算网络。它再次说明，Scale-up 域不一定止于单个服务器机箱。

上述两款产品使用的具体设备和连接方式不是所有计算系统的必要条件。有的加速器会在芯片内集成网络控制器，以自身的存储系统和片上互连提供数据，而不需要离散 PCIe NIC。分析方法仍然相同：找出数据源、目标、端点、连接路径、共享资源与完成条件。

## 从节点走向集群 {#next}

我们现在能够把一次跨节点通信分解为三段：源节点内部的搬运、外部网络中的转发，以及目标节点内部的搬运。

分析时先确定源数据和消费者在哪里，然后沿实际可用路径找出每个方向的容量。还需要知道多个数据流在何处共享资源，以及何时跨过数据可用的完成边界。

下一篇[《怎样把大量计算节点连接成一个集群？》](n02-cluster-fabric-topology.md)将把这里的两台服务器扩展成多台，并增加机架及多级交换节点。届时需要回答：同一个节点的出口即使很快，为什么流量送往不同机架时，实际可用带宽仍可能完全不同？

返回[集群与机架级 Scale-out 架构导读](README.md)。

## 相关阅读与参考资料

- [DMA 任务与地址生成](../../microarchitecture-v2/05-data-movement/e01-dma-task-and-address-generation.md)：硬件搬运任务怎样取得地址、长度并生成访问请求。
- [设备内存映射](../../compiler-runtime/05-device-driver/e02-device-memory-mapping.md)：软件怎样维护设备可访问资源及其生命周期。
- Linux，[PCI Peer-to-Peer DMA Support](https://docs.kernel.org/driver-api/pci/p2pdma.html)：PCIe 对端 DMA 的可达性、提供者与驱动协作；NVIDIA，[GPUDirect RDMA](https://docs.nvidia.com/cuda/gpudirect-rdma/)：经典 PCIe 路径的平台条件及同步约束。
- NVIDIA，[DGX H100/H200 User Guide](https://docs.nvidia.com/dgx/dgxh100-user-guide/introduction-to-dgxh100.html)：实际组件、拓扑与 GPU 对 NIC 关系；[DGX GB Rack Scale Networking](https://docs.nvidia.com/dgx/dgxgb200-user-guide/networking.html)：机架级专用互连及外部网络的职责。
- 既有 Wiki：[集合通信库、NIC 放置与系统拓扑](../../interconnect/NETWORK/06-system-integration/libraries-and-nic-placement.md)、[四张 GPU 做一次 AllReduce，哪个出口最忙？](../../interconnect/SCALEUP/04-software-and-collectives/four-gpu-allreduce-egress.md)。本文继承后者的两机四卡与带宽算例，并明确增加 NIC 侧共享 PCIe 分支。
