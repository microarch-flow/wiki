# 管理控制器怎样发现、监控和管理远端组件？

在[板级启动与系统管理](o03-board-bring-up.md)中，主板 BMC M 可以通过独立管理段访问加速卡控制子系统 H。H 又能通过自己的 SPI、I²C 和 GPIO 获取板上设备的状态。

假设现在增加第二张加速卡，其控制子系统记为 H2。M 想收集两张卡的温度、供电和健康状态，也希望在规定条件下对它们进行管理。

M 怎样知道请求应该发给哪张卡？如何理解收到的数字？怎样确认对方的身份符合平台预期？

这些问题分别需要解决管理信息的**传输、含义与信任**。本篇从一笔板温查询出发，建立这三个层次的认知。

## 一根 I²C 总线已经可以传输数据，为什么还需要管理协议？

H 所在卡的传感器 T 是 TMP117。上一篇已经知道，在数据有效时，温度寄存器 0x00 的 16 bit 值 0x0C80 按该器件的数据格式解码为 25 °C。

如果要求 M 直接知道每张卡的传感器型号、地址、电气连接和寄存器定义，M 就必须针对不同板卡编写大量特定逻辑。换了一种传感器，远端管理软件便可能需要一起变化。

更合理的一种分工是，让卡内 H 理解本地硬件，再对外提供通用的管理对象。例如 H 对外提供一个「卡上温度」对象，M 通过约定的管理消息访问它，而不需要亲自生成 TMP117 的 I²C 时序。

但 M 与 H 之间仍需要某种实际传输路径。例如 SMBus/I²C，或者适用的 PCIe 消息承载。它们具有不同的接口、地址形式与传输粒度。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![远端管理软件连接 BMC M，M 和 H 使用 MCTP 承载 PLDM 管理消息或 SPDM 信任消息；MCTP 可由 SMBus/I²C 或 PCIe VDM 等适用绑定承载，H 再访问本地传感器。](assets/o04-management-layers.svg)](assets/o04-management-layers.svg)

<figcaption>不同层次的职责。H 的本地传感器访问仍可使用普通 I²C；不要求每个外围器件都是 MCTP 或 PLDM 端点。</figcaption>

</figure>

DMTF 的平台管理通信基础架构（PMCI）提出了一组互补规范。对于本篇要解决的问题，可以先从三类职责理解它们：

| 机制 | 它解决的问题 |
| --- | --- |
| MCTP（Management Component Transport Protocol） | 管理消息怎样在端点间传输、找到目标、拆分和重组？ |
| PLDM（Platform Level Data Model） | 状态、传感器、设备信息及控制操作怎样用共同的模型表达？ |
| SPDM（Security Protocol and Data Model） | 通信对方怎样提供身份和状态的信任证据，以及建立适用的安全会话？ |

MCTP 可以承载不同类型的消息，PLDM、SPDM 是两种不同的上层协议，并不是 SPDM 必须经过 PLDM 再发送。

MCTP 也不是所有管理通信的必经路径。系统可以按需求使用其他管理协议或直接访问器件。本篇选用 DMTF 管理协议来说明跨组件通信中的常见设计。

远端管理软件与 BMC 之间还可能使用 Redfish 等管理接口。标准化的远程管理 API 与箱内组件管理通信具有不同的观察边界，可以互相配合而不是相互替代。

## 一个总线地址为什么不够？MCTP 怎样定位目标？

回到两张加速卡。为具体说明地址与通信关系，假设从 M 到 H、H2 的独立管理段采用支持 MCTP 的 SMBus/I²C 接口。

本例约定三个端点都支持这一绑定所需的发送和接收功能。物理地址是已经配置且不冲突的 7 bit 教学地址；不代表任何特定 PCIe 插卡的地址分配规则。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![同一 MCTP 管理网络中 M 的物理地址 0x20 和 EID 8，H 的 0x30 和 EID 9，H2 的 0x31 和 EID 10。两张卡各自局部 I²C 段上的 TMP117 均可使用 0x48。](assets/o04-endpoint-addressing.svg)](assets/o04-endpoint-addressing.svg)

