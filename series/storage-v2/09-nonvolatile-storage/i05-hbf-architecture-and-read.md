# NAND 的单次读取较慢，HBF 怎样向计算芯片提供高带宽？

假设一颗计算芯片正在执行大模型推理。它需要不断取得下一次计算所需的权重。如果权重只保存在 SSD 中，通常需要通过设备读取和数据搬运，将它们加载到计算芯片可访问的内存中。

计算芯片附近可以配置 [HBM（高带宽内存）](../06-dram/f06-dram-interface-families.md)，它能够快速提供数据，但封装附近的存储容量受裸片容量、堆叠与封装条件限制。我们希望在那里保存更多权重。

NAND 可以在较小面积中保存大量数据，而且在规定保持条件下不依赖持续供电。这为大量保存、反复读取权重提供了另一种选择。

但是，回顾 [NAND 的阵列与读取机制](../08-nonvolatile-media/h02-nor-and-nand-arrays.md)，要从 NAND 取得数据，需要选中目标 Page，感测单元状态，再输出读出的数据。单次感测及读取需要时间。怎样让计算芯片在单位时间内取得足够多的数据？

**HBF（High Bandwidth Flash，高带宽闪存）**是一种面向高带宽访问的 NAND 存储系统。它将多个 NAND 裸片堆叠起来，通过控制逻辑和多条近计算的数据通路，让不同存储资源可以并行地提供数据。

这里的 NAND 与 SSD 中的 NAND 都依靠存储单元保持数据。HBF 的主要变化是怎样组织和访问这些存储资源，而不是发明了一种新的存储单元。

本文以 [OCP HBF High-Level Base Die Specification v0.7.0（2026-08-03）](https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/) 为接口与组织依据。地址布局及读取过程中的部分条件会采用明确标注的教学假设。

## 怎样把 NAND 接到计算芯片附近？ {#hbf-organization}

如果使用一个 NAND 阵列，并且只有一条通向计算芯片的读取通路，那么即使增加该阵列的容量，同一时间能够读取的数据量也不一定增加。

我们需要多个可以独立感测和输出数据的存储资源，还需要足够宽的通路把它们取得的数据送到计算芯片。

HBF 在负责访问控制的 **Base Die（基底裸片）**上方堆叠保存权重的 NAND 裸片。规范将这部分堆叠称为 **Core Die**。其中的每颗 NAND 裸片内部仍然有 Block、Page 和阵列感测电路。

堆叠后的裸片通过 TSV（硅通孔）等内部互连与 Base Die 传递命令、数据和状态。Base Die 再通过封装内的多条主机通道（Host Channel）与计算芯片通信。

下图将计算芯片记为 xPU 或 Host。Base Die 中除了访问控制，还有缓存数据与检查、纠正错误的逻辑（ECC）；图中的 AXI 与 UCIe 是接下来要介绍的事务和通信接口。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![计算芯片将全局地址分配到独立的主机 Channel；各 Channel 经 UCIe 连接 Base Die，由控制逻辑、缓存和 ECC 处理读取，再通过内部互连访问各自的 NAND 存储资源。主机 Channel 数不等于裸片数。](assets/i05-hbf-organization.svg){: style="min-width:0"}](assets/i05-hbf-organization.svg)

<figcaption>功能示意：只画出部分主机 Channel。每个 Channel 有自己的地址范围和访问路径，不表示真实裸片尺寸、封装位置或 Channel 与 NAND Die 的一一对应关系。</figcaption>

</figure>

在 v0.7.0 的组织中，一个 HBF 堆叠体最多支持 16 个独立的 Host Channel。一个主机通道访问分配给它的 NAND 资源，不能通过它访问另一个主机通道中的数据。

设想 Channel 0 正在等待一页 NAND 数据的感测结果。如果 Channel 5 对应的资源可以独立工作，计算芯片就可以同时通过 Channel 5 取得其他位置的数据。前一个请求的等待无需使整个 HBF 停止读取。

注意，Channel 是接口与访问资源的划分，Die 是物理裸片。一个 Channel 可以管理多个内部资源；具体有多少 Die、Bank、Plane 及内部通路，需要结合设备配置理解。堆叠 16 颗 Die 不等于恰好有 16 条对应的数据通路。

