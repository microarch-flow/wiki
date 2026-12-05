# 主机怎样从一棵 PCIe 拓扑树找到设备？

在[片上寄存器访问](../06-soc-interconnect/f01-soc-address-and-register-access.md)中，CPU 已经知道计算单元的控制窗口在哪个地址范围，因此可以读取 STATUS 寄存器。

现在把计算单元换成两张插在服务器中的 PCIe 加速卡 A、B。主机可能在关机后更换其中一张卡，也可能增加一颗交换芯片。设备的数量、种类和连接关系不再由一份固定的 SoC 地址表决定。

主机甚至还不知道两张卡需要多少地址空间。**在没有为卡分配寄存器地址之前，主机怎样找到它们，又怎样知道哪一个访问能到达哪张卡？**

## 两张加速卡怎样连接到主机？

PCI Express（PCIe）是一种用于连接主机及 I/O 设备的高速串行互连。CPU 可以经它访问设备资源，设备也可以主动访问主机内存。

假设这台服务器只有一个用于本例的 Root Port，通过一颗 PCIe Switch 连接两张加速卡。下面这些部件承担不同的系统职责。

| 部件 | 在本例中的职责 |
| --- | --- |
| Root Complex（RC，根复合体） | 将主机处理器、内存系统与 PCIe 层次连接起来。 |
| Root Port（RP，根端口） | RC 面向下游的一处 PCIe 端口，连接交换机或直接连接设备。 |
| Switch（交换机） | 提供一个上行端口（USP）和两个下行端口（DSP），在端口之间转发 PCIe 事务。 |
| Endpoint（EP，端点） | 承载加速卡的设备功能，处理访问，也可以作为请求发起者。 |

这里的上行与下行表示相对根的位置，不是数据传输方向。每条 PCIe Link（链路）连接两个相邻端口，两个方向可以同时传输。

一条 Lane 包含一对发送差分线和一对接收差分线。x16 表示 16 条 Lane 组成一条链路，不表示连接了 16 个设备。链路的实际工作速率和宽度由相邻两端协商。

为了建立后续贯穿算例，假设 RP 至 USP 是 PCIe 4.0 x16，DSP A 和 DSP B 至各自加速卡均为 PCIe 4.0 x8，已完成训练和数据链路初始化。以下事务按传统 Non-Flit Mode 理解，不假设这些参数是某个真实产品的实测值。

PCIe Switch 不会把一条 x16 链路在电气上简单地分叉成两条 x8。三个端口各自面对独立的链路；交换机需要在内部接收、选择出口并转发事务。至于内部交换结构如何实现，留到交换机一篇展开。

## 主机为什么还需要另一棵逻辑树？

上述物理结构告诉我们有哪些芯片、端口和连线，却没有告诉系统软件怎样访问它们的配置寄存器。

PCIe 保留了传统 PCI 的总线、设备和功能编号体系。虽然外部链路是点对点的，软件仍以一棵由总线和桥连接而成的逻辑树来组织设备。

在本例这种单根、透明的 Switch 中，每个上、下行端口向软件呈现为一个 PCI-to-PCI Bridge（PCI 桥）。Root Port 也具有相应的桥配置接口。每座桥连接一条上游逻辑总线及一条次级逻辑总线。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同一系统的物理连接和逻辑枚举树。物理上有 RP 至 USP、DSP A 至 EP A、DSP B 至 EP B 三条链路；逻辑上有 Bus 00 至 04，Switch 的上行桥与两个下行桥由内部逻辑 Bus 02 相连。](assets/pcie-physical-logical-topology.svg)](assets/pcie-physical-logical-topology.svg)

<figcaption>同一颗 Switch 在两个观察层次中的表示。右图的 Bus 02 是软件可枚举的内部逻辑总线，并不要求芯片采用一条内部共享总线。编号是枚举完成后的示例结果。</figcaption>

</figure>

图中 Bus 01 对应 RP 与 USP 相连的一段层次。沿 USP 向下，软件还能看到 Bus 02 上的两座桥 DSP A、DSP B。各下行桥又分别接到 Bus 03、Bus 04。

因此，一个三端口交换芯片会在本例中呈现三个桥 Function，而不是一项不可分割的配置对象。Bus 00 是本例平台给出的根总线，也不代表另一条板级 PCIe 连线。

采用这种逻辑模型，系统即使遇到来自不同厂商的交换机，也能通过标准桥寄存器发现下游分支，而无须预先了解该交换机内部的电路结构。

## 怎样唯一地指定一项设备功能？

