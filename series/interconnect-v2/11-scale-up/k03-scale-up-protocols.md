# NVLink、UALink 等互连怎样实现多卡通信？

在[远端内存访问](k01-peer-memory-access.md)和[多卡交换网络](k02-scale-up-fabric.md)中，我们已经让 A 读取 B 的 4 KiB 缓冲区，并跟踪了请求、目标服务和返回数据经过的硬件资源。

现在假设 A 和 B 来自不同的系统。它们都可以发出读请求，也都具有高速串行端口。如果端口速率相同，能不能将它们接到同一颗交换芯片上，直接执行这次读取？

不能只看速率。我们还要知道，双方究竟按照什么规则描述访问、传递请求、识别目标、返回数据，以及如何确认操作已经结束。

## 一笔远端读取需要哪些层次的约定？

回到 A 的读取任务。A 的程序使用一段已经合法映射的地址，它希望读取 B 中连续的 256 B 数据。

要把这个请求从 A 的计算单元送到 B，再把数据送回 A，中间有几类不同的工作需要完成。

<figure class="micro-diagram" style="max-width:850px; margin:1.2rem auto" markdown="1">

[![从应用的远端内存访问，到事务请求与响应、网络转发、链路和物理层的不同职责。](assets/k03-protocol-contracts.svg)](assets/k03-protocol-contracts.svg)

<figcaption>同一远端读取的不同观察层次。这是功能分层，不表示每一种协议都采用相同的接口名称或独立实现这些模块。</figcaption>

</figure>

| 观察位置 | 需要解决的问题 |
| --- | --- |
| 程序和内存访问接口 | 哪些地址可访问？什么时候可以使用返回结果？ |
| 事务接口 | 怎样表达读取、目标位置、大小、响应关联和操作结果？ |
| 转发网络 | 怎样根据适用的标识或地址，选择下一段连接和输出端口？ |
| 链路与物理层 | 怎样传送数据，控制接收资源，并处理传输错误？ |

[互连共同基础](../01-foundations/README.md)已经建立了请求、事务与链路的层次。将它们放到实际 Scale-up 互连中，可以看出：物理信号能够被正确接收，并不说明上层能够识别对方发出的读请求。

下面先选取拥有公开事务规范的 UALink 200G 1.0，详细观察一笔读。再转向 NVIDIA、AMD 的真实系统以及基于 Ethernet 的方案，区分哪些行为已经公开确认，哪些不能由资料推断。

## UALink：一笔内存访问怎样转换成可传输的信息？

UALink（Ultra Accelerator Link）面向加速器之间的 Scale-up 通信。这里以公开的 **UALink 200 Specification Rev 1.0** 为固定案例，而不是把该联盟后续所有规范的能力都归于这个版本。

### 先形成一笔具体的事务

前文中，A 的虚拟地址 `0x8000_0000` 对应 B 的 4 KiB 缓冲区，B 的教学本地起始位置为 `0x2000`。

UALink 允许按目标加速器标识和适用的目标地址组织请求。规范给出多阶段地址翻译示例，但不规定所有端点必须采用同一种地址映射实现。

所以不能把上文的 A 虚拟地址或 B 本地地址直接当成 UALink 的线上地址。本例只假设映射结果存在，能使 B 定位相应缓冲区。

将第一段 256 B 读取交给 UALink 的协议接口（UPLI）。给 A、B 分别选择物理加速器 ID 1 和 2，并选择 Tag 7 来标识这笔读取。以下字段是规范公开的 UPLI **逻辑接口信号**（§2.7.4，表 2-2），不是固定的线缆报文布局。

| 字段 | 位宽 | 在本例中的含义 |
| --- | ---: | --- |
| ReqSrcPhysAccID | 10 | 源加速器 ID = 1 |
| ReqDstPhysAccID | 10 | 目标加速器 ID = 2 |
| ReqTag | 11 | 源端口内未完成事务的关联标识 = 7 |
| ReqCmd | 6 | 表示 Read 的操作编码 |
| ReqAddr | 57 | 适用的目标访问地址，由映射契约确定 |
| ReqLen | 6 | 以 4 B Doubleword 数减 1 表示长度，本次 256 ÷ 4 − 1 = 63 |

