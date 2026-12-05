# 为什么 UCIe、BoW 和 AIB 不能只按照带宽比较？

经过前面几篇，我们已经建立了一条从计算 Die A 到 I/O Die B 的通信路径。C 读取地址 `0x4000_0120` 中的 4 B 数据，M 返回 42。

现在考虑一个真实的架构设计问题：如果希望换一种封装内互连接口，应选择 UCIe、BoW，还是 AIB？

有一种接口声称具有更高的每线速率，另一种能够提供更多的数据线，还有一种提供协议承载及链路恢复机制。它们比较的是同一个东西吗？

## 先确定我们究竟要替换什么

对于 C，这次读取的行为没有改变：提交地址与读属性，等待与原事务对应的数据和状态。

在[跨 Die 事务路径](h02-die-to-die-transaction-path.md)中，A 侧网关保存原 AXI ID=0，分配 Tag 7；B 侧网关恢复本地访问，分配 ARID=2。返回数据再沿相反方向匹配到原请求。

如果更换封装内连接，至少需要解决以下三个不同的问题：

- 两颗裸片怎样连接并在规定的时序及电气条件下传输比特？
- 双方怎样组织传输对象、分配接收资源，并按适用规则处理错误？
- 怎样表达一笔读写、匹配返回值并保证原来的事务语义？

不同规范对这些问题的覆盖范围并不一样。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![UCIe 1.1 平面连接覆盖 PHY、Adapter 和所选协议映射；BoW PHY 2.0 与独立 TLL 规范分别覆盖物理接口和事务流／链路组织；AIB 2.0 着重并行接口及逻辑侧适配；CHI C2C 是协议消息承载组织而非指定 PHY。](assets/h04-standard-scope.svg)](assets/h04-standard-scope.svg)

<figcaption>图比较规范覆盖的职责，不表示不同标准的模块可以直接连接。协议层、事务层、链路层及 Adapter 的名称与具体职责必须按各自规范理解。</figcaption>

</figure>

### UCIe：定义多个层次之间的共同承载契约

沿用之前的 UCIe 1.1 平面连接基线。UCIe 定义 PHY、Die-to-Die Adapter 及适用的协议承载方式，并提供 FDI 和 RDI 等本地接口契约。

它可以承载相应版本的 PCIe、CXL 和 Streaming。在支持的模式下，Adapter 还负责选定的 Flit 格式及 CRC、重放等链路服务。

但 PCIe 和 CXL 自身仍定义各自的事务语义。若希望传输自定义的 AXI 消息，还要选择双方一致的映射，UCIe 并不会自动提供任意 AXI 事务的转换方式。

### BoW：区分物理接口与独立的事务、链路规范

OCP 的 Bunch of Wires（BoW）PHY 2.0 主要规定数据线、时钟、电气与时序、PHY 逻辑侧接口以及配置等要求。

也就是说，它首先解决信息怎样在两个物理端点之间交付。即使 PHY 已正确恢复数据，B 还要知道这些数据代表读请求、响应还是其他消息。

OCP 还独立提供 Transaction and Link Layer（TLL）Rev A、1.0 规范。它规定事务流到链路传输的组织方式，包括相关流控和复用契约。

例如，可以将本地 SoC 协议映射到事务流，再由链路层组织数据并交给 BoW PHY。具体协议变体、事务语义及两端使用的一致映射仍须按规范和实现核对。

TLL 1.0 对事务层包规定了单比特纠正、双比特检测（SECDED）的 ECC 保护。这与前面分析的 UCIe Adapter CRC 检测及重放方案不同。BoW PHY 的可选 FEC 信号线仅是连接资源，也不能据此推断它必然承载 TLL 规定的 ECC。

因此，不能说整个 BoW 规范体系只有 PHY，也不能认为任何支持 BoW PHY 的两个芯粒都已经实现同一种事务及链路层。

### AIB：着重于宽并行的芯粒间数据接口

Advanced Interface Bus（AIB）定义封装内的并行数据接口。本文选择 CHIPS Alliance 的 AIB 2.0 规范作为比较对象。