### 计算芯片怎样描述一次访问？

HBF 的目标接口与普通 SSD 的逻辑块命令不同。v0.7.0 将 HBF 定义为面向内存访问的非一致性设备，计算芯片侧（以下称 Host）可以构造带有地址、请求身份和读取范围的事务。

该规范使用 AXI 格式表达请求和响应，并将事务通过 UCIe 接口传输。AXI 规定怎样描述一次访问及其结果，UCIe 提供封装内裸片之间的通信接口。

这里不要求读者掌握 AXI 信号和 UCIe 的链路协议。只要知道 Host 发出地址与请求标识，HBF 根据地址读取数据，再通过接口返回数据和状态。关于请求如何在途及返回匹配，可阅读[第一笔请求还没有返回，为什么 DMA 能发出第二笔请求？](../../microarchitecture-v2/05-data-movement/e02-outstanding-requests-and-completion.md)。

规范中的一个 UCIe Channel 还可以包含多个虚拟 AXI 接口。它们是同一物理通道内的接口划分，不是额外增加的物理通道。

非一致性表示 HBF 接口本身不负责让 Host 中可能存在的缓存副本自动保持一致。软件与计算芯片仍需要根据系统约定处理数据放置、访问顺序与副本的同步。本文只读取已经有效保存、不会被同时修改的权重。

## 一段权重的地址怎样找到对应的 Channel？ {#host-address-mapping}

假设我们在 HBF 中保存了一批连续排列的权重。从计算芯片的角度，它们位于一段连续的地址空间中。现在需要读取从地址 `0x5000` 开始的 4 KiB 权重。

这里的地址是 HBF 区域内以字节为单位、从 0 开始的全局偏移。应用程序怎样把自己的地址转换到这一区域，由计算芯片及其软件处理。

如果连续的权重都放在 Channel 0 中，后续大量读取即使同时提出，也不能利用其他 Channel 中的资源。我们希望连续的数据可以分布到多个 Channel 中。

沿用[端口与 Bank](../01-foundations/a03-ports-and-banks.md#相邻四个字应该怎样分配)中介绍的交错方法，给本例定义一个简单的地址布局：

- 有 16 个 Host Channel，编号 0～15。
- 每连续 4 KiB 字节组成一个条带，条带按 Channel 0、1、……、15 的顺序分配，再从 Channel 0 开始下一轮。
- 每个 Channel 内的条带连续编号，从第 0 个开始。假设权重在加载时已按相同规则写入。

先把全局字节地址 A 除以 4096，得到全局条带序号 p。每 16 个条带轮回一次，所以 p 除以 16 的余数就是 Channel 编号，商则是该 Channel 内的页序号。

**p = ⌊A / 4096⌋，Channel = p mod 16**

**Channel 内页序号 = ⌊p / 16⌋**

本例每个条带恰好容纳一个 4 KiB NAND 数据页的有效载荷。为了找到页内具体字节，还要保留偏移 A mod 4096。Channel 内字节地址等于局部页序号 × 4096 加上这个偏移。

对于起始地址 `0x5000`，p = 5。5 除以 16，商为 0、余数为 5；页内偏移也为 0。因此这 4 KiB 数据保存在 Channel 5 的局部第 0 页，局部字节地址为 0。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![全局地址按4 KiB条带轮转分配到16个Channel，0x5000对应Channel 5局部第0页，0x10000对应Channel 0局部第1页。](assets/i05-hbf-address-mapping.svg){: style="min-width:0"}](assets/i05-hbf-address-mapping.svg)

<figcaption>教学映射。前 64 KiB 分布于全部 16 个 Channel，每个 Channel 保存其中一个 4 KiB 条带。图中的局部页号用于描述 Channel 内的地址空间，不是 NAND 物理 Page 编号。</figcaption>

</figure>

| HBF 全局起始字节地址 | Channel | Channel 内页序号 | Channel 内起始字节地址 |
| --- | ---: | ---: | --- |
| `0x0000` | 0 | 0 | `0x0000` |
| `0x5000` | 5 | 0 | `0x0000` |
| `0xF000` | 15 | 0 | `0x0000` |
| `0x10000` | 0 | 1 | `0x1000` |