一张卡可能不只提供一种可独立配置的服务。例如，一块网卡可以向系统呈现多个 Function（功能）。每个可独立配置的 Function 都有自己的配置空间和身份。

为了定位它，系统采用三级编号，合称 **BDF（Bus, Device, Function）**。在传统非 ARI（Alternative Routing-ID Interpretation）编号方式下：

| 编号 | 位数 | 作用 |
| --- | ---: | --- |
| Bus Number | 8 | 选择逻辑总线，共 256 个编号。 |
| Device Number | 5 | 选择该总线上的设备编号，共 32 个编码。 |
| Function Number | 3 | 选择设备内的功能编号，共 8 个编码。 |

这些数字描述编号空间，不表示一条点对点链路可以直接接上 32 个设备。在普通 PCIe 点对点链路的下游端，直接相连设备通常使用 Device 0；Switch 内部逻辑总线上则可以存在多个不同设备编号的下行桥。

假设两块加速卡各仅实现 Function 0。枚举完成后，A 的完整软件标识是 `0000:03:00.0`，B 是 `0000:04:00.0`。这些编号用十六进制表示。

以 B 为例，`0000` 表示软件使用的 PCI domain（这里对应同一个 PCI segment），`04` 是 Bus，`00` 是 Device，最后的 `0` 是 Function。Domain 不属于 PCIe TLP 中的传统 16 位 BDF 字段。

BDF 由当前系统的层次和编号决定，不是设备出厂时固定的序列号。卡换了插槽，或者重新分配总线号，看到的 BDF 都可能变化。

以后讨论设备主动发起 DMA 时，还会看到基于 Function 身份的 Requester ID。此时只须记住，BDF 指向一项功能，而不是一个 BAR 地址，也不是一条 Lane。

## 如果还没有 BAR 地址，主机先访问什么？

假设加速卡 B 的控制寄存器还没有获得供 CPU 使用的系统地址。PCIe Function 提供一份标准的**配置空间（Configuration Space）**，主机可以通过 BDF 和配置偏移访问它。

这相当于先读取设备提供的、按标准位置组织的一组配置寄存器。只有找到配置入口，软件才有机会了解设备类型、资源需求和支持能力。

PCIe 为每个 Function 定义 4 KiB 的配置地址空间，并非所有位置都实现可用寄存器；前 256 B 保持与传统 PCI 的兼容布局。开头的标准头帮助软件识别这个 Function 后续应如何配置。

| 配置空间位置 | 内容 | 此时能得到什么？ |
| --- | --- | --- |
| `0x00`～`0x03` | Vendor ID、Device ID | 厂商及设备型号标识。 |
| `0x04`～`0x07` | Command、Status | 部分访问使能与状态。 |
| `0x08`～`0x0B` | Revision ID、Class Code | 修订及设备类别。 |
| `0x0E` | Header Type | 配置头布局及多功能标志。 |
| `0x10` 起 | 随头类型变化 | 例如普通端点的 BAR0。 |
| `0x18`～`0x1A`（Type 1 头） | Primary、Secondary、Subordinate Bus Number | 桥的逻辑总线组织。 |

普通端点一般使用 Type 0 配置头，PCI-to-PCI Bridge 使用 Type 1 配置头。两者共用一部分标准字段，却对后续位置做不同定义。例如 `0x18` 在 Type 0 头可以是 BAR2，而在 Type 1 头是三个总线号及相关字段的起始位置。

软件不应把所有 Function 的配置空间当作相同的寄存器表。除标准头外，还可以依据 Capability List 及从 `0x100` 开始的 Extended Capability List 查找可选能力，例如 MSI-X 或 SR-IOV；一个能力存在，也不代表它已经被启用。

如果平台提供 ECAM（Enhanced Configuration Access Mechanism），主机可以访问一段专门用于配置空间的地址区域。RC 侧从这次访问中取得 BDF 和配置偏移，将远端配置访问转换成 PCIe Configuration Request。

以本例 Bus 00 对应的 ECAM 基址为起点，传统 BDF 下每个 Function 占 4 KiB 的配置地址槽，每个 Device 占 32 KiB，每个 Bus 占 1 MiB。因此 B 的配置偏移 `0x00` 对应 ECAM 基址加 `0x0040_0000`。

这段地址用于选择**配置空间**。即使卡的 BAR 完全没有分配，也可以进行这种配置访问。真实平台的根总线范围及配置访问方式由固件或硬件提供，并非都使用这个简单基址例子。

## 主机怎样从根总线逐级发现设备？

