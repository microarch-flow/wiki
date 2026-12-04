# 当端口越来越多时，为什么要采用多级交换？

在[共享资源与交叉开关](b01-shared-bus-and-crossbar.md)中，我们看到，一个完整的 Crossbar 可以让不同输入同时连接不同输出，但支持的候选连接数量会随端口数增加。

随后，我们把多个交换节点组成网络，也看到了在树形网络中，来自不同端点的通信可能汇聚到一条上行连接。

现在希望构建一个端口更多、能够支撑大量并行通信的交换系统。能否利用多个较小的 Crossbar，既减少大交换矩阵的成本，又避免不必要的连接阻塞？

## 为什么一个很大的 Crossbar 不一定合适？

假设交换系统有 16 个输入和 16 个输出，每个输入、输出每个传输机会最多交付一个 16 B Flit。这里仍只观察去程的单播传输，不计读响应的反向资源。

一个完整的 16 × 16 Crossbar 能提供 256 种输入至输出的候选连接。若输入和输出都增加至 64，候选连接就增加到 4,096 种。

**候选连接数 = 输入数 × 输出数**

这些候选连接并不是每次都同时使用。完整的 64 × 64 Crossbar 在上述条件下最多同时建立 64 对互不冲突的单播连接，而不是 4,096 对。

但如果每个输出都要从 64 路数据中选择，就需要为宽数据通路建设相应的选择电路、长距离连线及控制资源。端口数量越多，这些资源也越难组织。

能不能先将这些端口分组，再在组与组之间建立连接？

## 先把输入和输出分成多个组

将 16 个输入分为四组，每组连接一个小型入口交换模块；16 个输出也分为四组，每组连接一个出口交换模块。让所有入口模块与一个中间交换模块相连，再由中间模块连接所有出口模块。

<figure class="micro-diagram" style="max-width:840px; margin:1.2rem auto" tabindex="0" aria-label="16 输入和 16 输出分组后通过一个中间交换模块构成三级结构" markdown="1">

[![四个入口模块 A0 至 A3 各接四输入，并各有一条链路通向唯一的中间模块 K0；K0 分别连接四个出口模块 Z0 至 Z3，各有四输出。C 和 D 都位于 A0，访问 Z0 中的 M 和 Z1 中的 N，共用 A0 至 K0 的链路。](assets/grouped-single-middle.svg)](assets/grouped-single-middle.svg)

<figcaption>从左向右只画一个传输方向。节点内的尺寸表示 Crossbar 的输入数 × 输出数；每条级间连接每个传输机会最多交付一个 Flit。橙色标出 C、D 共同需要的级间资源。</figcaption>

</figure>

在这个结构里，任何输入都可以通过中间模块连接任意输出。

但如果 C、D 位于同一个入口模块 A0，分别读取不同出口组的 M、N，两条请求仍然必须经过 A0 通往 K0 的唯一链路。即使两个目的端都有空闲空间，它们也无法同时经过这条链路。

这与[树形拓扑](b03-network-topologies.md)中的跨组共享相似。减少连接资源后，原本可以独立推进的通信开始竞争某些内部链路。

因此，我们不仅需要让每个端点都能访问目标，还需要让多个互不冲突的端口对有足够的内部连接机会。

## 如果增加多个中间交换模块呢？

刚才的瓶颈来自每个入口只有一条通往中间模块的连接。现在增加三个中间模块，让每个入口都分别连接这四个模块，每个中间模块又分别连接四个出口。

<figure class="micro-diagram" style="max-width:840px; margin:1.2rem auto" tabindex="0" aria-label="四组入口、四个中间交换模块、四组出口构成的三级 Clos" markdown="1">

[![每个入口 A0 至 A3 都连接每个中间 K0 至 K3，每个中间都连接每个出口 Z0 至 Z3。C 到 M 经 A0、K0、Z0；D 到 N 经 A0、K1、Z1，使用不同的级间链路。](assets/clos-three-stage.svg)](assets/clos-three-stage.svg)