UPLI 还有其他控制信号，本表只选择理解这次读取所需的字段。11 位 Tag 的编码空间也不能直接当作端点必然支持的在途事务数。

若再发出第二段 256 B 读取，A 可以使用 Tag 8。两笔读取定位不同的目标区间，但源、目标 ID 都不改变。

UALink 200G 1.0 规定普通读写的最大长度为 256 B，并且不得跨越 256 B 对齐边界。例如在本地位置与协议地址的低位偏移一致的教学映射中，位置 `0x20fc` 开始的 8 B 读取跨过 `0x2100`，需要按相应访问规则拆成 4 B 与 4 B。

对于本例已合法映射、256 B 对齐且连续的 4 KiB 缓冲区，如果采用最大读长度，正好是 4,096 ÷ 256 = 16 笔读事务。

### 请求怎样经过发送端、交换节点和目标端？

UPLI 定义了请求、源端写入数据、读响应与数据、写响应等逻辑通道。例如一次普通 Read 不携带待读的数据，它到达目标后需要产生读响应。

但这些接口信号不能直接作为电信号在链路上传输。协议栈需要对信息进行组织，再通过相应的物理通道交付。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![UALink 1.0 中的256 B读请求由UPLI经过TL、DL和PHY，交换机转发至目标；B返回数据，A依据原事务Tag接收。](assets/k03-ualink-read.svg)](assets/k03-ualink-read.svg)

<figcaption>以公开规范的逻辑层次跟踪一笔读取。图中的字段、Flit 与数据拍属于不同接口，不是把一个请求固定打包成一个 TL Flit 或一个 DL Flit。</figcaption>

</figure>

| 层次 | 这一次读取怎样经过它？ |
| --- | --- |
| Protocol / UPLI | 表达读操作、地址、长度及关联信息；处理返回状态与数据。 |
| Transaction Layer（TL） | 采用 64 B TL Flit 组织事务信息和数据，处理对应流控、压缩及打包。 |
| Data Link Layer（DL） | 将 TL 信息组织成 640 B DL Flit，提供相邻连接的传送、CRC 检查与重放等服务。 |
| Physical Layer（PHY） | 通过约定的物理信号完成发送、接收及该层的编码、FEC 等处理。 |

交换节点收到相邻链路的数据后，在内部恢复所需的事务信息，根据目的加速器 ID 选择输出连接。规范规定，在 1.0 的单级交换模型中，交换节点转发独立的单播请求和响应，不必保存它们之间的事务关联状态。

物理加速器 ID 可以在端到端保持含义；本地端口号则不是同一种标识。规范 §2.5 的路径示例中，UPLI 的 ReqPortID 在本地端口侧生成，并非沿线缆端到端传播的字段。

B 最终在其协议接口取得读取要求，按目标访问契约提供数据。对于这次 256 B 读取，读响应的数据可以由四个 64 B UPLI 数据拍承载。

返回方向需要能找到 A；RdRspDstPhysAccID 对应原请求的 ReqSrcPhysAccID，RdRspTag 等于原 ReqTag。因此 Tag 8 的响应如果先回来，A 可以定位第二段的原事务，而不需要把它误当成第一段数据。

### 链路确认了发送，A 就可以开始计算吗？

这里有几个完全不同的状态。

首先，相邻连接的 DL 可以对收到的数据进行差错检查，并在规定条件下重放。即使 A 到交换节点的这段 DL Flit 已经被确认，也只反映相邻链路的传送状态，不说明 B 的读取已经执行。

其次，UPLI、相邻端点的 TL 以及交换核心的信用反馈有各自的观察边界（§2.6）。信用表示协议定义的可接纳额度，不是确认目标内存中的结果。

最后，B 的读响应返回到 A 的协议接口并按约定交付完整结果，才满足这笔远端读的事务完成条件。A 若还需要将结果交给本地计算单元，应继续满足上一篇讨论的可用与任务依赖。

顺序也需要遵守具体规则。UALink 1.0 的非严格模式保证同源、同目的、同 VC 且同一 256 B 对齐区域的相应请求顺序；其他请求可能重排，读写响应也可各自重排。

