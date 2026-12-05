# 多卡集合通信的数据究竟经过哪些物理链路？

在[多卡交换网络](k02-scale-up-fabric.md)中，A、B、C、D 可以通过不同的拓扑交换数据。我们已经看到，即使逻辑上只有两笔读取，实际路径不同，也会产生不同的链路竞争。

但是，大模型的多卡协作经常不是两颗卡之间的一次读取。一次 Tensor Parallelism 的计算可能需要四颗加速器合并各自产生的部分结果；一次 Expert Parallelism 的计算又需要将不同数据分别发送给不同专家所在的位置。

这些操作的通信量可以由算法计算出来。知道每颗卡需要发送多少字节，是否就能知道哪些链路会成为瓶颈？

## 为什么要把集合通信映射到物理网络？

假设一次张量并行的计算产生了四份部分结果。A、B、C、D 各拥有一个包含 1,024 个 32 位整数的向量，大小均为 4 KiB。

其他卡上的部分结果不能直接作为 A 的最终结果。若这些向量对应同一组输出位置，那么 A 需要对四份向量逐元素求和，并取得完整的和向量。B、C、D 也可能需要同样的结果。

这就是一种 AllReduce 的使用场景。[张量并行与布局转换](../../compiler-runtime/09-distributed-execution/i01-tensor-parallelism.md#layout-transition)已经解释了为什么不同计算布局会要求不同的集合操作。这里不重新推导模型并行，只跟踪通信数据。

本文沿用前面四卡系统的符号与大小，建立下面的教学条件：

- A、B、C、D 分别为通信组的 Rank 0、1、2、3，每个 Rank 对应一颗加速器，这是本例的映射。
- 每条物理链路全双工，每个方向提供 50 GB/s 的传输容量。
- 先只统计有效载荷，不计报头、控制消息、空填、重传和其他流量。
- 暂不计传播、排队、端点处理及归约时延，只用载荷和方向容量得到必要的服务时间下界。

这些条件并不代表上一章所讨论的实际 NVLink、xGMI 或 UALink 包格式，也不将 前篇的教学读请求和响应头套用到集合通信。

## 四颗卡怎样沿逻辑 Ring 得到完整结果？

先不画物理连接，只规定数据要按照 A → B → C → D → A 的邻接关系传送。这个顺序构成一个**逻辑环（Ring）**。

为了让不同数据可以并行传输，将每颗卡的 4 KiB 输入划分为四块：

| 数据块 | 每颗卡上的大小 | 对应位置 |
| --- | ---: | --- |
| C0 | 1 KiB | 第 0 至 255 个整数 |
| C1 | 1 KiB | 第 256 至 511 个整数 |
| C2 | 1 KiB | 第 512 至 767 个整数 |
| C3 | 1 KiB | 第 768 至 1,023 个整数 |

注意 A.C0 与 B.C0 对应同一组输出位置，但保存不同的贡献。最终 C0 需要包含 A、B、C、D 四份贡献的逐元素和。C1、C2、C3 同理。

### ReduceScatter：边传输，边归约

目标是让 A 最终只持有完整归约后的 C0，B 持有 C1，C 持有 C2，D 持有 C3。

例如选 C0 的第一个整数观察，假设 B 的贡献是 1，C 的贡献是 10，D 的贡献是 100，A 的贡献是 1,000。

B 先把自己的 C0 传给 C。C 按相同的位置加上自己的贡献，将部分和传给 D。D 再增加自己的贡献，最后 A 接收部分和并增加自身贡献，得到 1,111。

在这个过程中，传输的仍是一个 C0 数据块，而不是每次都附加一份新向量。其他块可以在不同位置同时进行相似的归约过程。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![C0在ReduceScatter阶段由B经C、D归约至A，随后AllGather阶段由A经B、C复制至D；其他数据块同时沿逻辑环推进。](assets/k04-ring-stages.svg)](assets/k04-ring-stages.svg)

<figcaption>跟踪一个 1 KiB 数据块的贡献集合与分发路径，其余三个块按相同逻辑并行推进。箭头表示逻辑发送方向，不表示物理设备之间必须存在直接链路。</figcaption>

</figure>

下表给出一种具体的四卡 Ring 日程。每一行表示一个逻辑通信轮次，每颗卡将指定数据块送往自己的后继节点。