<figcaption>细灰线表示其余候选连接，线条相交不代表电气相连。蓝色为 C → M，绿色为 D → N。两笔请求来自 A0 的不同外部输入，分别使用不同的级间输出；入口模块仍需具有相应交换能力。</figcaption>

</figure>

现在 C 可以经 K0 到达出口 Z0，D 可以经 K1 到达出口 Z1。两条路径不再需要共用 A0 的同一个级间输出。

这种通过第一阶段、第二阶段、第三阶段的多个小交换模块建立连接的方式，是典型的**三级 Clos 网络**。Charles Clos 在 1953 年的电话交换研究中，便讨论了减少候选交叉点与保持并行连接能力之间的设计取舍。

为了描述它，采用以下记法：Clos C(n, m, r)。

| 阶段 | 交换模块数量 | 每个模块的 Crossbar 尺寸 |
| --- | ---: | --- |
| 入口级 | r | n × m |
| 中间级 | m | r × r |
| 出口级 | r | m × n |

这里每个入口模块接 n 个外部输入，每个出口模块接 n 个外部输出。因此外部输入、输出各有 N = r × n 个。

每个入口模块均与每个中间模块有一条连接；每个中间模块均与每个出口模块有一条连接。各小交换模块内部都是完整的 Crossbar。

在此模型中，一对给定的外部输入与输出，可以经任意一个中间模块建立路径，因此有 m 条候选内部路径。但这些路径之间是否发生资源冲突，还取决于其他连接怎样使用各模块的端口。

## 为什么有多个中间模块仍然可能阻塞？

先缩小规模，观察只有四个外部输入、四个外部输出的三级网络，即 C(2, 2, 2)。它有两个入口模块 A0、A1，两个中间模块 K0、K1，以及两个出口模块 Z0、Z1。

这里先研究**静态连接模型**：每个外部输入、输出及每条级间链路最多同时承载一条等速单播连接。每个小 Crossbar 能同时建立端口不冲突的连接，暂不考虑包的到达时刻及缓冲。

令 C、D 都位于入口 A0，M、N 分别位于出口 Z0、Z1。再加入两个端点 E、F，分别接入口 A1、出口 Z0。

假设当前已经建立两条连接：

| 已有连接 | 使用的内部路径 |
| --- | --- |
| D → N | A0 → K0 → Z1 |
| E → F | A1 → K1 → Z0 |

此时 C 的外部输入和 M 的外部输出都未被占用。如果 C 也尝试连接 M，会出现什么？

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" tabindex="0" aria-label="四输入四输出 Clos 的结构阻塞和重排后连接成功" markdown="1">

[![初始连接 D 到 N 经 A0、K0、Z1，E 到 F 经 A1、K1、Z0。C 到 M 的新连接在 K0 遇到源侧占用，在 K1 遇到目标侧占用。重排 E 到 F 经 K0 后，K0 同时服务两对不同输入输出，C 到 M 可经 K1。](assets/clos-rearrangeable.svg)](assets/clos-rearrangeable.svg)

<figcaption>两个状态中的拓扑和外部端口完全相同。绿色为 D → N，紫色为 E → F，蓝色为新连接 C → M；橙色标出初始状态中阻止新连接使用中间模块的已占用链路。</figcaption>

</figure>

C 若选择 K0，会发现 A0 → K0 已经被 D 使用。如果选择 K1，则会发现 K1 → Z0 已经被 E 使用。

因此，虽然 C、M 两个外部端口都是空闲的，仍然无法在保持现有连接不变的情况下建立 C → M。这是交换网络的**结构阻塞（Blocking）**。

现在把 E → F 改为经 K0。K0 可以同时建立 A0 → Z1、A1 → Z0 两条不冲突的连接。原来 E 占用的 K1 → Z0 被释放，C 就可以经 K1 到达 M。

这说明当前外部连接需求本身并未超过该网络的结构容量，只是原来的内部路径配置阻挡了新连接的建立。