<figcaption>物理地址、MCTP 端点标识与卡内器件地址属于不同的作用域。本图不将局部温度传感器当作 MCTP 端点。</figcaption>

</figure>

如果只看物理段，M 可以向地址为 0x30 的 H 发起一次传输。这与[共享控制总线](o02-board-shared-control-bus.md)中的地址选择机制一致。

但假设未来某张卡通过另一种物理承载连接，或者设备位于另一个总线段，需要经过一个管理桥接组件。一个局部 I²C 地址就不能统一描述所有管理端点。

MCTP 引入端点标识 **Endpoint ID（EID）**，用于在相应的 MCTP 网络中识别消息的来源和目的。它独立于某个物理承载采用的地址格式。

本例分配如下：

| MCTP 端点 | 此管理段的物理地址（7 bit） | 本网络 EID |
| --- | --- | --- |
| 主板 BMC M | 0x20 | 8 |
| 第一张卡 H | 0x30 | 9 |
| 第二张卡 H2 | 0x31 | 10 |

H 的本地 TMP117 地址仍是 0x48；H2 的本地传感器 T2 也可以使用 0x48。由于两颗传感器位于两个独立的本地 I²C 段，它们不会因为这个相同地址就发生总线冲突。

MCTP EID 也有作用域与生命周期，不是设备的全球唯一硬件身份。EID 改变、重新初始化或改变网络关系时，管理软件需要维护相应映射。

### 刚启动时，M 怎样获得这份关系？

在本例中，先假设 M 是该管理段的 MCTP Bus Owner（总线所有者）。它负责该段按规则管理 EID 分配等工作。

这里的 Bus Owner 是 MCTP 管理职责，不能与物理 I²C 总线当前的控制器角色混淆。H 后续也可能主动获得总线控制权，用来向 M 传送消息。

本例先由平台描述获得 H、H2 的物理地址；仅通过 I²C 地址获得 ACK 并不能确定这是 MCTP 端点。M 需要通过适用的发现方式和协议交互识别端点。

随后总线所有者可以按规范使用 MCTP Control 消息，例如 Get Endpoint ID、Set Endpoint ID，查询或分配端点标识，并核对实际分配结果。

如果端点尚无有效分配的 EID，规范允许在相应条件下使用 Null EID 和底层物理寻址进行初始通信。具体设备发现、静态与动态 EID 分配流程需要遵循相应绑定与平台配置。

M 还可以用 Get Message Type Support 查询端点能够处理的其他消息类型（返回列表不含 MCTP Control 本身）。知道设备支持 MCTP，并不等于知道它支持每一种 PLDM 或 SPDM 功能。

不同物理段之间可能需要 MCTP Bridge。它按网络路由信息决定下一跳物理承载与目标，而不是将一个 I²C 地址直接当作全球设备地址。

在这一点上，MCTP 的目的端标识及路由关系与互连共同基础中的分层思想一致，但不是 PCIe 的枚举机制。

PCIe 的 BDF 用于相应 PCIe 拓扑的 Function 定位，CPU 的 MMIO 地址对应系统地址视图。MCTP EID 则用于管理网络的消息传输。它们的作用和分配过程不同。

## 一笔 MCTP 管理消息，怎样经过共享线路到达 H？

假设 M 已经知道 H 的 EID 是 9，并且可通过当前管理段的物理地址 0x30 到达。

M 要发送的并不是一次普通 TMP117 寄存器读取，而是「请 H 返回板温对象的读数」这类上层管理请求。

### 请求和响应为什么不是一次 I²C 读操作？

在 TMP117 的普通 I²C 读取中，H 发送寄存器指针，再通过重复 START 和读地址，从目标取得两字节数据。

MCTP 的 SMBus/I²C Transport Binding 采用不同的传输方式：发送一个 MCTP 包的端点主动取得总线控制权，并以 Block Write 将包交给接收端。对方要送回一个响应包时，也主动发起新的 Block Write。