| 阶段 | A → B | B → C | C → D | D → A |
| --- | --- | --- | --- | --- |
| 归约第 1 轮 | C3 | C0 | C1 | C2 |
| 归约第 2 轮 | C2 | C3 | C0 | C1 |
| 归约第 3 轮 | C1 | C2 | C3 | C0 |
| 分发第 1 轮 | C0 | C1 | C2 | C3 |
| 分发第 2 轮 | C3 | C0 | C1 | C2 |
| 分发第 3 轮 | C2 | C3 | C0 | C1 |

归约部分的每个接收者会将收到的部分和与自己的对应贡献相加。第一轮每个发送块含一个贡献，第二轮含两个，第三轮含三个；接收并归约之后，最终块包含四个贡献。

前三轮结束后，每颗卡持有一个完整归约的 1 KiB 数据块。整个通信组共有四个完整块，但每颗卡的归约输出只包含其中之一。这种结果布局就是 ReduceScatter（归约散播）。

### AllGather：向其他卡分发各自拥有的结果

若后面的计算只需要各自的归约块，ReduceScatter 已经达到目标。

若所有加速器都需要整个 4 KiB 和向量，还要让四块归约结果到达其他加速器。A 将完整 C0 传给 B，B 保留一份并继续将它传给 C，C 再交给 D。

这就是上表后三轮的 AllGather（全收集）。在这一阶段只复制已经完整归约的数据块，不再为 C0 加入原来的贡献。

如果独立执行 AllGather，每颗卡开始时就拥有自己负责的一份 1 KiB 数据，最后四颗卡都拥有按 Rank 对应顺序排列的 4 KiB 输出。这里使用的是由前一阶段产生的四个块。

AllReduce 的结果语义等价于 ReduceScatter 和 AllGather 的组合。这不表示所有库实现都必须采用刚才的六轮 Ring 算法。

### 先复算逻辑通信量

每轮，每颗卡发送 1 KiB 并从前驱接收 1 KiB。

| 操作 | 每 Rank 发送量 | 每 Rank 接收量 | 四卡逻辑发送量总和 |
| --- | ---: | ---: | ---: |
| ReduceScatter | 3 KiB | 3 KiB | 12 KiB |
| AllGather | 3 KiB | 3 KiB | 12 KiB |
| Ring AllReduce | 6 KiB | 6 KiB | 24 KiB |

发送和接收是同一次逻辑传输的两个观察端。不能先把四颗卡的发送相加得到 24 KiB，再把四颗卡的接收相加并认为网络额外传输了 24 KiB。

对 N 个 Rank、每 Rank 完整输入大小为 M 的均等分块 Ring AllReduce，上述计算可写成：

每 Rank 发送量 = 每 Rank 接收量 = 2 × (N − 1) × M ÷ N。

这些是相应算法的逻辑传输量。还不知道每一次逻辑传输经过几段实际链路。

## 同一个 Ring 放到不同的硬件上，会发生什么？

先把上述逻辑邻接关系放到两种实际连接组织中。

第一种是物理环 A—B—C—D—A，每对相邻加速器之间有一条全双工链路；第二种是每颗卡各以一条全双工链路连接交换节点 S。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![同一逻辑Ring在直连物理环和单级交换星网络中，每个逻辑邻居传6KiB；直连每次单跳而交换需要两段链路。](assets/k04-ring-physical.svg)](assets/k04-ring-physical.svg)

<figcaption>只统计完整 Ring AllReduce 的有效载荷。两种网络中每颗卡的发送和接收均为 6 KiB，但物理链路工作量不同。逆方向没有业务载荷不代表没有链路控制流量。</figcaption>

</figure>

直连物理环中，A→B、B→C、C→D、D→A 四条有向链路各承担 6 KiB；本例只使用顺时针的逻辑方向。

如果将同一个 Ring 放到单级星形交换网络，A→B 的 6 KiB 先占用 A→S，再占用 S→B。其他三组逻辑邻居也如此，每一份数据要经过两段物理连接。

| 物理拓扑 | 每个相关有向端点连接的累计载荷 | 累计链路工作量 |
| --- | --- | ---: |
| 直连物理环 | 顺时针方向 6 KiB，反方向 0 | 4 × 6 = 24 KiB·hop |
| 单级交换网络 | 每颗卡到 S、S 到每颗卡各 6 KiB | 8 × 6 = 48 KiB·hop |

这里 KiB·hop 用来汇总沿途每段物理连接承载的工作量，不是应用中新增的有效数据，也不是时间单位。