## 怎样理解可重排非阻塞与严格非阻塞？

对上述经典的对称三级 Clos（至少两个入口、出口模块，每组至少两个外部端口），在相同的单位速率单播连接模型下，通常区分以下两种保证。

**可重排非阻塞（Rearrangeably Nonblocking）**：任意一组外部输入输出的一对一匹配，都能找到一种内部路径配置实现它。只是增加连接时，可能需要重新安排已有连接的路径。

当 m ≥ n 时，上述经典 Clos 结构满足这一保证。原因是每个入口模块、出口模块都至多服务 n 条外部连接。

可以将这些连接在入口、出口模块之间分成至多 n 组，每组内没有两条连接共享同一个入口模块或出口模块；分别让每组使用一个中间模块，即可避免级间端口冲突。这一分组的存在由二部图边着色定理保证。

若 m 小于 n，则同一个入口模块即使面对 n 个不同外部输出，也只有 m 条级间链路。这种需求本身就不可能同时满足。

**严格非阻塞（Strictly Nonblocking）**：任意时刻，只要一对外部输入和输出均空闲，总能新增这对连接，并且不需要重新安排已经建立的连接。

可以计算这一保证需要多少个中间模块：

- 新连接的入口模块至少还有一个空闲外部输入，因此最多有 n − 1 个中间模块已被它的其他连接占用。
- 新连接的出口模块至少还有一个空闲外部输出，因此最多还有 n − 1 个中间模块因通往该出口的链路被占用而不可选。
- 两组不可选的中间模块合计最多有 2n − 2 个，即使它们完全不重合。

因此，只要中间模块数量满足：

**m ≥ 2n − 1**

就一定至少存在一个对上述入口、出口都可用的中间模块，足以保证严格非阻塞。

用刚才 n = 2 的例子来看，两个中间模块只能保证可重排非阻塞；增加第三个中间模块后，即使前两个被原有连接以最不利的方式占用，仍然有一条新路径可选。

| 中间模块数量 | 经典对称三级 Clos 的结构能力 |
| --- | --- |
| m < n | 无法实现某些合法的外部一对一匹配 |
| n ≤ m < 2n − 1 | 可重排非阻塞；不具有上述严格保证 |
| m ≥ 2n − 1 | 严格非阻塞 |

这里的保证基于前面明确的 Crossbar 模块、连接方式和单位速率单播模型。不能直接套用于非对称、多速率、多播或具有其他内部资源约束的网络。

尤其要注意，分组交换机并不是只建立一组永久连接。数据包的到达、调度、缓冲占用和接收端就绪状态会不断变化。

即使结构上能够实现非阻塞的端口匹配，实际硬件也可能因为仲裁、队列、同一输出竞争或下游暂时停收而产生等待。此前的[队头阻塞与 VOQ](b04-switch-buffers.md)仍会影响真实推进能力。

## 多级交换究竟节省了什么？

按照刚才的 C(n, m, r) 结构，计算各阶段 Crossbar 内的候选交叉点数量。

| 阶段 | 候选交叉点数 |
| --- | ---: |
| 入口级 | r × n × m |
| 中间级 | m × r × r |
| 出口级 | r × m × n |

合计为：

**候选交叉点数 = 2rnm + mr²**

注意，这是各模块支持的输入到输出连接关系总数。入口至中间级、中间至出口级分别有 rm 条连接，共有 2rm 条级间连接，不能把这两种不同的数量混在一起计算实际电路面积。

回看最初的 16 输入、16 输出例子，令 n = r = 4。也可以将输入、输出同时扩展到 64 个，令 n = r = 8。

| 外部端口（每方向） | 交换结构 | 候选交叉点数 | 结构保证 |
| --- | --- | ---: | --- |
| 16 | 单级 16 × 16 | 256 | 严格非阻塞 |
| 16 | C(4, 1, 4) | 48 | 阻塞 |
| 16 | C(4, 4, 4) | 192 | 可重排非阻塞 |
| 16 | C(4, 7, 4) | 336 | 严格非阻塞 |
| 64 | 单级 64 × 64 | 4,096 | 严格非阻塞 |
| 64 | C(8, 8, 8) | 1,536 | 可重排非阻塞 |
| 64 | C(8, 15, 8) | 2,880 | 严格非阻塞 |

