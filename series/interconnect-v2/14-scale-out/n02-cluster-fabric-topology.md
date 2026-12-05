# 怎样把大量计算节点连接成一个集群？

在[上一篇](n01-node-communication-path.md)中，我们用一台网络交换机连接了两台计算服务器。每台服务器有两张加速卡和一张网卡（NIC）。A1 的 4 MiB 结果可以经过两端 NIC，到达 B0 的内存。

如果只有两台服务器，这样的连接很简单。现在要增加更多计算节点。如果一台交换机的端口用完了，怎样继续增加服务器？如果所有服务器都想把数据发到另一组服务器，又需要多大的网络容量？

本篇从部署一个机架开始，逐步将网络扩展到多级交换结构，再讨论真实计算集群的多轨、多平面及功能网络。

## 怎样连接同一个机架内的计算节点？ {#rack-leaf}

机架（Rack）是安装服务器、交换机等设备的物理单元。计算节点（Node）是本例中独立运行、拥有本地计算和网络资源的一台服务器。在其他系统中，一个计算节点也可能对应一个计算托盘。

我们先在机架 0 中放置 A、C、D、E 四台服务器。每台仍采用上一篇的双加速卡结构，GPU 之间由独立的 Scale-up 互连连接，两张 GPU 共享一张连接外部网络的 NIC。

四张 NIC 分别通过一条链路连接到机架中的交换机 L0。

<figure class="micro-diagram" style="max-width:880px; margin:1.2rem auto" tabindex="0" aria-label="机架内四台计算服务器接入同一交换机" markdown="1">

[![机架 0 中 A、C、D、E 各有一张 NIC，连接同一交换机 L0。A1 的数据经过 NIC A、L0、NIC C 到达节点 C。](assets/n02-rack-leaf.svg)](assets/n02-rack-leaf.svg)

<figcaption>每条网络连接假定两个方向各可提供 25 GiB/s 的有效载荷带宽。绿色强调从 A1 经节点出口到节点 C 的路径，未进入其他机架；省略 C 内部至目标加速器的后续搬运。</figcaption>

</figure>

这台为机架中的计算节点提供网络接入的交换机，经常称为 Top-of-Rack（ToR）交换机。它通常放在机架内，但不要求安装在真正的顶部。

从网络拓扑观察，直接连接计算节点的交换机称为 Leaf（叶交换机）。本例的 L0 同时是 ToR 和 Leaf。实际也可以让一台 Leaf 服务相邻多个机架，或者让一台服务器连接不同 Leaf。

如果 A1 需要向 C0 发送数据，源数据先经过 A 的本地 PCIe 路径，进入 NIC A；然后由 L0 转发至 NIC C，再由 C 的内部路径写入 C0 的内存。

这里有两段外部网络链路：NIC A 到 L0，L0 到 NIC C。L0 只需要在自身的端口之间转发，不需要经过上级交换机。

机架并不一定就是一个完整的 Scale-up 域。虽然这四台服务器放在同一个机架，本例中每台服务器的两张 GPU 才构成独立的紧耦合域。不同服务器之间仍通过 Scale-out 网络通信。

## 一台 Leaf 的端口不够了怎么办？ {#leaf-spine}

现在把原来的服务器 B 和另外三台服务器 F、G、H 放到机架 1，使用 Leaf L1 接入网络。

如果只用一条链路把 L0 和 L1 连接起来，A 到 B 就可以通信。但机架 0 的四个节点都可能同时向机架 1 发送数据。一条 25 GiB/s 链路就成了整个机架的共享出口。

如果有十个机架，还需要在各 Leaf 之间铺设更多连接。用完全直连的方式，十台 Leaf 每台需要连接其他九台；增加机架时，已有的 Leaf 也需要新增端口。

另一种办法是增加专门连接 Leaf 的交换节点。它本身不需要连接计算服务器，而是负责不同 Leaf 之间的转发。这种网络中的上层交换机通常称为 Spine（脊交换机）。

先增加一个 Spine，再为了获得第二条路径，增加另一个 Spine。让每个 Leaf 都连接到两台 Spine。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="两机架通过两台 Spine 连接的 Leaf-Spine 网络" markdown="1">

[![机架 0 和机架 1 各有四个服务器与一台 Leaf；每台 Leaf 都与 S0 和 S1 相连；A 到 B 经 L0、S0、L1，还有经 S1 的备选路径。](assets/n02-leaf-spine.svg)](assets/n02-leaf-spine.svg)