Host 按已配置的映射，把这笔需求送到 Channel 5，并使用该 Channel 内的局部地址描述要读取的位置。

这种 16 通道、4 KiB 轮转的规则只是教学设定。v0.7.0 第 4.6 节区分全局地址和通道局部地址，第 11.1 节介绍软件如何分配和交错地址，但没有要求所有产品采用本例的地址位布局。

### 知道 Channel 内的地址后，怎样定位实际的 NAND Page？

Channel 5 内还有很多 NAND Page。刚才算出的局部第 0 页并不能直接告诉我们存储数据的裸片及物理 Block 编号。

进入 Base Die 后，控制器需要依据设备定义的内部映射，把 Channel 内地址转换成内部 Bank、Die、Block 和 Page 等信息，再选择对应的内部访问资源。

在规范中，可以根据设备配置信息了解内部组织和映射所需的参数。本文不额外指定物理 Die 编号或 Page 编号；假设局部第 0 页所对应的 NAND Page 已经有效保存了目标权重。

注意这里的局部地址到内部资源的定位机制，与 SSD 的 FTL 为逻辑块维护可迁移物理地址的机制是不同的问题。本篇只解释 HBF 读取时怎样找到位置，不假设 Base Die 提供完整的 SSD 式 FTL 和垃圾回收服务。

## 这 4 KiB 数据怎样从 NAND 返回给计算芯片？ {#hbf-read-path}

接下来继续追踪 Channel 5 的局部第 0 页。假设 Base Die 中尚未缓存这一页的数据，没有其他读写请求争用目标资源，也没有读取错误。

### 4 KiB 的读取需求怎样变成接口事务？

v0.7.0 的 Host 读访问基本单位为 64 B（需要按 64 B 对齐），单条读取不能跨越 4 KiB 的 NAND 页边界。

因此，完整的 4 KiB 包含 4096 ÷ 64 = 64 个这样的访问单位。在产品不支持 burst read（突发读）的情况下，Host 对这一页发出 64 条带不同 AXI ID 的 64 B 读请求。

这里的 ID 用于区分尚未完成的请求。第一条请求访问 Channel 5 的局部字节地址 `0x000`，下一条是 `0x040`，最后一条是 `0xFC0`。这些数值是字节偏移，不是接口地址字段的编码值。

实际可以同时存在多少笔未完成请求，要看 Host 和 HBF 的能力。

如果产品支持突发读，也可以按规范用一个跨多个 64 B 数据单元的读事务取得这一页。上层要读 4 KiB，不代表接口一定只有一条请求，也不代表 NAND 一定需要执行 64 次感测。

### 第一段 64 B 数据从哪里来？

假设第一条 64 B 请求经 UCIe 到达 Base Die。控制器从地址确定它对应的 NAND Page，然后检查是否已有该页数据。

由于这是一次缓存未命中，控制器需要调度一次内部读取，将命令和地址送到目标 Core Die。若该 Bank 正在执行尚未完成的读取，新的感测操作还要遵守同 Bank 的顺序约束。

[读取 NAND Page](../08-nonvolatile-media/h02-nor-and-nand-arrays.md#page-sensing)时，阵列选择对应的存储单元，通过位线感测得到数字判决。结果暂存在 NAND 阵列外围的 Page Buffer（页缓冲区）中。

Host 只请求了 64 B，但 v0.7.0 的 Base Die 与 NAND Core Die 之间读取的基本数据单位为 4 KiB。本次未命中需要按页从 NAND 取得数据。

这 4 KiB 数据经堆叠体内部通路返回 Base Die。控制器执行 ECC（错误纠正码）检查与纠错等处理，并保存供 Host 读出的页数据。

### 为什么后续请求可以不再感测同一页？

Base Die 为每个 NAND Bank 设置了用于保存已读页数据的 Cache Buffer（缓存缓冲区）。v0.7.0 规定每个 Bank 支持两个这样的缓冲区，可以保留至少两个 4 KiB 页的数据。

第一次读取相应数据后，假设该页保持有效且没有被其他访问替换。剩余请求需要的数据就在该 Bank 的 Cache Buffer 中。满足接口的访问顺序要求时，可以直接从中取出相应的 64 B，不必再次感测 NAND。

这两个缓冲区的角色不同：NAND 的 Page Buffer 参与阵列读取；Base Die 的 Cache Buffer 让后续 Host 请求复用已经取得的页数据。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![Host 的4 KiB权重需求经映射到Channel 5局部第0页，拆成64 B读事务。首笔未命中时 Base Die 发出页读，NAND 感测4 KiB并暂存 Page Buffer，数据返回后由ECC处理并进入Bank缓存；后续同页命中复用数据。各响应携带ID和状态，Host汇集完整数据。](assets/i05-hbf-read-path.svg){: style="min-width:0"}](assets/i05-hbf-read-path.svg)