这里的“外部端口”分别指该单向模型的输入数与输出数，不是双向物理端口之和。

对于 64 个输入、64 个输出的例子，多级方案在严格非阻塞条件下仍然可以减少候选交叉点。但在 16 端口的例子中，严格非阻塞的三级方案反而具有更多候选交叉点。

这说明多级交换不是在任何规模下都更划算。它提供了一种通过较小模块扩展端口数的方式，但也需要增加级间链路、相应缓冲和控制，并经过多级交换处理。

## 为什么会有 Fat-tree 和 Leaf-Spine？

回到[普通树形网络](b03-network-topologies.md)：16 个端点分成四组，每组四个端点，通过四个接入交换节点 L0 至 L3 接到同一个根节点。

如果每条双向连接的单方向容量为 W，四个端点同时向外发送时，一个接入节点可能收到合计 4W 的注入需求，但它通往根的上行连接只有 W。

上层的连接容量太小，会限制不同子树之间的通信。要缓解这个问题，可以让上层提供更大的聚合容量，例如使用更宽的连接、更多并行链路或更多交换模块。

这就是**胖树（Fat-tree）**的核心思想。Charles E. Leiserson 在 1985 年提出 Fat-tree，其连接容量可以根据不同层次的通信需求配置，而不必只改变处理器数量。

一种常见的工程实现是将前面三级 Clos 的入口和出口角色组织到同一组双向接入交换节点中，从而得到**折叠 Clos（Folded Clos）**。接入交换节点通常称为 Leaf（叶），中间级交换节点称为 Spine（脊）。

例如仍有四个 Leaf，各接四端点，再配置四个 Spine，让每个 Leaf 连接每个 Spine。

<figure class="micro-diagram" style="max-width:860px; margin:1.2rem auto" tabindex="0" aria-label="四叶四脊折叠 Clos 网络与指定等分切面" markdown="1">

[![四个 Leaf 各接四个端点，每个 Leaf 连接每个 Spine。将 L0、L1 及其八个端点分到左侧，L2、L3 和四个 Spine 及其八个端点分到右侧，切面经过八条 Leaf 到 Spine 的连接。](assets/folded-clos-cut.svg)](assets/folded-clos-cut.svg)

<figcaption>每条线表示一组全双工连接，橙色为跨越指定切面的八条连接。每个 Leaf 的四条本地端点接入连接未逐一绘制。图将 Spine 放在切面右侧便于计数，不表示实际机架或芯片中的位置。</figcaption>

</figure>

同一个 Leaf 上的两个端点可以在本地通信。对于不同 Leaf 的通信，路径经过源 Leaf → 一个 Spine → 目标 Leaf。

因此这里只有两种物理交换节点层，但一条跨 Leaf 路径经历三次交换处理。折叠后的每条 Leaf-Spine 物理连接要分别承载两个方向的流量。

在上例中，C、D 若位于 L0，M、N 位于 L1，可以分别通过不同 Spine 建立请求路径，不再只有普通树的一条上行连接可以使用。

实际数据中心中，Folded Clos 经常也被称作 Fat-tree。但 Fat-tree 强调上层聚合容量的组织，而 Leaf-Spine 描述一种连接结构；并不是任何画成两层的网络都自动满足全部非阻塞条件。

## 怎样判断网络的上层容量是否匹配？

仍然假设每个端点接入链路和 Leaf-Spine 链路的单方向容量都为 W。

每个 Leaf 接入四个端点，因此它的端点注入能力合计为 4W。若四个端点都向其他 Leaf 发送，就需要上行路径服务这些数据。