<figcaption>每段连接都为全双工，假定每个方向的有效载荷容量为 25 GiB/s。每台 Leaf 的四条下行合计 100 GiB/s，两条上行合计 50 GiB/s。</figcaption>

</figure>

现在，A 要把数据发送到 B，可以经过以下路径之一：

- NIC A → L0 → S0 → L1 → NIC B；
- NIC A → L0 → S1 → L1 → NIC B。

两条路径不需要任何中间计算节点接收、再从主机内存中转发数据。中间交换机依据相应的网络转发状态选择输出接口。

Leaf-Spine 描述了网络的连接结构。它有两类物理交换层，但一笔跨 Leaf 通信会经历三次交换处理：源 Leaf、Spine、目的 Leaf。

[多级交换架构](../02-switching-architecture/b05-multistage-fabrics.md)已经解释过，Clos 网络将大型交换结构组织为多个相互连接的交换级。上述 Leaf-Spine 是常见的折叠 Clos（Folded Clos）形式，并不要求交换机按图中的上下方向实际摆放。

### 哪些通信需要使用上层交换机？

仍跟踪 A1 的 4 MiB 数据，只改变目标加速器的位置。

| 目标位置 | 外部网络路径 | 外部载荷工作量 |
| --- | --- | ---: |
| 本服务器的 A0 | 不使用外部网络，使用机内互连 | 0 |
| 同机架的 C0 | NIC A → L0 → NIC C | 4 MiB × 2 = 8 MiB·hop |
| 另一机架的 B0 | NIC A → L0 → S0 → L1 → NIC B | 4 MiB × 4 = 16 MiB·hop |

本表仅统计外部网络上的有效载荷，不计节点内 PCIe、协议报头、控制和重传流量。从应用角度看，每种情况都只传送了一份 4 MiB 数据。

同机架的节点不一定连接同一台 Leaf，跨机架节点也可能连接同一台 Leaf。上表的区别来自实际拓扑，不是机架间的物理距离本身。

## Spine 增加了路径，带宽也能一起增加吗？ {#port-budget}

先不考虑报文怎样被分散到两条路径，观察机架 0 的物理连接。四张 NIC 都向外发送时，四个接入端口的单向容量合计为：

**4 × 25 GiB/s = 100 GiB/s**

但 L0 只有两条上层连接，可以提供的单向上行容量为：

**2 × 25 GiB/s = 50 GiB/s**

因此，如果四台服务器都有足够的数据要发送到机架 1，这些数据必须共用 50 GiB/s 的上行容量。

这种接入容量高于向上汇聚容量的结构称为超订阅（Oversubscription）。本文使用“下行端口所连接端点的最大注入容量 : 上行容量”这一收敛比口径。

| L0 的配置 | 接入端口合计 | 上层连接合计 | 收敛比 |
| --- | ---: | ---: | ---: |
| 一个 25 GiB/s 上行口 | 100 GiB/s | 25 GiB/s | 4:1 |
| 两个 25 GiB/s 上行口 | 100 GiB/s | 50 GiB/s | 2:1 |
| 两个 50 GiB/s 上行口 | 100 GiB/s | 100 GiB/s | 1:1 |
| 四个 25 GiB/s 上行口 | 100 GiB/s | 100 GiB/s | 1:1 |

上面最后两种是备选设计，不是同时加入原来的两条连接。它们还要求相应的物理端口、链路模式、Spine 接入与交换资源能够提供表中的容量。

若传送的数据大多留在同一台 Leaf 下，2:1 不代表每台服务器只能得到一半带宽。只有实际需要越过上层连接的流量，才会与其他此类流量竞争上层资源。

### 把端口数量也算进去

假设采购的教学用交换机都拥有八个相同容量的网络端口。原来的两叶两脊设计中，每台 Leaf 使用了六个端口，每台 Spine 使用了两个端口。

增加两个机架时，每台 Spine 再新增两个连接，就可以接入新的两台 Leaf。而原来的 Leaf 不需要增加通往它们的直接连接。

若采用四个同速上行口，Leaf 的八个端口将全部用于四下行、四上行。可以让四条上行各接一台 Spine，也可以给两台 Spine 各配置两条连接。后者要求有适当的并行链路转发或聚合机制。