现在回到系统刚启动的时候。主机知道如何访问根总线 00，但并不知道最下游会出现 Bus 03 和 Bus 04。软件需要从根总线开始，逐层探测可能的 Function，并为桥建立下游编号。

在一个可达的逻辑总线上，软件先尝试读取可能存在的设备 Function 0 的配置偏移 `0x00`。若得到有效的 Vendor ID，便可以继续读取 Header Type 等字段，判断接下来如何处理。

传统多功能设备通过 Header Type 的最高位报告多功能属性，软件可以再探测其余 Function。没有找到某个 Function 时，常见的主机软件界面返回全 1 的 Vendor ID（`0xFFFF`）或访问失败；这不意味着线上总会收到携带全 1 的成功响应。

点对点链路使扫描可以缩小范围，例如 Linux 在通常的 Root Port 和 Switch Downstream Port 下只需检查 Device 0。Switch 的内部逻辑总线上仍需区分不同的下行桥。

### 遇到桥时，怎样继续向下找？

在 Bus 00 上找到 RP（`00:01.0`）后，软件读取其 Type 1 配置头。为了让配置请求到达它下面的总线，需要设置或使用三个总线号。

| 字段 | 含义 |
| --- | --- |
| Primary Bus Number（P） | 桥自身所在的上游总线。 |
| Secondary Bus Number（S） | 桥直接连接的下游总线。 |
| Subordinate Bus Number（Sub） | 桥下整个子树覆盖的最大总线号。 |

假设本例从空白编号状态开始，根总线所辖层次可使用 00～FF，按深度优先顺序发现设备，不为热插拔额外预留编号。软件设置 RP 的 P/S/Sub 为 00/01/FF，临时开放下游编号范围。

由此能够在 Bus 01 上找到 USP，再设置 USP 的 P/S/Sub 为 01/02/FF。接下来在内部逻辑 Bus 02 上找到 DSP A，设置 P/S/Sub 为 02/03/FF，然后探测 Bus 03。

在 Bus 03 找到加速卡 A，没有需要继续向下编号的桥，就可以将 DSP A 的 Sub 收窄为 03。回到 Bus 02，再发现 DSP B，设置 P/S/Sub 为 02/04/FF，找到加速卡 B，并将 DSP B 的 Sub 收窄为 04。

最后，已无更多下游总线需要编号。沿递归返回，将 USP 和 RP 的 Sub 都收窄为 04。这样上层桥的覆盖范围包含各自的所有后代总线，不仅是紧邻的一条总线。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![深度优先枚举：长范围用于临时探测，再收窄桥覆盖范围；RP 的 P/S/Sub 为 00/01/04，USP 为 01/02/04，DSP A 为 02/03/03，DSP B 为 02/04/04。](assets/pcie-enumeration-bus-numbers.svg)](assets/pcie-enumeration-bus-numbers.svg)

<figcaption>总线号分配示意。所有值为十六进制；FF 只是本例允许的临时上限，不是所有平台必须采用的初始配置。真实系统可能沿用固件分配，或为热插拔保留更大的范围。</figcaption>

</figure>

最终，软件既得到六个 Function 的身份（四座桥和两个端点），也知道两个端点分别位于哪条分支。总线号不会凭借链路训练自动组织成这样的编号树，它需要主机枚举软件与桥配置共同建立。

上述过程是教学上的一次有效编号顺序。实际启动可由固件执行枚举与资源分配，操作系统随后遍历并沿用、补充或调整；编号受平台声明的总线范围、预留资源和设备拓扑约束。

## 枚举中的一笔配置读怎样到达 B？

我们已经知道主机怎样确定目标身份，以及每座桥持有的下游编号范围。还需要理解这份逻辑树如何落实为真正的通信。

PCIe 在事务层把配置读封装成**事务层包（Transaction Layer Packet，TLP）**。配置请求携带目标 BDF、寄存器位置等信息；它不以目标 BAR 的 Memory 地址选择出口。

先假设总线号已完成分配，主机再次读取 B 的配置空间偏移 `0x00`。目标总线为 04。此时一路按桥的 Secondary 与 Subordinate 范围判断。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![主机读取 0000:04:00.0 的配置偏移 0x00。RP 在外部上行链路发出 Type 1 配置请求；Switch 选择 DSP B，转换为 Type 0 发往 EP B；设备返回带数据的 Completion，沿原分支回到主机。DSP A 的外部链路不参与。](assets/pcie-config-read-path.svg)](assets/pcie-config-read-path.svg)