将面向外部的端点注入容量与可用上行容量之比称为**超额订阅比（Oversubscription Ratio）**。这里比较同一方向的端口标称容量。

| 四 Leaf 的组织方式 | 每 Leaf 下联容量 | 每 Leaf 上行容量 | 超额订阅比 |
| --- | ---: | ---: | ---: |
| 普通树，一个上层交换节点 | 4W | W | 4:1 |
| 两个 Spine，每 Leaf 均连接两者 | 4W | 2W | 2:1 |
| 四个 Spine，每 Leaf 均连接四者 | 4W | 4W | 1:1 |

如果一个 Leaf 的四个端点都同时向其他组传输，第一种结构的上行最多只能承载注入能力的四分之一。

但如果通信主要发生在同一 Leaf 内，则不需要占用这些上行连接。因此超额订阅比是结构容量关系，并不表示任意具体工作负载一定受到相同比例的性能限制。

1:1 也只说明这一层的聚合上行容量与端点注入容量相等。不同的流量路径和其他层的资源竞争仍可能造成拥塞，不能把这一比例直接等同于严格非阻塞的电路连接保证。

## 什么是截面容量？

现在在上面的四叶四脊网络图中画一条虚拟的线，将 L0、L1 及其八个端点划到左侧，其余两个 Leaf、八个端点和所有 Spine 划到右侧。

任何从左侧端点发往右侧端点的数据，都至少要经过一条跨越这条线的连接。

统计所有从左侧到右侧的跨界链路容量之和，就得到这个方向的**截面容量（Cut Capacity）**。

在这个指定划分中，左侧有两个 Leaf，每个 Leaf 有四条通向右侧 Spine 的连接，所以左向右的截面容量为 8W。

如果只使用两个 Spine，就只有四条跨界连接，容量为 4W。普通树若将根节点放在右侧，则只有两条跨界连接，容量为 2W。

假设 W = 16 B/周期，时钟为 1 GHz，即 16 GB/s 的单方向原始传输容量。这与此前的 16 B Flit 链路口径一致。

| 指定的左右端点等分截面 | 单方向跨界连接数 | 左向右容量 |
| --- | ---: | ---: |
| 普通树 | 2 | 32 GB/s |
| 两个 Spine | 4 | 64 GB/s |
| 四个 Spine | 8 | 128 GB/s |

对于八个左侧端点同时以每个 W 的速率持续向右侧注入数据的工作负载，四个 Spine 的例子在这个截面上有足够的标称容量；普通树则不可能承载全部需求。

这只是一个必要条件。还需检查具体目的端的容量、路径使用情况以及节点处理能力，才能判断真实可达到的传输率。

如果研究网络的**对分带宽（Bisection Bandwidth）**，一般需要在规定的等分划分中取最小截面容量，而不只是任意选择一条切线。此处的等分对象是终端，交换节点可按合法划分放入两侧。

全双工连接可以分别提供两个方向的容量，但不能把双向合计容量作为一个方向的可用容量，也不能把链路原始传输容量直接当作有效读数据吞吐率。[链路带宽与有效吞吐](../01-foundations/a05-link-metrics.md)中已建立相应的统计口径。

## 多级交换在真实系统里怎样使用？

Google 的 Jupiter 网络研究介绍了数据中心通过多级 Clos 和通用交换芯片扩展网络规模的实践。其价值不仅在于连接数量，也在于交换设备的模块化组织和系统控制。

NVIDIA HGX AI Factory 的参考架构同样采用 Leaf-Spine 组织 GPU 计算网络，通过网络接口连接计算节点。这是跨节点的数据中心网络设计，不是 GPU 芯片内部的交换结构。

这些系统并不能通过拓扑名称直接得到应用性能。例如[专家并行](../../compiler-runtime/09-distributed-execution/i03-expert-parallelism.md)中的 All-to-All 首先描述不同参与者之间的数据需求。将其映射到真实的 Leaf、Spine、网卡及目标端口之后，才能计算各物理资源承担的流量。