两种拓扑的最忙有向链路都需要传输 6 KiB。在教学容量 50 GB/s 下，它们的链路服务时间下界均为：

6 × 1,024 B ÷ 50 GB/s = 122.88 ns。

但交换网络还需要转发，端点要处理归约，实际执行受传播、包头、依赖、有限缓冲和交换内部服务等限制。两种网络拥有相同的容量下界，并不表示其真实 AllReduce 时间相同。

对一般网络，可以记每个有向物理连接 e 的累计载荷为 Wₑ、方向容量为 Bₑ；在本模型下，总时间至少需要覆盖最忙方向的 Wₑ ÷ Bₑ。这是服务下界，尚未包含依赖与延迟。

这也是为什么「直连拓扑」与「Ring 算法」不能混称。完全直连的八卡系统也可以选择一个逻辑 Ring，只使用其中相应的连接；未选中的物理连接不会自动加入数据传输。

## 如果两个加速器组之间只有一条连接呢？

现在将 A、B 接入交换节点 SL，C、D 接入交换节点 SR，两个交换节点之间再用一条全双工链路连接。

这是一个带有共同上层路径的教学分组网络。并非某个具体产品的物理布线，也不假定 UALink 200G 1.0 支持这种交换机互连。

保持逻辑环 A → B → C → D → A：

- A→B 与 C→D 在各自分组内经过本地交换节点。
- B→C 必须经过 SL→SR；D→A 必须经过 SR→SL。
- 两条方向各累计 6 KiB，而四颗加速器连接交换机的端口流量仍各方向 6 KiB。

现在只改变逻辑 Ring 中的 Rank 顺序，使用 A → C → B → D → A。每一对逻辑邻居都需要跨越两个交换节点之间的连接。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![同一双叶交换网络上的分组Ring和交错Ring，跨分组链路每方向分别承载6KiB和12KiB。](assets/k04-hierarchical.svg)](assets/k04-hierarchical.svg)

<figcaption>只改变逻辑 Ring 顺序，不改变端点、链路带宽或总逻辑发送量；箭头对应完整操作累计在跨交换连接各方向上的有效载荷。</figcaption>

</figure>

| 统计位置 | 分组 Ring | 交错 Ring |
| --- | ---: | ---: |
| SL → SR | 6 KiB | 12 KiB |
| SR → SL | 6 KiB | 12 KiB |
| 四条端点链路各方向 | 6 KiB | 6 KiB |
| 累计链路工作量 | 60 KiB·hop | 72 KiB·hop |
| 最忙有向链路的服务下界 | 122.88 ns | 245.76 ns |

交错 Ring 的两条同向逻辑流在交换节点出口争用同一方向的传输能力。即便四颗卡的端口还有能力发送，SL→SR 的单条链路也不能同时承担超过 50 GB/s 的流量。

这是拓扑感知通信的重要价值：在相同的物理资源上，调整逻辑邻接关系与路径分配，就可能改变最忙的有向连接。

实际系统还可能有多个交换平面或上层路径，使流量能够分担至不同链路。此时必须按实际分配统计，而不能简单把可用路径数量乘上任意一笔传输的带宽。

## 如果换成 Tree，通信量会减少吗？

还可以不用 Ring 传递部分和，而是组织一棵逻辑树。

假设树的根是 A，B 和 C 是 A 的两个子节点，D 是 C 的子节点。归约时 B→A、D→C，随后 C 将自己与 D 的部分和发送给 A。

每条树边传送一份完整的 4 KiB 向量。A 得到全部贡献后，再通过对应树边把结果传给所有参与者。这是一个简单的树形归约与分发模型。

其完整逻辑发送量为：

归约：3 × 4 KiB = 12 KiB；分发：3 × 4 KiB = 12 KiB。

总共也是 24 KiB，与之前的四卡 Ring AllReduce 相同。但是数据不再均匀地分布到所有端点的方向。

如果逻辑树的每条边都有直接物理连接，那么单条有向连接承载 4 KiB；若把同样的树放到单级交换节点 S，则 A 和 C 都有两个逻辑树邻居。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![普通交换节点转发端点树的归约流量，A和C各方向8KiB；具备理想网内归约和多播的S把四份贡献合并并向每卡发送4KiB结果。](assets/k04-tree-offload.svg)](assets/k04-tree-offload.svg)

