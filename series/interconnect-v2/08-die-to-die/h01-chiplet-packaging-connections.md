# 把两颗裸片放进同一个封装，为什么还需要专门的互连？

在[片上 NoC](../06-soc-interconnect/f05-axi-noc-network-interface.md)的算例中，计算单元 C 从 SRAM 控制器 M 所管理的地址 `0x4000_0120` 读取一个 32 位整数，得到 42。请求在片上网络中转发，响应最终回到 C 的 AXI 接口。

现在，我们把 C 与 M 放在两块不同的裸片上，再把它们装进同一个封装。对于 C 来说，仍然希望发出同样的读取请求，得到同样的 42。

但对于硬件来说，原来连续的片内布线路径已经在裸片边界断开。需要建立裸片到裸片（Die-to-Die，D2D）的连接。怎样让这一次读取继续发生？

## 为什么把一个系统拆成两块裸片？

如果所有功能都位于同一块裸片（Die）上，计算逻辑、存储控制器和 I/O 电路可以通过片内金属布线连接。这样的系统通常称为单片式设计（Monolithic Design）。

但这些功能并不一定适合使用相同的制造工艺。例如，计算逻辑可能从更先进工艺的面积和性能中获益，而 I/O 电路可能更重视耐压、接口特性与制造成本。

一种选择是将计算功能单独做成计算 Die A，把存储控制器和外部 I/O 接口放到 I/O Die B。这里继续令 B 上的 M 管理原来的 SRAM 地址窗口：`0x4000_0000`～`0x4000_FFFF`。本次读取的是偏移 0x120 处的 4 B 数据，假设不存在需要维护的缓存副本。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同一笔 4 B 读取在单裸片中经过片上互连；拆分后从计算裸片 A 跨越封装连接到 I/O 裸片 B 的 M，响应再回到 C。](assets/h01-monolithic-versus-chiplet.svg)](assets/h01-monolithic-versus-chiplet.svg)

<figcaption>蓝色为读请求，绿色为读响应。只改变物理划分，不改变本例的地址、数据和发起端观察到的事务契约；省略具体片上网络拓扑。</figcaption>

</figure>

为与其他裸片共同组成系统而设计的功能裸片，通常称为**芯粒（Chiplet）**。芯粒没有统一的面积阈值，也不要求一定来自不同厂商。

| 概念 | 指什么 |
| --- | --- |
| Die（裸片） | 从晶圆分割出来的单块半导体器件，可以实现完整系统或部分功能。 |
| Chiplet（芯粒） | 以协同集成为目的设计的功能裸片，例如计算芯粒、I/O 芯粒。 |
| Package（封装） | 集成裸片及连接、支撑、供电和保护等结构，并提供面向外部系统的接口。 |

Die 说的是制造出来的对象，Chiplet 强调它在系统中的角色。封装内的被动硅中介层虽然也是硅结构，却不是本例中负责计算或 I/O 的功能芯粒。

将功能拆分后，同一个计算芯粒可以和不同数量或配置的芯粒组合。对于一定的制造缺陷条件，较小的裸片也可能更容易获得可用器件。

但是，切分系统不能消除计算端与存储之间的通信。它只是把原来的一部分片内通信转移到了封装内。新增的接口电路、封装布线、组装、测试和散热都会产生代价。

因此，芯粒并不必然比单片方案更便宜或更快。[OCP 的异构芯粒集成成本研究](https://www.opencompute.org/chiplets/66/cost-modeling-analysis-for-heterogeneous-integration-of-chiplets)讨论了多个制造与集成环节的共同影响。

## 两块裸片之间，电信号经过什么地方？

A 和 B 已经是两个独立的硅体。如果 A 的电路要改变 B 的输入信号，就需要在两端电路之间建立导电路径。

发送端的物理接口产生电信号，信号经过裸片上的金属布线、接点以及封装内的连接结构，到达接收端的物理接口。接收端再根据约定的电气条件和时序恢复数据。

裸片在封装中的放置方式和布线结构会改变这条路径。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![封装剖面示意：2D 经过封装基板，2.5D 经过整片中介层或局部硅桥，3D 经过相邻裸片的垂直连接界面。](assets/h01-package-cross-sections.svg)](assets/h01-package-cross-sections.svg)

<figcaption>示意图不按比例绘制，只跟踪一条 A 到 B 的代表性信号通路。省略其他信号、时钟、供电、接地、回流、机械和热设计结构。</figcaption>

</figure>

### 裸片并排，通过封装基板连接

在常见的 2D 多裸片封装中，A、B 并排放置在封装基板上。两颗裸片分别通过焊盘与凸点连接到基板，基板上的布线将它们相连。