<figcaption>读取路径与数据粒度的教学示意。假设第一次未命中，后续同页请求在缓存有效时得到服务。图不规定实际流水时序，也不要求所有 64 条事务同时在途。</figcaption>

</figure>

实际设备允许缓存未命中、数据传输、ECC 和其他请求在满足依赖条件时重叠。这里按因果顺序描述路径，而不是给出必须逐个完成且不能重叠的硬件阶段。

<details markdown="1">
<summary>补充：Base Die 中还可能有哪些缓冲资源？</summary>

v0.7.0 还描述了可选的 SRAM Scratchpad。Host 可以显式管理其中的数据，独立于 NAND 的页缓存；其容量和访问能力由产品决定，且不具备 NAND 的断电保持能力。

它既不是 NAND 的 Page Buffer，也不是上述自动保存已读页数据的 Bank Cache Buffer。本文的读取不访问 Scratchpad。

</details>

### Host 怎样知道需要的权重已经取得？

每条读取的响应包含返回的数据、AXI ID 和相关状态。不同 ID 的请求可能不按发出顺序完成；同一 ID 则受到接口的顺序约束。

Host 保存请求 ID 与目标数据位置的关系。每收到一条响应，就把其中有效的数据交给对应的接收位置，并记录该部分已经完成。

若全部 64 个 64 B 数据片段都已正确取得，Host 就拥有所需的 4 KiB 权重。若请求只需要其中一部分，不必等待不属于此次需求的数据。

ECC 能纠正部分错误，但并不保证每次读取都得到有效数据。按照规范，部分返回状态表示数据可用但存在维护警告，另一些表示数据无效或需要重试。Host 需要依据状态判断是否可以使用响应。

至此，权重已通过 HBF 接口返回 Host。它们最终被保存到寄存器、片上缓冲还是其他内存，要由计算芯片的数据搬运与执行方案决定。

## 一个 Page 的感测仍然需要时间，为什么总带宽能够提高？ {#parallel-bandwidth}

现在回到文章开头的问题。一次读取要经过地址定位、阵列感测、数据传输和错误处理。靠近计算芯片以及宽接口有助于缩短或加速其中的传输，但 NAND 阵列本身的操作仍需要时间。

关键是能够同时处理不同的数据读取需求。

还记得前 64 KiB 权重的交错布局吗？它们分别保存在 16 个 Channel 中。假设多个 Channel 有独立可用的内部访问资源，Host 可以在 Channel 5 等待 NAND 感测时，继续向其他 Channel 提出读取。

为了区分读取延迟与带宽，先考虑其中两个条带：地址 `0x5000` 的 4 KiB 权重和地址 `0x6000` 的 4 KiB 权重，分别在 Channel 5、6。

假设每个资源处理一整页读取并返回数据都需要时间 T，期间该资源无法接纳下一页。两份数据已有效保存，且没有其他限制，返回通路足以承载并行结果。

| 读取安排 | 第一个 T 内取得 | 第二个 T 内取得 | 取得 8 KiB 所需时间 |
| --- | --- | --- | --- |
| Host 等第一笔完成才发第二笔 | Channel 5 的 4 KiB | Channel 6 的 4 KiB | 2T |
| Host 同时提出两笔独立读取 | 两个 Channel 各 4 KiB | 不需要 | T |

第二种安排没有让 NAND 的一次感测更快。但是，两次读取的等待可以重叠，Host 在相同长度的时间内取得的总数据量翻倍。