二者的上行容量相同，但交换机数量、可连接的其他 Leaf 数量及共享资源不同。多条链路连到同一颗 Spine，也不等于拥有同样数量的独立交换节点。

若一台交换机的端口具有不同的速率或者可以拆分（Breakout），必须先确认拆分后的链路数量、速率和总容量，再做这张端口分配表。

厂商宣称的端口交换容量通常还需要核对是否包含收发两个方向。一个全双工端口只占用一个本地物理端口，却有两个不同方向的传输资源。不能用双向合计的数字作为机架的单向发送容量。

## 截面容量和单节点带宽有什么不同？ {#cut-capacity}

回到两机架、两 Spine 的 2:1 原始设计。现在四台机架 0 的服务器同时向机架 1 的四台服务器发送数据。

尝试把整个系统划成两组：一组包括机架 0 的服务器与 L0，另一组包括机架 1 的服务器、L1 和两台 Spine。

在图中，这个切面只经过 L0→S0、L0→S1 两条上层连接。无论怎样选择网络路径，从机架 0 发往机架 1 的数据最终都需要跨过这个切面。

我们可以得到以下约束：

| 观察边界 | 机架 0 → 机架 1 方向的容量上界 |
| --- | ---: |
| 源端四张 NIC 的发送口 | 100 GiB/s |
| L0 的两条上行 | 50 GiB/s |
| 两台 Spine 到 L1 的连接 | 50 GiB/s |
| 目标四张 NIC 的接收口 | 100 GiB/s |

因此，这组通信的总有效载荷吞吐上界至多为 50 GiB/s。计算这批单向流量时，不应将源侧加上线缆另一端的同一份流量，也不应再加上反向容量。

这里 50 GiB/s 是一个给定划分下的有向截面容量。严格讨论一个拓扑的等分截面带宽（Bisection Bandwidth）时，需要研究将端点等分成两组的合法切分，取最小的跨割容量。不能用任意选取的一个截面替代全局最小值。

例如四张卡各从不同服务器发送 4 MiB，本次共需要跨过这个切面 16 MiB。只考虑此处的共享容量，理论完成时间至少为：

**16 MiB ÷ 50 GiB/s = 312.5 µs。**

这里仍采用上一篇的有效载荷带宽假设。它不是实测延迟，不包含传播、分块、队列、端点处理或同步所产生的额外约束。

如果四台服务器发送的目的都是 B，那么 NIC B 的单向接收能力只有 25 GiB/s。即使整个机架拥有 50 GiB/s 的可用截面容量，这组特定通信也不能超过这个目标出口。

### 有两条路径，流量一定会均分吗？

物理拓扑只表明 L0 可以经 S0 或 S1 到达 L1。软件和设备还需要建立实际可用的转发状态，并选择使用哪些路径。

例如在支持等价多路径（Equal-Cost Multi-Path，ECMP）的路由式 Ethernet 网络中，多个流可以被分散到不同上行。常见实现按照流的字段进行散列，使同一流通常保持在某条路径上。

但四个流也可能都被映射到 S0。此时 S1 即使空闲，也不会自动为 S0 上的流传送数据。这组通信能利用的共享上行就只有 25 GiB/s。

InfiniBand 的转发由子网配置及相应路由机制建立；是否支持、启用并成功利用多路径，也需要检查具体实现。不能把 Ethernet IP 的 ECMP 机制直接套到所有 InfiniBand Fabric。

物理连接、路由可达性和实际流量分配是三个不同层次。Ethernet 若采用二层转发，还要处理可能的环路。本文示意的是具备适用路由的可用路径，而不假设将交换机接成环就能自动利用全部链路。

参见[分组路由](../03-routing-and-flow-control/c01-routing.md)、[IP 路由与 ECMP](../12-system-networking/l03-ip-routing.md)和[InfiniBand Fabric](../13-rdma/m03-infiniband-fabric.md)。

## 当上层交换机的端口也用完时怎么办？ {#fat-tree}

在两层 Leaf-Spine 结构中，每台 Spine 需要为各台 Leaf 提供连接。因此，能容纳的 Leaf 数量仍受 Spine 端口数影响。

例如每个 Spine 只有八个端口，每个 Leaf 占用其中一个，那么这一连接模式最多能接入八台 Leaf。若仍需扩大集群，可以选用更多端口的交换机，也可以增加交换层，把多个 Leaf 组织成新的局部交换组。