因此 M 向 H 发送管理请求、H 向 M 返回管理消息，是两个有各自开始与结束的总线传输过程。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![M 以物理地址 0x30 向 H 发送独立写事务，MCTP 源 EID 8、目的 EID 9、Tag 3、TO 1；H 回应时发起向 0x20 的写事务，源目的反转并使用同一 Tag、TO 0。](assets/o04-mctp-request-response.svg)](assets/o04-mctp-request-response.svg)

<figcaption>一次请求及响应承载在两次独立的 MCTP SMBus/I²C 写事务中。两端的物理接口均具备相应能力；确认字节交付与上层请求完成分开。</figcaption>

</figure>

在本例的请求中，MCTP Transport Header 的源 EID 为 8、目的 EID 为 9。M 选择 3 bit Message Tag 的值 3，并设置 Tag Owner（TO）为 1，表示该 Tag 由当前消息发送端发起。

对于本例的请求/响应关联，H 返回响应时交换源和目的 EID，并沿用 Tag=3、TO=0，因为 Tag 由对端 M 发起。

这些字段帮助端点区分不同的管理消息。Tag 不是设备身份凭证，也不是任意数量未完成请求的无限资源。端点管理 Tag 的占用与释放，以免同时在途的消息相互混淆。

MCTP 的消息类型用于说明载荷交给哪类上层处理逻辑。根据 DSP0239，MCTP Control 的类型为 0x00，PLDM 为 0x01，普通 SPDM 为 0x05；SPDM 相关的 Secured Messages 使用另外的类型 0x06。

类型值与 MCTP Transport Header 不同，它位于消息首包的载荷开头。包含消息类型的字节还有用于完整性检查的 IC 位；本例关注类型而非全部协议字段。

### 底层物理包里有什么？

在 MCTP 的 SMBus/I²C 绑定中，一个 MCTP 包被封装到相应的 Block Write 格式中。物理目的地址决定本段接收者，绑定的源地址信息帮助接收端取得物理来源，命令码（0x0F）、字节计数及每包必需的 PEC 按绑定定义使用。

本例请求的线端目的地址字节为 0x60（7 bit 地址 0x30 加写方向），响应的目的地址字节则为 0x40（地址 0x20 加写方向）。

绑定源地址字段的低位按规范固定为 1；因此请求和响应的源地址字段分别为 0x41、0x61。这一位不是另一次 I²C 读请求。

两端都需要检查和处理所属层的结果。即使 I²C 的每个字节得到 ACK，或者 PEC 检查成功，也不能推断 H 已经解释 PLDM 命令和返回有效测量。

这与我们在[片上寄存器访问](../06-soc-interconnect/f01-soc-address-and-register-access.md)中区分请求接纳和操作完成的思路相同。

## 消息太长，物理承载一次传不完怎么办？

假设 H 不只是返回一个传感器读数，还需要传回一份较长的管理信息，而当前路径一次 MCTP 包允许承载的载荷有限。

这时管理消息需要拆成多个 MCTP 包，并在接收端重组。消息是上层所要表达的完整信息，包是这份信息在传输路径中分次交付的单位。

MCTP Base Specification 定义基准传输单元为 64 B，对应 MCTP 包的载荷大小，不包括 4 B 的 MCTP Transport Header 及底层绑定开销。部分实现可按规范支持更大的传输单元。

为便于观察，取一条独立的 100 B 教学消息。它包含开头的消息类型字节，假设当前使用 64 B 的包载荷大小，则应拆成 64 B 和 36 B 两个包。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![100 B MCTP 消息拆成 64 B 和 36 B 两个载荷；每包有自己的 4 B Transport Header，SOM/EOM 分别为 1/0 和 0/1，包序号 0 和 1，消息类型仅首包提供。](assets/o04-mctp-fragmentation.svg)](assets/o04-mctp-fragmentation.svg)

<figcaption>独立的教学分包例，不是前述短板温读取命令的实际长度。箭头表示同一消息在两个包之间的重组关系。</figcaption>