这些规则针对规范定义的接口边界，不等于加速器内部对不同地址的所有访问都具有全局顺序。即使读写目标参与 B 自身的本地一致性，也不自动建立全部加速器的硬件缓存一致性。

### 200G 能传多少有效数据？

UALink 200G 1.0 的白皮书给出单 Lane 名义传输速率 200 Gb/s（每方向）。换算为字节是 200 ÷ 8 = 25 GB/s；四 Lane 的站点相应方向容量为 100 GB/s。

其物理线路速率还包含相应编码与 FEC 等开销。名义速率也不是用户载荷吞吐，需要继续考虑不同层次的控制信息、打包、信用、空闲或重放。

例如，规范 §5.4.6 表 5-20 给出一个明确的 TL 打包例子：在该段 TL stream 的指定压缩及打包条件下，传送五份 256 B 的读响应有效数据。

| 项目 | 数值 |
| --- | ---: |
| 读响应有效数据 | 5 × 256 = 1,280 B |
| 该方向 TL 传输量 | 21 × 64 = 1,344 B |
| 示例中有效数据占 TL 传输量 | 1,280 ÷ 1,344 ≈ 95.24% |

该例还包含其他控制、请求与填充信息，反映特定的双向操作、打包及压缩场景。这不是一笔独立读取的固定开销，也不是经过 DL、PHY 后的实际应用效率。

因此，对我们那块 4 KiB 缓冲区，可以确定使用最大对齐粒度时需要 16 笔请求，包含 4,096 B 响应有效数据。若没有具体的打包、压缩、链路和状态条件，就不能进一步确定固定的线上字节数。

前两篇使用的 16 B 请求和 16 B 响应头部仅是通用教学假设，不应拿它们来计算 UALink 的实际报文大小。

### UALink 后续版本仍然只是单播转发吗？

不能从 1.0 的交换规则直接推断后来版本。联盟已将 Common 与 DL/PL 等规范组件分开，并在 2026 年 4 月发布 Common 2.0 与 200G DL/PL 2.0 等更新。

Common 2.0 引入网内计算（In-Network Compute）能力。是否支持特定数据类型、归约操作、参与组与实际卸载，还需要核对规范组件、端点、交换设备和软件实现。

因此，“1.0 交换机仅单播转发”是限定版本的事实；“所有 UALink 都不支持网络内处理”则不是。

## NVLink 和 xGMI 怎样把相同的访问放到现实系统中？

并非每一种互连都会公开与 UALink 相同层次的事务字段。因此，下面不为任何未公开的报文格式编造对应关系，而是追踪公开系统拓扑和软件访问契约所能确认的路径。

### AMD：一对设备可以使用独立的连接

在 AMD Instinct MI300X 八卡平台中，每颗 GPU 与其他七颗都有直接的 Infinity Fabric 对等连接（xGMI）。如前篇所述，整个八卡组具有 28 对逻辑双向连接。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" markdown="1">

[![MI300X八卡使用GPU间专用连接，而GB200 NVL72每GPU通过18条NVLink连接不同的交换ASIC；突出A和B的访问路径。](assets/k03-real-paths.svg)](assets/k03-real-paths.svg)

<figcaption>两种真实系统的公开拓扑抽象。AMD 图突出 A 到 B 的直接连接；NVIDIA 图展开部分交换平面。这里只描述连接及容量口径，不复刻内部配线或未公开的协议实现。</figcaption>

</figure>

当 A 启用了受支持的 HIP Peer Access 并建立对 B 的可用映射，A 可以对 B 的内存发起合法访问。具体物理路径仍要以设备拓扑和平台配置为准。

在上述八卡平台内，A 与 B 可通过两者间的直接 xGMI 连接，目标 B 提供数据，响应沿相应的返回方向到达 A。

官方 MI300X 平台资料标明每对连接 128 GB/s 双向。一对对称连接的方向容量为 64 GB/s。若只计算 4 KiB 有效数据的发送工作量，4,096 B ÷ 64 GB/s = 64 ns。

这不是远端读延迟；实际还要计入未知的协议开销、端点存储服务、请求去程、传播和返回等时间。每颗 GPU 的七条连接双向聚合 896 GB/s，也不能直接用于计算单一对等设备的流量。