其物理连接、数据和时钟组织、逻辑侧适配及初始化等职责有对应的接口约定。即使它具有称为 Adapter 的逻辑模块，也不能据此假定其功能和 UCIe 的 Die-to-Die Adapter 完全相同。

如果要通过 AIB 完成 C 的读取，系统仍需要实现双方约定的消息格式、访问目标、返回匹配、顺序和流控。AIB PHY 并不会因为 42 出现在接收数据口就自动完成原 AXI 事务。

例如，Intel 的 AIB 资料展示了通过中介层或硅桥连接芯粒的思路；AIB 规定接口，EMIB 则是一种局部硅桥封装技术，两者不是同一类对象。

## 在三种方案中，数据如何经过封装？

接下来仅观察 PHY 所使用的活动数据连接。为了能和已有算例关联，先选取 UCIe 和 BoW 的可比速率条件，再观察一个已公开的 AIB 2.0 实现。

<figure class="micro-diagram" style="max-width:980px; margin:1.2rem auto" markdown="1">

[![三种单方向配置：UCIe 1.1 Standard Package x16 在8 GT/s，BoW-128的16条数据线在8 Gb/s，公开Arvon AIB 2.0通道40条数据线在4 Gb/s，单方向原始带宽分别16、16、20 GB/s。](assets/h04-physical-lanes-and-timing.svg)](assets/h04-physical-lanes-and-timing.svg)

<figcaption>配置对照，不是各标准的全部规格或最大带宽排名。只计算活动数据线，不计时钟、控制、边带、冗余、供电、接地及反方向。</figcaption>

</figure>

### UCIe 1.1：以一个标准封装模块为观察单位

一个标准封装（Standard Package）模块具有每方向 16 条单端数据 Lane，以及规定的时钟、Valid、Track 和边带等连接资源。

先进封装（Advanced Package）配置还定义了 x32、x64 等模块及相应的修复和布线要求。模块可以在符合规则的系统中聚合，但不能仅根据名称就认为可以任意增减数据线。

现在假设两端共同选择标准封装 x16 的 8 GT/s 模式，每次传输承载一个数据位。单方向原始数据线带宽为：

**16 × 8 Gb/s ÷ 8 = 16 GB/s**

这与我们前面一直使用的教学带宽数值相同。不过，16 B 的教学 Flit 不能被当作实际 UCIe 协议 Flit 或物理传输单位。

### BoW PHY 2.0：以一个单向 Slice 为观察单位

BoW PHY 2.0 中，一个普通宽度的单向 Slice 具有 16 条单端数据线与一对差分转发时钟连接。还允许按相应配置使用额外的 FEC、AUX 信号。

一个 BoW-128 配置以 4 GHz 的转发时钟工作，数据在两个边沿传输（DDR），所以每条数据线的比特率是 8 Gb/s。

此时每个传输时隙有 16 bit 数据。连续传送一个 128 bit 的字需要八个传输时隙，即四个时钟周期。4 GHz 的周期为 0.25 ns，因此理想占线时间是 1 ns。

单方向原始带宽仍为 16 × 8 Gb/s ÷ 8 = 16 GB/s。每线 8 Gb/s 已经计入两个时钟边沿，不能再次乘以 2。

BoW 也定义了半宽等配置。普通 Slice 在工作时沿一个方向传输；可配置方向并不表示同一组连接可以同时收发。本例的读响应需要反方向相应的 Slice 和连接资源。

### AIB 2.0：以 Arvon 的一个通道为观察单位

Arvon 是公开发表的异构芯粒研究系统，使用 EMIB 将 FPGA 与 DSP 芯粒组合。其中 DSP 芯粒之间的 AIB 2.0 接口实现提供一个具体的工程对照。

该实现的一个 AIB 2.0 通道具有 40 条发送数据线及 40 条反方向接收数据线。假设使用论文中的每线 4 Gb/s 条件，与其 2 GHz 双沿时钟配合。

在一个 0.5 ns 的时钟周期中，40 条线路共能传输 80 bit。因此，单方向原始带宽为：

**40 × 4 Gb/s ÷ 8 = 20 GB/s**

两个相反的方向同时满载时，原始带宽合计可以为 40 GB/s，但读取的响应方向仍为 20 GB/s。论文中的双向合计能力不能直接与前面两个单向数值比较。