这时会遇到与刚才相同的问题：较高层必须提供与下方注入需求相匹配的聚合容量。否则节点数量增加了，但上层链路仍会限制跨组通信。

Fat-tree（胖树）强调的正是这一点：随着通信向上汇聚，让较高层拥有足够的组合容量。这可以通过更多交换节点和连接实现，不一定需要单条上行链路的速率越来越高。

### 一个由同速四端口交换机构成的网络

为了观察增加一层后怎样继续分配端口，我们使用一个小型标准化 Fat-tree 教学结构。它对应 Al-Fares 等人在 2008 年研究的数据中心 k 端口交换机 Fat-tree 中的 k=4 情况。

每个交换机具有四个同速端口，每个计算节点仍连接一个 25 GiB/s 网络端口。

<figure class="micro-diagram" style="max-width:1000px; margin:1.2rem auto" tabindex="0" aria-label="四端口交换机构成的三级 Fat-tree" markdown="1">

[![四个 Pod 各有两台 Edge 和两台 Aggregation，每台 Edge 接两个计算节点，每个 Aggregation 接两台 Core；四台 Core 与各 Pod 按对应端口关系连接。](assets/n02-fat-tree.svg)](assets/n02-fat-tree.svg)

<figcaption>标准 k=4 教学结构。所有物理链路同速且全双工。Pod 是网络组织单元，不要求每个 Pod 对应一个实际机架。</figcaption>

</figure>

每个 Pod 包含四台计算节点、两台 Edge（接入交换机）和两台 Aggregation（汇聚交换机）。同一个 Pod 内，两台 Edge 分别连接两台 Aggregation。

| 交换角色 | 一台交换机的四个端口怎样使用 | 整个网络的数量 |
| --- | --- | ---: |
| Edge | 2 端口接计算节点，2 端口分别接两台 Aggregation | 8 |
| Aggregation | 2 端口分别接两台 Edge，2 端口接对应组的 Core | 8 |
| Core | 4 端口分别接四个 Pod 中的对应 Aggregation | 4 |

四个 Pod 各容纳四个节点，共有 16 个计算节点。每一级的连接都能用四端口交换机实现，没有要求一台交换机直接连接所有节点。

仍检查一个 Pod：下方四个节点可以贡献 100 GiB/s，而两台 Aggregation 合计提供四条向 Core 的连接，也是 100 GiB/s。上层聚合容量因而与本组最大注入容量匹配。

当两个节点位于不同 Pod 时，一条路径经过 Edge → Aggregation → Core → Aggregation → Edge，共五次交换处理。组内通信则可以不进入 Core。

这是一种具备完整容量配平的特定 Fat-tree 构造。实际集群还需考虑布线、设备端口配置、转发及负载均衡，不是所有被称为 Fat-tree 的系统都具备相同的拓扑和性能保证。

工程中也经常把两层折叠 Clos 称作 Fat-tree。因而判断一个真实集群时，应看它的连接和容量，而不能仅依据名称推断层数或是否无阻塞。