<figcaption>蓝色为配置读请求，绿色为带数据的完成响应。蓝色路径中的 Type 0 和 Type 1 指配置请求的类型；不是配置头布局。图不表示 Switch 必须采用某一种内部队列或 Fabric。</figcaption>

</figure>

| 经过的位置 | 依据 | 请求怎样推进？ |
| --- | --- | --- |
| RP `00:01.0` | 04 在 01～04 内，但不是 01。 | 发出 Type 1 Configuration Read，继续向下。 |
| USP `01:00.0` | 04 在 02～04 内，但不是 02。 | 向内部逻辑层次转发，按下行桥范围选择分支。 |
| DSP A `02:01.0` | 04 不在 03～03 内。 | 不会选中 A 分支。 |
| DSP B `02:02.0` | 04 正好等于 Secondary。 | 将 Type 1 转成 Type 0，发往直接连接的 EP B。 |
| EP B `04:00.0` | 目标 Device 0、Function 0。 | 读取本 Function 的配置寄存器，并生成带数据的 Completion。 |

这棵树中，Type 1 配置请求用于寻找更深层次的总线；到达目标总线的逻辑边界时，转换为针对该总线设备的 Type 0 配置请求。比如访问 DSP B 自身的配置空间，只需到达内部 Bus 02，而不用经过连接 EP B 的外部链路。

不要把这里的 **Type 0/1 Configuration Request** 与前面的 **Type 0/1 配置头** 混为一谈。即使读的是一座桥自己的 Type 1 配置头，最后一级配置访问仍可使用 Type 0 请求。

Completion 按请求者 ID 路由。在本例的树中它沿两条物理链路返回主机；这不要求 Switch 为每笔配置读记录去程路径。

收到成功的带数据 Completion 后，主机才得到实际的 Vendor ID 和 Device ID。配置写也有自己的 Completion，不是普通的 Memory Write。后面将继续追踪请求身份和完成条件。

如果只把 RP 的 Subordinate 从 04 改为 03，其他状态不动，Bus 04 就不再位于这座桥的覆盖范围内。即使 B 与 DSP B 之间的物理链路仍然正常，原配置读取也不再具有正确的配置转发路径。

### 一笔配置事务与一跳物理传输有什么关系？

从[共同的链路可靠性](../04-link-reliability/d03-link-lifecycle.md)中，我们已经知道，信息能在局部链路交付，并不等于目标事务已完成。PCIe 也将职责分层组织。

| 层次 | 对这笔配置读负责什么？ |
| --- | --- |
| Transaction Layer（事务层） | 生成与解释配置请求、执行事务路由与流控、生成完成响应。 |
| Data Link Layer（数据链路层） | 在一对相邻端口间保护链路传输；本例 Non-Flit Mode 包括序号、链路 CRC、确认及重放机制。 |
| Physical Layer（物理层） | 在协商好的 Lane 上把链路数据传送至相邻端口，并负责链路建立等物理操作。 |

B 的配置读取实际穿过两条外部链路：RP 至 USP，DSP B 至 EP B。每条链路都有自己的局部传输过程。Switch 并不是把接收的电信号直接接到另一条 Lane 上，它转发的是事务信息。

数据链路层的局部确认不是 B 的配置寄存器已经被读取的证明。即使第一跳确认成功，主机仍须等待完整的配置读响应。传统 Non-Flit 与后续 Flit Mode 的链路保护方式将在链路一篇区分。

## 看到了设备，为什么应用程序还不能使用它？

本例中，主机已经得到下面这棵软件可见的逻辑树。Linux 的 `lspci -D -t` 可以展示类似关系。下列是**依据本教学拓扑构造的简化输出**，不是从服务器采集的实测结果。

```text
-[0000:00]---01.0-[01-04]---00.0-[02-04]--+-01.0-[03]----00.0  EP A
                                        \-02.0-[04]----00.0  EP B
```

其中 `[01-04]` 表示 RP 覆盖的下游总线范围，`[02-04]` 表示 USP 的覆盖范围。卡 A 和 B 都是各自总线上的 Device 0、Function 0。

真实 Switch 也采用这种软件可见组织。例如 Broadcom PEX 8664（Gen2）器件手册的 4.7 节明确描述上行、下行 PCI-to-PCI Bridge 和内部虚拟总线，以及按总线号传播配置访问的机制。

这说明软件模型并不是教学假想出来的内部交换结构。它描述产品对配置软件呈现的行为，但不要求所有 PCIe Switch 的内部缓冲、交换矩阵或端口设备编号分配方式与该芯片相同。