<figcaption>左侧普通 S 不执行归约，右侧 S 支持本例假设的全组归约与复制。比较完整操作的纯载荷工作量，不假定两种方案的真实执行时延或具体厂商内部实现。</figcaption>

</figure>

映射到单 S 的教学端口流量为：

| 端点 | GPU → S | S → GPU |
| --- | ---: | ---: |
| A、C（各自） | 8 KiB | 8 KiB |
| B、D（各自） | 4 KiB | 4 KiB |

累计链路工作量仍是 48 KiB·hop，但最忙的端点方向需要 8 KiB，服务时间下界是 8 × 1,024 B ÷ 50 GB/s = 163.84 ns。

另外，C 必须先收到 D 的对应贡献并完成归约，才能交付包含两者的部分和。分发时，D 必须等待 C 获得对应的完整结果。树的局部依赖与端口共享都可能影响完成时间。

这里按完整向量描述逻辑依赖。真实实现可以分块流水，也可以采用多棵互补树，将不同数据分配给不同树以平衡负载。上述计算不能推广为所有 Tree 都比 Ring 慢。

### 分层归约能否减少跨分组流量？

仍使用 SL 接 A、B，SR 接 C、D 的分组网络。

假设先由 B→A、D→C 分别形成组内部分和，再让 A、C 互相发送各自的 4 KiB 部分和。两个组代表都能够归约得到完整结果，最后各自向本组另一颗卡分发。

这样，跨分组链路仅在 SL→SR 与 SR→SL 各承担 4 KiB。端点 A、C 则仍各方向承担 8 KiB，其余两颗卡各方向 4 KiB。

总工作量为端点链路 48 KiB·hop 加跨分组的 8 KiB·hop，共 56 KiB·hop。跨分组流量减少了，但最忙端点方向的服务时间下界仍为 163.84 ns。

因此，分层算法并非只要减少跨组流量就一定更快。应当看本来的瓶颈是否在跨组链路，以及新的组内计算与传输是否会成为瓶颈。

## 如果交换节点也能执行归约呢？

前面的普通 S 只负责转发每笔已有数据的消息。归约仍然由加速器执行。

在支持相应网内计算的另一种教学模型中，假设 S 能够接收四份输入向量，将同一位置的数据归约，并把结果复制给四颗加速器。

此时，每颗卡向 S 上传一份完整的 4 KiB 数据，再从 S 取得一份完整的 4 KiB 结果。每个方向的端点连接只承载 4 KiB。

累计工作量是：

4 × 4 KiB（上行）+ 4 × 4 KiB（下行）= 32 KiB·hop。

因此，最忙方向的链路服务时间下界是 81.92 ns，而不是普通单 S 上 Ring 的 122.88 ns 或前面端点树的 163.84 ns。

但 S 不是凭空生成结果。一个归约块必须收齐正确的参与者贡献，识别所属的通信组、轮次、对应块和算子，再提供完整结果。交换设备也需要管理归约状态、算术资源、缓冲区、复制路径与完成条件。

一些路径负载可能减少，新的交换内部计算或结果分发也可能成为瓶颈。一个 81.92 ns 的单方向容量下界，不意味着完整归约与分发能在这一时间内完成。

[多端通信与网内计算](../05-multi-endpoint-communication/e03-in-network-reduction.md)已解释部分和及参与者状态，[集合通信卸载](../05-multi-endpoint-communication/e05-collective-offload.md)进一步讨论资源与故障。本例只统计给定路径的负载。

上一章中的 NVIDIA 第三代 NVSwitch 公开支持 SHARP 归约及多播；CUDA 的 multimem 指令也公开了对映射到多物理位置的数据执行读归约与多播写入的访问契约。

实际 NCCL NVLS 可以用这些受支持的能力优化通信，但其具体分块与路径取决于硬件、算法、通信组和资源。上面的理想 S 模型不是一份真实 NVLS 逐端口流量报告。

## Expert Parallelism：为什么发送总量相同，瓶颈仍会改变？

在 Tensor Parallelism 的上述例子中，各 Rank 对应位置的归约数据大小相同。Expert Parallelism 则常常需要将不同 Token 分配给不同专家。

