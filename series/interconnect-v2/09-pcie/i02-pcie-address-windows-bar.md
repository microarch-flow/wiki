# CPU 访问一个 BAR 地址时，请求怎样找到设备？

在[设备发现与枚举](i01-pcie-topology-and-enumeration.md)中，主机已经发现了两张加速卡 A、B，分别是 `0000:03:00.0` 和 `0000:04:00.0`。我们知道怎样根据 BDF 找到它们的配置空间。

现在，驱动要读取 A 的版本寄存器。假设卡的手册仅给出这样一条信息：版本寄存器位于 BAR0 内偏移 `0x100`，宽度为 32 位。

可是这个偏移应加在哪个基址上？主机如何为两张卡安排不会冲突的地址？一个读请求怎样穿过 Switch，最终到达正确的寄存器？

本文继续使用原来的单根双卡拓扑和 PCIe 4.0 Non-Flit Mode。所有地址、卡内资源和寄存器值均为教学假设。我们沿一次 4 B 读取，建立主机、PCIe 网络和设备内部这三个地址视图的关系。

## 配置寄存器与业务寄存器，为什么要分开寻址？

PCIe 为 Function 提供了标准配置空间。它告诉系统设备是什么、支持哪些能力、需要哪些资源。可是版本寄存器不是标准配置空间中的一项，它由加速卡的设计者定义。

对于普通 Endpoint 的 Type 0 配置头，配置偏移 `0x10` 存放第一个基址寄存器，即 **BAR0（Base Address Register 0）**。这个寄存器让系统能够为设备的一段地址窗口安排位置。

这里有两个不同的位置：

| 位置 | 寻址方式 | 意义 |
| --- | --- | --- |
| A 的配置空间偏移 `0x10` | 目标 BDF + 配置偏移 | 找到 BAR0 寄存器，了解或设置窗口基址。 |
| A 的 BAR0 内偏移 `0x100` | 窗口基址 + 资源内偏移 | 找到卡的版本寄存器，读取设备定义的数据。 |

若系统最终为 A 的 BAR0 分配 PCI 总线基址 `0x8000_0000`，则版本寄存器在 PCIe 地址空间中的位置是 `0x8000_0100`。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![配置读使用 A 的 BDF 和配置偏移 0x10，读取 BAR0 的基址；普通 Memory Read 使用分配后的 PCIe 地址 0x8000_0100，命中 BAR0 并选择资源内偏移 0x100 的版本寄存器。](assets/pcie-config-vs-memory-address.svg)](assets/pcie-config-vs-memory-address.svg)

<figcaption>配置空间与 BAR 所描述的资源是两个不同的地址空间。配置请求通过 BDF 定位 Function；Memory Request 通过 PCIe 地址定位资源。图中基址表示已经完成分配后的状态。</figcaption>

</figure>

这里的 BAR 不等于整段存储区。BAR 是一个配置寄存器；**BAR 所映射的地址窗口**才是主机访问设备资源的入口。

即使平台通过 ECAM 将配置访问映射进 CPU 地址空间，RC 仍将远端访问转换成 Configuration Request。而正常的 Memory BAR 访问，会转换成 Memory Request。地址在 CPU 一侧表现为访存，并不代表 PCIe 侧使用同一种事务。

## 主机怎样知道 BAR 需要多大的地址范围？

假设 A 的设计者希望 BAR0 提供 64 KiB 的访问范围，其中有版本寄存器、SRAM 等资源，也可能存在没有定义的地址。

现在还未分配窗口基址。卡需要向主机表达两件事：它希望映射到哪一类地址空间，以及需要多大的、怎样对齐的范围。

### 窗口大小怎样落实为硬件地址译码？

64 KiB 等于 2 的 16 次方字节。一个窗口内任一字节的位置，可以用低 16 位表示。

若把窗口起点放在 64 KiB 的整数倍位置，例如 `0x8000_0000`，则 `0x8000_0000`～`0x8000_FFFF` 都具有相同的高 16 位，只有低 16 位变化。

因此，对于本例的 32 位 Memory BAR，设备可以比较请求地址的位 31:16 与 BAR 中已编程的高 16 位；命中后，再根据低 16 位选择窗口内的资源。

若基址放在 `0x8000_0020`，等长范围就会跨过一个 64 KiB 边界，不能再用这组固定的高 16 位来表示。因此，普通 BAR 的窗口大小为 2 的整数次幂，基址按该大小自然对齐。

