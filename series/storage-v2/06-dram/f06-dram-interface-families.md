# 同样是 DRAM，为什么 DDR、LPDDR、GDDR 和 HBM 的组织不同？

一颗处理器需要能扩充容量的主存，一台移动设备需要在有限的供电条件下工作，一颗计算加速器则可能需要每秒从外存取得数百 GB 的数据。

它们都可以使用 DRAM。存储电容仍需要感测、恢复和刷新，数据仍要经过开行、列选择和接口传输，为什么市场上却有 DDR、LPDDR、GDDR 和 HBM 等不同的内存家族？

差别很大一部分来自存储阵列怎样向外部提供数据：怎样划分可独立访问的资源，用多少根数据线，每根线能传多快，以及为这些线路和电路付出怎样的供电、布线和封装代价。

## 从一条已经用满的 DDR4 数据通路出发

[上一篇](f05-dram-shared-resource-timing.md)介绍过一个 64 bit 的 DDR4-1600 Channel。八颗 x8 器件共同提供 64 bit 有效数据宽度，每次 BL8 交付 64 B。

假设许多读请求已经分布在不同 Bank Group，可以在满足时序约束的条件下连续使用 DQ，不留下空隙。此时单方向理论峰值为：

**64 bit × 1,600 MT/s ÷ 8 = 12.8 GB/s**

如果计算单元需要每秒取得更多数据，仅增加 Bank 或 Rank，已经无法突破这条共享数据通路的峰值。

从这个公式出发，有两个直接办法：

- 提高每根数据线每秒能交付的有效数据量。
- 增加能够同时工作的有效数据线数量。

前者需要线路及收发电路能够更快地传递和辨认信号，后者需要更多接口电路和物理连接。还有一个问题：这些线是否总要一起工作？如果让其中一部分可以独立服务另一个地址，已有线路可能被利用得更充分。

接下来分别研究通用 DDR（Double Data Rate）、低功耗 LPDDR（Low Power Double Data Rate）、图形内存 GDDR（Graphics Double Data Rate）和高带宽内存 HBM（High Bandwidth Memory）采用的不同组织。

本文选取几个有厂商资料支持的代表性代际和配置。不讨论哪个家族在任何条件下都更好；所有带宽均采用十进制 GB/s，只计算一个方向的有效数据传输峰值。

## DDR：为什么 DDR5 将 64 bit 拆成两条 32 bit 通路？

通常所说的 DDR 内存家族，是面向通用主存的 DDR SDRAM。它常通过 DIMM（Dual In-line Memory Module，双列直插式内存模块）连接处理器，使系统可以按通道、插槽和模块组织容量。

DDR 的双沿数据传输方式也被其他内存家族采用，所以这里的 DDR 是一种接口家族，而不只是双沿传输这种信号技术。

### 不改变总位宽，能不能增加独立访问的机会？

假设控制器同时收到两笔 64 B 读取，数据已经分别在两个打开的 Bank 中。

在[器件接口篇](f03-dram-interface-organization.md)的 DDR4 配置中，八颗器件在一次列访问中共同交付 64 B。另一笔读取虽然目标不同，仍然需要等待这套 DQ 可用。

现在考虑让 64 根有效数据线不再每次都共同工作，而是分成两个各有 32 根数据线的组，并给两组各自的命令、地址和器件访问资源。

每一组可以独立选择所需的 Bank、行与列。同一时刻，两组数据线能够分别传送不同请求的数据。如果一组正在等待开行，另一组也可能继续服务自己的请求。

但如果仍使用 BL8，每组一次突发只能交付 32 × 8 ÷ 8 = 32 B。要保持原来一次列访问交付 64 B 的粒度，就需要让一组传输更多次。

这正是典型非 ECC DDR5 DIMM 模块的组织：总有效数据宽度仍为 64 bit，但采用两个独立的 32 bit **子通道（Subchannel）**，默认完整突发长度为 BL16。

<figure class="micro-diagram" style="max-width:600px; margin:1.2rem auto" markdown="1">