假设四颗卡分别负责一部分专家。路由计算已经决定每份数据应送到哪颗卡，这就是 [专家并行中的路由矩阵](../../compiler-runtime/09-distributed-execution/i03-expert-parallelism.md#routing-matrix) 所描述的通信需求。

这里以 KiB 为单位，将一份或多份 Token 向量的通信量抽象成数据块，不推导具体模型的 Hidden Size、Top-k 或精度。

假设每颗卡需要分发 4 KiB 数据，其中目的地为自身的 1 KiB 可以在本地交付，其他 3 KiB 需要发送给远端。首先考察均匀分配：每颗卡给每个其他端点发送 1 KiB。

那么每颗卡的远端发送量和接收量都等于 3 KiB，四卡远端逻辑发送合计 12 KiB。

### 调整目的分布，而不改变任何源端的发送量

现在改变专家路由结果，产生以下非均匀矩阵。源端是行，目的端是列。

| 源 ＼ 目的 | A | B | C | D | 本地加远端发送 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1 | 2 | 1 | 0 | 4 |
| B | 1 | 1 | 0 | 2 | 4 |
| C | 0 | 2 | 1 | 1 | 4 |
| D | 0 | 3 | 0 | 1 | 4 |
| 本地加远端接收 | 2 | 8 | 2 | 4 | 16 |

单位均为 KiB，对角线的 4 KiB 表示四颗加速器各自的本地数据，不通过外部 Fabric。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![四卡非均匀All-to-All数据矩阵，远端发送均为3KiB，B远端接收7KiB；交换S到B的链路成为热点，分组网络两方向跨叶分别为3KiB和5KiB。](assets/k04-alltoall-matrix.svg)](assets/k04-alltoall-matrix.svg)

<figcaption>数据矩阵表示特定一批分发需求，不是固定大小 All-to-All 接口格式。去除对角线后才统计实际外部通信；本地数据仍消耗本地存储和处理资源。</figcaption>

</figure>

每颗卡的远端发送量仍是 3 KiB，四卡合计仍是 12 KiB。但是远端接收量变为：

| 目标端点 | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| 远端接收量 | 1 KiB | 7 KiB | 1 KiB | 3 KiB |

如果四颗卡经单级 S 通信，那么 B 的 S→B 方向必须接收 7 KiB。其容量下界为 7 × 1,024 B ÷ 50 GB/s = 143.36 ns，而均匀情况仅需 61.44 ns。

两种分布的远端总发送量相同，累计物理工作量也同为 24 KiB·hop。这说明总通信量和平均通信量无法说明哪个端口会过载。

采用完全直连网络时，A、C、D 发往 B 的数据可以利用不同的物理连接，但它们仍需要共享 B 的接收与本地存储服务。因此也不能直接把所有数据都除以某一条链路的带宽。

### 再放到分层网络上

在 SL(A、B) 与 SR(C、D) 的网络中，按照每对源和真实目的地重新统计：

- SL→SR：A→C 的 1 KiB，加上 B→D 的 2 KiB，共 3 KiB。
- SR→SL：C→B 的 2 KiB，加上 D→B 的 3 KiB，共 5 KiB。

均匀分配时，两个方向的跨组流量均为 4 KiB。两种分布的总工作量都仍为 24 + 8 = 32 KiB·hop，但方向和端点热点不同。

在实际 EP 中，源端的发送量也可能不同，需要根据 Token 路由、专家位置、数据重复和实际打包计算。普通 All-to-All 的等长分块接口不等于这个变长矩阵；可以通过相应 All-to-Allv 或匹配的 Send/Recv 等机制实现。

### 返回计算结果是否一定与分发一样？

如果每份数据的处理结果大小不变，并且逐份沿原源、目的关系返回，则 Combine 阶段的通信矩阵就是前面矩阵的转置。

此时 B 从接收热点变成发送热点，例如在单 S 中，B→S 变成 7 KiB。归还方向的带宽与先前接收方向的带宽必须分别分析。

实际实现也可能进行本地合并、去重、填充、数据类型转换以及按权重聚合。只有确认输出字节和数据流，才能得出返回矩阵；不能将 Dispatch 的通信量直接当作 Combine 的通信量。

Megatron Core 的 MoE Dispatcher 文档公开了包含 EP 数据分发、专家计算和结果合并的实际执行流程。在其部分实现中，专家所在的 TP 组还需要相应的 AllGather 与 ReduceScatter。

DeepSeek-V3 的技术报告也给出一种实际的分层 EP 路径：训练时先通过跨节点网络传输到对应 GPU，再经节点内 NVLink 转发到目标专家所在 GPU。这属于特定实现，并不是所有 EP 的固定路径。