这种路径不一定需要额外的硅中介层。但基板能提供多少布线通道、接点可以安排多密、信号要经过多远，都会限制两颗裸片之间的接口规模。

### 裸片仍然并排，增加高密度布线结构

在 2.5D 集成中，通常在并排的功能裸片之间使用密度更高的中间连接结构。它可以是覆盖多个裸片的硅中介层，也可以是重布线层（Redistribution Layer，RDL）构成的中介层。

如果只有 A 与 B 相邻边缘需要高密度连接，不必用整块硅覆盖两颗裸片下方。还可以使用局部硅桥，主要的高密度跨 Die 信号从桥内经过，其余连接按设计由 RDL 或封装基板承载。

例如，TSMC 的 [CoWoS](https://3dfabric.tsmc.com/english/dedicatedFoundry/technology/cowos.htm) 包含硅中介层、RDL 中介层及局部硅互连方案；Intel 的 [EMIB](https://www.intel.com/content/www/us/en/foundry/packaging.htm) 是嵌入封装基板的局部硅桥技术。

### 裸片上下堆叠，缩短相邻层之间的连接

3D 集成将功能裸片上下放置，使它们可以通过相邻面的连接界面交换信号。层间电气连接可通过微凸点（Micro-bump），也可使用铜与介质直接键合的混合键合（Hybrid Bonding）。

硅通孔（Through-Silicon Via，TSV）则是穿过硅体的导体。当信号或供电需要通过一层硅到达另一侧时，才需要相应的穿硅连接。

所以，不能把 TSV 与两颗裸片之间的直接键合混为一谈。2.5D 的硅中介层也可具有 TSV，负责向下连接基板；在中介层内横向到达另一颗芯粒的信号，则不一定经过 TSV。

更多工艺与剖面细节可见[封装技术分类](../../chip-development/FAB/wiki/04-back-end-packaging/packaging-taxonomy.md)及[硅通孔](../../chip-development/FAB/wiki/04-back-end-packaging/3d-routes/tsv-through-silicon-via.md)。

## 能把信号送到对面，为什么还不能完成读取？

假设我们已经选好了封装，把 A 和 B 的接点连通。此时有了一条物理路径，却还没有规定这条路径传送的是什么。

例如，C 提交的读地址并不是一根电线上独立传送的数值。B 还要知道这是一次读取、目标在哪里、需要几个字节，以及如何把结果交还给原请求。

可以把这个问题分成三个层次。以 UCIe 1.1 的传统分层架构作为例子：

<figure class="micro-diagram" style="max-width:920px; margin:1.2rem auto" markdown="1">

[![A 与 B 各自具有 Protocol、Die-to-Die Adapter 和 PHY；两端 PHY 由封装内电气通道连接，而上层各自维持消息与传输规则。](assets/h01-layer-contracts.svg)](assets/h01-layer-contracts.svg)

<figcaption>三个层次描述不同的接口职责，不是三个独立芯粒。物理信号真正穿越封装通道，上层协议的逻辑通信要经过下层承载。具体标准及工作模式不一定采用完全相同的分层名称或功能。</figcaption>

</figure>

| 层次 | 在本次读取中解决的问题 |
| --- | --- |
| Protocol（协议层） | 消息代表读取还是写入？携带什么地址、操作属性和响应信息？什么条件下可以宣布事务完成？ |
| Die-to-Die Adapter（适配层） | 怎样把上层提供的传输对象交给底层，接收后怎样交还上层？在所选模式需要时处理格式、链路级校验与重放等。 |
| PHY（物理层） | 怎样将数字信息变成经过封装通道的电信号，并在另一端按约定恢复；怎样组织数据线、时钟、对齐和物理初始化？ |

注意，封装布线自身只承载电信号。它不会识别读取地址，也不会保存待返回的事务信息。

即使两端 PHY 能正确传送比特，若适配层不理解对端的传输格式，或者上层协议对地址及响应的约定不一致，读取仍不能正确执行。

上电后也不能把这几层的就绪混为一谈：物理链路能够传输之后，适配层还要处于允许交付的状态；系统还需要完成必要的地址、路由和端点资源配置。两端遵循同名标准，不代表支持相同版本、封装接口、协议模式及可选能力。

关于物理链路怎样达到工作条件，可参见[两端怎样判断一条高速链路已经可以工作？](../16-electrical-links/p06-link-training-and-signal-quality.md)。

UCIe 是一种对多个层次规定接口契约的标准。在 UCIe 1.1 中，Protocol 与 Adapter 之间的数字接口称为 FDI，Adapter 与 PHY 之间称为 RDI。在具体模式中，Adapter 的可靠性职责有所不同。

其他标准并不必然定义同样的层次。例如，OCP 的 BoW PHY 2.0 主要描述物理接口，OCP 还另有 BoW 事务与链路层规范；AIB 规范定义宽并行物理接口；Arm CHI C2C 则面向 CHI 消息的片间承载。它们不是处于同一抽象层次的可直接替换接口。

UCIe 与各标准的详细模式、版本和互操作条件将在后面的文章中比较。当前只需建立一个判断：**封装结构提供路径，PHY 传输信号，适配与协议约定让传输真正成为有意义的通信。**

## 回到这笔读取：什么才叫完成？

在拆分后的系统中，C 仍然提交 AXI 读请求。A 上的跨 Die 网关需要接住或转发这份请求，并按系统约定保留能够关联返回数据的信息。

B 接收并恢复读取消息，使其能进入 B 内的片上互连，最终交给 M。M 接纳请求、访问 SRAM，再沿返回方向交付 42。

<figure class="micro-diagram" style="max-width:940px; margin:1.2rem auto" markdown="1">

[![读请求从 C 经 A 网关、跨 Die 链路和 B 网关传到 M；返回数据经历相反的跨 Die 方向；只有原 AXI 读响应完成握手，C 才收到 42。](assets/h01-read-completion.svg)](assets/h01-read-completion.svg)

<figcaption>事件先后关系示意，不代表固定周期。即使 B 已收齐请求，或 A 已收齐响应的链路传输对象，也不等于原 AXI 事务已完成。</figcaption>

</figure>

在本例中，应区分以下几个事件：

- B 的物理接口收到信号并恢复比特。
- B 的接收逻辑取得完整请求，M 随后接纳并执行读取。
- A 取得完整响应，恢复原请求所对应的 AXI 数据及状态。
- C 与 A 侧接口完成最后的读响应握手，C 收到 42；C 内部结果何时可用还取决于其写回通路。

如果 B 的网关没有空闲缓冲，或者 M 暂时不能接纳请求，即使封装通道能正常传输，系统也不能无限制地继续发送请求。跨 Die 网关必须参与资源管理和反压。

这些职责可以由独立模块实现，也可以与网络接口、协议层或其他逻辑组合。仅凭模块名称无法确定事务状态保存在哪里。

## 封装连接越密，系统就越快吗？

封装内通道通常较短，可以在合适的工艺和电气条件下采用许多并行的数据连接，并把发送端的时钟转发给接收端。短距链路也可以采用串行方式，具体取决于通道和接口设计。

先不指定某种实际标准，只假设 A 到 B 和 B 到 A 各有 16 条独立的数据线，每条以 8 Gb/s 的原始比特率传输。这里每线速率已经包含其实现采用的全部传输边沿。

单方向原始数据线带宽为：

$$
B_{raw}=\frac{16\times 8\ \mathrm{Gb/s}}{8}=16\ \mathrm{GB/s}
$$

两个方向可同时工作时，双向合计为 32 GB/s。但是返回方向仍然只有 16 GB/s，并不会因为另一个方向空闲就自动变成 32 GB/s。

如果有 16 B 的传输对象要在这一方向连续送出，理想占线时间为 1 ns；若为 64 B，则是 4 ns。这些数字只表示连续发送相应比特所需的时间，不包括额外编码与协议开销、排队、传播、采样、目标访问和返回匹配。

本例真正需要的有效读取量仍然只有 4 B。它可能被承载在更大的传输对象中，所以不能直接从 16 GB/s 推出每秒完成多少笔这种读取。

增加数据线数量可以提高原始带宽，却会消耗裸片上的接口边缘或键合面积、接点和布线资源。提高每线速率也要满足通道的信号与时序要求。详细原因见[并行与串行电链路](../16-electrical-links/p01-parallel-and-serial-links.md)。

既有带宽分析中的[原始带宽与有效交付量](../01-foundations/a05-link-metrics.md)仍然适用。系统吞吐还取决于读取可以同时在途多少笔，以及 M 和返回路径能够服务多少数据。

## 真实系统怎样利用这种划分？

AMD EPYC 9005 系列处理器将计算核心组织在多个 CCD（Core Complex Die）中，通过 GMI 连接中央 I/O Die。I/O Die 提供 DDR5 内存接口、外部 I/O 及内部数据交换等功能。该系列的 Zen 5 / Zen 5c CPU 工艺分别为 4 nm / 3 nm，I/O Die 为 6 nm，说明功能拆分可以支持不同工艺的组合。

这是计算芯粒通过 I/O 芯粒访问内存的真实产品实例，与本文的功能划分相似。它使用 AMD Infinity Fabric，不能据此假定它采用 UCIe，或者其内存访问与本文的非一致性教学算例具有完全相同的语义。[AMD EPYC 9005 架构总览，2025 年 4 月，第 5 页](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/user-guides/58462_amd-epyc-9005-tg-architecture-overview.pdf#page=5)、[第五代 EPYC 架构资料，第 7 页](https://docs.amd.com/api/khub/documents/UIqhAbjRhgnzgzzdVU4pUw/content#page=7)

AMD MI300X 则进一步结合了垂直集成的计算与 I/O 芯粒和封装内 HBM 存储堆栈。HBM 堆内的垂直连接与 HBM 到逻辑芯粒的连接是不同的物理及接口边界，不能把它们都视为同一种通用 D2D 协议。[AMD MI300X 架构资料](https://instinct.docs.amd.com/projects/amdgpu-docs/en/docs-30.10.1/gpu-partitioning/mi300x/overview.html)

读者可结合[存储系统集成与封装](../../storage-v2/10-system-integration/j05-memory-packaging-and-integration.md)进一步理解 HBM 组织与连接资源。

## 接下来怎么读

我们已经知道为什么两颗裸片之间需要一条专门的物理与逻辑通信路径。但还有一个问题没有解决：A 接纳请求后究竟留下什么状态，B 怎样恢复请求，返回的 42 又如何准确对应原来的读取？

接下来阅读[一笔访问怎样跨越 Die 边界并正确返回？](h02-die-to-die-transaction-path.md)，沿同一个地址和同一笔读事务，展开跨 Die 网关的数据通路、封包、返回匹配和资源流控。随后再研究链路怎样建立、维护、恢复以及多芯粒系统怎样组织。

- [Chiplet 与封装内互连导读](README.md)：查看后续阅读顺序。
- [一笔 AXI 事务怎样穿过片上 NoC？](../06-soc-interconnect/f05-axi-noc-network-interface.md)：补充本例的地址、接口、标签和返回匹配前置认知。
- [链路重置或降级时，在途事务怎么办？](../04-link-reliability/d03-link-lifecycle.md)：了解链路状态和事务状态为什么需要分开。

## 参考资料与适用范围

- [OCP：芯粒模型标准化建议](https://www.opencompute.org/documents/ocp-odsa-cdx-proposed-standardization-of-chiplet-models-for-heterogeneous-integration-2-pdf)，芯粒概念及集成边界。
- [TSMC 3DFabric](https://3dfabric.tsmc.com/english/dedicatedFoundry/technology/3DFabric.htm)、[SoIC](https://3dfabric.tsmc.com/english/dedicatedFoundry/technology/SoIC.htm)，封装与堆叠实例。
- [UCIe Consortium 2022 公开白皮书，第 4–5 页](https://www.uciexpress.org/_files/ugd/0c1418_c5970a68ab214ffc97fab16d11581449.pdf)，介绍初始分层和标准及先进封装接口。
- [UCIe Consortium Hot Chips 2023 公开教程：Protocol](https://hc2023.hotchips.org/assets/program/tutorials/ucie/UCIe%20Protocol.pdf)、[UCIe 1.1 规范公开副本（第 2、3 章等）](https://tmng-al.uspto.gov/resting2/api/casedoc/cms/case/99231699/tmdocument/20250612064611159321SPE0011.pdf)。本文采用 1.1 传统分层作认识模型，不用它代替新版本全部功能。
- [UCIe Consortium 发布公告](https://www.uciexpress.org/press-releases)：截至 2026 年 12 月，联盟已公告 UCIe 4.0；2.0 及以后版本的扩展能力须按对应规范与模式判断。
- [OCP BoW PHY 2.0](https://www.opencompute.org/marketplace/it-infrastructure/bunch-of-wires-bow-phy-specification-2-0/) 与 [OCP BoW Transaction and Link Layer](https://www.opencompute.org/chiplets/25/transaction-and-link-layer-specification-for-bunch-of-wires-bow-interfaces)，两个规范的职责范围不同。
- [CHIPS Alliance AIB 规范仓库](https://github.com/chipsalliance/AIB-specification)、[Arm AMBA CHI C2C Architecture Specification（IHI0098A）](https://documentation-service.arm.com/static/691c2cfd69f16e048ca621a4)，物理接口与事务承载的不同观察层次。
- [旧版：芯粒怎样在封装内连接？](../../interconnect/D2D/01-foundations/in-package-connections.md) 及 [旧版：芯粒是什么，为什么要把系统拆开？](../../interconnect/D2D/01-foundations/what-is-a-chiplet.md)，保留原始资料供对照学习。