若 A 和 C 同时读取 B，可以分别利用 B→A、B→C 的不同物理连接；前篇中两组数据都必须经过 B→S 的共享瓶颈不再存在，但 B 的本地存储、内部接口及事务额度仍可能共享。

### NVIDIA：多个交换 ASIC 形成并行路径

对照 DGX GB200 NVL72，18 个计算托盘共包含 72 颗 GPU；9 个交换托盘共包含 18 颗 NVLink Switch ASIC。

每颗 GPU 的 18 条 NVLink 分别连接这些交换芯片。A 和 B 之间不需要 18 条物理直连，而是具有经相应交换平面到达对方的候选路径。

NVLink 5 的公开端口容量为每条 100 GB/s 双向、每颗 GPU 18 条合计 1.8 TB/s 双向。这些连接的方向容量可以按前篇的方法计算，但实际事务由哪些平面承载、如何分配及调度，要以系统实现为准。

CUDA 支持相应拓扑上的 Peer Access。对于不同进程或不同计算节点的可共享内存，还需要使用适用的虚拟内存管理和跨节点共享机制。

例如 NVIDIA IMEX 的公开模型使用导出与导入共享内存句柄，并建立适用的虚拟地址、物理资源与 Fabric Address 映射。A 的合法访问需要这些条件，不能仅因两颗 GPU 在同一个 NVLink 域就访问任意内存。

### 管理面和数据面怎样协同？

真实交换系统需要在任务发起前形成可用的网络。GB200 的公开管理软件资料说明，NVLink Subnet Manager 负责发现拓扑、分配本地标识（LID）、配置转发表和分区；Fabric Manager 等管理组件参与 Fabric 配置、端口映射及状态监测。

配置完成后，业务数据由实际硬件通路转发，不表示每笔读写还要由管理程序查表并搬运数据。

AMD 同样提供查询 xGMI 拓扑、链路和错误等信息的管理工具。其 GPU 重置行为资料说明，重置影响范围可能超过单颗 GPU，取决于 xGMI hive、平台、驱动和正在执行的访问。

这些实例都可以用[访问域、性能资源与故障域](k02-scale-up-fabric.md)的三个观察边界来理解：管理配置提供某种通信能力，并不自动等于任意内存映射、独立性能或故障隔离。

### 是否支持读写，就必然支持远端原子和一致性？

CUDA 和 HIP 都有查询对等访问能力的接口，也有针对对等原子能力的独立查询。要执行某个远端原子操作，需要确认操作类型、目标内存及原子作用域等条件。

例如 CUDA 的 Native Atomic 支持属性以及对具体原子操作的能力查询，并不能由“NVLink 已连接”替代。ROCm 的 GPU 原子操作文档也区分内存位置、粗粒度与细粒度内存以及适用的原子作用域。

类似地，发布与获取本轮数据所需的同步契约仍然存在。某个系统内部具有局部一致性能力，不等于所有 GPU 的任意远端访问均参与全系统硬件一致性。

以上公开文档能支持对访问能力、实际拓扑、管理职责和操作条件的判断，但不足以重建 NVLink 5 或 xGMI 的完整线上包头、精确事务编号编码、信用数量或交换芯片内全部状态机。

## 如果使用 Ethernet，怎样承载同一种读取？

此前的[Ethernet Switch 数据通路](../12-system-networking/l05-ethernet-switch-data-plane.md)已建立了根据网络信息转发帧的认识。若要将 Ethernet 用于紧耦合加速器协作，仍然需要回答更上层的问题：A 想读 B 的内存，该如何表达访问与返回？

这里比较两个不同职责的公开标准：**ESUN 1.0** 和 **SUE-T 1.0.0**。

<figure class="micro-diagram" style="max-width:850px; margin:1.2rem auto" markdown="1">

[![Scale-up Ethernet 的网络承载和加速器事务接口具有不同职责；交换机转发网络帧不等于执行远端内存访问。](assets/k03-ethernet-layering.svg)](assets/k03-ethernet-layering.svg)

<figcaption>基于 Ethernet 的加速器通信功能分层。网络承载可以有多种选择，上层事务语义由对应端点接口决定；不能据此推断与其他 Scale-up 线上协议直接互操作。</figcaption>