</figure>

| 包 | 载荷字节量 | SOM（消息起始） | EOM（消息结束） | 包序号（示例） |
| --- | ---: | --- | --- | --- |
| 第一个包 | 64 B | 1 | 0 | 0 |
| 最后一个包 | 36 B | 0 | 1 | 1 |

两个包保持同一源 EID、目的 EID、Tag 和 TO；Packet Sequence Number 帮助接收端检查同一消息中的包顺序，按规定模 4 递增。初始值不一定是 0，本例选择 0。

SOM 让接收端识别消息开始，EOM 标识完整消息的结束。续包不会重新附加另一个消息类型字节；类型位于完整消息的开头。

不计底层承载开销时，两个包共占据 100 + 2 × 4 = 108 B。若经过不同传输绑定，还会增加各绑定自己的封装及交付开销。

这和[一笔通信为什么拆成多个传输单元](../01-foundations/a04-transfer-granularity.md)中的共同机制相同。传输包被接纳，并不表示所有分片已到达；即使完整消息已经重组，也不一定意味着上层管理操作成功。

MCTP 的基础消息交付不是通用的可靠事务重试服务。接收方发现分包不完整、包顺序异常或其他错误，可能无法向上层交付完整消息。请求的超时、重试与操作副作用需要按对应的协议处理。

## M 取得消息之后，怎样知道其中的数字是什么意思？

现在已经能够将一份管理消息送到 H，再将响应送回 M。但 MCTP 并没有规定「板温」对象如何标识、单位是什么、读数何时有意义。

假设某个设备返回 2500。这个值可能代表温度、电压，也可能是设备状态编码。即使知道是温度，2500 仍不一定表示 2500 °C。

为了使管理者能理解不同设备提供的信息，需要一套关于管理对象、属性与操作的共同约定。

**PLDM** 定义上述数据模型及多种管理消息。其中 Platform Monitoring and Control 类型包含对传感器的监测、事件通知和控制对象访问等规范。

### 先认识传感器，而不是直接盲读寄存器

假设 M 已通过 MCTP 认识 H，并按 PLDM 基础发现机制了解其支持的 PLDM 类型及命令。H 在自己的 PLDM Terminus（终止端）中为卡上温度建立一个 Numeric Sensor（数值传感器）对象。

MCTP EID 与 PLDM Terminus 的标识 TID 不是同一个概念。TID 不必等于 EID，也不是每笔传感器读取命令中的附加地址字段。这里简化为 H 提供一个 PLDM Terminus，并在其管理对象范围内为 T 对应的传感器选择 Sensor ID 42。

M 通过 PLDM 的 GetPDR 等操作获取相应的 Platform Descriptor Record（PDR，平台描述记录）。PDR 描述实体、传感器及控制对象等相关属性与关系。

这里 H 的数值传感器描述采用一组教学配置：

| 描述属性 | 本例定义 |
| --- | --- |
| Sensor ID | 42 |
| 实体/测点 | 第一张加速卡的板上 T 温度 |
| BaseUnit | 摄氏度 |
| UnitModifier | −2（数值单位为 0.01 °C） |
| Resolution | 1（每计数一个该单位） |
| Offset | 0 |
| RateUnit / AuxUnit | 无速率及辅助单位 |
| SensorDataSize | sint16（有符号 16 bit） |

这是 H 实现 PLDM 数据对象时采用的示例编码，不是 TMP117 数据手册的寄存器格式。不同设备可以依据同一标准提供不同的传感器描述。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![H 读取本地 TMP117 温度寄存器值 0x0C80，解码为 25 °C，根据 PLDM 数值传感器 PDR 转换为 2500；M 获取 PDR 后以 Sensor ID 42 查询，按描述解释返回的 2500。](assets/o04-pldm-sensor.svg)](assets/o04-pldm-sensor.svg)

<figcaption>同一温度在器件寄存器、H 的管理对象与远端管理软件三个观察边界中采用不同编码。PDR 与读取值共同确定含义。</figcaption>

</figure>