这里用比较高位来说明地址译码关系，不要求硬件必须使用单个 16 位比较器，也不要求在传递请求时一定执行减法。

### 软件怎样取得设备声明的大小？

Memory BAR 的低 4 位是地址空间类型、地址宽度、预取属性等信息，不是基址的低 4 位。对本例这个普通 32 位、不可预取的 Memory BAR，低 4 位均为 0。

为了支持上述 64 KiB 窗口，BAR0 的位 31:16 可以保存基址，而位 15:4 固定返回 0。设备就能通过哪些地址位可用于存放基址，间接表达需要的窗口大小。

系统资源分配阶段，可以在设备处于安全初始化状态、没有相关业务访问的前提下，关闭相应地址空间译码，保存 BAR 原值，进行标准的全 1 写入和读回探测，再恢复原值。这里解释这个机制的原因，不是让驱动对正在运行的设备重新探测 BAR。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![A 的 32 位非预取 Memory BAR0 读回 0xFFFF_0000，位 31:16 是可编程基址位，位 15:4 固定为 0，低四位为类型属性；清除属性、按 32 位取反加一得到 64 KiB，然后分配 0x8000_0000。](assets/pcie-bar-size-and-base.svg)](assets/pcie-bar-size-and-base.svg)

<figcaption>读取全 1 探测结果，能够知道哪部分地址位可以保存基址。这些步骤由系统资源管理软件在适当阶段执行，图中不是业务访存操作。</figcaption>

</figure>

本例读取结果为 `0xFFFF_0000`。清除低 4 位属性之后，得到地址掩码 `0xFFFF_0000`。在 32 位范围内取反并加一：

- 取反：`0x0000_FFFF`。
- 加一：`0x0001_0000` = 65,536 B = **64 KiB**。

低 16 位形成窗口内的字节位置，因此分配得到的基址必须按 64 KiB 对齐。这也解释了为什么普通 BAR 不需要另外定义一个独立的窗口大小寄存器。

Linux 的 PCI 探测代码实现了这种保存原值、探测掩码、恢复原值的过程，并将解析得到的资源交给后续资源管理。未实现的 BAR、特殊资源及 64 位 BAR 需要分别处理，不能对任意配置寄存器使用这条计算方法。

### 能把任意一种 BAR 放到任意地址吗？

普通 Type 0 配置头为 BAR0～BAR5 预留六个 32 位槽，但不要求设备全部实现。

| BAR 的类型或属性 | 对资源分配有什么影响？ |
| --- | --- |
| 32 位 Memory BAR | PCIe 地址窗口必须位于 4 GiB 地址范围内。 |
| 64 位 Memory BAR | 用相邻两个 32 位槽组成基址，可根据平台和桥窗口的能力安排到更高地址范围。 |
| Prefetchable（可预取） | 整个范围的读访问无副作用，并允许适用的写合并等优化。 |
| Non-prefetchable（不可预取） | 不能按上述可预取资源的保证任意优化访问，常用于具有访问副作用的控制寄存器。 |

64 位 BAR 的大小计算需要把低、高两部分当作完整的 64 位地址掩码处理，低 4 位属性仍位于低半部分。不能把第二个槽当成一个独立的 BAR。

在 PCIe 4.0 的普通非 Legacy Endpoint 中，可预取 Memory BAR 通常采用 64 位寻址，以便获得更大的可分配地址范围；反过来，支持 64 位寻址并不意味着该资源必定可预取。

可预取也不等于普通的 CPU Cacheable 内存，更不代表 PCIe Switch 会发出预取请求。驱动仍须依据资源属性、寄存器访问语义和 CPU 架构使用合适的 I/O 映射。

本文使用 PCIe 4.0 的传统属性名称；PCI-SIG 后续针对 6.2 的术语变更说明也强调，不应直接用 Prefetchable 推断 CPU 的内存属性。

此外，部分设备支持 Resizable BAR，能够报告若干可选择的资源大小。系统可根据实际可用地址资源配置支持的尺寸。本文假设两张卡仅使用普通固定大小 BAR。

## 两张卡都需要 64 KiB，主机只分配 128 KiB 就够了吗？

假设 A、B 的 BAR0 都是前述的 64 KiB 非预取 Memory BAR，且本例地址范围内没有其他已分配资源。平台在 PCIe 地址空间内提供一段从 `0x8000_0000` 开始的可分配范围。