</figure>

### ESUN 提供什么？

OCP 的 Ethernet for Scale-Up Networking（ESUN）1.0 网络规范面向 Scale-up 交换网络。它定义了精简的 4 B 网络扩展头（EH）及相关转发信息，并利用配置的 48 位 Ethernet 目的地址完成相应转发。该版本采用配置的转发表，不依赖普通 Ethernet 的动态 MAC 地址学习和老化。

其交换机要求支持 PFC、基于信用的流控（CBFC）和链路本地重传（LLR）等能力。端点和交换机的具体要求应按规范区别处理，例如端点的 CBFC、LLR 在该版并非同样的必选要求。

这些是网络承载、拥塞和可靠传输机制。ESUN 本身并没有定义 A 的远端 Load 怎样翻译访问地址、目标内存权限、事务结果或跨设备缓存一致性。

因此，如果一个设备宣称支持 ESUN，还不能据此判断它支持我们开始的远端 Load 或原子操作。需要再检查加速器端点所使用的事务或消息接口。

### SUE-T 如何组织端点事务？

OCP 在 2026 年 10 月公开的 Scale-Up Ethernet Transport（SUE-T）Base Specification 1.0.0 提供了一个具体的端点传输案例。它是不同于 ESUN 的规范，基于 UEC UET 的 Unified Local Profile，并定义加速器（XPU）与传输接口。

它可以采用 ESUN 等规范允许的网络承载方式，而不意味着每个 ESUN 网络中都必须运行 SUE-T。

假设把 4 KiB 读取中的第一笔 256 B 事务交给支持相应操作的 XPU 接口，端点向传输模块表达目标 XPU ID、操作类型、访问地址、长度及适用的顺序模式。该接口的单笔事务数据最大为 256 B。

规范的映射过程将命令组织成 CMD_PDU，并按目的 XPU 与流量类别组织队列。随后选择适用的 PDC，将待处理命令机会式打包，使用 UET RODL 传送。该版采用 8 B RODL 头及包序号等传输信息。

一个包至多可打包规范规定的 16 个 CMD_PDU，但还须满足实际包大小等约束。不能由这个上限推断 16 笔 256 B 读取或响应总能进入同一个包。

接收端依据传输层的包序号等信息处理可靠交付、ACK 或 NACK，拆解命令并交给 XPU。目标 XPU 再执行相应存储服务。地址翻译及内存注册、保护域等机制不在该 SUE-T 基础规范的范围内。

### ACK 究竟确认了什么？

SUE-T 1.0.0 §7.1 对命令提供了两种不同的确认模式。它们正好可以解释为何仅看一个 ACK 信号，无法判断计算任务是否可以继续。

<figure class="micro-diagram" style="max-width:850px; margin:1.2rem auto" markdown="1">

[![Delivery ACK只确认目的端命令交付，事务响应独立返回；Operational ACK在目的XPU处理后携带响应信息。](assets/k03-sue-ack.svg)](assets/k03-sue-ack.svg)

<figcaption>两种 SUE-T 确认模式的逻辑边界。图不规定真实报文数量或延迟。两种均不能与相邻链路 LLR 的确认混为一谈，也不能直接代替消费者同步。</figcaption>

</figure>

| 模式 | 观察到的确认 | 事务结果由谁跟踪？ |
| --- | --- | --- |
| Delivery ACK | 命令已交付至目标 | XPU 层的事务响应独立传回，XPU 完成关联 |
| Operational ACK | 目标 XPU 已处理命令，并通过规定的 ACK 机制返回响应信息 | SUE-T 跟踪相应事务状态 |

两个模式中，确认的含义、状态保存的位置和资源回收条件不同。尤其是前一个模式，可靠交付命令并不意味着这次远端读取已经取得数据。

这一点与 UALink 的相邻链路重放、目标服务和原事务响应的区分具有相同的分析意义，但各协议并不因此具有相同报文定义。

ESUN 的链路本地重传应对相邻链路相关错误。它不是 SUE-T 的端到端可靠传输，也不能替代目标 XPU 返回操作结果。网络中其他丢包及异常仍需相应端到端机制处理。