PLDM 定义传感器数值的转换方法。先在 PDR 指定的单位下，按 Reading × Resolution + Offset 取得转换结果，再依据单位倍率与适用的单位信息理解物理值。

对于本例，UnitModifier=−2，表示一个单位为 0.01 °C。H 取得 TMP117 的有效寄存器值 0x0C80，按器件格式换算为 3200 / 128 = 25 °C，再表示为 2500 个百分之一摄氏度单位。

因此 M 接收到 2500 后，可按本例的 PDR 换算：

**(2500 × 1 + 0) × 10⁻² °C = 25 °C。**

管理软件不必了解 TMP117 是怎样选择寄存器、用多少个时钟交付温度值，仍可以依据共同的数据模型解释 H 提供的状态。

### 真实的一笔 PLDM 温度读取

假设 H 已建立相应对象，T 此时可以取得有效读数。M 发出 PLDM Platform Monitoring and Control（Type 0x02）的 GetSensorReading 命令（0x11），指定 Sensor ID 42。

本例不要求手动重新启用事件状态评估（RearmEventState=false）。

PLDM 头中还包含 Instance ID 等用于请求和响应匹配的信息。假设此请求采用 Instance ID=2，H 回应同一请求时使用相应标识。

它与前面 MCTP Transport Header 的 Message Tag=3 是不同层次的标识。MCTP 负责管理消息传输，PLDM 负责所定义的上层请求与响应；两者不能相互替代。

对于正常返回，本例 H 的响应可以包含成功的 CompletionCode、sint16 数据类型、enabled 的 SensorOperationalState、相关传感器状态以及 PresentReading=2500（0x09C4，按 PLDM 的多字节低字节在前顺序传送为 0xC4、0x09）。

GetSensorReading 并不保证每次请求都会使物理传感器启动一次新转换。规范允许返回周期采样的最近值，也允许请求时采样，具体由实现决定。

### 传输粒度与字节开销

把这笔短读取与前面的物理承载联系起来。这里假设普通未封装在安全会话中的 PLDM 消息，使用 1 B 的 MCTP 消息类型（PLDM 绑定规定 IC=0）和 3 B 的 PLDM Header。

请求数据由 2 B SensorID 和 1 B RearmEventState 构成，因此本例的 MCTP 单包载荷为 1 + 3 + 2 + 1 = 7 B。

成功响应包含 7 B 的完成码、数据大小、运行状态和其他状态字段，以及 2 B 的 sint16 读数，因此单包载荷为 1 + 3 + 7 + 2 = 13 B。这里不是普通错误响应的格式。

在 DSP0237 SMBus/I²C 绑定中，若使用单包传输，字节计数包含 1 B 绑定源地址和 4 B MCTP Transport Header 加包载荷；因此请求和成功响应的 Byte Count 分别为 12（0x0C）与 18（0x12）。此外还有物理目的地址、命令码、字节计数与 PEC。

| 本例传输 | MCTP 包载荷 | 按上面格式在线路上交付的字节量（含物理地址、PEC） |
| --- | ---: | ---: |
| M 向 H 的请求 | 7 B | 7 + 9 = 16 B |
| H 向 M 的成功响应 | 13 B | 13 + 9 = 22 B |

每个交付字节还有一个确认时钟。假设双方在 400 kHz 下连续交付，共需 (16 + 22) × 9 = 342 个 SCL 时钟周期（含 ACK），即 **855 µs** 的理想时钟时间。

这不是整次管理查询的延迟。两次传输之间还可能有仲裁、启动停止时间、等待间隔、处理开销以及 H 读取本地传感器的时间。若使用其他绑定、分包或安全封装，线路开销也会不同。

## 如果传感器不再正常，M 怎样获得正确的状态？

在上一篇中，假设 H 曾经于 120 ms 取得 T 的温度 25 °C，但后来 T 的 I²C 访问出现异常。这时 H 自身与 M 的管理通信仍可能正常工作。