该实现还提供可选的数据总线反转（DBI）机制，其中每 20 个数据位置包含 19 bit 信息及 1 bit 反转指示。启用该方式时，计算协议及其他开销之前的信息容量上界为 20 × 19/20 = 19 GB/s。

以上线数、时钟频率和具体 DBI 配置均来自 Arvon 实现，不能推广成每个 AIB 2.0 通道的固定配置或应用有效吞吐。

## 相同的原始带宽为什么还会产生不同的物理代价？

UCIe x16 与普通 BoW-128 在上述假设下都提供单向 16 GB/s。Arvon 的 AIB 示例用更多的数据连接获得了稍高的原始带宽。

但当两块芯粒只能提供有限的相邻边缘或连接区域时，数据路径的数量就成为新的约束。除了数据连接，还需要为时钟、控制、供电、接地和其他功能留出位置。

考虑一个不绑定任何标准的独立物理模型：假设采用单端宽并行 NRZ 的 16 条数据线，每条 8 Gb/s；或者采用四条 32 Gb/s 差分 NRZ 串行数据 Lane。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同样16 GB/s单方向原始带宽：16条8 Gb/s单端数据路径与4条32 Gb/s差分串行Lane，数据导体数和每符号时间不同。](assets/h04-equal-bandwidth-different-wires.svg)](assets/h04-equal-bandwidth-different-wires.svg)

<figcaption>独立教学对照，不对应某种特定 PHY 的完整引脚布局或实测结果。仅比较数据导体和原始容量，未规定参考时钟及其他信号的数量。</figcaption>

</figure>

四条差分串行 Lane 需要八个数据导体，数量少于前面的十六个单端数据导体。但两种配置的收发器、时钟方式、终端、布线间距和通道条件也可能不同。

并行接口可用较多的连接降低每线速率，接收端仍需要控制多条数据线与随路时钟的偏斜。较高速的串行接口可以减少数据路径数量，但通常需要更严格的信号和时序条件，以及适用的串并转换和时钟恢复电路。

串行并不意味着一定使用嵌入时钟，并行也不意味着不需要训练或串并转换。BoW 本身就可以用较宽的本地逻辑接口连接 PHY 内部的串行化逻辑。

实际上，封装内也有针对短距高速串行互连的 OIF CEI-112G-XSR+ 等规范，并非只能采用宽并行。详细的短距并行、串行、PAM4 与通道预算对照可见[电链路接口选择](../16-electrical-links/p07-electrical-link-budget-and-selection.md)。

因此，比较带宽密度时，还要明确究竟是每毫米芯片边缘、每平方毫米连接面积，还是整个 PHY 的面积；不能用数据线数量代替实际实现的面积和功耗。

## 怎样从数据线带宽得到读事务的有效带宽？

现在返回 C 的这笔 4 B 读取。之前的教学系统使用一份 16 B 请求和一份 32 B 响应。后者包含 16 B 响应头、4 B 读数据及 12 B 填充。

如果 B 能以 16 GB/s 连续发送这种 32 B 响应，仅从回程原始容量计算的有效读带宽上界为：

**16 GB/s × 4/32 = 2 GB/s**

然而，这个 4/32 比例属于我们自己的消息组织方式，不是 BoW、AIB 或 UCIe 的通用固定效率。

为了把物理带宽与协议代价分开观察，暂时假设这三种物理实现都能承载完全相同的教学响应格式，且不引入额外开销或发送间隙。

| 可供教学格式使用的单方向容量（假设） | 仅由回程容量得到的有效读带宽上界 |
| ---: | ---: |
| 16 GB/s | 2 GB/s |
| 20 GB/s | 2.5 GB/s |
| 19 GB/s（Arvon 示例启用 DBI 后的信息量） | 2.375 GB/s |

上表只比较相同响应格式在不同容量下的结果，不表示实际三种标准达到了这些应用带宽。任何额外的映射、编码、流控、片上服务和在途窗口限制都需要另计。

例如，在[UCIe Flit 承载](h02-die-to-die-transaction-path.md)的实际 Format 2 例子中，68 B Flit 包括 64 B 协议信息和 4 B 适配层开销。