如果只观察两个 Endpoint 自身的地址译码，两块 64 KiB BAR 只要自然对齐且不重叠，就可以紧挨着排列。但是现在两个 Function 处于 Switch 的不同分支。每座桥还必须知道多大的地址范围属于其子树。

与上一篇按 Bus Number 范围转发配置事务不同，Memory Request 的目标由地址表示，不携带用来指明目标 Function 的 BDF。透明桥根据配置的地址窗口决定哪些 Memory Request 可以向下游转发。

传统 Type 1 配置头中有 Memory Base 和 Memory Limit 两个字段，用来描述普通的非预取 Memory 窗口。它们与 Endpoint 的 BAR 不同：BAR 表示该 Function 的资源位置，桥窗口描述**需要送往其下游的地址范围**。

### 为什么桥的地址窗口比 Endpoint BAR 更大？

以传统非预取 Memory 窗口为例，Base 和 Limit 字段各保存 32 位地址的高 12 位（31:20）。

计算起始地址时，低 20 位视为 0；计算结束地址时，低 20 位视为 1。例如两个字段都表示 `0x800`，则窗口为：

- Base = `0x8000_0000`。
- Limit（含尾字节）= `0x800F_FFFF`。
- 窗口大小 = Limit − Base + 1 = **1 MiB**。

它不能表示任意大小的 64 KiB 窗口，因为这个传统桥窗口的粒度就是 1 MiB。

于是，如果把 B 紧跟在 A 后面分配到 `0x8001_0000`，虽然两个 BAR 没有重叠，但它们会落入同一个 1 MiB 区间。在本例的两个独立下行分支中，仅使用上述标准窗口就无法为两座桥配置互不重叠的范围。

我们改为将 B 放在下一个 1 MiB 边界 `0x8010_0000`。各级桥窗口随之设置为：

| 桥或设备 | PCIe 地址范围（含首尾） | 大小 |
| --- | --- | ---: |
| Root Port `00:01.0` | `0x8000_0000`～`0x801F_FFFF` | 2 MiB |
| USP `01:00.0` | `0x8000_0000`～`0x801F_FFFF` | 2 MiB |
| DSP A `02:01.0` | `0x8000_0000`～`0x800F_FFFF` | 1 MiB |
| DSP B `02:02.0` | `0x8010_0000`～`0x801F_FFFF` | 1 MiB |
| EP A BAR0 | `0x8000_0000`～`0x8000_FFFF` | 64 KiB |
| EP B BAR0 | `0x8010_0000`～`0x8010_FFFF` | 64 KiB |

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![RP 与 USP 的 Memory 窗口覆盖连续 2 MiB；DSP A 与 DSP B 分别覆盖互不重叠的 1 MiB；EP A、B 各自的 BAR0 只占所属窗口的前 64 KiB。读 0x8000_0100 时命中 A 分支及 A BAR0。](assets/pcie-bridge-window-routing.svg)](assets/pcie-bridge-window-routing.svg)

<figcaption>桥窗口形成逐层覆盖的地址路由关系。两个下行分支的地址不重叠；每个分支中仍有尚未分配给 BAR 的空洞。图为教学结构，不代表 Switch 内部物理 Fabric 或真实 SRAM 容量。</figcaption>

</figure>

因此，从根部看，本例为两块卡保留了 2 MiB 的 PCIe 地址范围，其中只有 128 KiB 分配给两个 BAR。这里保留的是地址空间，不是主机额外分配了 2 MiB DRAM，也不是 Switch 分配了同等大小的缓存。

如果以后 A 分支中还要加入一个同类的 64 KiB BAR，且 `0x8001_0000`～`0x8001_FFFF` 未被使用，就可能在现有窗口内完成分配。新 BAR 不必导致已有桥的覆盖范围扩大。

真实资源分配往往需要收集各个子树的 BAR 大小、对齐和属性，自底向上计算桥所需范围，再从平台可用地址空间中安排基址。最终结果不一定像本例一样紧凑，也不保证全部资源都能被满足。

桥一般还分别提供 I/O 和 Prefetchable Memory 等窗口。标准非预取 Memory Base/Limit 描述的是 32 位范围；可预取窗口还有相应的高位扩展机制。不能仅凭端点支持 64 位 BAR，就断定它一定能通过任意桥映射到 4 GiB 以上。

## CPU 使用的地址，就是 BAR0 里的数字吗？