M 再发出 GetSensorReading，H 也许能够成功处理这条管理消息，却无法返回当前有效的温度。例如暂时无法取得有效状态或读数时，可以按设备契约报告 StatusUnknown；确诊传感器故障可以报告 Failed。

若平台配置使对象不可用（例如所监测组件未安装），可以报告 Unavailable。PLDM 规定在 Unavailable 时须忽略 PresentReading。这些状态不能仅凭一次通信异常机械地互换。

所以可能同时观察到：

- MCTP 消息正确到达，响应也正确返回。
- PLDM 请求得到了成功的完成码。
- 对象的有效状态却表明物理传感器读数不可用。

M 不应将无效读数解释为 0 °C，也不能把之前的 25 °C 当作当前温度。可按管理软件的规定保存最后有效值、获取时间和异常状态。

普通 GetSensorReading 响应不包含通用的实际测量时间戳字段。BMC 记录的获取时间与物理传感器完成测量的时刻并不必然相同。

### 持续查询，还是让设备主动报告？

M 可以定期向 H 查询传感器状态。如果温度越过所定义的阈值，支持相应事件机制且完成必要设置的 H 也可以通过 PLDM PlatformEventMessage 等适用机制报告状态变化。

此时 H 可以是事件消息的发起端，而 M 是事件接收者，不再是每笔通信中固定的请求发起方。

事件消息帮助管理软件定位需要进一步关注的对象，但不表示系统自动执行了恢复动作。M 仍需要依据对象状态、事件配置、平台策略与具体权限决定下一步。

PLDM 也可以描述 Effecter（控制对象），以共同的数据模型表达某些可改变的状态或设置。在不同系统中，这类对象可以映射到特定的设备功能。

发出控制请求并取得成功响应，不表示受控的电源、复位或链路状态已经达到目标。需要观察命令本身的定义、控制对象实际状态及其完成条件，仍遵守[启动与故障恢复](o03-board-bring-up.md)中的边界。

## 能通信、能读温度，为什么还需要设备信任机制？

假设 M 向 EID 9 发送消息，并收到一份格式正确的响应。它能确定该消息按照指定传输与管理格式被接收，但这还不等于证明响应者是预期的真实设备，或者已经符合平台信任要求。

EID 只是管理通信的端点标识，PLDM Sensor ID 只是相应管理对象的标识。它们都不能单独作为强身份认证凭据。

因此 DMTF 还定义了 **SPDM（Security Protocol and Data Model）**，用于支持设备身份认证、测量证据以及适用的安全会话建立等能力。

<figure class="micro-diagram" style="max-width:960px; margin:1.2rem auto" markdown="1">

[![M 作为 SPDM Requester，H 作为 Responder；协商双方支持的能力和算法，验证设备身份凭据及持有证明，按需求取得状态测量并建立相应安全会话。认证通过不自动等于操作授权或设备健康。](assets/o04-spdm-trust.svg)](assets/o04-spdm-trust.svg)

<figcaption>一种典型的基于证书的信任关系建立方式。不同版本、能力与平台策略决定具体顺序及可用机制；不是完整密码协议时序。</figcaption>

</figure>

以一种基于设备证书的实现为例，M 作为 SPDM Requester，H 作为 SPDM Responder。双方可以按所支持的版本、能力和算法进行协商。

M 可以获取设备的证书及相应证明，根据配置的可信根与信任策略验证证书链及设备是否持有对应的密钥。证明成功与仅看到一个设备自报标识具有不同的含义。

如果平台还需要了解设备固件或配置相关状态，可以在支持的情况下请求测量证据，并依据参考值、策略及适用的证明机制进行评估。测量值是否符合预期，需要由验证方判断。

SPDM 还支持在双方具备相应条件时建立安全会话，并按照适用的 Secured Messages 规范保护在该会话内承载的消息。保护范围取决于会话、协商能力及承载方式，不能推断整条 I²C 总线的所有普通通信自动加密。

需要区分：