若单方向原始带宽为 16 GB/s，且持续发送完整的这类 Flit，暂不考虑其他开销，那么协议信息容量上界为 16 × 64/68 ≈ 15.06 GB/s。

这个 94.12% 是所选 Flit 格式中的协议信息比例，不是应用数据效率。上层消息里仍可能包含地址、类型、事务标识和填充；一笔读也不一定独占一个 Flit。

比较两种实现的实际应用带宽，需要在相同业务、方向、保护机制及观测边界下计算或测量。已有的[互连带宽与延迟](../01-foundations/a05-link-metrics.md)分析方法仍然适用。

## 如果需要的是另一种通信契约，应该选择什么？

除了上面三种接口，还可以观察三个有代表性的例子。它们帮助理解为什么接口选择往往发生在不同的职责层次。

### 选择 BoW.Flexi 时，读取可以采用不同的消息格式

BoW.Flexi 1.0.0 是 OCP 的另一套规范，范围包含事务层、链路层和 PHY。它不能直接按照前面的 BoW PHY 2.0 DDR Slice 规则计算。

沿用同一个 SRAM 字的地址及内容，但现在让 A、B 各自具有相应的 AHB 桥接逻辑。原来的 AXI 发起方 C 如仍保留，则还需要满足语义的本地 AXI/AHB 转换。

参照 BoW.Flexi 1.0.0 附录 A 的 AHB 桥示例，假设只观察一笔普通的系统接口读取；选用 32 bit 地址、每方向 8 条数据线的 x8 SDR 配置，不启用 ECC 和可选字段。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![BoW.Flexi普通AHB桥读取0x4000_0120：3 bit读命令001、3 bit大小010、32 bit地址合计38 bit补齐40 bit；响应010及32 bit数据42合计35 bit补齐40 bit；x8 SDR各占5周期。](assets/h04-bow-flexi-read.svg)](assets/h04-bow-flexi-read.svg)

<figcaption>参考 BoW.Flexi 1.0.0 的消息字段构造教学读取，图中分块按逻辑字段组织，非实际线路位序。只统计数据包占线，不包含 Frame、包间隔及桥接等待的全部成本。</figcaption>

</figure>

| 方向 | 未补齐的消息内容 | 补齐后 | x8 SDR 占用 |
| --- | --- | ---: | ---: |
| A → B | 命令 001（3 bit）、大小 010（3 bit）、地址（32 bit） | 38 + 2 = 40 bit | 5 周期 |
| B → A | 命令 010（3 bit）、读值 42（32 bit） | 35 + 5 = 40 bit | 5 周期 |

BoW.Flexi 使用转发时钟、Frame 及配置的数据通路。本例每周期传输 8 bit，不使用前面的 DDR 算式，所以 40 bit 需要五个链路时钟周期。

A 的桥接逻辑接收请求并等待读取结果，B 解析请求、访问目标并返回数据。A 仍需把返回交付给原访问。

该参考的普通系统接口每方向只支持一笔在途系统事务，因此不能直接提供前面两笔 AXI 读的并发行为。Advanced System Interface 可以有不同的事务及流控约定。

该版本还规定复位、配置与可选 ECC，但未定义 PHY training。它不是一个直接替换 UCIe Adapter 的同名模块。

这里仅使用附录 A 的参考桥及其包长，不主张所有 BoW.Flexi 实现必须采用该桥；实际采用时还应核对规范正文、附录适用性以及双方一致性要求。

### CHI C2C 的主要问题不是每 Lane 传得多快

如果 A、B 需要共同维护缓存一致性，跨 Die 连接除了普通请求和读数据，还可能需要承载探查、权限变化等消息。

但这不表示原来的非一致性 SRAM 读取必须变成这些协议。只有当系统选择了相应的一致性模型，才需要引入相关事务语义。

Arm 的 CHI C2C 规定跨芯片的 CHI 消息组织、容器及流控等要求。以 Issue A 的共享容器 Format X 为例，其容器总长为 256 B。