到这里我们拥有了一份 PCIe 地址分配表。但驱动不能直接把 BAR0 读出的 `0x8000_0000` 当作 CPU 指针。

我们先回顾[片上的 MMIO 地址译码](../06-soc-interconnect/f01-soc-address-and-register-access.md)。CPU 可以通过地址读取寄存器，前提是这个地址已经被映射到正确的目标，并且使用了符合设备语义的访问方式。

PCIe 系统在 CPU 的地址空间与 PCIe 总线地址空间之间还有一个主机桥。假设本例的主机桥建立如下对应关系：

| 地址视图 | 映射范围 |
| --- | --- |
| CPU 主机物理地址（Host PA） | `0x4_8000_0000`～`0x4_801F_FFFF` |
| PCIe 总线地址 | `0x8000_0000`～`0x801F_FFFF` |

这是非恒等的教学映射，两侧都覆盖 2 MiB，窗口内偏移保持不变。某些系统的主机物理地址与 PCIe 地址数值相同，也只是这种映射的一种特例。

对于 A，系统已经登记其 Host PA 起点为 `0x4_8000_0000`，PCIe BAR0 基址为 `0x8000_0000`。注意 A 的 BAR 是 32 位的，但这里的 Host PA 已经超过 4 GiB，不违反 BAR 的地址宽度要求，因为宽度约束作用在 PCIe 地址视图。

在 Linux 中，驱动应从系统已经分配的 PCI resource 获取地址资源，申请使用权，并通过 `pci_iomap()` 等接口建立 I/O 映射。记返回的映射起点为 V_A。读取版本寄存器时，驱动按设备约定进行 32 位 MMIO 访问。

在本例假设 CPU 使用 MMU，V_A 所映射的主机资源由系统页表和 I/O 属性建立正确的访问条件。CPU 地址翻译与设备 DMA 所用的 IOMMU 翻译是不同的路径。

主机桥接下来把 CPU 的物理地址映射到 PCIe 请求的地址字段。具体的转换机制取决于平台，不要求硬件真的在每次访问时执行两次加减法。

## 沿着请求看一次完整的地址选择

假设相关链路已建立，主机 I/O 映射有效，沿途各级桥允许内存请求向下游转发，A 的 Memory Space Enable（MSE）已经开启，卡内资源也已经能够正常提供服务。

驱动要读取 V_A + `0x100` 处的 4 B。这一次访问的主机物理地址是 `0x4_8000_0100`。

主机桥根据前述映射得到 PCIe 地址 `0x8000_0100`，RC 侧发送一笔 Memory Read TLP。接下来需要寻找目标的是这个 PCIe 地址，而不是 Host PA 或 CPU 虚拟地址。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![CPU 的有效 I/O 映射 V_A+0x100 到 Host PA 0x4_8000_0100，主机桥转换到 PCIe 地址 0x8000_0100，经过 RP、USP 和 DSP A 到 EP A。A 命中 BAR0，取得偏移 0x100，映射到片内 0x4000_0100 的版本寄存器；返回值 0x0001_0002。](assets/pcie-mmio-read-address-path.svg)](assets/pcie-mmio-read-address-path.svg)

<figcaption>蓝色为读请求，绿色为读数返回。每一级地址属于不同视图；Switch 在本例的透明转发路径不重新分配 BAR 地址。卡内映射及版本寄存器值是设备设计示例。</figcaption>

</figure>

| 位置 | 根据什么选择？ | 选择结果 |
| --- | --- | --- |
| 主机桥 | Host PA 落在已建立的 MMIO 窗口 | 对应 PCIe 地址 `0x8000_0100`。 |
| RP | 地址命中共同的 2 MiB Memory 窗口 | 请求进入连接 Switch 的链路。 |
| Switch USP | 地址命中其下游范围 | 继续选择对应下行分支。 |
| DSP A / DSP B | 地址只落在 DSP A 的 1 MiB 窗口 | 请求从 DSP A 发往 A。 |
| EP A | 地址落在 BAR0 的 64 KiB 范围 | 命中 BAR0，窗口内偏移为 `0x100`。 |

A 端内部不一定直接使用 PCIe 地址。假设卡内将 BAR0 起点映射到其本地地址空间的 `0x4000_0000`，那么版本寄存器对应本地地址为：

**0x4000_0000 + 0x100 = 0x4000_0100。**

所以 A 的 PCIe 控制器可以将这次访问转换成片内接口上的读请求，卡内互连再选择版本寄存器。