| 观察结果 | 可以说明什么？ |
| --- | --- |
| 发现 EID 9 | 管理网络中存在相应可寻址端点。 |
| SPDM 身份认证成功 | 验证方按其信任策略接受相应的身份证据。 |
| 测量证据符合策略 | 相应的测量与验证条件得到满足。 |
| 安全会话建立 | 会话内消息可以获得所协商的保护。 |
| 操作获准 | 相应授权机制与策略允许该操作。 |
| 设备业务功能就绪 | 还需满足电源、链路、设备与软件的实际工作条件。 |

仅完成身份认证或建立安全会话不会自动授予所有设备操作权限。DMTF 也定义了相应的 SPDM 授权相关规范；平台需要结合适配的机制及策略决定哪些操作被允许。

这里不展开证书格式、密钥交换和密码学算法。对于理解管理互连而言，首先要建立边界：通信可达、身份可信、操作获准和设备可用是不同条件。

## 这些管理消息只能通过 SMBus/I²C 传送吗？

不只如此。MCTP 的核心消息传输语义与具体物理承载分层，DMTF 为不同接口定义相应 Transport Binding。

例如 MCTP over PCIe VDM 使用 PCIe 的 Vendor Defined Message 机制承载 MCTP 包。这与本篇所选 SMBus/I²C 绑定的物理寻址、交换路径及包开销不同。

更换承载后，MCTP EID、消息类型与 PLDM 等上层管理含义仍可按相应规范使用；但底层必须已经满足其通信条件，而且端点、路由与绑定必须支持该方式。

如果当前 PCIe 主链路仍未建立，就不能指望依赖这条链路的 MCTP over PCIe VDM 路径发送消息。采用独立、已工作管理段的价值正在于其可达条件可能不同。

同样，UCIe 的初始化边带、PCIe 的独立控制信号、加速器交换域的管理软件与平台管理消息也不是同一层标准。它们分别服务于具体的通信、配置与系统管理职责。

### 实际加速器管理也需要这一分层

OCP OAM（Open Accelerator Module）设计规范 v1.1 中的系统管理部分给出了明确的应用例子：管理控制器可以用 PLDM 等机制发现传感器，并通过 PLDM over MCTP 监测和报告模块的健康、内存及互连链路等错误信息。

DMTF 的 PLDM Accelerator Modeling（DSP2061）是相关的信息性建模指南，展示了加速卡、加速器、存储和加速器之间连接等对象的建模方式。它有助于将主业务路径与可管理对象建立对应，但不表示所有产品采用本篇教学地址或对象编号。

现实中还有许多外围及管理接口，按研究需求选择即可：

| 接口或机制 | 典型用途与边界 |
| --- | --- |
| MDIO | 以太网等适用 PHY 的管理寄存器访问；不是以太网业务数据路径。 |
| PMBus | 电源转换及管理器件的标准命令，包括适用的电压、电流、功率与故障信息。 |
| JTAG | 符合器件设计的测试、边界扫描和调试等功能；不等于开放所有设备管理状态。 |
| USB、MIPI、CAN | 具有各自接口、数据承载与应用范围的技术；不一定属于本文的 MCTP/PLDM 管理路径。 |

接口能够搬运比特是一回事，适用协议定义的管理能力是另一回事。系统应依据接口、端点实现、状态与权限建立具体的访问契约。

## 回到整块加速卡：什么时候才真正获得一项可用的管理信息？

现在沿最初的温度查询，重新检查所需条件：

1. M 和 H 的管理电源、时钟、复位及通信路径已经具备工作条件。
2. M 能够在管理网络中定位 H，传输并关联管理消息。
3. H 支持所需的 PLDM 类型、命令与管理对象，能够取得相应状态。
4. M 按 PDR、操作状态与数据有效性解释返回值。
5. 需要建立设备信任或受保护通信时，系统满足适用的 SPDM 等能力与平台策略。

业务链路仍未就绪，并不一定阻止上述管理行为；反过来，即使上述步骤都成功，也不意味着 NPU 已经具备全部业务能力。