如果都能够独立工作，更多资源也可以用这种方式增加总带宽。即使在一个 Host Channel 内，多个内部 Bank 等资源也可以提供并行机会；同 Bank 的读取还会受到其资源与顺序约束。

但如果 Host 只提出地址 `0x5000` 的读取，其他 Channel 即使空闲，也不能替 Channel 5 读取其中的数据。或者 Host 的接收资源不足，即使 NAND 同时准备好很多数据，也要等待返回。

因此，取得高带宽至少依赖三个条件：数据被放到能独立访问的资源上，Host 有足够多可以同时进行的读取，以及从 NAND 到计算芯片的整条返回路径能承载这些数据。

### 规范中的带宽数字表示什么？

OCP v0.7.0 第 4.2 节表 4 给出了三种接口速度等级，最大用户带宽分别为 0.384、1.536 和 3.072 TB/s（十进制）。

例如表 2 的最高配置，16 个 Channel，每个 Channel 的单方向 64-bit 主通路以 32 GT/s 工作，按表中假设的 75% AXI 效率计算：

**16 × 64 × 32 × 10⁹ / 8 × 75% = 3.072 TB/s**

这表示指定条件下的聚合接口带宽计算值，而不是 NAND 的实际供数能力或测得的权重读取速度。规范第 4.1 节将最高数字写成 TiB/s，此处采用表 2 的计算及表 4 的 TB/s 单位。

Sandisk 在 2025 年 7 月发布的 [HBF Fact Sheet](https://documents.sandisk.com/content/dam/asset-library/en_us/assets/public/sandisk/collateral/company/Sandisk-HBF-Fact-Sheet.pdf) 中给出首代产品 1.6 TB/s 读取带宽和 512 GB 容量的目标。这是厂商在特定时间公布的产品目标，不是上述规范等级中的统一实际规格，也不是实测结果。

厂商资料中的 512 GB 为十进制容量，实际可用容量可能更少；OCP 第 4.2 节表 3 列出的 512 GiB 是二进制容量示例，两者不能直接等同。

能否持续获得这些带宽，还需要控制器、NAND 和实际工作负载共同满足条件。后面会在大模型权重访问的场景中继续研究这个问题。

## 接下来怎么读

HBF 让 NAND 靠近计算芯片，并通过独立通道、内部存储资源和较宽的互连增大并行读取的能力。它适合探索大量读取已保存数据的场景，但高聚合带宽无法消除单次 NAND 读取的等待。

刚才我们假设权重已有效保存在 HBF 中、且不会在读取时更新。实际部署仍需写入模型权重，并在长期使用时维护保存的数据。

NAND 仍然按 Page 编程、按 Block 擦除。如果一个 Block 里仍有需要保留的数据，更新另一页时，应由谁来安排擦除、搬迁和重新编程？下一篇[HBF 更新一个 NAND Block 时，谁负责保护仍然有效的数据？](i06-hbf-write-and-maintenance.md)将从这个问题出发，理解 HBF 的写入与数据维护职责。

## 参考资料

- [OCP，HBF High-Level Base Die Specification v0.7.0，2026-08-03](https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/)：第 3、4.1～4.6 节，设备定位、接口速度、Host Channel、Base Die 与 Core Die 组织及映射；第 5.2.4、5.3、5.5 节，AXI 格式、读粒度、缓存、顺序及状态；第 11.1～11.2 节，软件地址分配及访问建议。
- [OCP Storage Contribution Archive](https://www.opencompute.org/contribution-family/storage/)：公开规范的版本入口。本文采用截至 2026-11-29 核对到的 v0.7.0。
- [Sandisk，HBF Fact Sheet，2025-07](https://documents.sandisk.com/content/dam/asset-library/en_us/assets/public/sandisk/collateral/company/Sandisk-HBF-Fact-Sheet.pdf)：面向推理读取的设计动机及厂商公布的首代容量、带宽目标；其中性能比较基于厂商内部测试及仿真条件。
- [Sandisk 与 SK hynix，HBF 标准化进展，2026-08-03](https://www.sandisk.com/company/newsroom/press-releases/2026/2026-08-03-Sandisk-and-sk-hynix-advance-global-standardization-of-hbf)：第一份公开 HBF 技术规范的发布背景。