比如设备采用 AXI4-Lite 控制接口，具体的握手与目标服务承接[已有的 AXI 读写机制](../06-soc-interconnect/f02-axi-five-channel-transactions.md)。

假设该寄存器返回 `0x0001_0002`。A 形成一笔带数据的 Completion，沿两条外部 PCIe 链路回到主机。本文观察的是地址选择与资源服务，返回包如何被原请求者匹配将在下一篇解释。

这不是 PCIe 要求所有设备采用 AXI 或使用 `0x4000_0000` 的内部映射。AMD 的 PCIe AXI Bridge（PG194）就公开展示了 BAR 命中后的 PCIe 到 AXI 地址转换；不同设备可以选择自己的内部地址组织。

现在若驱动读取 BAR0 内偏移 `0x120`，可以重新沿同一条路径计算：

| 观察位置 | 地址或内容 |
| --- | --- |
| CPU 的 I/O 映射 | V_A + `0x120` |
| Host PA | `0x4_8000_0120` |
| PCIe 目标地址 | `0x8000_0120` |
| A 的本地地址 | `0x4000_0120` |
| 本例的 SRAM 字 | 42 |

这次路由没有任何改变，但卡内选择的是 SRAM，而不是版本寄存器。两笔访问分别获得 4 B 数据；是否存在独立的 CSR 与存储控制器、内部是否使用桥接和 NoC，由卡的实际设计决定。

## 为什么能读到设备的 BAR0，却仍然读不到寄存器？

设备枚举和资源分配分别建立了不同的访问关系。一个配置请求能正确到达 A，不代表普通 Memory Request 的路由和译码也已经正确。

可以对照四个独立的教学状态。下表观察的是 PCIe 侧已进入互连的目标地址，不假设驱动可以越过自己的 I/O 映射。BDF 及配置路径仍有效；不对正在工作的设备实际修改寄存器。

| 观察地址或状态 | 这笔 Memory Read 能否找到目标？ |
| --- | --- |
| `0x8000_0100`，所有映射、窗口及使能正常 | 经 A 分支命中 A BAR0，选择版本寄存器。 |
| `0x8001_0100`，其他条件不变 | 命中 A 分支的桥窗口，却不命中 A 的 64 KiB BAR0。 |
| `0x8000_0100`，DSP A 尚未配置有效 Memory 窗口 | 配置 BDF 仍可达，但无法按原内存窗口进入 A 分支。 |
| `0x8000_0100`，A 的 MSE 未开启 | 地址范围正确，A 却未允许对应 Memory BAR 的译码服务。 |

这几种情况不要仅凭主机读取到的某个数值来判断。未命中地址、设备不支持访问及其他失败可能报告不同的错误，具体响应和平台处理将在后面讨论。

还需要区分 Command 寄存器中的两个使能条件：

- **Memory Space Enable（MSE）**：允许设备响应其 Memory 地址资源访问。桥也需要相应的内存转发条件。
- **Bus Master Enable（BME）**：对端点控制其主动发起相应请求的能力，例如 DMA。

主机读取 A 的版本寄存器，由主机发起请求、A 响应。在满足其他条件时，不要求端点已经启用 BME 才能返回这次读取的 Completion。桥的 BME 另有对上游请求转发的职责，不能直接套用端点的解释。

因此，能读到 Vendor ID、能读到 BAR 分配结果、能完成 MMIO 和设备能主动 DMA，是不同的状态。驱动需要取得实际资源，并按照设备契约建立映射及使能，才能进入后续任务执行。

## 接下来怎么读

回到开始的问题：设备设计者通过 BAR 声明资源需要的地址范围，主机软件为资源及各级桥安排不冲突的窗口。CPU 通过正确的 I/O 映射发出访问，主机桥转换地址，Switch 按地址选择分支，Endpoint 再通过 BAR 命中和内部译码定位目标。

现在把观察对象固定在 `0x8000_0120` 的 4 B SRAM 访问上。主机可以读取 42，也可以发出对这块资源的写入。下一篇[《为什么 PCIe 读取需要 Completion，而普通写入通常不需要？》](i03-pcie-tlp-read-write-completion.md)将沿这两种操作解释事务返回。什么才是事务的完成？

