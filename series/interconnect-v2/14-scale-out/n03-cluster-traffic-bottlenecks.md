# 同样的通信量为什么会产生不同的任务完成时间？

在[上一篇](n02-cluster-fabric-topology.md)中，两个机架各有四台服务器，通过两台 Spine 交换机连接。每台服务器拥有两张加速卡，却只有一张 NIC 接入计算网络。

现在四张加速卡正在执行同一次张量并行计算。它们每张卡都发送相同数量的数据。如果只改变数据传给哪张卡，整个计算任务完成的时间会发生变化吗？

我们先跟踪一次完整的集合通信，找出数据实际经过的物理链路。然后观察专家并行、流水线并行及 Prefill-Decode 分离中不同的通信需求。

## 先明确四张卡位于网络中的什么位置 {#system}

回到前两篇的贯穿系统。只选取服务器 A 和 B 参与本次四卡通信，其余服务器暂时不产生流量。

A 位于机架 0，包含 A0、A1；B 位于机架 1，包含 B0、B1。每张卡有本地存储，两张同机卡具有独立的专用互连，并通过 PCIe Switch 共享本机 NIC。

| 物理连接 | 每个方向的教学有效载荷容量 |
| --- | ---: |
| 同机 GPU 之间的专用连接 | 100 GiB/s |
| 各 GPU 至本机 PCIe Switch 的独立分支 | 50 GiB/s |
| 本机 NIC 至 PCIe Switch 的共享分支 | 50 GiB/s |
| 每张 NIC 至对应 Leaf 的网络链路 | 25 GiB/s |
| 每条 Leaf–Spine 连接 | 25 GiB/s |

所有连接都按全双工建模。L0、L1 各有两条上行，分别连接 S0、S1。在两条路径都可用时，每个机架对另一个机架的指定单向截面容量上界是 50 GiB/s。

