# 为什么同一种互连协议需要不同的物理接口？

在前六篇中，芯片 A 和 B 需要连续传递两个 32 位字：`0xB2000000`、`0xA5A5A5A5`。假设每 3.2 ns 输入一个字，单向数据需求为 10 Gb/s。

我们用一条 10 GBd NRZ 串行链路解释了数据怎样经过信道，并在接收端恢复判决和数据边界。

现在改变两个芯片的位置：它们可能位于同一封装内，也可能安装在两块电路板上，甚至需要通过铜缆连接。

**两端交换的信息没有改变，为什么电气接口的位宽、时钟、收发器和连接方式可能完全不同？**

## 数据要经过哪些物理结构？

假设 A 和 B 是同一封装中的两颗裸片。它们之间的连接可能由凸点、重布线层、封装基板、硅桥或中介层形成。短距、高密度的连接为大量并行数据路径提供了可能性。

如果把它们移到电路板上，信号还可能经过封装引脚、焊点、PCB 走线、过孔及连接器。使用铜缆时，则又引入线缆导体、屏蔽和连接器等结构。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![三种电链路物理路径教学示意：封装内宽并行数据和转发时钟，PCB差分串行链路，经过连接器的铜缆连接。](assets/p07-physical-paths.svg)](assets/p07-physical-paths.svg)

<figcaption>图示为代表性的连接方式，不规定封装内必然使用并行接口、PCB 和线缆必然采用嵌入时钟 SerDes。参考回流、供电和具体封装结构不能仅由数据线数量确定。</figcaption>

</figure>

在[通道传播与损耗](p02-channel-propagation-and-loss.md)中，我们已经知道，信号经过这些不同结构时，电磁传播、阻抗不连续、频率损耗及串扰都可能不同。

因此，选择物理接口时不仅需要问“两端传输什么信息”，还要问“电信号经过什么结构、能以多大的幅度和时间余量到达接收端”。

封装结构本身并不定义事务协议。关于不同封装连接结构的详细实现，见[封装内的信号完整性](../../chip-development/FAB/wiki/06-cross-cutting-engineering/signal-integrity-in-package.md)。

## 一定要提高每条 Lane 的速率吗？

回到我们的 10 Gb/s 单向传输需求。为了看清物理接口的基本取舍，先忽略线路编码、训练、空闲以及其他协议开销，只比较原始容量。

在[并行与串行传输](p01-parallel-and-serial-links.md)中，已经知道相同的原始容量可以通过不同的数据路径数量、符号率及调制方式实现。现在将导体数与参考频点也纳入比较。

| 教学方案 | 单向数据路径 | 每路径符号率 | UI | 数据导体数 |
| --- | ---: | ---: | ---: | ---: |
| 并行、单端 NRZ | 32 | 312.5 MBd | 3.2 ns | 32 |
| 两条差分 NRZ | 2 | 5 GBd | 200 ps | 4 |
| 一条差分 NRZ | 1 | 10 GBd | 100 ps | 2 |
| 一条差分 PAM4 | 1 | 5 GBd | 200 ps | 2 |

四种方案均为 10 Gb/s 原始比特容量。表中只统计数据导体，不包括时钟、控制、边带、冗余、电源、参考或地连接。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同样10Gb/s的四种教学方案分别采用32条单端数据、2条差分NRZ、1条差分NRZ或1条差分PAM4通道，数据导体数与UI不同。](assets/p07-lane-rate.svg)](assets/p07-lane-rate.svg)

<figcaption>相同单向原始容量下，线路数量、符号间隔、每符号比特数和连接密度之间的取舍。图中的符号率一半仅是用于比较通道高频损耗的参考频点。</figcaption>

</figure>

若封装能提供足够多的低损耗短距连接，可以通过更宽的数据接口降低每条路径的速率。数据与时钟可以由同一发送端一起提供，接收端仍须处理数据线与时钟间的偏斜。

如果可用连接数量减少，就可能提高单路径符号率，或者提高每个符号的比特数。但是快速变化的信号需要更严格的时序与通道条件；更多电平又可能缩小电压判决余量。