[![DDR4 示例八颗 x8 组成 64bit 通道，BL8 一次读64B；DDR5 非 ECC 模块分为两个32bit子通道，各四颗x8，BL16每子通道一次64B，可各自处理不同目标的读取。](assets/f06-ddr-subchannels.svg){: style="min-width:0"}](assets/f06-ddr-subchannels.svg)

<figcaption>以两种单 Rank x8 非 ECC 模块为例。图中数据路径表示有效数据位宽，不含命令、地址、供电及校验等所有实际引脚。</figcaption>

</figure>

DDR5 同时将每颗器件的内部预取深度从 DDR4 的 8n 提高为 16n。每次列访问将更多内部并行数据准备给高速接口，完整 BL16 在外部依次送出这些数据。

对一颗 x8 器件，完整 BL16 为 16 B；同一个子通道中的四颗器件合起来交付 64 B。另一个子通道也可以独立完成一笔 64 B，而无须让八颗器件共同完成同一个 RD。

### 两个子通道会让峰值自动翻倍吗？

先假设拆分前后的每线数据率相同，都为 R。原来是 64 × R ÷ 8；拆分后两个子通道合计仍然是 2 × 32 × R ÷ 8。总峰值没有改变。

一笔 64 B 只使用其中 32 根线，要传输 16 次才能取得全部数据，比 64 根线上的八次传输更长。但另一笔独立请求可以同时使用另一个子通道。

因此拆分带来的主要收益是更多独立访问机会，而不是凭空增加数据线。DDR5 的实际代际演进还提高了每线数据率。

例如 Micron MTC8C1084S1UC48BA1 是一款 16 GB、x64、单 Rank x8 的 DDR5-4800 UDIMM。按其两个子通道计算：

| 观察范围 | 有效位宽 | 完整突发 | 理论峰值 |
| --- | ---: | ---: | ---: |
| 一个子通道 | 32 bit | 64 B | 19.2 GB/s |
| 两个子通道合计 | 64 bit | 各自 64 B | 38.4 GB/s |

相比前面的 DDR4-1600，数据率提高了三倍，整个模块的理论峰值也提高了三倍。两个子通道内部仍各有共享资源；要获得聚合峰值，还需要各自有足够的合法请求。

DDR 面向通用系统的容量与模块组织，同时在代际演进中提高数据率、调整通道和阵列组织。增加模块容量、增加独立通道、提高接口速率仍是不同的动作。

## LPDDR：如果并不总需要传数据，能不能少让电路工作？

移动设备、电池供电系统以及部分服务器或推理芯片不仅关心带宽，还关心完成任务消耗的能量。内存既要在繁忙时送出数据，也要在等待下一笔访问时继续保存数据。

在[电压与频率篇](../../semiconductor-foundations/supply-voltage-and-frequency/README.md)中，我们知道数字电路的信号线和节点具有电容。把节点从低电压充到较高电压，再放回低电压，会产生能量消耗。

在简化的全摆幅电容负载模型中，一次由电源完成的充电所消耗的能量与 C × V² 有关。降低电压、减小负载电容，或减少不必要的翻转，都会改变这部分能量。

真实内存接口还有驱动、接收、终端匹配及内部电路等开销，不能只根据一个电压值算出整颗 DRAM 的功耗。

### 为什么 LPDDR5 要区分命令时钟与数据时钟？

在 DDR4 算例里，CK 是命令时钟，DQS 为每个数据突发提供时序参考。提升数据率时，普通 DDR4 的 CK 频率也会随之提高。

LPDDR5 的一种设计思路是让命令侧和高速数据侧采用不同的时钟速率。它有命令时钟 CK，以及由控制器送入 DRAM 的高速数据时钟 WCK。

器件使用 WCK 为写入采样和读出数据的时序提供参考。读数据还可以使用器件提供的可选读数据选通信号 RDQS。具体时钟与信号模式须按器件规定。

以 Micron 的 MT62F512M32D2DR-031 WT:B 为例，其封装包含两个独立的 x16 LPDDR5 Channel，可在 6,400 MT/s 的数据率下工作。本例选用 Bank Group 模式，WCK 与 CK 的频率比为 4:1，关闭核心的动态电压频率切换（DVFSC）。