## 这些互连都能用于集合通信，但是不是都在交换机中执行归约？

假如 A、B、C、D 各保存一份数据，而下一项任务需要所有数据的和。最基本的方法是先经通信网络交换数据，再由加速器计算。

拥有普通远端读写能力的网络，可以作为这种算法的承载；它不必支持交换芯片内的算术运算。但有些真实系统还提供专门的多播或归约功能。

例如 NVIDIA 第三代 NVSwitch 的公开结构中具有 SHARP 控制器、算术单元和嵌入式 SRAM，可以为适用的集合通信提供硬件归约和多播支持。这是特定代际公开确认的硬件结构，不能把相同资源数量直接推广到其他代际。

在支持 CUDA Multicast 与适用 multimem 指令的环境中，可以让一组设备的多个物理内存位置对应一个多播对象。multimem 的读归约操作能在规定条件下对这些副本执行归约，而多播写入可以把值交给多个位置。

这不是多份内存自动变成了一个全局一致缓存。参与组、映射、支持的操作以及消费者同步仍需要遵守软件与硬件契约。NCCL NVLS 等软件路径还取决于可用的硬件资源和运行配置。

UALink Common 2.0 则已经引入网内计算接口能力，但仅凭规范发布不能确认任何具体产品都已实现或适用某个集合操作。

[网内归约机制](../05-multi-endpoint-communication/e03-in-network-reduction.md)和[集合通信卸载](../05-multi-endpoint-communication/e05-collective-offload.md)已经说明了这些功能所需的状态与资源。本专题下一篇将关注同一集合通信在不同路径上的实际流量和完成条件。

## 两个设备声称支持高速 Scale-up，怎样判断它们能否互通？

到这里，我们已经看到不同系统提供类似的访问功能，但落实到接口、传输与系统管理时有不同约定。

| 检查对象 | NVLink / NVSwitch | AMD xGMI | UALink 200 1.0 | ESUN + SUE-T 1.0.0 |
| --- | --- | --- | --- | --- |
| 公开的访问依据 | CUDA P2P、VMM 等支持条件 | HIP P2P 与内存模型 | 明确的 UPLI 事务规范 | SUE-T XPU 与传输接口 |
| 网络组织实例 | GB200 多交换平面 | MI300X 对等全连接 | 1.0 单级交换，允许多个平面 | ESUN 支持多跳，以配置地址转发 |
| 需要分别确认 | 设备、域、管理及操作能力 | 拓扑、Peer 权限、作用域 | 公共及链路规范版本、端点、交换能力 | 网络承载、端点事务、注册权限和传输配置 |

真正判断兼容性时，先查两端及中间组件是否具备共同的物理承载和相应协议版本，再查操作及目标寻址、流控和可靠性、管理配置、访问范围、内存顺序与最终完成契约。

需要区分三类证据：规范明确要求或允许的能力、具体产品公开确认的实现、仍然需要实机验证的行为。相同 SerDes 速率、同样的 256 B 读取或者相同的“支持 AllReduce”描述，都不足以证明线协议互通。

也不能因为不同协议都利用高速电信号或某些共同的 PHY 技术，就把它们接到同一网络上而不需要适配。

## 接下来怎么读

以前两篇的 A、B、C、D 四卡网络为基础，这篇已经明确实际互连如何承载访问，以及协议可能为端点和交换节点提供哪些功能。

下一篇[《多卡集合通信的数据究竟经过哪些物理链路？》](k04-accelerator-collective-paths.md)将从一组数据块出发，将 Tensor Parallelism、Expert Parallelism 的逻辑通信映射到物理端口、链路和交换设备，分析复制、归约、热点与任务同步。

- [上一篇：多颗加速器怎样共享高带宽通信网络？](k02-scale-up-fabric.md) · [回到加速器 Scale-up 导读](README.md) · [新版系列导读](../README.md)
- 对照[PCIe 读写响应](../09-pcie/i03-pcie-tlp-read-write-completion.md)、[CXL 的内存访问语义](../10-memory-fabric/j01-cxl-io-cache-mem-semantics.md)和[RDMA 操作与完成](../13-rdma/m02-rdma-operations-completion.md)，理解不同系统提供的不同访问契约。