如果 10 Gb/s 指的是编码输入前的数据需求，而不是原始线路容量，就还需要扣除相应编码开销。例如 8b/10b 下需要 12.5 Gb/s 原始容量，64b/66b 下需要 10.3125 Gb/s。

实际封装设计还要关注岸线长度、凸点间距、走线层数、时钟和边带等连接资源。数据路径减少不一定意味着整个封装或 PHY 面积按相同比例减小。

## 封装内为什么既有宽并行接口，也有高速串行接口？

一种具体的宽并行实例是 OCP 的 BoW（Bunch of Wires）PHY。其普通单向 Slice 由 16 条单端数据连接和一对差分时钟连接组成，还可能有额外的 FEC 或 AUX 信号连接。

这种组织让一组数据共享发送端提供的时序，而不必为每条数据线都采用完整的嵌入时钟串行接收器。

作为另一类实例，UCIe 的封装内物理接口也使用转发时钟。其初始化与主带训练仍需按约定调整本地接收时序，不能因为距离很短就省略所有校准或对齐。

在存储系统中也能看到宽接口与源同步时序。例如 [DDR 接口的数据组织](../../storage-v2/06-dram/f03-dram-interface-organization.md)介绍了 DQ 与 DQS 的关系；HBM 等近距接口则利用封装连接密度提供很宽的数据通路。

反过来，封装内并不排斥高速串行连接。OIF CEI-112G-XSR+-PAM4 就针对封装内裸片与裸片、裸片与光引擎等短距应用定义高速串行电气接口。

假设比较以下两个明确的单方向配置：

| 选择 | 原始容量计算 |
| --- | --- |
| 3 个普通 BoW-64 Slice，每 Slice 16 条数据线，每线 4 Gb/s | 3 × 16 × 4 = 192 Gb/s |
| 2 条 CEI-112G-XSR+ PAM4 Lane，每 Lane 48 GBd | 2 × 48 × 2 = 192 Gb/s |

BoW-64 采用 2 GHz 转发时钟的双沿传输，每线 4 Gb/s；48 GBd 是 XSR+ 36～58 GBd 规范范围内选取的对照点。这两个配置仅在所列方向的原始数据容量上相同。

它们的控制信号、参考时钟、编码或 FEC、封装连接、功耗和延迟均未在该算式中确定。不能由此判断哪一个系统更高效，也不能认为它们可以直接互连。

## 距离增加以后，哪些条件先发生变化？

[前面的传播算例](p02-channel-propagation-and-loss.md)取 10 cm 路径，假设传播速度是 2 × 10⁸ m/s，则第一符号经过约 500 ps 到达接收端。

如果保持同一假设的传播速度，把路径增加到 1 m，传播延迟就是 5 ns。对于 100 ps 的 UI，分别相当于 5 和 50 个 UI。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同一100ps UI与假定传播速度下，10cm和1m通道的理想传播延迟分别为500ps和5ns，发送32位占线时间保持3.2ns。](assets/p07-reach-and-time.svg)](assets/p07-reach-and-time.svg)

<figcaption>本图比较固定传播速度下的理想延迟，不表示真实 PCB 或线缆的传播速度相同，更不表示两条路径在相应速率下都满足实际 BER 目标。</figcaption>

</figure>

在无失真且能连续发送的假设下，A 并不需要等到第一个符号到达 B 才能发送下一位。因此，只增加传播距离并不会直接改变理想线路的稳态容量。

但从 A 发出第一个符号，到 B 收到并能够使用完整的 32 位字，需要考虑传播、接收判决、解串和对齐等延迟。

实际较长或更复杂的通道往往还会引入不同的频率损耗、反射、串扰或抖动。最终限制链路速率的，可能不是传播时间本身，而是接收器能够满足的判决条件。

## 怎样判断一条通道是否超出了收发器的能力？

在通道分析中，我们用某个频点的幅度比描述损耗。例如在相同实数参考阻抗、适当的前向传输定义下，幅度比为 0.5 对应约 6 dB 的正值插入损耗。