| 项目 | 此配置的数值 |
| --- | ---: |
| CK 频率 | 800 MHz |
| WCK 频率 | 3,200 MHz |
| 每 WCK 周期的数据传输次数 | 2 |
| 每 CK 周期对应的数据传输次数 | 8 |
| 每根 DQ 的数据率 | 6,400 MT/s |

<figure class="micro-diagram" style="max-width:600px; margin:1.2rem auto" markdown="1">

[![LPDDR5 示例 CK800MHz，每个CK周期有四个WCK周期；WCK3.2GHz双沿共有八次数据传输机会。x16通道BL16跨两个CK周期交付32B。](assets/f06-lpddr5-clocks.svg){: style="min-width:0"}](assets/f06-lpddr5-clocks.svg)

<figcaption>图只表示所选频率比及数据传输次数，省略其他字节通路的 WCK，不表示实际读写采样相位、前导或 RDQS 波形。需要满足相应同步和合法命令条件，数据才能传输。</figcaption>

</figure>

这里不再用“数据率等于 CK 频率的两倍”来计算。命令和地址也有自身的取样及编码规则，不能将 DDR4 的命令时序直接用于 LPDDR5。

对本例的一个 x16 Channel，BL16 一次交付 16 × 16 ÷ 8 = 32 B，名义数据传输时间为 16 次 ÷ (6,400 × 10⁶ 次/s) = 2.5 ns。

对于一笔 64 B 数据，可以根据地址映射采用两次 BL16；本模式还支持 BL32，一次列访问对应 64 B。按 JESD209-5C 的 Bank Group、4:1 模式读 BL32，数据分成两段各 16 次的传输，中间间隔 8 个 WCK 周期。

因此 32 次传输的有效数据时长共 5 ns，两段之间又有 2.5 ns 空隙。在相应时序允许时，另一 Bank Group 的访问可以利用这段空隙。

每通道的理论峰值是 16 × 6.4 ÷ 8 = 12.8 GB/s，两条通道合计 25.6 GB/s。两个通道可以分别选择地址并访问自己的存储资源。

### 空闲时还有哪些电路可以少消耗能量？

如果命令与数据始终依赖同一条高速时钟，即使暂时没有数据传输，只要还需要命令时序参考，也可能需要持续驱动高速时钟电路。分开设计后，命令 CK 可以保持在较低频率。

在允许的模式下，没有数据需要传输时可以停止 WCK，减少相关时钟电路的切换功耗。下次传输前则需要按器件要求重新建立 WCK 与 CK 的同步关系。

这款器件还支持低摆幅接口及不同电压和速率的工作方式，其高速接口的 VDDQ 标称为 0.5 V。这是数据接口的供电值，不是所有 DRAM 内部电路的供电值。

更长时间空闲时，还可以采用支持的低功耗状态。例如 Self-Refresh（自刷新）允许器件在规定条件下自行维持数据，不依赖控制器持续发送普通 REF 命令。

若系统已经确认有一部分存储区域的数据不需要保留，还可以使用器件支持的 Partial-Array Self-Refresh（部分阵列自刷新），将刷新范围限制在需要保持数据的区域。

这类机制不会使 1T1C 单元变成非易失性存储。不在保留范围内的数据不能假定仍然有效，重新访问前须由系统按照相应模式处理。

更深的低功耗状态可能不保证保持数据，需要按具体器件规定重新初始化或装载。

有些模式需要进入、退出或重新同步的时间。若频繁从空闲转回繁忙状态，额外的等待和切换能量可能影响收益。DDR、GDDR 等也支持一定的低功耗机制，LPDDR 的特征在于更重视这些工作条件。