其中链路头为 6 B，协议头为 10 B，另有 12 个 20 B 的消息 Granule（共 240 B）。消息位置占比为 240/256 = 93.75%，但其中有自己的消息字段及可能未用位置，不能当作 240 B 的应用数据。

CHI C2C 可以使用相容的 UCIe Streaming 承载配置，但具体容器、Flit 格式及两端能力需要严格匹配。它本身并不等同于某种 PHY 或完整的 UCIe Adapter。

Issue B 已经发布；这里的数字只针对 Issue A。若要深入探查、权限和数据交接语义，应结合[缓存一致性互连中的 ACE 与 CHI](../07-coherent-interconnect/g05-ace-chi-coherent-interconnect.md)。

### 上下堆叠的物理接口也不一定使用同一种承载架构

UCIe 2.0 引入 UCIe-3D，针对堆叠芯粒之间的高密度垂直连接优化设计。两块裸片不再只利用相邻边缘的横向连接空间。

假设相对连接面有 100 μm × 100 μm 的理想规则网格，忽略边界等限制。连接点间距为 10 μm 时，按面积估算可放置约 100 个位置；间距为 5 μm 时，可放置约 400 个位置。

这些只是几何位置数，不代表数据线数量或某个 UCIe-3D 产品的参数。实际还要分配时钟、供电、接地、测试等连接，并满足工艺及电气条件。

联盟展示的一种 UCIe-3D 架构中，NoC 可直接连接垂直 PHY，不采用前文传统平面 D2D Adapter 的 CRC/Replay 路径。不能把平面接口的状态机和重放流程原样套用，也不能由此断言整个系统没有检错或纠错。

因此，UCIe-3D 与混合键合分别描述接口设计和实现工艺，即便属于同一个标准家族，仍要核对具体接口配置能否互连。

## 最终怎样判断两颗芯粒能不能一起工作？

现在重新拿回本篇开头的要求：C 发起对 `0x4000_0120` 的 4 B 读请求，最终得到 42，而且系统还要在其他请求竞争、错误或反压条件下满足约定的正确性。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![从封装连接和凸点映射开始，依次核查电气工作模式、传输格式与可靠性流控、事务语义及整个读取的实际行为。](assets/h04-compatibility-check.svg)](assets/h04-compatibility-check.svg)

<figcaption>按职责边界检查接口和系统匹配。不是规范一致性测试清单或固定流程；设计中的配置和验证可以交叉进行。</figcaption>

</figure>

| 检查范围 | 应当核对的共同契约 |
| --- | --- |
| 封装连接 | 凸点间距、线序、方向、通道及可用连接资源 |
| PHY | 版本、封装类型、宽度、速率、时钟、电气及初始化 |
| 传输与适配 | 接收边界、格式、流控、错误处理、恢复条件 |
| 事务映射 | 地址、操作属性、身份、顺序、返回及端点资源 |
| 业务验证 | 实际读取结果、正常及错误路径、吞吐和延迟口径 |

即使两个芯粒分别通过各自声称适用的规范测试，也还需要检查双方是否支持相同的必需配置，并在目标封装与业务场景中验证组合的工作条件。

接口名称不同也不意味着永远不能配合。例如 CHIPS Alliance 公开了 UCIe/AIB 互操作指南。此类专门方案需要按其规定匹配接口、模式及上层约定，不能作为任意 UCIe 和 AIB 芯粒都能直接连接的依据。

UCIe 联盟已在 2026 年公布 4.0 规范，3.0、4.0 等后续版本还扩展了不同速率及系统能力。本篇主要使用 1.1 平面连接及 2.0 的垂直连接示例，不将新版本的功能追溯为旧版本的必选能力。

接口的选择不是选出标称带宽最高的名称，而是确定**满足所需事务契约的可用路径**，再在真实封装、流量、能耗及资源约束下比较系统性能。

## 接下来怎么读

我们已经能够判断一条跨 Die 连接需要哪些物理资源及协议服务，也能够用具体配置区分物理带宽、协议承载和有效读数据。

接下来阅读[多颗芯粒怎样组成一颗完整的计算系统？](h05-multi-chiplet-fabric.md)，增加更多计算 Die，观察多个网关怎样共享 I/O Die 与存储控制器，进一步研究多芯粒拓扑、资源竞争及系统性能上界。