工程中可以使用**链路预算（Link Budget）**描述指定通道与收发器条件所允许的损伤范围。其中某些接口会规定特定频点上的插入损耗限制，以及额外的回波损耗、串扰等要求。

先看一个独立教学实验。仍选择 10 GBd NRZ，因此符号率一半为 5 GHz。假设在指定参考面、工作模式及收发器条件下，5 GHz 的正值插入损耗上限为 10 dB。

真实通道包含若干部分。如果它们是线性的、参考阻抗口径一致，并且连接足够匹配、可以忽略显著的多次反射，那么各段幅度比近似相乘，使用 dB 表达的损耗便近似相加。

我们为第一条通道设定以下损耗：

| 路径部分 | 5 GHz 正值插入损耗（假设） |
| --- | ---: |
| TX 封装 | 0.8 dB |
| PCB 走线 | 4.0 dB |
| 连接器 | 1.4 dB |
| RX 封装 | 0.8 dB |
| 合计 | 7.0 dB |

因此，该频点上的预算余量为 10 − 7 = **+3 dB**。假设后一条路径还增加一段 5 dB 线缆和另一个 1 dB 的连接器，则总损耗为 13 dB，余量变为 **−3 dB**。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![独立5GHz教学损耗预算：TX封装0.8、PCB4、连接器1.4、RX封装0.8合计7dB；增加5dB线缆和1dB连接器后13dB，对10dB上限分别余3dB和负3dB。](assets/p07-channel-budget.svg)](assets/p07-channel-budget.svg)

<figcaption>预算数值为教学假设，未由前面 10 cm 传播算例推导。只说明匹配近似下同参考面、同一频点的损耗筛选，不表示某规范的真实电气限制或实测结果。</figcaption>

</figure>

如果规范的参考面已经排除了某一封装，或者测得的通道损耗已经包含连接器，就不能将同一部分重复加入预算。

满足一个频点的损耗限制，并不证明整个通道满足规范。频响形状、反射、串扰、噪声、收发器的均衡能力以及[眼图和误码率](p06-link-training-and-signal-quality.md)同样重要。

反之，13 dB 超过了这个假设的筛选上限，只能说明当前条件不符合指定限制，不能据此直接算出 BER。

如果用两条 5 GBd NRZ 路径代替一条 10 GBd 路径，符号率一半变为 2.5 GHz。同一物理结构在该频点可能具有较小的损耗，但必须重新核对这个模式的实际通道限制、连接资源和对齐条件。

### 真实规范为什么区分传输距离类别？

OIF 的 Common Electrical I/O（CEI）系列为不同应用定义电气互连要求。以 2024 年发布的 CEI Rev. 05.2 中 CEI-112G PAM4 条目为例，可看到以下不同的适用通道：

| 规范项 | 指定的典型应用或通道范围 |
| --- | --- |
| XSR | 封装基板上的极短距连接，0～50 mm |
| VSR | 主机到模块，支持至少 200 mm 主机板、一个连接器及 20 mm 模块 PCB 的通道 |
| MR | 0～500 mm PCB，至多一个连接器 |
| LR | 0～1000 mm PCB，至多两个连接器 |

表中的 VSR 描述是该项的支持能力，不是任意通道的最大物理长度。不同规范要求还包括具体参考面、损耗频率与电气测试条件。例如同版 CEI 的 MR 条目将部分插入损耗曲线作为参考建议，规范通道要求还包括通道工作余量（COM）。由此可见，单频插损不能替代实际规范判定。

CEI-112G-XSR+ PAM4 是另一个明确的规范项，其指定符号率范围为 36～58 GBd；相关通道要求在符号率一半处的凸点到凸点（bump-to-bump）插入损耗上限为 13 dB。

这个 13 dB 与本文前面的 5 GHz、10 dB 教学上限不是同一个频点、参考面或收发条件。不能因为数值大小相同或相近，就直接比较通道能传多远。