LPDDR 常见于板载或紧凑封装系统，但不能据此断定它一定焊死在电路板上。例如使用 LPDDR5X 的 [Samsung LPCAMM2](https://semiconductor.samsung.com/dram/module/lpcamm2/) 就采用可拆卸模块形式。

## GDDR：如果计算端一直需要取数据，怎样提高每根数据线的传输率？

假设图形处理或并行计算产生了大量独立读写请求，多个 Bank 可轮流准备数据。瓶颈已经出现在存储器与计算芯片之间的数据接口。

一种办法是让每根数据线在同样的时间内送出更多数据。这正是 GDDR 的重要设计目标之一。

以 Micron MT61K512M32KPA-16:E GDDR6 器件为例，一个 x32 封装包含两个 x16 通道，可按每数据引脚 16 Gb/s 的速率传输。GDDR6 的这类通道采用 16n Prefetch，完整 BL16 交付 32 B。

如果让 32 根数据线共同响应一条 BL16 列命令，一次就要传 64 B。采用两个各有命令、地址和数据资源的 x16 通道，可以保持单次 32 B 的访问粒度，还能在两个通道访问不同地址。

| 观察范围 | 有效位宽 | 完整突发 | 理论峰值 |
| --- | ---: | ---: | ---: |
| 一个 x16 通道 | 16 bit | 32 B | 32 GB/s |
| 一个 x32 器件的两个通道 | 32 bit | 各自 32 B | 64 GB/s |

GDDR6 的每引脚数据率比前面的 DDR4-1600 高十倍，但一个 x32 封装的有效位宽只有该 64 bit DDR4 通道的一半。因此上述代表性单器件峰值为 64 GB/s，而不是 128 GB/s。

如果系统连接八颗这样的器件，且每颗拥有独立的有效数据线，并能同时按上述速率工作，总有效数据宽度为 256 bit，理论峰值为 512 GB/s。

这里是在数实际连接的数据线。若为了增加容量而让更多器件复用同一接口，不能直接用器件数量乘以单颗器件的峰值。

### 把信号送快一些，为什么需要更严格的物理实现？

对于本例二电平的 GDDR6 数据接口，每根数据线每秒需要承载 160 亿个 bit。一个 bit 的名义时间宽度是：

**1 ÷ (16 × 10⁹) s = 62.5 ps**

前面的 DDR4-1600 每次数据传输对应 625 ps。数据率提高到十倍，留给一次信号传输的时间尺度缩到了原来的十分之一。

数据线不是理想导线。发送端电压改变后，信号沿封装和板级连接传播，可能受到损耗、反射、串扰和相对时钟偏移的影响。接收端需要在足够稳定的时间与电压范围内辨认数据。

例如，若旧连接上某些偏差占用了几十 ps，放到只有 62.5 ps 的名义时隙中，就会占据更大的比例。这说明高速连接为什么需要更仔细的线路设计、PHY（物理接口）及时序训练。

实际 GDDR6 的命令时钟和数据时钟也可采用不同的频率。以 Micron 技术说明中的高速 QDR（Quad Data Rate）WCK 模式为例，器件内部还通过倍频电路将 WCK 频率提高一倍。

这样，每个外部 WCK 周期可以对应四次数据传输。例如 WCK 为 4 GHz，内部倍频后采用双沿传输，就能达到 16 Gb/s。具体工作模式以器件为准，不能把实际数据率等同于 CK 的两倍。

上面的 62.5 ps 是数据 bit 的名义时间宽度，不是命令周期或存储阵列的响应时间。

高速 I/O 会带来收发电路、信号质量和供电设计方面的压力。GDDR 能提供较高的每线带宽，但不能仅凭家族名称就断定其实际能耗一定高于 DDR、LPDDR 或 HBM。

## HBM：如果把更多数据线放在计算芯片附近呢？

刚才通过提高每根数据线的速率，取得了较高的带宽。但如果目标再提高，仅依靠继续加速数据线，或者在电路板上增加大量独立走线，都可能受到接口面积、功耗和信号质量等限制。

能不能改变存储器和计算芯片的连接方式，让更多数据线在更短的距离内并行工作？

HBM 将多片 DRAM 裸片（Die）垂直堆叠在一起，形成一个 Stack，并通过高密度的近距离连接与计算芯片交换数据。

### 一笔读取怎样从堆栈中的 DRAM 到达计算芯片？

以一种使用硅中介层的 HBM 封装为例。存储堆栈与计算裸片位于同一个封装内，中介层上的细密走线将二者连接。

堆栈内部，多层 DRAM 通过硅通孔（TSV）及层间连接结构形成垂直互连。堆栈底部的 Base Die 负责相应的接口及组织功能。

<figure class="micro-diagram" style="max-width:620px; margin:1.2rem auto" markdown="1">

[![HBM封装示意：选中 DRAM die 的读数据沿堆内TSV向下，经底部接口后沿封装中介层横向到达计算芯片PHY；堆叠层数影响容量，示例HBM3对外1024bit由16条64bit通道组成，每条分为2个32bit伪通道。](assets/f06-hbm-data-path.svg){: style="min-width:0"}](assets/f06-hbm-data-path.svg)

<figcaption>箭头追踪一次读取的数据路径，省略 CA、时钟、供电与层间连接细节。图中的层数、芯片大小、布线数量不代表实际产品的比例或引脚布局。</figcaption>

</figure>

控制器发出命令后，选中的 DRAM 阵列仍要按照前面几篇介绍的机制完成开行、感测和列选择。读出的数据经过相应的堆内通路，到达面向计算端的接口，再经封装内走线交给计算芯片的 PHY。

堆栈中的垂直连接和堆栈外通往计算裸片的横向连接，是两段不同的物理路径。实际产品也可使用其他高密度封装互连方案，不一定都采用整片硅中介层。

注意，增加堆叠层数，在单层容量相同的条件下，可以增加总存储容量。但如果 Stack 的对外位宽和每线速率未变，就不能按层数乘一次带宽。

HBM 的高带宽来自堆栈的宽接口及独立访问组织，堆叠则有利于在有限的封装面积内提供更多存储容量。两者结合，不是只把普通 DRAM 叠得更高。

### 1,024 bit 的接口，会一次传输整个堆栈的数据吗？

以本文完整接口的 HBM3 Stack 为例，对外共有 1,024 根有效数据线，分成 16 条 64 bit 的物理 Channel。

如果一条 Channel 的全部数据线总要一起访问一个目标地址，一些小粒度请求就可能无法充分利用这些独立 Bank 和数据通路。

HBM3 进一步将每条 64 bit Channel 分为两个各有 32 bit 数据通路的 **Pseudochannel（伪通道）**。

这两个伪通道各自有独立的 Bank 等资源和数据线，可以分别进行适用的列访问；但仍然共享所属物理 Channel 的行命令总线、列命令总线及相关时钟等资源，需要满足相应的命令与时序限制。

HBM3 将行命令与列命令的传输通路分开，在规定条件下可以重叠发出相应命令。因此也不能直接照搬前面普通 DDR4 一套 CA 的命令占用规则。

因此，16 条物理 Channel 提供 32 个伪通道，不等于 32 条连命令和控制资源都完全独立的物理 Channel。

为了保持较小的访问粒度，HBM 不同代际也会调整数据通路的划分和突发长度：

| 组织 | HBM2E 示例 | HBM3 示例 |
| --- | ---: | ---: |
| Stack 的总有效数据位宽 | 1,024 bit | 1,024 bit |
| 物理 Channel | 8 × 128 bit | 16 × 64 bit |
| 每个 Channel 的伪通道 | 2 × 64 bit | 2 × 32 bit |
| 伪通道完整突发长度 | BL4 | BL8 |
| 单个伪通道的一次完整突发 | 32 B | 32 B |

HBM3 单个伪通道的完整突发仍为 32 × 8 ÷ 8 = 32 B。虽然整个 Stack 有 1,024 bit 的宽数据接口，一次普通伪通道列访问却不需要动用全部数据线。

采用相应组织，许多目标位于不同通道和伪通道的独立请求可以在满足共享资源约束时交错工作，并行使用更多数据线。

### 为什么每根线不如 GDDR6 快，总带宽却更高？

以 Samsung 一款 6.4 Gb/s 每引脚的 HBM3 Stack 为例：

**1,024 bit × 6.4 Gb/s 每引脚 ÷ 8 = 819.2 GB/s**

该速率只有上面 GDDR6 例子的 40%，但总有效数据宽度是单个 x32 GDDR6 器件的 32 倍。宽接口使这个 Stack 的聚合理论峰值可以很高。

若只观察一个 32 bit 伪通道，其理论峰值为 25.6 GB/s。一笔访问这个伪通道的请求不能直接调用全部 Stack 的 819.2 GB/s。

这样的宽接口依赖短距离、高密度的物理连接，并要求相应的封装互连、供电、散热和测试能力。缩短连接在适当实现下有利于降低通信负载及部分传输能耗，但整个系统的能效与成本仍需结合实现计算。

## 为什么不能只比较这几种内存的峰值带宽？

将前面使用的五种配置放在一起。下面的“总有效位宽”是指定观察对象的对外有效 DQ 之和；“一次完整突发”指单个对应访问通路，不是把所有数据线同时响应一个普通列命令。

| 观察对象 | 数据通路组织 | 一次完整突发 | 总有效位宽 | 每引脚位率 | 单方向峰值 |
| --- | --- | ---: | ---: | ---: | ---: |
| DDR4-1600，一个单 Rank 64 bit Channel | 1 × 64 bit | 64 B | 64 bit | 1.6 Gb/s | 12.8 GB/s |
| DDR5-4800，一个非 ECC DIMM | 2 × 32 bit 子通道 | 64 B | 64 bit | 4.8 Gb/s | 38.4 GB/s |
| LPDDR5-6400，一个 x32 封装 | 2 × 16 bit Channel | 32 B（BL16） | 32 bit | 6.4 Gb/s | 25.6 GB/s |
| GDDR6-16Gb/s，一个 x32 器件 | 2 × 16 bit Channel | 32 B | 32 bit | 16 Gb/s | 64 GB/s |
| HBM3-6.4Gb/s，一个 Stack | 16 × 64 bit；32 个 32 bit 伪通道 | 32 B/伪通道 | 1,024 bit | 6.4 Gb/s | 819.2 GB/s |

若一笔 64 B 读取映射到两个 32 B 的完整突发块，GDDR6 与 HBM3 示例便需两次相应的列访问。它们可能位于同一条数据通路，也可能在不同通路中并行，取决于具体地址映射和时序。

这些配置有不同的容量、规模和封装边界。这个表用于检查接口组织及理论上界，不是控制了相同容量、成本或整机功耗后的产品排名。

如果在一个系统中有多条 Channel、多个 Rank、多个器件或多个 Stack，先检查实际并行的数据通路，再计算峰值。多颗器件拼成一个 Rank、多个 Rank 共用一条接口、多个独立 Channel 的计算方式不同。

### 更高的数据率，也意味着更早得到首个数据吗？

在前面的 DDR4-1600K 算例中，列读的 CL 为 11 CK，tCK 为 1.25 ns；其名义 CL 时间为 13.75 ns。

上述 DDR5-4800 模块的数据率是它的三倍，但手册所列 CL 为 40 CK，时钟频率为 2,400 MHz。名义 CL 时间为 40 ÷ 2,400 MHz ≈ 16.7 ns。

这组具体规格说明，接口数据率提高，不保证列读的绝对等待时间按同样比例下降。它们也只是两组器件配置中的 CL 参考值，不能当成 CPU 读请求的端到端延迟，更不能推出某个家族总是更快或更慢。

通过较多独立请求和足够的缓冲，可以将内部等待与其他访问重叠，更充分地使用共享数据通路。若下一次访问必须等待前一次读取结果才知道地址，增加通道也未必能减少这条依赖链的等待。

## 这些家族之间怎样取舍？

前面看到的各种接口组织不是互相排斥的设计原则。窄通道、更多内部并行、更高速的 I/O、宽接口及低功耗状态，可以在不同器件中组合使用。

| 家族 | 常见的设计侧重 | 需要付出的代价或检查的条件 |
| --- | --- | --- |
| DDR | 通用主存、容量和模块组织、逐代提高接口能力 | 模块、通道、板级连接、实际共享资源 |
| LPDDR | 兼顾活动与空闲能耗，较灵活的通道与数据时钟 | 状态退出和同步代价、保持范围、可用容量及集成方式 |
| GDDR | 通过高每引脚数据率和系统总线获得带宽 | 高速传输、PHY、电路板布线、供电及散热条件 |
| HBM | 近距离宽接口、多个通道和较高带宽密度 | 堆栈和封装互连、供电、散热、测试及系统成本 |

具体系统的需求不同。例如，处理器可以使用 LPDDR 作为主存；GPU 可以使用 GDDR、HBM，也可以与其他计算单元共享系统内存。不能仅凭计算芯片的类型决定内存家族。

如果想选出合适的器件，容量和峰值带宽只是第一步。还要知道流量分布、读写比例、可独立工作的请求数量、所需响应时间，以及系统能够实现的有效带宽和能耗。系统层面的比较留给[系统级存储组织与集成](../10-system-integration/README.md)。

<details markdown="1">
<summary>深化：不同代际还改变了哪些接口条件？</summary>

普通 DDR 家族在提高速率的过程中逐步调整内部预取及访问组织。

| 代际 | 预取深度 | 代表性组织变化 |
| --- | ---: | --- |
| DDR | 2n | 数据在时钟的两个边沿传输 |
| DDR2 | 4n | 增加预取深度以适应外部接口 |
| DDR3 | 8n | 进一步提高数据率，增加内部预取 |
| DDR4 | 8n | 引入 Bank Group，调整组内与跨组时序 |
| DDR5 | 16n | 典型模块使用两个子通道，阵列及刷新组织也有变化 |

DDR5 还改变了器件及模块的供电、命令和阵列组织。例如上述模块中的 x8 器件有 32 个 Bank，分为八组；两个子通道分别访问自身的 Bank。模块内部还可以集成电源管理芯片（PMIC）。

不同代际的模块、引脚、电气及协议条件不能仅凭相似名词认定兼容。DDR5 还支持不同的刷新模式。例如 SAME-BANK REFRESH 选择的是各 Bank Group 中相同编号的 Bank，而不是整个 Rank 只刷新一个 Bank。未被选中的 Bank 可以在适用约束下继续工作。

某些代际引入了 On-die ECC（器件内部纠错）等机制，并不替代系统端的校验保护。其作用范围留给[数据完整性与存储可靠性](../11-reliability/README.md)。

提高数据率也不一定只靠增加信号时钟。GDDR6X 使用四种信号电平（PAM4），GDDR7 则引入三种电平（PAM3）及相应编码。每数据引脚的 Gb/s 已经体现有效位率，不能再按电平数乘一次。

例如 Micron GDDR7 产品简介中列有 32 Gb/s、x32 配置，对应 128 GB/s 的理论有效数据峰值；这不是所有 GDDR7 器件的规定速率。不同编码的符号率和传输位率要分别计算。

HBM 的代际也在改变物理组织，例如 HBM4 的有效数据接口可扩至 2,048 bit。不能将 HBM3 的 16 Channel、1,024 bit 或这里的突发粒度直接套到其他代际。

无论接口家族如何变化，从上电到可访问都需要按具体器件完成规定的初始化和配置，以及该接口所需的训练。训练用于建立可靠的电气工作窗口，不会代替 DRAM 的刷新和正常命令时序。

可按需阅读[DRAM PHY：初始化、训练与工作窗口](../../storage/03-dram/protocols/dram-interface-init-training.md)。

</details>

## 下一步：怎样将一笔实际请求送到这些资源？

从[一颗电容怎样保存一个 bit](f01-1t1c-dram-cell.md)开始，我们已经了解了单元感测、行缓冲、Bank 并行、外部数据接口，以及命令与共享资源的各类时序约束。

但处理器提交的请求不直接携带 DRAM 的开行命令。即使接口提供多条 Channel，控制器也需要根据请求地址确定具体资源、将请求拆成相应的传输粒度，并遵守器件的状态和时序要求。

接下来可以进入[内存控制器与请求调度](../07-memory-controller/README.md)，研究一笔读写请求怎样转化为合法命令、怎样跟踪在途访问，以及控制器怎样在多个合法候选中选择下一步操作。

## 参考资料与适用条件

- [Micron，DDR5: Client Module Features，第 1 页图 1](https://www.mouser.com/pdfDocs/ddr5_key_module_features_wp_client.pdf#page=1)：DDR5 模块的两个独立子通道、BL16 与 64 B 数据量。
- [Micron，DDR5 SDRAM UDIMM MTC8C1084S1UC，Rev. F，2021 年 10 月](https://www.mouser.com/datasheet/2/671/mtc8c1084s1uc_srx8_udimm_diereva-3193802.pdf#page=2)：表 2 的 4,800 MT/s、38.4 GB/s 与 CL40；第 6 页图 2 的模块组织。
- [Micron，TN-40-03: DDR4 Networking Design Guide，第 2 页表 1](https://www.mouser.com/pdfDocs/tn_4003_ddr4_network_design_guide.pdf#page=2)；[Micron，DDR5 SDRAM: New Features](https://www.mouser.com/pdfDocs/ddr5_new_features_white_paper.pdf)：DDR 家族预取及 DDR5 的接口、刷新组织。
- [Micron，LPDDR5 441b/315b Multipackage (Y31M)，Rev. A，2021 年 5 月](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/8885/441b-315b-y31m-lpddr5-multi-pkg.pdf#page=1)：功能特性、器件和通道组织、工作电压、时钟与突发模式；第 13 页的封装引脚定义。[MT62F512M32D2 系列产品目录](https://www.micron.com/products/memory/dram-components/lpddr5)提供代表性历史产品规格。
- [JEDEC，JESD209-5C LPDDR5/5X](https://www.jedec.org/standards-documents/docs/jesd209-5c)：第 2.2 节的 CK/WCK、突发及 Bank 模式（图 5 为 BG 模式的 BL32 读），第 2.3 节表 12 的速率限制；[Synopsys，A New Generation of LPDDR](https://www.synopsys.com/blogs/chip-design/new-generation-lpddr-advancements.html)的 WCK 同步与低功耗机制；[AMD UG583 的 LPDDR5 信号与连接说明](https://docs.amd.com/r/en-US/ug583-ultrascale-pcb-design/Signals-and-Connections-for-LPDDR5-Interfaces)列举 CK、WCK 和 VDDQ。
- [Micron，TN-ED-03: GDDR6: The Next-Generation Graphics DRAM，Rev. A，2017 年 11 月](https://www.mouser.com/pdfDocs/tned03_gddr6-4.pdf#page=4)：第 4–5 页的通道和预取组织、第 10–11 页的器件连接及数据时钟（图 10）；[MT61K512M32KPA-16:E 产品规格](https://sg.micron.com/products/memory/graphics-memory/gddr6/part-catalog/part-detail/mt61k512m32kpa-16-e)。
- [Micron，GDDR7 Memory Product Brief](https://assets.micron.com/adobe/assets/urn%3Aaaid%3Aaem%3A087330f6-6d71-4575-b622-cb10f20cdaf0/renditions/original/as/gddr7-product-brief.pdf)：GDDR6 与 GDDR7 信号编码差异和代表性引脚速率；[Micron GDDR6X](https://www.micron.com/products/memory/graphics-memory/gddr6x)的 PAM4 说明。
- [Synopsys，What Designers Need to Know About HBM3](https://www.synopsys.com/articles/hbm3-ip-dwtb.html)：Channel Architecture 部分比较 HBM2E 和 HBM3 的通道、伪通道及突发长度；[Samsung HBM3](https://semiconductor.samsung.com/dram/hbm/hbm3/)列出 6.4 Gb/s、约 819 GB/s 的配置。
- [JEDEC，JESD238A HBM3 公开预览](https://store.accuristech.com/products/preview/2522825)：第 1 页的 Scope 和 Features；[Babaie 等，Efficient Caching with A Tag-enhanced DRAM（HPCA 2025），图 4A 及第 III.A 节](https://arch.cs.ucdavis.edu/assets/papers/TDRAM-HPCA-2025.pdf)说明 HBM3 共享命令通路。
- [SK hynix，HBM 的 TSV 连接与系统集成说明](https://news.skhynix.com/en/creating-new-values-in-dram-using-through-silicon-via-technology-for-continued-scaling-in-memory-system-performance-and-capacity/)；可对照 [HBM 封装路线](../../chip-development/FAB/wiki/04-back-end-packaging/hbm-as-case-study/README.md)进一步了解堆栈、中介层、散热和封装取舍。
- [Samsung HBM 产品总览](https://semiconductor.samsung.com/dram/hbm/)：各代际的接口配置；[旧版 NPU 外存选型](../../storage/06-system-integration/hbm-vs-lpddr-for-npu.md)提供从单笔权重访问到系统容量、带宽与成本的分析。