## 参考资料

- UALink Consortium, [UALink 200 Specification Rev 1.0, Evaluation Copy](https://ualinkconsortium.org/wp-content/uploads/2025/12/UALink200_Specification_v1.0_Evaluation_Copy-v2.pdf)：§1.4 地址模型、§2.5–2.7 接口和读响应、§5.4.6 表 5-20 TL 打包、§6 DL、§10 交换；[1.0 White Paper](https://ualinkconsortium.org/wp-content/uploads/2025/04/UALink-1.0-White_Paper_v3.pdf)。
- UALink Consortium, [Specification Directory](https://ualinkconsortium.org/specification/)；[2.0 规范发布（2026-04-07）](https://ualinkconsortium.org/wp-content/uploads/2026/04/UALink-2.0-Specification-PR_FINAL.pdf)：Common、DL/PL 组件及网内计算。
- NVIDIA, [DGX SuperPOD GB200 Reference Architecture: Network Fabrics](https://docs.nvidia.com/dgx-superpod/reference-architecture-scalable-infrastructure-gb200/latest/network-fabrics.html)；[Blackwell Ultra 架构：NVLink 5](https://developer.nvidia.com/blog/inside-nvidia-blackwell-ultra-the-chip-powering-the-ai-factory-era/)；[DGX GB200 User Guide: Software](https://docs.nvidia.com/dgx/dgxgb200-user-guide/software.html)。
- NVIDIA, [CUDA Driver API: Peer Device Memory Access](https://docs.nvidia.com/cuda/cuda-driver-api/cuda_driver_api/group__CUDA__PEER__ACCESS.html)；[IMEX: Multi-Node Memory Sharing Model](https://docs.nvidia.com/multi-node-nvlink-systems/imex-guide/overview.html)；[CUDA C++ Virtual Memory Management](https://docs.nvidia.com/cuda/cuda-programming-guide/04-special-topics/virtual-memory-management.html)。
- NVIDIA, [Third-generation NVSwitch](https://developer.nvidia.com/blog/upgrading-multi-gpu-interconnectivity-with-the-third-generation-nvidia-nvswitch/)；[PTX ISA 8.7：multimem 指令](https://docs.nvidia.com/cuda/archive/12.8.2/parallel-thread-execution/index.html)；[NCCL NVLS Enable](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/env.html#nccl-nvls-enable)。
- AMD, [MI300X Platform Data Sheet](https://www.amd.com/content/dam/amd/en/documents/instinct-tech-docs/data-sheets/amd-instinct-mi300x-platform-data-sheet.pdf)；[ROCm MI300 architecture](https://rocm.docs.amd.com/en/latest/reference/gpu-arch/mi300.html)；[HIP Peer-to-Peer API](https://rocm.docs.amd.com/projects/HIP/en/latest/doxygen/html/group___peer_to_peer.html)。
- AMD, [GPU atomic operations](https://rocm.docs.amd.com/en/latest/reference/gpu-atomics-operation.html)；[libhipcxx memory model：Atomicity](https://rocm.docs.amd.com/projects/libhipcxx/en/latest/libcudacxx/extended_api/memory_model.html#atomicity)；[AMD SMI GPU reset behavior](https://rocm.docs.amd.com/projects/amdsmi/en/latest/conceptual/gpu-reset-behavior.html)。
- OCP, [ESUN Network Operator Requirements Base Specification Rev 1.0](https://www.opencompute.org/documents/ocp-esun-network-operator-requirements-base-specification-rev-1-0-final-pdf/)：网络转发及端点/交换机能力要求。
- OCP, [Scale-Up Ethernet Transport (SUE-T) Base Specification v1.0.0（2026-10-08）](https://www.opencompute.org/wp-content/uploads/2026/10/Scale-Up-Ethernet-Transport-SUE-T-Base-Specification-v1.0.0.pdf)：§3–6 端点传输与承载、§7.1 确认模式。
- 既有 Wiki：[旧版协议与系统案例](../../interconnect/SCALEUP/03-protocols-and-systems/README.md)；[高速电链路](../16-electrical-links/README.md)用于理解物理承载，但不由物理速率推断事务互通。