假设允许[同 PCIe Switch 的 P2P 直接访问](n01-node-communication-path.md#gpu-path)，不存在主机内存中转载荷。存储服务、交换机内部及其他资源暂时具有足够能力。我们只统计有效载荷，不计协议、控制、重传及其他任务流量。

## 每张卡发送的数据量一样，为什么出口流量不同？ {#ring-mapping}

在张量并行（Tensor Parallelism，TP）中，多张卡可能分别计算出同一组输出的部分和。要使每张卡得到完整结果，一种常见通信操作是 AllReduce（全归约）。

为追踪数据，沿用旧版四卡算例：每张卡持有一个 4 MiB 的输入向量，四张卡要对对应位置逐元素求和，并各自取得完整的和向量。

例如，向量的第一个位置在 A0、A1、B0、B1 中分别是 1、2、4、8。最终每张卡在该位置都应得到 15。这里采用不会溢出的整数加法，避免浮点计算顺序影响示例结论。

### 固定同一种环形算法

采用四 Rank 的 Ring AllReduce，将每张卡的输入分成四个 1 MiB 的块。Rank 是参与本次集合通信的逻辑身份，在本例中每个 Rank 对应一张 GPU。

前 3 步为 ReduceScatter：每张卡向后继者发送一个块，接收方加入本地对应的贡献。后 3 步为 AllGather：沿环复制已完成归约的块，使所有参与者都得到完整结果。

六步中，每个逻辑环边每步传送 1 MiB，累计传送 6 MiB。每张卡发送和接收各 6 MiB，四张卡的逻辑发送量合计为 24 MiB。

完整的环形归约过程见[多卡集合通信的数据究竟经过哪些物理链路？](../11-scale-up/k04-accelerator-collective-paths.md)。本文固定这个算法，只改变环的邻接关系及实际网络路径。

### 第一种环：让同机的两张卡相邻

逻辑环为：

**A0 → A1 → B0 → B1 → A0**

每一步，A0 向 A1 发送的块可以走同机专用互连。A1 向 B0 发送的块必须经 A 和 B 的 NIC，跨越两个机架。

同样，B0 至 B1 使用机内路径，B1 至 A0 则使用反向的跨机架路径。两条机间逻辑边占用同一个网络系统的不同方向。

每一步 A 的发送口只承担 1 MiB。六步结束，A 的 NIC 向 B 发出 6 MiB。B 的 NIC 向 A 同样发出 6 MiB。

### 第二种环：让两台机器中的卡交替排列

逻辑环改为：

**A0 → B0 → A1 → B1 → A0**

现在四条逻辑边都跨机架。每一步 A0、A1 各要向 B 发送一个 1 MiB 的块。它们的 GPU PCIe 分支独立，但后面共用 NIC A 的 PCIe 分支和网络发送口。

因此 A 的 NIC 每步需要发送 2 MiB，六步累计为 12 MiB。B 的 NIC 同样在反向发送 12 MiB。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="同机相邻和两机交替的四卡逻辑环映射" markdown="1">

[![同机相邻环的两条本地边各为 6 MiB，跨节点每方向 6 MiB；两机交替环四条边全部跨节点，每方向 12 MiB，两卡共享同一 NIC。](assets/n03-ring-mapping.svg)](assets/n03-ring-mapping.svg)

<figcaption>箭头表示六步累计的逻辑发送边及节点出口流量。每条逻辑环边均为 6 MiB，变化的是这些流量经过的物理资源。</figcaption>

</figure>

两种环中没有改变 GPU 数量、输入向量大小、算法或每张卡的逻辑发送量。改变的只是逻辑邻居所在的位置。结果却是每台机器的跨机架发送量翻了一倍。

## 怎样把逻辑数据量记到真实链路上？ {#physical-accounting}

再仔细观察一次跨机架的传送。A1 发送给 B0 的某个数据块，会经过如下连接：

A1 → PCIe Switch A → NIC A → L0 → S0 或 S1 → L1 → NIC B → PCIe Switch B → B0。

这条有效载荷路径包含四段节点内部的 PCIe 链路和四段外部网络链路。机间传送的同一份数据出现在多个物理链路的账上。

如果源和目标在同一服务器，本例会选择直接 Scale-up 连接，完全不使用这些网络链路。

### 先按方向统计端点与节点资源

为了便于比较，表中的每个数字表示所列出的每个具体方向各自承载的有效载荷，不是将两个方向相加的值。

| 六步累计的载荷 | 同机相邻环 | 两机交替环 |
| --- | ---: | ---: |
| A0→A1、B0→B1 的本地专用连接 | 各 6 MiB | 0 |
| A0、B0 各自朝本机 PCIe Switch | 0 | 各 6 MiB |
| A1、B1 各自朝本机 PCIe Switch | 各 6 MiB | 各 6 MiB |
| 本机 PCIe Switch→A0、B0 | 各 6 MiB | 各 6 MiB |
| 本机 PCIe Switch→A1、B1 | 0 | 各 6 MiB |
| A、B 各自的 Switch→NIC 共享分支 | 各 6 MiB | 各 12 MiB |
| A、B 各自的 NIC→Switch 共享分支 | 各 6 MiB | 各 12 MiB |
| A、B 各自的 NIC 网络发送口 | 各 6 MiB | 各 12 MiB |
| A、B 各自的 NIC 网络接收口 | 各 6 MiB | 各 12 MiB |

本地专用连接独立于 PCIe 分支，因此第一行的载荷无需再记入其他行。表中省略所有无载荷的本地方向。

反过来验算：同机相邻时，24 MiB 的逻辑发送量由两条本地边共 12 MiB 和两条跨机架边共 12 MiB 构成。两机交替时，全部 24 MiB 都必须经过外部网络。

如果统计链路工作量（MiB·hop），每份跨机架载荷都会经过四段外部链路。因此两种排列的外部网络工作量分别为 12 × 4 = 48 MiB·hop 和 24 × 4 = 96 MiB·hop。

再计入节点内部 PCIe 及专用连接，工作量分别为：

- 同机相邻：12 × 8 + 12 × 1 = 108 MiB·hop。
- 两机交替：24 × 8 = 192 MiB·hop。

这些总量可以帮助分析物理资源占用，但不能直接除以一条链路的带宽得到整个任务的时间。不同链路可能并行传送，上下游也可能流水推进。

### 两台 Spine 能不能分担这个出口？

在两机交替环中，A0→B0 和 A1→B1 都有 6 MiB 的跨机架载荷。

假设两条流都选择 S0，L0→S0、S0→L1 两个方向分别需要传送 12 MiB。S1 空闲。此时虽然有两个物理上行，实际上只使用了其中一个。

如果两股流能够分别经过 S0 和 S1，每条 Spine 路径上的每段链路只承载 6 MiB。但是在进入 L0 之前，两股流仍必须经过 NIC A 的同一个发送口；到达 L1 之后，也必须经过 NIC B 的同一个接收口。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="不同 Spine 路径选择下的共享 NIC 出口" markdown="1">

[![两股 A 到 B 的 6 MiB 流量可以集中通过 S0，也可以分布至 S0 和 S1；无论怎样选择，两端 NIC 的单向网络链路都承担 12 MiB。](assets/n03-spine-paths.svg)](assets/n03-spine-paths.svg)

<figcaption>只跟踪 A 至 B 的方向，反方向独立计数。两条 Spine 路径能够分担机架上行，却无法改变两端单 NIC 接入链路的载荷。</figcaption>

</figure>

这说明即使网络可提供多个路径，也只有对应的共享资源恰好位于这些路径的分支之间时，增加路径才可能解决瓶颈。

如果瓶颈位于分支之前或重新汇合之后，例如源 NIC 或目标 NIC，增加 Spine 的数量并不能改变该位置的服务能力。

## 怎样从每条链路的流量推导时间？ {#bound}

设某个物理资源的一个方向在整个任务中需要承载 V 字节有效载荷，其有效服务速率上限为 B。仅服务这批数据，就至少需要 V ÷ B 的时间。

不同资源可以同时工作，所以整个任务的完成时间至少不能小于所有必要资源中最大的 V ÷ B。这只是下界；数据依赖和动态执行还可能带来更长的时间。

| 所观察的有向资源 | 单向容量 | 同机相邻占用下界 | 两机交替占用下界 |
| --- | ---: | ---: | ---: |
| 活跃的机内专用链路 | 100 GiB/s | 6 MiB ÷ 100 = 58.594 µs | 0 |
| 活跃的独立 GPU PCIe 分支 | 50 GiB/s | 117.188 µs | 117.188 µs |
| 共享 NIC PCIe 分支 | 50 GiB/s | 117.188 µs | 234.375 µs |
| NIC 的网络发送或接收口 | 25 GiB/s | 234.375 µs | 468.750 µs |
| 单条 Spine 路径（集中单路时） | 25 GiB/s | 234.375 µs | 468.750 µs |
| 两条 Spine 路径（交替环均分时） | 各 25 GiB/s | 不采用本列分担情形 | 各 234.375 µs |

表中容量以 GiB/s 为单位，1 GiB = 1024 MiB。相邻环的 Spine 项假设每个方向的单股流固定走一条路径；交替环则比较两种分配方式。

即使交替环的两股流经不同 Spine，唯一的 NIC 仍提供最紧的资源下界。因此两种环理想完成时间分别不小于：

- 相邻环：6 MiB ÷ 25 GiB/s = 234.375 µs。
- 交替环：12 MiB ÷ 25 GiB/s = 468.750 µs。

切记，这不证明两种编排的实际时间一定恰好相差两倍。它只证明第二种编排必须让共享出口处理两倍的有效载荷。

### 哪个块迟到，会影响后面的计算吗？

例如在第一轮归约中，选择让 A0 向 B0 发送块 0。B0 必须取得该块、完成适当归约，才能在下一个逻辑阶段将相应部分和交给后继者。

在交替环中，A1 也需要使用 NIC A。如果 A1 的流量先被服务，A0 的块可能晚到 B0，进一步推迟 B0 发出的依赖数据。

这不意味着所有真实 Ring 实现都会在每一步设置全局屏障。分块、通道及本地归约可以交叠执行。但是任何依赖某个接收块的操作，都不能在对应数据满足消费条件之前进行。

当下一项计算要求获得完整 AllReduce 结果时，一个没有完成的块就可能阻止对应 rank 继续执行。整组完成则需要各参与者满足相应的完成条件，而不是取各 rank 完成时间的平均值。

## 张量并行为什么对这些路径敏感？ {#tensor-parallel}

实际 Transformer 计算中，一组张量可以有 512 个待处理位置，每个位置包含 4096 个 BF16 元素。假设这一输出需要执行全归约，则每个 Rank 的待归约向量为：

**512 × 4096 × 2 B = 4 MiB**

这正好对应前面的教学数据规模，但真实计算的数据类型和求和语义由模型及实现规定。

[张量并行与布局转换](../../compiler-runtime/09-distributed-execution/i01-tensor-parallelism.md)已经解释了部分和为何需要归约，以及不同分片布局为什么可能改用 AllGather 或 ReduceScatter。

早期 [Megatron-LM](https://arxiv.org/pdf/1909.08053) 的 Transformer 切分方案在 Attention 和 MLP 的前向处理中分别采用集合归约。其他并行布局、序列并行和算子融合可能改变通信次数、大小及方式。

当一层的后续计算依赖本次通信完成，而下一层又依赖当前层的输出时，上述网络等待可能多次进入模型的执行关键路径。

因此工程中常优先将需要频繁紧密通信的 TP 组组织在高带宽 Scale-up 域中；若必须跨节点，则要根据实际操作及路径重新计算。是否可这样放置还取决于显存、并行规模及整体任务需求。

## 为什么专家并行会使部分网络出口特别忙？ {#expert-parallel}

专家并行（Expert Parallelism，EP）与 TP 的通信需求不同。MoE 模型的不同专家分布在不同加速卡上，一个 token 需要根据路由结果被发送到对应专家。

因此每个源端并不一定向每个目标发送相同数量的数据。一次变长的 All-to-All 派发（Dispatch）可以表示为源到目标的消息矩阵，而不只是一个张量大小。

具体路由、去重和返回合并方式见[专家并行与 token 路由](../../compiler-runtime/09-distributed-execution/i03-expert-parallelism.md)。这里从已经确定的目的列表开始，观察网络资源。

### 目标分散与目标集中

利用此前扩展的八节点系统。假设机架 0 的 A、C、D、E 各有 512 份需要送至机架 1 的专家输入向量。

其中每份包含 4096 个 BF16 元素，占 8 KiB。假设每份向量独立传送，仅计有效激活载荷，不计标记、填充、复制、返回和其他业务。

每个源节点需要发送 512 × 8 KiB = 4 MiB，四个节点合计 16 MiB。下面只改变目的位置。

| 源节点 | 目标分散：发到 B、F、G、H 各节点 | 目标集中：发到 B |
| --- | ---: | ---: |
| A | 各 128 份（1 MiB） | 512 份（4 MiB） |
| C | 各 128 份（1 MiB） | 512 份（4 MiB） |
| D | 各 128 份（1 MiB） | 512 份（4 MiB） |
| E | 各 128 份（1 MiB） | 512 份（4 MiB） |
| 目标节点累计接收 | B、F、G、H 各 4 MiB | B 接收 16 MiB，其余 0 |

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="专家输入的目标分散与集中造成不同物理出口流量" markdown="1">

[![四个源节点各发送 512 份向量；均匀派发时四个目的节点各接收 512 份，集中派发时 B 单独接收 2048 份。两种情况机架间载荷均为 16 MiB。](assets/n03-expert-traffic.svg)](assets/n03-expert-traffic.svg)

<figcaption>固定相同的总量及源节点负载，改变目的节点的分布。假设真实路由能利用两条 Spine、相关专家有足够接收与处理资源。</figcaption>

</figure>

两种情况都需要跨越机架间截面。假设实际能够使用两条上层路径，并均衡承担各 8 MiB，则指定单向截面容量为 50 GiB/s，服务下界为 16 MiB ÷ 50 GiB/s = 312.5 µs。

但目标集中时，B 的 NIC 必须接收全部 16 MiB。即使 B 中的专家分布在 B0 和 B1，也必须共用同一个 25 GiB/s 的网络接收口。

因此：

| 约束 | 目标分散 | 目标集中 |
| --- | ---: | ---: |
| 机架间截面服务下界 | 312.5 µs | 312.5 µs |
| 最忙的目的 NIC 服务下界 | 156.25 µs | 625 µs |
| 以上资源给出的完成时间下界 | 312.5 µs | 625 µs |

目的分散也不代表实际一定能达到 312.5 µs。例如该批数据如果全部经过 S0，S0 的对应链路需要传送 16 MiB，也会产生 625 µs 的下界。

专家计算负载本身的变化没有计入这个模型。本例只用目的分布改变后的通信需求说明：即便逻辑派发量相等，物理出口上的最大负载也可能不同。

派发之后还有专家输出返回及 Combine。若每个独立向量的返回大小与输入相同，且不采用去重或合并，返程需要承担相应的等量反向载荷。真实实现必须根据实际输出与路径另行计数。

## Incast 怎样变成任务的等待时间？ {#incast}

继续观察目标集中时的 L1。两条 Spine 下行连接都可以向 L1 送入数据，但前往 B 的出口只有一条。

假设在某个时刻，两条上层连接开始以各 25 GiB/s 的有效载荷速率向 L1 送入目标为 B 的数据，持续到全部 16 MiB 到齐。

如果 B 的接入口可以同时按 25 GiB/s 服务，输入速率为 50 GiB/s，输出速率却只有 25 GiB/s。

每经过一段时间，就有额外的数据排在 B 出口对应的待服务队列中。这种多个发送端在短时间内向同一接收方向汇聚的现象称为 Incast。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="两条输入汇聚共享出口造成理论排队积压" markdown="1">

[![两条上层链接共同输入 50 GiB/s，目标 NIC 接口输出 25 GiB/s；前 312.5 微秒累计输入 16 MiB、输出 8 MiB、积压 8 MiB，再经过 312.5 微秒排空。](assets/n03-incast-queue.svg)](assets/n03-incast-queue.svg)

<figcaption>忽略传播、包粒度与其他开销，并假设没有反馈限速、链路持续供给、缓冲足够的理想流体模型，不是实测交换机队列大小。</figcaption>

</figure>

| 观察时刻 | 累计输入 | 累计输出 | 尚待输出 |
| --- | ---: | ---: | ---: |
| 0 | 0 | 0 | 0 |
| 156.25 µs | 8 MiB | 4 MiB | 4 MiB |
| 312.5 µs | 16 MiB | 8 MiB | 8 MiB |
| 625 µs | 16 MiB | 16 MiB | 0 |

直到上层链路传完全部 16 MiB 时，目标出口还只有一半数据通过。最后一部分数据至少仍需要 312.5 µs 的额外服务，才能排空这一理想队列。

这不是对 L1 的实际缓冲区规格的要求。真实网络中，如果接收空间有限，流控可能使待传数据积压在上游，端到端调速也可能降低输入速率；其他机制则可能丢包并恢复。

这些机制并没有增加目标接入链路的服务容量。它们主要改变什么时候、在哪里等待，以及是否需要额外的重传。

参见[拥塞与 QoS](../03-routing-and-flow-control/c06-congestion-and-qos.md)、[Ethernet 交换数据面](../12-system-networking/l05-ethernet-switch-data-plane.md)与 [RoCE 拥塞控制](../13-rdma/m04-roce-congestion.md)。

### 为什么平均延迟不足以描述整个通信组？

如果某个专家先收到所有输入，它可以按其实现的调度条件较早开始计算。另一个专家还在等待输入，则相应结果可能较晚返回。

当后续任务需要等待所有有关专家的结果或全部相关数据块时，最慢的数据交付和计算路径可能影响整个任务。平均消息延迟无法描述这类依赖。

这里的尾延迟是统计意义上较慢的一部分通信操作或请求的完成时间。整组需要同步时，其完成时间还受最慢相关参与者的完成条件约束；两种指标不能直接等同。

[Meta 的生产 RoCE AI 训练网络研究](https://engineering.fb.com/wp-content/uploads/2024/08/sigcomm24-final246.pdf)报告了其实际系统中的短时集中通信、路径散列问题与 Incast，并通过接收侧控制可在途流量缓解拥塞传播。这是具体集群及通信库采用的机制，不代表所有 RDMA 网络默认拥有相同策略。

### 能否先利用机内互连，再向远端专家分发？

如果一个输入向量需要送到同一远端节点上的多个专家，一种可选方案是跨网络只传送一份，再利用远端节点内的 Scale-up Fabric 分发。

[DeepSeek-V3 技术报告](https://arxiv.org/html/2412.19437v2#S3.SS2.SSS2)的训练阶段讨论了限制单个 token 的目标节点范围，以及先经 InfiniBand 送到目标节点再通过 NVLink 转发的分层通信方式。

该报告描述的 Prefill 部署单元包含 4 台节点、32 张 GPU，采用 EP32，仍通过 IB 与 NVLink 两级传送。Decode 部署单元则包含 40 台节点、320 张 GPU，采用 EP320，派发及返回使用 IB 直接点到点传送以降低延迟。

这是特定模型与部署的实现差异，不能将训练的分层路径直接当成所有推理 EP 的固定路径。

改变跨节点发送副本数可以减少网络负担，但需要额外考虑机内转发、缓冲和消费依赖。实际是否能复用同一份输入，取决于数据布局及通信实现。

## 流水线并行的通信需求有什么不同？ {#pipeline-parallel}

流水线并行（Pipeline Parallelism，PP）将模型的不同层或阶段分给不同计算单元。前一阶段完成的激活，是后一阶段的输入。

假设四个连续阶段 P0、P1、P2、P3 分别位于四张 GPU。当前只有一个微批，三处阶段边界的激活各为 4 MiB。它们不一定是同一批字节，只是给定形状相同。

如果将连续阶段尽量放在同机，计算顺序经过 A0→A1→B0→B1，只有 P1→P2 的边界跨机架。

若四个阶段依次放在 A0→B0→A1→B1，则每个阶段交接都跨机架。

| 观察项 | 同机相邻 | 两机交替 |
| --- | ---: | ---: |
| 三处边界的逻辑发送总量 | 12 MiB | 12 MiB |
| 机内专用路径载荷 | 8 MiB | 0 |
| A→B 跨架载荷 | 4 MiB | 8 MiB |
| B→A 跨架载荷 | 0 | 4 MiB |

两种方案的网络流量不同。还需要注意，当前只有一个微批，后续阶段要等上游计算与激活交接。

若假设每个阶段必须等完整激活后才能继续，不进行分块重叠，忽略计算开销，则三处通信占用的必要时间沿依赖路径相加，而不能把三处都当成独立并行的流量。

本例 4 MiB 本地传送的下界为 39.0625 µs，跨架传送的下界为 156.25 µs。因此，相邻方案的通信串行下界为 234.375 µs，交替方案为 468.75 µs。

当多个微批同时处于不同阶段，通信和计算可能重叠，传输会对共享资源形成新的竞争，时间不能简单按单个微批的下界乘以微批数。

PP 的边界消息也不总是 4 MiB。上述 BF16、4096 宽输入中，512 个位置对应 4 MiB；普通自回归 Decode 的单请求单新位置只对应 8 KiB，批量及实际布局需要另计。

[流水线并行与数据并行](../../compiler-runtime/09-distributed-execution/i02-pipeline-and-data-parallelism.md)解释了阶段交接及任务推进方式。本专题仅追踪其中的激活怎样通过网络。

真实系统还可能将阶段与张量并行组合。例如 [Megatron-LM 的分布式训练研究](https://arxiv.org/pdf/2104.04473#page=7)中，若同一阶段的多个 TP rank 各持相同张量，可分别跨节点发送不重复的分块，再在接收节点内恢复完整张量。

这可以减少冗余的跨节点传送并利用多个 NIC，但需要核对原始数据确实重复、目标能够重组，以及重组所使用的机内资源。

## Prefill-Decode 分离为什么还需要关注 KV Cache 的传送？ {#pd-transfer}

前几种通信都发生在模型计算过程中。Prefill-Decode（PD）分离还有一种不同的交接需求：Prefill 实例计算出请求的历史 K、V 状态，而 Decode 实例需要这些历史状态才能继续生成。

因此除了模型并行通信，还可能需要将已经生成的 KV Cache 迁移到 Decode 所在的计算节点。

沿用[Prefill-Decode 分离](../../compiler-runtime/09-distributed-execution/i05-prefill-decode-disaggregation.md)中的教学模型，假设普通分头 K、V 的存储布局如下：

| 参数 | 假设值 |
| --- | ---: |
| 模型层数 | 80 |
| 每层 KV 头数 | 8 |
| 每头维度 | 128 |
| K 和 V 的份数 | 2 |
| 每元素存储大小 | 2 B |

因此每个位置的完整 KV 状态大小为：

**80 × 8 × 128 × 2 × 2 B = 320 KiB。**

假设 Decode 实例缺少的历史共有 2000 个位置，且需完整迁移上述格式的全部状态。逻辑传送的有效载荷为：

**2000 × 320 KiB = 625 MiB。**

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" tabindex="0" aria-label="PP 阶段激活路径及 PD 分离的 KV 状态交接" markdown="1">

[![PP 相邻映射两次机内交接、一次跨机架交接，交错映射三次跨机架；PD 交接时 A 两张卡的 KV 分片经共享 NIC 发送给 B，收到并建立可用状态后才能继续 Decode。](assets/n03-pipeline-kv.svg)](assets/n03-pipeline-kv.svg)

<figcaption>两个案例是不同的计算任务。PP 追踪依次经过三个阶段边界的激活，PD 则追踪待迁移的历史状态；每个案例按实际资源和消费依赖分析。</figcaption>

</figure>

假设这批 KV 状态分布在 A0、A1，由两端软件建立合法的分片接收及映射，不需要额外复制或布局重排。

A0、A1 即使能够同时准备数据，也要经共享的 25 GiB/s 网络出口。因此单次迁移的出口服务时间下界为：

**625 MiB ÷ 25 GiB/s ≈ 24.414 ms。**

如果机架 0 的四个节点分别迁移同样大小的状态，目标为机架 1 的四个独立节点，并且两条 Spine 能充分、均衡服务，则 2500 MiB 必须经过合计 50 GiB/s 的截面，至少需要 48.828 ms。

如果四份状态全部送入 B 的同一张 NIC，即使有两个 GPU 负责接收，仅目标出口就至少需要 97.656 ms。

这不代表 PD 分离需要每次发送完整历史。前缀复用、已存在的 KV、分片方式、复制、压缩、数据类型及 MLA 等不同模型状态组织都会改变实际传送量。

同时，NIC 可靠交付与 Decode 可消费 KV 并不是同一事件。接收者还要完成适当的数据写入、可见性、状态安装及依赖交接，才能使用这些历史。

[DistServe](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin) 的公开设计在部分拓扑条件下将对应层的 Prefill 和 Decode 分段放在同一节点内，以利用 NVLink 传输 KV 状态；也采用接收方按需获取的方式处理 KV 传送突发。这体现了状态交接路径和调度之间的实际约束。

## 怎样判断实际 AI 任务会被什么限制？ {#analysis-method}

上述几种工作负载不应该用同一个“带宽利用率”描述。

| 通信需求 | 造成实际压力的物理因素 |
| --- | --- |
| TP 集合通信 | 逻辑通信组、分块、拓扑映射、反复出现的计算依赖 |
| EP 专家派发与返回 | 源到目标的非均匀流量、共享接收口、突发及专家就绪 |
| PP 阶段交接 | 连续阶段所在位置、每微批激活大小、跨阶段依赖及并发 |
| PD 状态迁移 | 缺失 KV 数据量、分片与接收布局、集中迁移和 Decode 就绪 |

分析某个真实任务时，可以使用以下顺序：

1. 从模型布局和任务执行得到实际通信清单：谁向谁、发送多少、何时可发、后续谁等待它。
2. 将参与者映射到 GPU、NIC、Rail、Leaf、Spine 及实际可用路径。
3. 按每个方向和共享资源统计有效载荷，包括实际复制、转发和分片。
4. 用每个方向的容量求必要的服务时间下界，再考虑队列、调度及任务依赖。
5. 用实际端口流量、队列和完成时间验证假设，核查采样窗口及字节统计口径。

例如 [NCCL Tests 的性能说明](https://github.com/NVIDIA/nccl-tests/blob/master/doc/PERFORMANCE.md)将 AllReduce 的算法带宽（algbw）按输入数据规模 S 除以耗时 t，并用 2(n−1)/n 将它转换成归一化的 busbw。

四 Rank 情况下，这一系数为 1.5。在相同算法及字节口径下将相邻环的时间下界代入公式，就会得到 algbw = 16.667 GiB/s、busbw = 25 GiB/s；交替环则分别为 8.333、12.5 GiB/s。

这些是教学假设下归一化带宽的理想上限，并沿用 GiB/s 口径，不是 benchmark 测量或工具原始输出。即使通过测试获得一个真实的 busbw，也不能从该值直接推断每个 PCIe 端口或 Spine 链路的实际流量。

多通道、替代算法、层次化通信和网内计算可能改变实际数据路径。只修改逻辑 Rank 的编号并不能保证通信库采用想象中的物理环。

测量时应确认运行时实际选择的操作、路径及通信时间窗，对比 GPU 端点、NIC、各交换端口的有向字节、忙碌时间和适用队列统计。跨接口比较计数还需核对是否包括报头、重放和其他业务。

## 回到整个集群 {#next}

现在我们已经能从一份逻辑通信需求出发，沿真实路径找到可能的共享瓶颈，并区分资源服务时间与计算任务完成时间。

但如果原来能够使用的某一路径突然失效，先前的容量、路由和任务推进条件就可能同时发生改变。

下一篇[《链路或节点失效时，计算网络怎样继续运行？》](n04-cluster-fault-domains.md)将从同一组 Leaf、Spine 和 NIC 出发，讨论路径故障、节点故障与通信操作恢复之间的关系。

返回[集群与机架级 Scale-out 架构导读](README.md)。

## 相关阅读与参考资料

- [多端集合通信的流量与物理路径](../05-multi-endpoint-communication/e04-collective-traffic.md)和[多卡集合通信的数据究竟经过哪些物理链路？](../11-scale-up/k04-accelerator-collective-paths.md)。
- [张量并行](../../compiler-runtime/09-distributed-execution/i01-tensor-parallelism.md)、[流水线并行](../../compiler-runtime/09-distributed-execution/i02-pipeline-and-data-parallelism.md)、[专家并行](../../compiler-runtime/09-distributed-execution/i03-expert-parallelism.md)及[Prefill-Decode 分离](../../compiler-runtime/09-distributed-execution/i05-prefill-decode-disaggregation.md)：通信需求、模型布局及任务依赖的来源。
- NVIDIA，[NCCL Tests Performance](https://github.com/NVIDIA/nccl-tests/blob/master/doc/PERFORMANCE.md)：集合通信测量及归一化带宽口径。
- Shoeybi 等，[Megatron-LM](https://arxiv.org/abs/1909.08053)；Narayanan 等，[Efficient Large-Scale Language Model Training on GPU Clusters Using Megatron-LM](https://arxiv.org/abs/2104.04473)：特定 TP/PP 布局和阶段间传输优化。
- DeepSeek-AI，[DeepSeek-V3 Technical Report](https://arxiv.org/html/2412.19437v2)：训练通信、Prefill 和 Decode 的各自部署及通信组织。
- Zhong 等，[DistServe](https://arxiv.org/html/2401.09670v3)，OSDI 2024：PD 实例放置、KV Cache 状态交接、数据获取与突发处理。
- Gangidi 等，[RDMA over Ethernet for Distributed AI Training at Meta Scale](https://engineering.fb.com/wp-content/uploads/2024/08/sigcomm24-final246.pdf)，SIGCOMM 2024：生产训练集群的路径分配、拥塞与接收侧流量管理。
- 既有 Wiki：[四张 GPU 做一次 AllReduce，哪个出口最忙？](../../interconnect/SCALEUP/04-software-and-collectives/four-gpu-allreduce-egress.md)、[并行策略与通信模式](../../interconnect/SCALEUP/05-workloads-and-performance/parallelism-traffic.md)、[工作负载与网络流量模式](../../interconnect/NETWORK/07-performance-and-reference/workload-patterns.md)。