- [上一篇：主机怎样从一棵 PCIe 拓扑树找到设备？](i01-pcie-topology-and-enumeration.md) · [主机与设备 I/O 互连（PCIe）](README.md)。
- [地址空间与页表](../../storage-v2/05-address-translation/e01-address-spaces-and-page-tables.md)解释 CPU 的虚拟地址翻译；[设备上下文与驱动](../../compiler-runtime/05-device-driver/e01-device-context-and-driver.md#control-path)解释驱动怎样通过受控的 MMIO 接口操作设备。
- [一笔 AXI 事务怎样穿过片上 NoC？](../06-soc-interconnect/f05-axi-noc-network-interface.md)继续解释设备内部可能采用的事务承载方式。

## 参考资料

- PCI-SIG，[PCI Express Base Specification Revision 4.0 Version 1.0（2017）](https://pcisig.com/PCIExpress/Specs/Base/_4.0_1.0)：兼容配置头、Memory BAR、地址路由及使能规则；[Resizable BAR Capability ECN](https://pcisig.com/PCIExpress/ECN/Base/ResizableBARCapability)：可选窗口大小能力；[Removing Prefetchable Terminology（2024 ECN）](https://pcisig.com/PCIExpress/ECN/Base/RemovingPrefetchableTerminology)：说明历史术语与设备访问语义的区分。本文以 4.0 传统模式及普通固定 BAR 为基线。
- Linux：[PCI 探测与资源读取源码](https://github.com/torvalds/linux/blob/master/drivers/pci/probe.c)、[配置寄存器定义](https://github.com/torvalds/linux/blob/master/include/uapi/linux/pci_regs.h)：BAR 类型、掩码探测及桥窗口读取。
- UEFI Forum，[UEFI Specification 2.10 §14 PCI Bus Support](https://uefi.org/specs/UEFI/2.10/14_Protocols_PCI_Bus_Support.html)：PCI Bus Driver 和设备 Driver 的资源分配职责。
- AMD，[AM052：PF0_TYPE1_HDR_MEM_LIMIT_MEM_BASE_REG](https://docs.amd.com/r/en-US/am052-versal-aie-prime-pcm-gen2-register-reference/PF0_TYPE1_HDR_MEM_LIMIT_MEM_BASE_REG-MMI_PCIE_CTRL_DSP-Register)：传统非预取 Memory Base/Limit 字段和 1 MiB 粒度。
- Broadcom / PLX Technology，[PEX 8664-AA Data Book v1.5 §4.7（2013）](https://docs.broadcom.com/doc/PEX_8664-AA_Data_Book_v1.5_25Jan13.pdf#page=121)：透明 PCIe Switch 的地址窗口及按地址转发行为；该产品属于 Gen2，此处仅参考经典桥软件模型。
- AMD，[PG213：PF BARs Tab](https://docs.amd.com/r/en-US/pg213-pcie4-ultrascale-plus/PF-BARs-Tab)：PCIe 4.0 IP 的 Memory BAR 配置及属性示例，具体 IP 的槽位限制不代表所有设备。
- AMD，[PG054：Core Response to Command Register Settings](https://docs.amd.com/r/en-US/pcie_7x/Core-Response-to-Command-Register-Settings)：Endpoint 的 Memory BAR 译码使能及发起侧职责，需注意部分 IP 由用户逻辑落实相应要求。AMD [PG194：Address Translation](https://docs.amd.com/r/en-US/pg194-axi-bridge-pcie-gen3/Address-Translation)、[Example 3](https://docs.amd.com/r/en-US/pg194-axi-bridge-pcie-gen3/Example-3)：PCIe 与 AXI 地址之间的实际映射实例。
- Linux：[PCI 驱动指南（6.6）](https://docs.kernel.org/6.6/PCI/pci.html)、[Bus-Independent Device Accesses](https://docs.kernel.org/driver-api/device-io.html)：主机物理资源、PCI 总线地址和 I/O 映射接口。
- 既有 Wiki：[主机第一次读卡上的寄存器，地址是怎么来的？](../../interconnect/PCIE/03-configuration-enumeration-addressing/config-space-bar-capability.md)、[桥怎样用总线号找到设备，又怎样用地址窗口转发访问？](../../interconnect/PCIE/03-configuration-enumeration-addressing/enumeration-bus-number-resource-allocation.md)、[配置、BAR 与 DMA 的地址视角](../../interconnect/PCIE/03-configuration-enumeration-addressing/mmio-config-dma-address-view.md)、[PCIe 到 AXI/NoC 的事务边界](../../interconnect/PCIE/06-workloads-case-studies/pcie-vs-axi-noc-boundary.md)。