到这里，从[独立控制信号与板级串行接口](o01-board-point-to-point-control.md)、[共享控制总线](o02-board-shared-control-bus.md)，到[设备启动与管理路径](o03-board-bring-up.md)，再到跨组件的传输、管理消息与信任关系，已经形成一条完整的板级外围和系统管理知识路线。

- [回到板级外围与系统管理互连](README.md) · [新版系列导读](../README.md)。
- 对照[PCIe 链路建立与恢复](../09-pcie/i05-pcie-link-lifecycle-and-reliability.md)与[PCIe 设备发现](../09-pcie/i01-pcie-topology-and-enumeration.md)，理解具体业务承载与配置、发现的边界。
- 对照[芯粒的边带与链路启动](../08-die-to-die/h03-d2d-link-bringup-and-reliability.md)，理解接口自身的控制与平台管理消息的不同层次。

## 参考资料

以下采用本篇编写时 DMTF 已公开发布的规范版本；真实产品采用的版本、可选能力及适用的组合需分别核对。

- DMTF，[PMCI 概览](https://www.dmtf.org/standards/pmci)，管理组件通信、传输与数据模型规范的总体分工。
- DMTF，[DSP0236 MCTP Base Specification, v1.4.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0236_1.4.0.pdf)，端点标识、包头、分包重组、消息 Tag 及 MCTP Control。
- DMTF，[DSP0237 MCTP SMBus/I²C Transport Binding, v1.2.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0237_1.2.0.pdf)，§6.3、§6.11：物理封装、PEC 及双向 Block Write。
- DMTF，[DSP0238 MCTP PCIe VDM Transport Binding, v1.4.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0238_1.4.0.pdf)，PCIe 消息承载。
- DMTF，[DSP0239 MCTP IDs and Codes, v1.12.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0239_1.12.0.pdf)，消息类型标识。
- DMTF，[DSP0240 PLDM Base Specification, v1.2.1](https://www.dmtf.org/sites/default/files/standards/documents/DSP0240_1.2.1.pdf) 与 [DSP0241 PLDM over MCTP Binding, v1.0.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0241_1.0.0.pdf)，PLDM 基础发现、Instance ID、头与传输绑定。
- DMTF，[DSP0248 PLDM for Platform Monitoring and Control, v1.4.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0248_1.4.0.pdf)，GetSensorReading（§20.2 / Table 32）、状态与事件、Effecter 及 GetPDR。
- DMTF，[DSP0251 PLDM PDR Specification, v1.0.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0251_1.0.0.pdf)，Numeric Sensor PDR 的数据描述、单位及数值转换公式。在 DSP0248 v1.4.0 中相关 PDR 定义已移至此独立规范。
- DMTF，[DSP0274 SPDM Specification, v1.4.1](https://www.dmtf.org/sites/default/files/standards/documents/DSP0274_1.4.1.pdf)，身份、测量与安全会话；[DSP0275 SPDM over MCTP Binding, v1.0.2](https://www.dmtf.org/sites/default/files/standards/documents/DSP0275_1.0.2.pdf)、[DSP0277 Secured Messages, v2.0.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0277_2.0.0.pdf) 及 [DSP0276 Secured Messages over MCTP, v2.0.0](https://www.dmtf.org/sites/default/files/standards/documents/DSP0276_2.0.0.pdf)。
- DMTF，[SPDM 工作组标准](https://www.dmtf.org/standards/spdm)，包括 SPDM Authorization 与相关授权策略规范。
- DMTF，[DSP2061 PLDM Accelerator Modeling, v1.0.1](https://www.dmtf.org/sites/default/files/standards/documents/DSP2061_1.0.1.pdf)，信息性加速器实体、传感器与控制对象建模资料。
- OCP，[Accelerator Module Design Specification v1.1](https://www.opencompute.org/documents/ocp-accelerator-module-design-specification-v1p1-1-pdf/)，§11 系统管理、传感器发现及健康状态报告。
- TI，[TMP117 Data Sheet, Rev. D](https://www.ti.com/lit/ds/symlink/tmp117.pdf)，本地温度传感器的数据格式及接口。