除了上述结构，也可以采用更复杂的多级、分组式拓扑。可继续选读[Flattened Butterfly 与 Dragonfly](../../interconnect/NOC/03-topology/flattened-butterfly-dragonfly.md)和[多 Chiplet 系统的互连拓扑](../../interconnect/D2D/03-system-design/multi-chiplet-topology.md)。这些结构还需要结合端口规模、物理跨度及实际链路能力分析。

## 回看交换架构与拓扑

至此，可以把一笔通信需要的资源分成几个彼此关联的问题：

- [共享连接与 Crossbar](b01-shared-bus-and-crossbar.md)：不同输入、输出在结构上能否同时建立连接？
- [交换节点](b02-switch-node.md)：一个包怎样取得出口并通过节点内部的数据通路？
- [网络拓扑](b03-network-topologies.md)：多个节点之间能够形成哪些路径，路径经过哪些共同资源？
- [缓冲与队列](b04-switch-buffers.md)：已有路径暂时不可用时，包存放在哪里，其他包能否独立前进？
- 多级交换：如何在规模增长时选择模块与级间连接，建立满足容量和连接需求的网络？

这些结构知识能够说明数据**可能**从哪里经过，以及哪些资源需要共用，却不能单独决定实际执行过程。下一专题[路由、仲裁与流控](../03-routing-and-flow-control/README.md)将深入讨论怎样选择路径、分配交换机会以及让包在有限资源下正确推进。

- [上一篇：为什么一个阻塞的数据包会挡住另一个可以发送的数据包？](b04-switch-buffers.md)
- [返回交换架构与拓扑](README.md) · [新版系列导读](../README.md)

## 参考资料

- Charles Clos, [A Study of Non-Blocking Switching Networks, Bell System Technical Journal (1953)](https://www.nokia.com/bell-labs/publications-and-media/publications/a-study-of-non-blocking-switching-networks/)：多级交换与减少交叉点的设计背景。
- Stanford EE384Y, [Introduction to Clos Networks](https://web.stanford.edu/class/ee384y/Handouts/clos_networks.pdf)：三级 Clos 的可重排、严格非阻塞条件与严格非阻塞证明。本文使用 C(n, m, r) 记法，与讲义中部分变量符号不同。
- Charles E. Leiserson, [Fat-Trees: Universal Networks for Hardware-Efficient Supercomputing, IEEE Transactions on Computers (1985)](https://www.cs.uic.edu/~balajee/550-papers/fat-tree-orig.pdf)：胖树的层级容量组织及原始理论模型。
- IETF, [RFC 7938: Use of BGP for Routing in Large-Scale Data Centers, §3.2 (2016)](https://www.rfc-editor.org/rfc/rfc7938.html#section-3.2)：Folded Clos、Leaf-Spine 和上下联容量比。
- Carnegie Mellon University, [15-418/618: Interconnection Networks](https://www.cs.cmu.edu/afs/cs/academic/class/15418-f24/www/lectures/14_interconnects.pdf#page=12)：截面及最小等分割容量。
- Arjun Singh et al., [Jupiter Rising: A Decade of Clos Topologies and Centralized Control in Google's Datacenter Network](https://research.google/pubs/jupiter-rising-a-decade-of-clos-topologies-and-centralized-control-in-googles-datacenter-network-2/)：实际数据中心多级 Clos 设计。
- NVIDIA, [HGX AI Factory Reference Architecture: Network Logical Architecture](https://docs.nvidia.com/reference-architectures/hgx-ai-factory-h100-h200-b200/network-logical-architecture)：GPU 集群 Leaf-Spine 网络案例。
- 既有 Wiki：[Tree 与 Fat-tree](../../interconnect/NOC/03-topology/tree-and-fat-tree.md)、[拓扑设计指标](../../interconnect/NOC/03-topology/topology-design-metrics.md)、[Clos、ECMP 与多轨](../../interconnect/NETWORK/02-ethernet-and-ip/clos-ecmp-and-rails.md)。