参见 [A Scalable, Commodity Data Center Network Architecture](https://doi.org/10.1145/1402958.1402967) 和 [RFC 7938 §3.2：Clos 网络中的数据中心部署](https://www.rfc-editor.org/rfc/rfc7938.html#section-3.2)。

## 多张 NIC 应该怎样接入网络？ {#rails-planes}

目前每台计算服务器只有一个 NIC，两个 GPU 的跨节点流量共用它。我们现在扩展节点：为每台服务器再增加一个独立的 NIC 和网络端口，使 GPU0、GPU1 分别靠近 NIC0、NIC1。

一台服务器可以将两张 NIC 接入同一张计算网络，也可以将它们按不同的通信路径组织起来。

### Rail：让不同节点上对应的位置使用同一组网络资源

假设所有服务器的 NIC0 都接入一组 Leaf，所有 NIC1 都接入另一组 Leaf。两组 Leaf 可以连接同一组 Spine，以支持跨组通信。

使用多个网络接口和通信路径称为多轨（Multi-rail）。进一步按节点中对应的 NIC、端口或加速器亲和组组织接线，是一种轨道优化（Rail-optimized）的多轨设计。

如果 A.GPU0 使用 NIC0 向 B.GPU0 通信，且 A.NIC0 与 B.NIC0 都在同一台 Leaf 下，那么不需要访问 Spine。同编号接口的通信可以优先使用对应轨道，而减少上层链路上的流量。

但从 NIC0 到 NIC1 的通信，可能仍需要经过两组 Leaf 之间的上层交换资源。这种轨道优化不表示两个轨道必须是完全不互通的独立网络。

### Plane：为不同路径提供相对独立的交换资源

还可以构建两套相互独立的计算交换网络，并让 NIC0 接入 Plane 0、NIC1 接入 Plane 1。每个平面都有自己的 Leaf、Spine 及连接。

在图示的完全独立平面中，A.NIC0 不能经过交换网直接到达 B.NIC1。若需要跨平面传送，应选择可达的对端接口，或由系统另行安排数据交接；不是交换机自动跨平面转发。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="多轨连接与独立网络平面的区别" markdown="1">

[![同编号 NIC 分别接入对应 Rail 的 Leaf，轨间可以共享 Spine；另一种组织则使用两套独立 Leaf-Spine 平面，节点分别以 NIC0、NIC1 接入。](assets/n02-rails-and-planes.svg)](assets/n02-rails-and-planes.svg)

<figcaption>Rail 强调接口到网络的映射，Plane 强调交换资源的组织。图中的独立平面不共享外部交换链路，但真实系统还需确认节点内部资源是否共享，以及软件怎样选择路径。</figcaption>

</figure>

如果两张网卡各有一个 25 GiB/s 的单向网络出口，且两张卡的数据搬运能力、节点内部的 PCIe 路径和两个网络平面都有余量，那么节点的同向网络注入容量上界可以提高到：

**25 + 25 = 50 GiB/s。**

只有流量真正分配给两个端口才可能利用这个总容量。一个通信操作并不会因存在两个端口就自动拆分至两个平面；这取决于通信软件、连接资源及传输实现。

再考虑双端口 NIC 的情况。如果两个端口共用一条只能提供 25 GiB/s 的主机侧数据路径，那么即使两个端口都标为 25 GiB/s，它们也无法同时从该路径获得 50 GiB/s 的数据。

同样，两个轨道可能在 Spine 汇合，或者同一节点的 GPU 都选择了同一张 NIC。因此，多网卡、多轨和多平面需要从物理连接与实际流量映射一起分析。

前文的[NIC 亲和性](n01-node-communication-path.md#numa-affinity)仍然适用。实际部署可以记录 Rank、GPU、NIC、端口、Rail、Leaf 和 Spine 的映射关系，使每条业务流能够对应到具体的共享资源。

## 为什么集群通常不只有一张网络？ {#functional-networks}

刚才增加的两套网络都用于加速器间的数据交换。在实际集群中，还有一些通信不属于这种 GPU 到 GPU 的数据搬运。

例如一台推理服务器需要接收用户请求，从存储系统加载模型权重，向调度服务报告状态。如果这些流量和模型并行通信全部占用同一组 NIC 与交换机，就可能在物理链路和队列中发生竞争。

因此，集群通常按职责组织网络。这里先区分功能，不限定一定采用几套物理交换机。

| 网络功能 | 主要通信对象与内容 |
| --- | --- |
| 计算网络（Compute Fabric） | 计算节点、GPU/NPU 之间的中间数据、集合通信和跨节点数据交换 |
| 服务网络（Service / Front-end Network） | 用户请求、负载均衡、应用服务、控制服务与结果返回 |
| 存储网络（Storage Network） | 计算节点至存储系统的权重读取、数据集访问、Checkpoint 等 |
| 带内管理网络（In-band Management） | 操作系统已运行时的节点部署、任务管理、监控和软件服务 |
| 带外管理网络（Out-of-band Management，OOB） | BMC 和交换机等设备的独立管理接口、设备状态及远程操作 |

计算网络常被称为东西向（East-West）网络，表示集群内部的节点间通信。与外部业务、服务和存储相关的接入路径也常被归入南北向（North-South）网络。

这些方向名称是工程中的描述方式，并不是软件通信的协议保证。例如存储节点可能位于集群内部，它与计算节点的物理通信仍取决于设计的网络位置。

有的集群为计算、存储和带外管理配置不同的网络设备；有的系统让服务、存储、带内管理经过同一个物理网络，再通过 VLAN 等方式组织逻辑隔离。

逻辑隔离可以限制哪些端点和业务互通，却不自动为每类业务保留独立物理带宽。如果使用相同的端口和交换缓冲资源，流量仍可能相互影响。

带外管理用于独立于节点业务操作系统的部分管理功能，并不代表管理路径与所有业务组件、电源或其他资源都完全隔离。进一步的故障边界和恢复条件将在本专题后续讨论。

## 真实 GPU 集群怎样分配交换机端口？ {#real-superpod}

上一篇已经看到 DGX H100/H200 服务器拥有八张单端口计算网络 ConnectX-7，以及其他存储和管理接口。

把这些服务器组成集群后，首先要决定的是每个网络端口连接到哪里，怎样在多个机架之间扩展这些连接，以及为不同方向的通信预留多少容量。

### DGX H100 SuperPOD：InfiniBand 集群

NVIDIA 的 [DGX H100 SuperPOD 参考架构](https://docs.nvidia.com/dgx-superpod/reference-architecture-scalable-infrastructure-h100/latest/network-fabrics.html)使用 NDR InfiniBand 作为计算 Fabric，并将 32 个 DGX 系统的设计规模组织为一个可扩展单元（Scalable Unit，SU）。

SU 是参考架构规定的一组可复制的服务器和网络资源。这个数量不等于某个协议的地址域大小，也不等于一个物理机架能够容纳固定数量的服务器。

在一个完整的 32 节点设计单元内，每台 DGX 的八个计算网络端口分别对应八条 Rail。

同一 SU 中，各节点对应同一个 Rail 的端口接入同一组 Leaf 资源，可以在一台 Leaf 中完成同轨节点间的转发。跨 SU 或跨轨通信则可以进入 Spine 层。

官方设计表给出了以下设备和连接数量：

| 设计单元数量 | 实际 DGX 节点 | GPU 数量 | Leaf | Spine | 计算及 UFM 接线计数 | Spine–Leaf 接线计数 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 SU | 31 | 248 | 8 | 4 | 252 | 256 |
| 4 SU | 127 | 1,016 | 32 | 16 | 1,020 | 1,024 |

这是参考架构的官方计数，而非现场测量。32/128 是设计槽位规模，实际分别为 31/127 台计算节点，因为该配置让出了一台 DGX 对应的接入资源供 UFM（统一 Fabric 管理系统）连接。

例如 1 SU 有 31 × 8 = 248 个 DGX 计算连接，官方还计入 4 条 UFM 接线；256 个设计下行位置并未全部成为实际计算或管理连接。

实际部署保留管理连接和设计预留，不能简单用设计节点数替代实际计算节点数。接线计数也不能直接视为物理光模块、OSFP 笼位或独立线缆组件的数量。

### 为什么 8 台 Leaf 可以连接 4 台 Spine？

该参考设计采用 QM9700 NDR 交换机。官方[布线指南](https://docs.nvidia.com/dgx-superpod/design-guide-cabling-data-centers/latest/ndr-components.html)说明，一台 QM9700 在 32 个 OSFP 物理连接器中提供 64 个 NDR 网络端口，每个连接器承载两个端口。

对于一个完整的 SU 设计，可以用 64 个逻辑网络端口进行平衡预算：一台 Leaf 的 32 个下行位置用于节点及预留管理连接，32 个上层端口连接 Spine。

8 台 Leaf 各提供 32 个上层连接，合计 256 条。4 台 Spine 各使用 64 个端口，恰好也是 256 个对侧端口。这与官方设计的 Leaf–Spine 连接计数相符。

如果这些上层连接均以 400 Gb/s 工作，则逐条上层链路同向的名义容量之和为：

**256 × 400 Gb/s = 102.4 Tb/s。**

这个数字是 Leaf–Spine 边界上一组链路的容量之和，不是任意节点之间可获得的带宽，也不是集群最小等分割带宽。目的端接收容量、真实路由及流量是否经过上层仍需要另行分析。

如果 31 台 DGX 的八个计算端口分别按 400 Gb/s 工作，端点侧的同向名义注入容量合计为 31 × 8 × 400 Gb/s = 99.2 Tb/s。管理接口、预留位置与业务应用的实际吞吐不是这个计算中的额外 GPU 注入能力。

同一参考架构还采用独立 InfiniBand 存储网络、Ethernet 带内管理网络和带外管理网络。计算 Fabric 的上述预算不包含这些网络的端口容量。

### Ethernet 网络同样可以组织 Rail 和 Plane

[NVIDIA GB300 NVL72 AI Factory 参考架构](https://docs.nvidia.com/reference-architectures/nvl72-ai-factory/network-logical-architecture)是另一种以 Spectrum-X Ethernet 组织计算网络的公开例子。

一个 GB300 NVL72 机架包括 18 个计算托盘、72 张 GPU；机架内部采用 NVLink 专用互连。参考架构中每个计算托盘的四个 ConnectX-8 NIC 分别关联计算端点，采用每 NIC 800 Gb/s 的容量组织两条 400 Gb/s 网络连接。

计算网络配置两个平面，每个平面包含四条 Rail。不同托盘中对应的加速器和端口可以连接到对应的 Rail。这里一个 Rail 并不等于一个平面，而是平面内部的接线分组。

每个托盘的八条 400 Gb/s 连接，同向名义容量合计为 3,200 Gb/s，即 400 GB/s。两个平面仍可能共享同一 NIC 的内部资源、主机资源或物理连接器，不能单凭双平面得到两倍的应用吞吐或无条件的故障恢复保证。

该参考架构还配置 CPU 的汇聚网络与独立管理接口，并在部分规模配置中支持融合计算和汇聚网络。它反映的是一种具体规模、用途与成本下的设计选择，而非所有 Ethernet 集群的固定组织。

上述两个实例展示了同一分析方法：先明确服务器或托盘如何提供网络端口，再根据计算域、Rail、Leaf、Spine 和功能网络逐段建立连接及容量预算。

## 从网络拓扑回到计算任务 {#next}

在本篇的两机架系统中，A 与 B 的通信经过两个 Leaf 和一个 Spine。只要改变消息的目标，实际经过的网络链路就可能完全不同。

同一张物理拓扑上，不同任务也可能产生不同的流量分布。即便每台服务器发送的数据量相同，究竟经过哪条 NIC、哪一个 Leaf、哪一段上行以及哪个目标接收口，都会影响任务完成时间。

下一篇[《同样的通信量为什么会产生不同的任务完成时间？》](n03-cluster-traffic-bottlenecks.md)将重新使用 A0、A1、B0、B1 四张加速卡构成的通信组，比较不同逻辑环顺序产生的物理流量，再结合大模型推理的通信需求，理解机架与集群网络中的真正瓶颈。

返回[集群与机架级 Scale-out 架构导读](README.md)。

## 相关阅读与参考资料

- [多级交换架构](../02-switching-architecture/b05-multistage-fabrics.md)：Clos、Fat-tree、非阻塞的条件与截面容量。
- [多卡集合通信的数据究竟经过哪些物理链路？](../11-scale-up/k04-accelerator-collective-paths.md)：逻辑通信与真实链路工作量的区别。
- IETF，[RFC 7938: Use of BGP for Routing in Large-Scale Data Centers](https://www.rfc-editor.org/rfc/rfc7938.html)：Clos 网络在大规模路由式数据中心的部署、并行链路及路径选择。
- Al-Fares、Loukissas、Vahdat，[A Scalable, Commodity Data Center Network Architecture](https://cseweb.ucsd.edu/~vahdat/papers/sigcomm08.pdf)，SIGCOMM 2008：基于等速 k 端口交换机的 Fat-tree 构造。
- NVIDIA，[DGX H100 SuperPOD: Key Components](https://docs.nvidia.com/dgx-superpod/reference-architecture-scalable-infrastructure-h100/latest/dgx-superpod-components.html)、[Network Fabrics](https://docs.nvidia.com/dgx-superpod/reference-architecture-scalable-infrastructure-h100/latest/network-fabrics.html)、[NDR Components](https://docs.nvidia.com/dgx-superpod/design-guide-cabling-data-centers/latest/ndr-components.html)：SU 规模、端口、网络分工及实际接线计数。
- NVIDIA，[NVL72 AI Factory: Network Logical Architecture](https://docs.nvidia.com/reference-architectures/nvl72-ai-factory/network-logical-architecture)：GB300 NVL72 托盘与双平面的计算网络、汇聚网络和管理网络。
- 既有 Wiki：[Clos、ECMP 与多轨](../../interconnect/NETWORK/02-ethernet-and-ip/clos-ecmp-and-rails.md)、[集合通信库、NIC 放置与系统拓扑](../../interconnect/NETWORK/06-system-integration/libraries-and-nic-placement.md)、[拓扑与带宽](../../interconnect/SCALEUP/02-fabric-architecture/topology-and-bandwidth.md)。