CEI 是电气接口实现协议（Implementation Agreement），并不定义上层的访存地址、网络帧或事务重放语义。因此，一个电气通道符合 CEI 的某项要求，也不能据此判断完整的上层协议是否能够互通。

## 如果通道超出了预算，增加一个中间芯片就可以解决吗？

回到 5 GHz 处总损耗为 13 dB 的教学通道。除了缩短路径、改进材料、减少不连续，还可以考虑在适当位置增加电气信号处理组件。

### Redriver 怎样改善波形？

一种常见做法是使用线性 Redriver，在输入处接收连续电信号，通过模拟增益和均衡改善送入下一段通道的波形。

假设 Redriver 在 5 GHz 提供 +6 dB 的幅度增益。在理想线性且匹配的条件下，整个路径在这一频点的净损耗将由 13 dB 减少到 7 dB。

但这不意味着通道已经重新获得一条完整的、与原来相同的质量预算。放大器前面的噪声及失真也可能继续影响输出。

例如假设某个信号频率成分的幅度为 100 mV，同频噪声为 20 mV。若一同乘以 2，输出变为 200 mV 和 40 mV，两者的幅度比仍为 5。

实际 Redriver 可以调整频率响应，影响后续通道增加的损伤和噪声余量，但它不建立新的符号时钟和独立的数据恢复结果。限幅型器件还可能进行一定的幅度整形，仍不能因此视为重新定时。

### Retimer 为什么与 Redriver 不同？

Retimer 则通常在输入侧使用接收器恢复符号时序及数据，再由自己的发送器生成新的输出波形。

因此，在物理传输的观察层次，它可以将一条较难处理的长通道划分为不同的电气通道段，每一段面对相应的收发器条件。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![13dB教学通道中，Redriver提供模拟增益而不恢复时钟；Retimer通过接收恢复、重新判决和TX重新发射形成两段需独立核查的电气通道。](assets/p07-redriver-retimer.svg)](assets/p07-redriver-retimer.svg)

<figcaption>两类组件的功能边界。Retimer 的电气分段需重新计算新增封装、连接和器件条件；图中 7/6 dB 两段只是独立教学假设，不是保证可用的实际配置。</figcaption>

</figure>

例如，假设采用 Retimer 后重新设计的两段通道（包含相关新增连接）在相应参考面上的损耗分别为 7 dB 和 6 dB，且各段适用的假设限制仍为 10 dB，则两段分别具有 +3 dB 和 +4 dB 的插损余量。

这为进一步验证提供了条件，但不证明 Retimer 能保证整个系统符合目标 BER。两段实际速率、调制、参考时序、协议和训练规则仍需分别满足要求。

### Retimer 能够恢复前面已经传错的比特吗？

回到[通道分析](p02-channel-propagation-and-loss.md)中第 2 个符号（从 0 开始编号）的例子。发送的符号是 1，某一次采样得到 +100 mV。如果 Retimer 在正确时刻用 0 V 门限判为 1，就可以由自身 TX 重新输出名义 +200 mV 的符号目标。

但若这次受到了额外 −120 mV 扰动，采样值变为 −20 mV，而 Retimer 实际判成 0。假设它没有在这个观察位置额外纠错，即使后面的新发送波形非常理想，重发的仍然是错误的 0。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![Retimer对正100mV采样正确判1并重新发出正200mV目标；受到负120mV扰动时采样变负20mV，误判0后重新发出负200mV目标。](assets/p07-retimer-decisions.svg)](assets/p07-retimer-decisions.svg)

<figcaption>这是忽略额外纠错与电路非理想因素的独立判决示意。输出为重新选择的发送目标，不是直接复制输入模拟电压，也不表示实际输出毫无抖动。</figcaption>

</figure>

Retimer 可以重新建立一段电气发送条件，减轻跨段累积的波形与时序劣化，但本身不能凭空知道前段已经误判的真实比特。其 CDR 仍有跟踪响应，TX 也仍然会产生自身的噪声与抖动。