设备能被发现，只说明主机已经能够通过配置路径识别 Function。完整枚举在通常的平台流程中还包括资源分配；从这里到应用能提交工作，需要继续满足以下条件。

| 已达到的阶段 | 还不能据此证明什么？ |
| --- | --- |
| 链路建立并完成必要初始化 | 配置路径正确，设备 Function 可读。 |
| Function 已被发现 | BAR 已分配，访问窗口已建立。 |
| BAR 与桥窗口已分配 | 设备已使能，CPU 映射和寄存器访问正确。 |
| 驱动能访问设备寄存器 | 设备内部已初始化，DMA 地址、权限和队列已准备好。 |
| 已提交设备任务 | 该任务已经执行完成，结果可供使用。 |

例如两块卡都出现在 PCIe 拓扑中，仍可能因为主机没有足够的 MMIO 地址资源而无法获得所需 BAR。对需要 DMA 的设备，还要建立合法的 DMA 映射并满足 Bus Master Enable 等发起条件。

这些阶段的职责与[设备上下文与驱动](../../compiler-runtime/05-device-driver/e01-device-context-and-driver.md)相衔接。枚举不等于驱动绑定；驱动绑定也不等于设备任务已经准备就绪或结束。

## 接下来怎么读

回到开始的问题：主机不必先知道卡的业务寄存器地址。它通过根总线、配置空间和桥的总线号逐级发现 Function，建立 BDF 和逻辑层次；配置请求据此找到目标。

下一篇[《CPU 访问一个 BAR 地址时，请求怎样找到设备？》](i02-pcie-address-windows-bar.md)将沿用同一棵树，为 A、B 各自的 BAR0 分配不同的地址窗口，跟踪一次 CPU 对版本寄存器的读取。通过这个例子来理解：为什么能读取设备的配置空间，却可能访问不到它的业务寄存器？

- [返回主机与设备 I/O 互连（PCIe）](README.md) · [新版系列导读](../README.md)。
- 若想回顾物理连接与流量路径的关系，见[多个交换节点怎样组成一个网络？](../02-switching-architecture/b03-network-topologies.md)。
- 已有[桥的总线号与地址窗口](../../interconnect/PCIE/03-configuration-enumeration-addressing/enumeration-bus-number-resource-allocation.md)可作为地址分配机制的参考。

## 参考资料

- PCI-SIG，[PCI Express Base Specification 版本目录](https://pcisig.com/specification-overview/pci-express-base)：规范涉及体系结构、事务、链路和配置接口。本例以 PCIe 4.0、传统编号、Non-Flit Mode 为基础；以下公开资料用于核查具体机制，不将更新代际的链路格式混入示例。
- Broadcom / PLX Technology，[PEX 8664-AA Data Book v1.5（2013）](https://docs.broadcom.com/doc/PEX_8664-AA_Data_Book_v1.5_25Jan13.pdf#page=121)，§4.7 PCI-Compatible Software Model、§4.1.1.4 Port Numbering：透明交换机的虚拟桥层次、配置请求传播与下行端口设备编号实例。
- AMD，Zynq UltraScale+ Device Technical Reference Manual（UG1085）：[Enhanced Configuration Access Mechanism](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Enhanced-Configuration-Access-Mechanism)、[Generation of Type-0 or Type-1 Configuration Transactions](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Generation-of-Type-0-or-Type-1-Configuration-Transactions)：主机侧配置访问转换及 Type 0/1 选择实例。
- UEFI Forum，[Platform Initialization Specification 1.8，PCI Enumeration](https://uefi.org/specs/PI/1.8/V5_Introduction.html)：固件枚举与资源分配职责。
- Linux：[PCI 主机桥及 ACPI 配置访问](https://docs.kernel.org/PCI/acpi-info.html)、[PCI 设备及桥扫描实现](https://github.com/torvalds/linux/blob/master/drivers/pci/probe.c)、[PCI 配置寄存器布局](https://github.com/torvalds/linux/blob/master/include/uapi/linux/pci_regs.h)、[PCI 驱动指南（6.6）](https://docs.kernel.org/6.6/PCI/pci.html)：实际内核扫描、配置字段、资源申请及设备使能。
- 既有 Wiki：[Root Complex、Switch、Endpoint：请求经过谁？](../../interconnect/PCIE/02-link-transaction-basics/topology-root-complex-switch-endpoint.md)、[PCIe 三层架构](../../interconnect/PCIE/02-link-transaction-basics/layered-architecture-transaction-data-link-physical.md)、[配置空间与 BAR](../../interconnect/PCIE/03-configuration-enumeration-addressing/config-space-bar-capability.md)。