这也说明真实模型不是只执行孤立的一次 All-to-All 或 AllReduce。通信之间可能有计算依赖，同一批数据的分发与返回并不一定能同时利用全双工带宽。

## 数据已经到达的时候，下一项计算能启动吗？

回到第一组 AllReduce。C 收到 B 的 C0 之后，只有按本例的访问契约获得对应数据，才能将它与自己的 C0 归约，并将正确的部分和发送给 D。

D 不需要等待其他所有块都在 C 完成，但必须等待自己的这份依赖数据可用。如果采用分块流水，实现还需保证接收缓冲、计算资源、相关状态和后续发送条件满足。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![跟踪C0的归约贡献集合和分发依赖，区分分块完成、局部输出可用、全组完成与缓冲区复用。](assets/k04-completion.svg)](assets/k04-completion.svg)

<figcaption>箭头表示本例的块级依赖，不代表实际硬件必须执行全组轮次屏障。每个结果消费者还需满足自身所需的数据范围与同步契约。</figcaption>

</figure>

每个 Rank 的结果可能在不同时刻完整可用。需要分别判断：

| 事件 | 含义 |
| --- | --- |
| 数据到达 | 对应传输位置收到数据，但可能仍需交付、检查或归约。 |
| 块完成 | 本块所需贡献或分发已经达到对应要求。 |
| 局部集合操作完成 | 指定 Rank 的操作满足其 API 的完成条件，输出可按契约使用。 |
| 全组完成 | 所有相关参与者的操作均达到约定的完成条件。 |
| 资源安全复用 | 已不再有相关访问、传输或消费者使用该资源，并满足适用的所有权约定。 |

前三轮归约和后三轮分发的表格是理解算法所需的逻辑日程，而不是规定六次全组 Barrier。调度与同步的粒度取决于协议、库及执行实现。

例如 NCCL 集合调用与 CUDA Stream 关联。主机调用返回通常表示操作已被提交，并不表示设备完成。消费者可以使用同 Stream 顺序，或建立适用的跨 Stream 事件依赖，等待结果可用。

如果普通集合接口仅提供整个输入或输出缓冲区的完成保证，不能仅因某些数据包已到达，就让后续计算提前读取其中一段。分块提前消费需要相应的接口或执行契约支持。

EP 也有类似问题。一个专家可以在其所需数据、槽位和依赖满足时处理对应数据；对于某 Token 的最终结果，还要等待所需专家结果并进行正确的组合。