- [一笔访问怎样跨越 Die 边界并正确返回？](h02-die-to-die-transaction-path.md)
- [上电后两颗芯粒怎样建立并维持可靠连接？](h03-d2d-link-bringup-and-reliability.md)
- [Chiplet 与封装内互连导读](README.md)
- [电链路预算与接口选择](../16-electrical-links/p07-electrical-link-budget-and-selection.md)
- [电通道建模及验证](../16-electrical-links/p08-advanced-signal-integrity-modeling.md)

## 参考资料与适用范围

- [UCIe 1.1 规范公开副本，第 5.2.1 节](https://tmng-al.uspto.gov/resting2/api/casedoc/cms/case/99231699/tmdocument/20250612064611159321SPE0011.pdf#page=144)，核查标准/先进封装模块及活动数据连接；[UCIe 1.1 官方白皮书](https://www.uciexpress.org/_files/ugd/0c1418_f42749720fb142318512a74cfd85dc8d.pdf)，承载模式及 Adapter 服务。
- [OCP BoW PHY 2.0 公开文本，第 5.4、6、8、10 节](https://www.opencompute.org/documents/bow-specification-v2-0d-final-pdf/)，Slice、数据速率、源同步 DDR 与逻辑侧接口。公开文本修订表仍带 Draft 字样，需核对实际使用版本。
- [OCP BoW Transaction and Link Layer Rev A、1.0](https://www.opencompute.org/documents/transaction-and-link-layer-specification-for-bunch-of-wires-bow-interfaces-pdf-pdf/)，第 6.2、8.1.1 节的事务包 ECC 与事务流、链路承载机制。
- [CHIPS Alliance AIB 2.0 规范](https://github.com/chipsalliance/AIB-specification/blob/master/AIB_Specification%202_0.pdf)、[Arvon，IEEE JSSC 2024，第 III 节](https://web.eecs.umich.edu/~zhengya/papers/tang_jssc24.pdf)，AIB 接口与具体 40 线实现、DBI 和封装实例。
- [CHIPS Alliance UCIe/AIB 互操作指南](https://github.com/chipsalliance/AIB-specification/blob/master/UCIe_AIB_Interoperability_Guide_v7.pdf)，特定兼容方案入口。
- [Intel AIB 技术白皮书](https://www.intel.com/content/dam/www/public/us/en/documents/white-papers/accelerating-innovation-through-aib-whitepaper.pdf)，接口与先进封装连接的分工。
- [OCP BoW.Flexi 1.0.0，第 4–7 章及附录 A](https://www.opencompute.org/wp-content/uploads/2026/10/bow-flexi_1p0_final.pdf)，x8 SDR、参考 AHB 桥、消息格式、对齐和可选 ECC。
- [Arm AMBA CHI C2C Architecture Specification，Issue A，第 B2、B3、B5 章](https://documentation-service.arm.com/static/691c2cfd69f16e048ca621a4)；[Arm Issue B 更新说明](https://developer.arm.com/community/arm-community-blogs/b/soc-design-and-simulation-blog/posts/from-complexity-to-simplicity-scaling-and-future-proofing-chiplets-with-amba-chi-c2c-property-negotiation)。
- [UCIe 2.0 官方白皮书](https://www.uciexpress.org/_files/ugd/0c1418_b6481ec611e24c6e91f1beb743b0c860.pdf)、[联盟 UCIe-3D 技术介绍](https://chipletsummit.com/proceeding_files/a0qVV0000032cp3/20260218_K-4_Das%20Sharma.PDF)、[联盟规范版本介绍](https://www.uciexpress.org/specifications)。
- [旧版 BoW PHY](../../interconnect/D2D/bow-phy.md)、[BoW.Flexi](../../interconnect/D2D/bow-flexi.md)、[AIB 2.0](../../interconnect/D2D/02-interfaces/aib-2.md)、[CHI C2C](../../interconnect/D2D/02-interfaces/chi-c2c.md) 与 [UCIe-3D](../../interconnect/D2D/02-interfaces/ucie-3d.md)，保留详细原始案例。