一般而言，这种数据恢复与重新发送会带来额外电路、时钟、功耗及延迟。Redriver 的模拟处理也具有功耗及群延迟，但其功能及代价不同。应按具体器件在目标通道中比较，而不是由名称直接得到数值。

对于 PCIe，规范定义的 Retimer 还需要按相应版本参与物理层的训练等过程，通常对系统枚举保持透明。它并不是一个独立处理 TLP 的 PCIe Switch；两个电气通道段也不等于两个独立的事务或重放边界。参见[PCIe 链路生命周期](../09-pcie/i05-pcie-link-lifecycle-and-reliability.md)。

## 相同的传输能力，更多 Lane 一定会消耗更多能量吗？

再回到最早的 10 Gb/s 单向原始容量。比较两条 5 Gb/s NRZ 路径和一条 10 Gb/s NRZ 路径。

假设两种教学方案都使用 8b/10b，持续发送数据字符，不计其他开销。编码输入侧的数据速率均为 8 Gb/s。

为比较能量，再指定同一个功耗边界，统计两端对应收发器及共享时钟等相关电路的平均功耗。假设每 Lane 的功耗已经包含该方向对应的 TX 与 RX，并且两种方案的共享电路功耗都为 10 mW。

| 项目 | 两条 5 Gb/s 路径 | 一条 10 Gb/s 路径 |
| --- | ---: | ---: |
| 单 Lane 功耗（假设） | 20 mW | 45 mW |
| Lane 总功耗 | 40 mW | 45 mW |
| 共享功耗 | 10 mW | 10 mW |
| 所统计总功耗 | 50 mW | 55 mW |

每比特能耗是同一观察窗口内消耗的能量除以对应的比特数量。持续稳定工作时，可使用平均功耗 P 除以相应比特速率 R：

**E = P / R**

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![两条5Gb/s路径与一条10Gb/s路径的教学总功耗分别50和55mW，线路能耗5和5.5pJ/bit，8Gb/s编码输入数据能耗6.25和6.875pJ/bit。](assets/p07-energy-comparison.svg)](assets/p07-energy-comparison.svg)

<figcaption>两种方案原始容量相同，编码输入侧的数据速率也相同；功耗是指定两端模块所选边界的假设值，不是器件规格。不同分母必须分别注明。</figcaption>

</figure>

这两个方案的每线路比特能耗分别为 5 和 5.5 pJ/bit。而仅扣除 8b/10b 编码开销后，按编码输入的数据比特计算则为 6.25 和 6.875 pJ/bit。

如果第二种方案的单 Lane 假设功耗改为 35 mW，它的总功耗就变为 45 mW，排序也会发生变化。因此，不能仅由 Lane 数量判断能效。

实际比较时，还应该明确是否包含时钟、数字编码、协议适配、FEC、终端以及中间 Retimer 等模块。对共享电路也不能重复计入。在空闲、训练和重传期间，根据同一观察时间窗口实际消耗的能量及实际交付的比特计算，才有意义。

例如，UCIe 1.1 对能效采用从发送 FDI 到接收 FDI 的两端 Adapter 与 PHY 相关功耗边界。这个数字不能直接与只统计某个 TX 驱动电路的每比特能耗比较。

## 为什么同一协议可以设计出多种物理接口？

现在可以回到本文开头的问题。协议规定需要交换的信息及其处理规则；物理接口需要在对应介质上实现这些传输。

例如 IEEE 802.3by-2016 的 25 Gb/s Ethernet 定义了不同电气 PHY：25GBASE-KR 面向电背板，25GBASE-CR 面向屏蔽平衡铜缆。它们可以提供相应的 Ethernet 服务，却有各自的通道、电气及连接要求。

PCIe 同样存在板卡连接器规范与线缆连接规范。PCI-SIG 在 2024 年公开说明，面向 PCIe 5.0/6.0 的 CopprLink v1.0 包含内部和外部铜缆规范，分别使用相应连接器，覆盖 32/64 GT/s 的指定电气接口目标。该次公开介绍给出内部线缆在单个系统内的 1 m 应用、外部线缆最长至 2 m 的应用范围，须按相应线缆规范检查实际合规条件。