这就是[局部完成与全组完成](../05-multi-endpoint-communication/e02-multicast-progress.md)与[任务依赖和资源生命周期](../../compiler-runtime/01-foundations/a05-task-and-resource-lifecycle.md#completion-and-visibility)在真实多卡通信中的含义。

## 如何从真实系统的带宽数字判断性能？

NCCL 和 RCCL 都公开了 Ring、Tree 等集合通信实现及拓扑相关选择。NCCL 也提供 NVLS 等卸载路径；不能只从调用 AllReduce 就确定实际选择的算法或物理转发路径。

MI300X 八卡的物理全连接，与 GB200 NVL72 的多交换平面，决定了逻辑邻居对应的通信资源可能不同。真实系统可能使用多个 Channel、实际路径分配、并行分块、端点通信引擎及相应卸载机制。

要知道究竟哪些链路工作了，应确认实际通信组与 Rank 映射、运行库选择的算法和通道、对应的物理路径，再通过设备或交换机提供的计数器与实测进行验证。

例如 nccl-tests 将算法带宽（algbw）定义为每 Rank 对应的完整数据大小除以操作时间。对于 N 个 Rank 的 AllReduce，它给出归一化 bus bandwidth：

busbw = algbw × 2 × (N − 1) ÷ N。

对本例四卡而言，该系数为 1.5。对于 AllGather、ReduceScatter，按该文档对应的完整输出或输入大小定义，其归一化系数为 (N − 1) ÷ N。

这是用于性能报告与比较的归一化指标，不是某条物理 Lane 或交换节点的实际测量值。尤其在多跳网络、非 Ring 算法或网内卸载中，不能根据该指标直接推断物理 Byte-hop 或各端口流量。

## 回到一开始的问题

同样的四颗加速器、同样的 AllReduce，逻辑环映射到直连网络与交换网络后，累计物理链路工作量不同。改变环顺序，也可以在不改变逻辑数据量的情况下使某个共享方向翻倍。

端点树、分层归约及网内计算可以改变不同的资源需求，但它们也会引入不同的依赖与服务条件。EP 的非均匀目的分布更会使平均通信量失去对热点的描述能力。

分析实际系统，可以沿同一条因果链继续：

1. 根据模型执行和数据布局，确定参与者以及每一阶段必须得到的数据。
2. 按集合操作选择的实际算法与分块，确定逻辑源、目的和依赖。
3. 将每一份传输映射到有向物理链路，按方向累计字节与共享资源负载。
4. 检查端点存储、交换节点、归约、流控和缓冲等服务能力。
5. 在延迟、同步、状态与可见性约束下，判断相关计算何时真正能够执行。

## 接下来怎么读

从单笔对端访问到交换 Fabric、真实协议，再到多卡通信的数据路径，本专题已经建立了分析 Scale-up 系统的一条完整主线。

增大系统规模时，还会遇到设备与网卡的连接、不同协作域间的通信，以及跨节点、跨机架的共享网络问题。可以继续了解[集群与机架级 Scale-out 架构](../14-scale-out/README.md)，或按需要回到[RDMA 与高性能网络传输](../13-rdma/README.md)。

对于容量、链路服务、真实延迟和任务执行时间的统一分析，后续可参考[互连性能分析、建模与设计权衡](../18-performance/README.md)。

- [上一篇：NVLink、UALink 等互连怎样实现多卡通信？](k03-scale-up-protocols.md) · [回到加速器 Scale-up 导读](README.md) · [新版系列导读](../README.md)
- [集合通信在物理路径上的流量](../05-multi-endpoint-communication/e04-collective-traffic.md)讨论通用映射机制；[张量并行](../../compiler-runtime/09-distributed-execution/i01-tensor-parallelism.md)、[专家并行](../../compiler-runtime/09-distributed-execution/i03-expert-parallelism.md)从模型执行和软件调度角度补充相同问题。

## 参考资料

- NVIDIA, [NCCL Collective Operations](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/usage/collectives.html)：ReduceScatter、AllGather、AllReduce、All-to-All 的结果与 Rank 语义。
- NVIDIA, [nccl-tests: Performance](https://github.com/NVIDIA/nccl-tests/blob/master/doc/PERFORMANCE.md)：algbw 与 busbw 的计算及归一化含义。
- NVIDIA, [Massively Scale Your Deep Learning Training with NCCL 2.4](https://developer.nvidia.com/blog/massively-scale-deep-learning-training-nccl-2-4/)：互补双二叉树及分块选择；[NCCL Environment Variables](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/env.html)：Ring、Tree、NVLS、NVLSTree 等算法和配置边界。
- NVIDIA, [Introducing NVIDIA HGX H100](https://developer.nvidia.com/blog/introducing-nvidia-hgx-h100-an-accelerated-server-platform-for-ai-and-high-performance-computing)：第三代 NVSwitch 的 SHARP 归约与多播；[NCCL Device API 2.28.9](https://docs.nvidia.com/deeplearning/nccl/archives/nccl_2289/user-guide/docs/usage/deviceapi.html)：公开端点及 multimem 归约例子。
- NVIDIA, [NCCL CUDA Stream Semantics](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/usage/streams.html)：设备异步执行和流完成；[Point-to-Point Operations](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/usage/p2p.html)：匹配发送与接收。
- AMD, [What is RCCL?](https://rocm.docs.amd.com/projects/rccl/en/docs-7.14.0/what-is-rccl.html)：GPU 拓扑、xGMI、Ring、Tree 和集合通信能力。
- NVIDIA, [Megatron Core: MoE Token Dispatcher](https://docs.nvidia.com/megatron-core/developer-guide/0.19.0/apidocs/core/core.transformer.moe.token_dispatcher.html)：实际 Dispatch、专家计算、TP 相关布局操作及 Combine 的依赖。
- DeepSeek-AI, [DeepSeek-V3 Technical Report](https://arxiv.org/html/2412.19437v1)，§3.2.2、§3.5.1：特定训练系统的分层 All-to-All 与端点转发/搬运资源。
- 既有 Wiki：[旧版集合通信及软件](../../interconnect/SCALEUP/04-software-and-collectives/README.md)；[旧版负载与性能](../../interconnect/SCALEUP/05-workloads-and-performance/README.md)。