不能把这些物理接口理解为向任意电路板连接中加入一段线缆就能工作。线缆组件、连接器和收发两端必须满足对应规范与配置。实际链路需完成相应的训练、质量检测及协议初始化。

甚至当封装内的另一种互连接口承载 PCIe 事务时，也不一定直接使用原生 PCIe 电气 PHY。例如 UCIe 可以经适配层承载相应的协议语义，实际裸片间的数据时序却由 UCIe 的物理接口规定。

因此，接口设计应将几个选择分别明确：

- **协议语义**：需要承载哪些操作、可靠性与服务条件。
- **传输容量**：方向、编码、符号率及线路数量。
- **连接及通道**：封装或板卡、连接密度、介质、参考面及电气限制。
- **系统成本**：时延、功耗、面积、器件、测试和互操作。

这些条件共同决定适合使用怎样的物理接口。不应只根据一个产品的传输距离、线速率或每比特能耗来评价整个系统。

## 怎样从这些经验走向定量的链路预测？

本篇已经能够从明确的服务需求出发，比较不同的连接方式、通道预算、信号恢复组件与能耗。

然而，插入损耗的单个数值还不足以预测任意数据的接收波形，我们之前的两抽头离散模型也只是说明机制的简化模型。

深化阅读[怎样从信道模型预测高速链路的工作边界？](p08-advanced-signal-integrity-modeling.md)将研究怎样获得通道响应、使用 S 参数及 IBIS-AMI 等模型预测接收表现，并通过测试码型、误码统计、环境条件和实测结果验证模型的适用边界。

返回[电信号传输与高速电链路](README.md)。

## 参考资料

- [OCP，BoW PHY Specification 2.0](https://www.opencompute.org/documents/bow-specification-v2-0d-final-pdf/)：普通 Slice 的数据连接、转发时钟及工作模式。
- [OIF，Common Electrical I/O（CEI）Rev. 05.2](https://www.oiforum.com/wp-content/uploads/OIF-CEI-05.2.pdf)：112G PAM4 的 XSR、VSR、MR、LR 等通道条件；[CEI-112G-XSR+-PAM4 规范发布公告](https://www.oiforum.com/oif-unveils-cei-112g-xsr-pam4-extended-extra-short-reach-implementation-agreement-paving-the-way-for-advanced-interconnectivity/)：XSR+ 适用场景、符号率、参考面及损耗。
- [UCIe Consortium，Specifications](https://www.uciexpress.org/specifications)；[UCIe 介绍与问答](https://www.uciexpress.org/post/introduction-to-ucie-webinar-q-a-recap)：封装内源同步接口、协议承载及能效边界；[UCIe Rev 1.1 公开规范副本，Table 2-1](https://tmng-al.uspto.gov/resting2/api/casedoc/cms/case/99231699/tmdocument/20250612064611159321SPE0011.pdf#page=34)。
- [PCI-SIG，PCI Express Retimers vs. Redrivers](https://pcisig.com/blog/pci-express%C2%AE-retimers-vs-redrivers-eye-popping-difference)；[Retimers Webinar](https://pcisig.com/sites/default/files/files/PCI-SIG_Webinar_Retimers_final.pdf)：模拟处理、判决与重新发送及协议边界。
- [IEEE 802.3 工作组，25G Ethernet 规范项公开资料](https://www.ieee802.org/3/maint/public/law_1_0916.pdf#page=7)：IEEE 802.3by-2016 的 25GBASE-CR/KR 对应条款。
- [PCI-SIG，Cabling Webinar（2024）](https://pcisig.com/sites/default/files/files/PCI-SIG%20Cabling%20Webinar_FINAL.pdf#page=10)；[CopprLink Internal Cable Specification v1.0](https://pcisig.com/PCIExpress/Specs/Cable/CopprLinkInternalCable_5.0and6.0_1.0)：PCIe 电气线缆及连接器规范实例。
