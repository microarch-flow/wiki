# 存储系统系列重构计划书

版本：v1.0 · 2026-11-29

仓库：[microarch-flow/wiki](https://github.com/microarch-flow/wiki)

网站：[从硅到系统](https://microarch-flow.github.io/wiki/)

状态：十四个知识域、十二个专题与 57 篇初版文章基线已确认；新版目录及专题导读独立建立；A 专题 4 篇、B 专题 4 篇、C 专题 3 篇、D 专题 5 篇、E 专题 5 篇与 F 专题 6 篇、G 专题 5 篇、H 专题 5 篇、I 专题 7 篇、J 专题 5 篇、K 专题 3 篇与 L 专题 5 篇初稿完成。57/57 篇初稿已具备，后续按认知路线逐篇复核打磨。

本文件是跨会话协作的维护入口，记录知识范围、认知依赖、文章基线、旧内容迁移及完成状态；以仓库现行版本为准，不作为博客正文。

## 一、目标与已确认的决定

- 围绕一个问题重建知识体系：计算所需的数据怎样保存，又怎样在需要时被正确、高效地提供给计算单元？
- 延续 [Wiki 与博客设计规则](wiki-blog-design-rules.md)以及[计算微架构](microarchitecture-v2-plan.md)、[编译器与运行时系统](compiler-runtime-plan.md)的重构方法。先用知识域检验覆盖与主讲职责，区分知识层次，再以认知依赖和具体问题组织正文，不照搬旧目录。
- 从数据状态及一次访问请求出发，解释逻辑地址、资源定位、请求接纳、服务过程、状态改变、响应和可见性。由存储单元扩展到阵列、宏、控制器及系统，不把同名概念在不同抽象层次的行为混为一谈。
- 共十四个知识域，组织成 A–L 十二个阅读专题。初版 57 篇（54 篇常规、3 篇深化）；这是覆盖基线而不是固定篇数。正文写作发现相邻问题需要合并或拆分时，先检验认知密度与实际依赖，再同步维护计划、状态和导航。
- 同时覆盖 SRAM、DRAM、NAND 等真实介质，片上显式存储、Cache、地址翻译、DRAM 控制器、SSD/HBF、异构系统组织、数据完整性及存储性能建模。针对 CPU、MCU、GPU 和确定性 NPU 保留独立学习路线；文件系统、数据库和分布式对象存储不是本系列主线。
- 详细解释存储自身的组织与访问服务。计算微架构负责指令执行、DMA 内部结构与任务协作；互连负责传输协议及详细一致性协议；编译器与运行时负责数据布局选择、Buffer 分配复用、任务调度与模型状态管理。不因本轮重构改写其他系列。
- 继承旧文有效推导、算例、资料版本、参考清单和历史公开链接，核查前提及技术事实；不将已有有效内容误判为缺失，也不为压缩文章数删除必要知识。

## 二、新旧目录、发布和阅读入口

- 新版源码：[series/storage-v2/](../series/storage-v2/README.md)，独立编号目录和 SVG 知识关系图；旧版源码 [series/storage/](../series/storage/README.md) 暂时保留，不删除、不移动、不重写旧正文。
- 原有存储系统主入口与八个主系列保持不变。新版在原存储系列下提供独立入口，公开地址为 `storage-v2/`；旧站点的路径、锚点、索引与阅读资料继续可用。通过导读与关联链接逐步开放新正文，不必等整个系列完成。
- 各目录的 README.md 为读者建立宏观定位、核心问题、贯穿算例、知识关系、边界及计划阅读顺序；计划条目尚未发布时不添加正文链接、不创建空文件。正文实际发布并验证后再添加链接与更新该行状态。
- 图解使用静态 SVG，Graphviz 源文件与 SVG 同置于目录的 assets/；实线表示主要前置，虚线表示按问题参考。图解与导航按实际文章同步更新。源码文件名前缀使用下表稳定编号。
- 新版稳定后，由用户确认旧版资料的归档、退出或兼容方案。届时核查公开 URL、锚点、站内链接、搜索、评论路径与历史深入资料；不得提前废弃原资料。
- 本计划随内容进展调整。在新会话开展某专题时，先阅读本计划、专题导读、已发表的必要前置正文及对应旧资料。遵循仓库 AGENTS.md 和共同设计规则。

| 专题 | 源码目录 | 常规 | 深化 | 合计 |
| --- | --- | ---: | ---: | ---: |
| A · 存储系统共同基础 | [01-foundations/](../series/storage-v2/01-foundations/README.md) | 4 | 0 | 4 |
| B · SRAM 单元与存储宏 | [02-sram/](../series/storage-v2/02-sram/README.md) | 4 | 0 | 4 |
| C · 片上存储组织与显式管理 | [03-on-chip-storage/](../series/storage-v2/03-on-chip-storage/README.md) | 3 | 0 | 3 |
| D · Cache 与多级缓存 | [04-cache/](../series/storage-v2/04-cache/README.md) | 5 | 0 | 5 |
| E · 地址空间、翻译与保护 | [05-address-translation/](../series/storage-v2/05-address-translation/README.md) | 4 | 1 | 5 |
| F · DRAM 单元、阵列与接口 | [06-dram/](../series/storage-v2/06-dram/README.md) | 6 | 0 | 6 |
| G · 内存控制器与请求调度 | [07-memory-controller/](../series/storage-v2/07-memory-controller/README.md) | 5 | 0 | 5 |
| H · 非易失性存储介质 | [08-nonvolatile-media/](../series/storage-v2/08-nonvolatile-media/README.md) | 4 | 1 | 5 |
| I · 非易失性存储系统 | [09-nonvolatile-storage/](../series/storage-v2/09-nonvolatile-storage/README.md) | 6 | 1 | 7 |
| J · 系统级存储组织与集成 | [10-system-integration/](../series/storage-v2/10-system-integration/README.md) | 5 | 0 | 5 |
| K · 数据完整性与存储可靠性 | [11-reliability/](../series/storage-v2/11-reliability/README.md) | 3 | 0 | 3 |
| L · 性能分析、建模与设计权衡 | [12-performance/](../series/storage-v2/12-performance/README.md) | 5 | 0 | 5 |
| 合计 | | 54 | 3 | 57 |

## 三、十四个知识域、知识层次与主讲边界

知识域决定覆盖范围，不等于读者的章节顺序。本节的基础（支撑）、核心与深化是本系列的阅读层次；同一知识点在不同文章中可处于不同层次。

| 层次 | 判断依据 | 写作方式 |
| --- | --- | --- |
| 基础／支撑 | 知道定义、关系、必要的前置认知及适用条件，即可继续推导当前机制 | 简明交代，必要时用小算例回顾 |
| 核心 | 不理解其机制，就无法理解本域或相关后续核心机制 | 正文展开必要的因果、结构、状态与过程 |
| 深化 | 不影响基本主线，但可以用于更细定量分析、实际实现、研究或特定应用 | 在主线之后深化、选读或独立案例 |

属于某一知识域的核心，不意味着所有读者都必须掌握该知识，例如 NAND 擦除是 SSD 路线的核心，却不是 Cache 路线的先修。下表既是知识覆盖清单，也是未来评审是否遗漏重要知识的检查基线。

| 知识域 | 基础／支撑知识 | 核心知识 | 深化知识 | 主要承载 |
| --- | --- | --- | --- | --- |
| 01. 存储系统共同基础 | Bit、Byte、Word、地址范围、容量、位宽、访问粒度与对齐；易失、非易失；延迟、带宽、吞吐、并发；片上/片外、本地/远端 | 数据状态与位置的区分；读写请求（地址、大小、掩码、数据、身份及状态）；接纳、响应及数据可用边界；请求/操作/传输粒度；时间与空间局部性、工作集、数据复用和跨层搬运；存储技术、组织、角色、协议与集成的区别；层次的容量、时延、功耗和成本动机 | 存储与计算速度演变、工作集/访问模式统计 | A01、A04；L01 |
| 02. 存储阵列与访问组织 | 抽象存储单元、逻辑深度与位宽、行列、地址译码、端口、Bank | 地址到逻辑条目与行列的映射；选择、读写与掩码；逻辑组织与物理实现的区分；共享资源、Bank 划分、独立接纳与共享返回通路；多端口、复制、Banking、时分复用；交错映射、固定步长访问与冲突、仲裁、同址访问语义；用具体器件解释布线、外围负载和容量的取舍 | 复杂映射与哈希、CAM/TCAM、阵列物理优化 | A02、A03；B02–B04、F02 |
| 03. SRAM 单元与存储宏 | CMOS 反相器、反馈、双稳态、供电保持、预充和感测概念 | 6T 单元保持、读扰动、写翻转与未选中状态；位线差分、感测及写驱动；字线、列 MUX 和局部阵列；Macro 地址、控制、数据、时钟、写掩码；接纳间隔、访问延迟、同步采样、同址碰撞、部分写；1RW/1R1W/2RW 等端口契约及物理实现成本；多 Bank 结构与共享路径 | 7T/8T 等变体、SNM、Vmin、读写辅助；漏电、低功耗保持/唤醒、宏拼接、先进工艺缩放；BIST/ECC 主讲见 K | B01–B04 |
| 04. DRAM 单元与阵列 | 电荷、电容、泄漏、电荷共享、感测、参考电位与预充 | 1T1C 存储、感测恢复及写入；ACT 开行如何感测整行；Row Buffer、列选择、写入其他位保持、预充与开关行；行命中/空闲/冲突；Bank 与 Subarray 独立及共享资源；读取恢复不同于周期刷新；保持时间和刷新资源占用 | eDRAM/pSRAM、立体电容、内部细粒度并行、工艺与变异；错误保护见 K | F01、F02；F05 |
| 05. 非易失性存储介质 | 易失与非易失、ROM/OTP/EEPROM/Flash 分类，读/编程/擦除粒度、保持和耐久性 | 浮栅/电荷俘获、阈值状态和读参考；NOR 选址、随机读取及 XIP 所需条件；NAND String、选择管、感测和页缓冲、Page/Block/Plane/Die；编程验证与抑制、整块擦除、原位更新限制；SLC/MLC/TLC/QLC、阈值分布和密度/速度/寿命代价；P/E、保持及扰动 | 3D NAND、pSLC、其他 NVM（MRAM、ReRAM、PCM、铁电等）、介质实现与工艺 | H01–H05 |
| 06. 片上存储组织与显式管理 | RF、SPM、TCM、Local/Shared Memory、地址和数据放置；私有/共享；驻留和消费 | Register File 逻辑编号与存储条目、标量/向量组织、供数端口；显式地址和本地资源可达性；TCM 紧耦合路径、访问时间可预测的条件；逻辑缓冲与宏/Bank/分区、并发访问仲裁、同址读取合并与广播条件；权重/激活/部分和缓冲、数据到达与可用、覆盖条件；多缓冲的共享物理路径约束 | Cache/SPM 共享阵列、可配置分区、分层 RF、分布式 Tile Local Memory、最坏服务时间 | C01–C03；J03、L02 |
| 07. Cache 与多级缓存 | 局部性、工作集、Line、Tag、Set、Way、Offset、Valid/Dirty、数据副本 | 地址分解与查找、Tag/Data 阵列；直接/组相联/全相联；缺失、填充、候选及替换，首次/容量/冲突缺失；直写/写回与写分配/不写分配独立维度、部分写与写回；MSHR、兼容请求合并、非阻塞 Cache、Fill/Writeback Buffer、在途限制；多级与私有/共享缓存、Inclusive/Exclusive/Non-inclusive、层间流量；预取收益与污染；最新数据、权限及 Clean/Invalidate 等必要语义 | 高级替换、预取、Cache 分区/锁定、压缩、Sector/Victim Cache、GPU 专用缓存；VIPT 等与 08 汇合 | D01–D05；E03 |
| 08. 地址空间、翻译与保护 | 虚拟、物理、设备、本地地址空间；页与页内偏移、虚拟与物理连续性；访问者和权限 | 地址空间隔离/共享、页表和多级遍历、PTE、权限与属性、Page Fault；TLB 的命中、缺失、填充、上下文及失效；区分 TLB Miss/Data Cache Miss/Page Fault；页表变更、ASID、TLB Shootdown；地址别名及 PIPT/VIPT/VIVT 的查找/翻译并行；设备 MMU/IOMMU、IOTLB、地址隔离及共享地址语义；直接物理寻址/MPU 保护 | 大页、TLB Reach、Page Walk Cache、两阶段翻译；设备 ATS/PASID/PRI 等接口按需引用互连 | E01–E05；J04 |
| 09. DRAM 接口与器件组织 | CA、CK、DQ、DQS、SDR/DDR、MT/s、Burst；Channel/Rank/Chip/Die/器件位宽 | 颗粒组织、容量与 Rank 拼位宽，多个 Channel 和共享 Channel 的 Rank；Prefetch 与 Burst；ACT/RD/WR/PRE/REF；tRCD/tRAS/tRP/tRC/CL 等单 Bank 约束、Bank Group/跨资源时序、数据总线未来占用、读写切换与刷新命令约束；DDR/LPDDR/GDDR/HBM 的接口、通道及伪通道组织和设计目标；初始化后可访问的模式和条件 | 标准代际参数、RDIMM 等模块、PHY 校准/Training/ODT、低功耗状态、具体标准与器件资料 | F03–F06 |
| 10. 内存控制器与请求调度 | 读写事务、请求/响应队列、在途请求、背压、MC/PHY 职责；物理地址和器件粒度 | 地址拆分、交错/哈希与资源定位、前端拆分/合并、掩码与子请求跟踪、数据响应；请求队列、Bank 行状态、命令合法性及 CA/DQ 预约；FCFS/FR-FCFS、行策略；读写队列、写排空、同址及部分重叠顺序/转发；刷新作用域、时限及提前/推迟；多请求者公平、老化、QoS、隔离、进展与背压 | 高级应用感知/有界时延调度，多通道协同、功耗及错误约束、具体控制器实现、命令级模型见 L | G01–G05 |
| 11. 非易失性存储系统 | 裸 NAND 与受管理设备，SSD/eMMC/UFS、块地址 LBA、主机与介质粒度、可见与持久 | SSD 控制器/缓冲/通道、FTL 查找、读路径、异地写入、旧版本失效、部分写与元数据；有效/无效/空闲页、坏块、预留空间、GC、TRIM/Deallocate、磨损均衡及放大；接纳/完成/可见/持久不同，易失写缓存及 FLUSH/FUA、掉电保护、元数据版本更新和恢复；HBF 的 base die、core die、地址定位、读取粒度和并发、主机与设备的写擦及维护分工 | 复杂 FTL、ZNS、Open-Channel、设备产品、Load/Store 持久内存、特定 HBF 规范/产业参数与权重案例 | I01–I07；K、L |
| 12. 系统级存储组织与集成 | 片上/外、私有/共享、本地/远端、UMA/NUMA、Host/Device Memory、Die/Stack/Module/Package | MCU/CPU/GPU/NPU 典型层次及需求；多 Channel/Controller、NUMA 页归属与远近路径；私有/共享片上资源、多级数据位置和供数；独立内存、共享物理内存、统一虚拟地址的区别；异构层次、数据放置与迁移代价、CXL 扩展/池化/共享；DDR/LPDDR/GDDR/HBM/HBF/SSD 配置及封装对容量、位宽、带宽、功耗、散热、良率和成本的影响 | 内存分解、压缩、跨设备内存池、近存集成、3D 缓存；厂商产品及混合存储场景 | J01–J05；L02、L05 |
| 13. 数据完整性与存储可靠性 | bit error、软/硬错误、保持/扰动/磨损/传输错误，保护粒度与故障域，检测/纠正/恢复不同 | Parity、CRC、ECC/SECDED 和码字覆盖/保证；校验生成检查、部分写读改写、初始化、纠正不等于回写、Scrubbing；MBIST 与冗余行列修复；SRAM/DRAM/NAND 不同错误及覆盖；on-die、系统和传输保护边界；CE/UE、错误地址、Poison、隔离、页退休、重映射、恢复及冗余，维护流量与容量代价 | Chipkill、BCH/LDPC、交错、故障率模型、故障注入、设备生命周期及高级容错 | K01–K03；介质及设备域 |
| 14. 性能分析、建模与设计权衡 | 观察边界与窗口、容量、延迟、吞吐、位宽/速率、并发、平均/分位、能耗/功率、逻辑/物理字节 | 峰值/实际/有效带宽、粒度与流量、局部性和工作集、访问冲突、在途数/排队/等待及饱和；多级容量/带宽预算、有效数据与实际搬运、计算供数上界与瓶颈；分析/固定服务时间/队列/事务/命令/周期/事件模型和选择精度；资源状态、合法动作、事件、守恒；Microbenchmark/Trace/计数器、校准/独立验证/误差敏感性；容量/性能/面积/能耗/成本/可预测性/Pareto | gem5、Ramulator、DRAMsim3、CACTI 等固定版本模型案例；联合维护/故障/尾延迟、热/能耗、参数扫描和多目标搜索 | L01–L05；各专题随机制引入 |

### 3.1 容易重叠的知识点及唯一主讲职责

| 主题 | 归属与边界 |
| --- | --- |
| 通用阵列与实际电路 | A02/A03 建立抽象接口、地址映射、并发资源；B02–B04、F02、H02 分别推导实际阵列、外围和物理行为。不把逻辑 Bank 数直接当作实际并行能力。 |
| SRAM 与 RF/Cache/SPM/TCM | B 解释介质和宏能提供什么行为；C、D 解释用这些资源做什么、怎样管理。寄存器重命名、指令选择与发射由微架构主讲。 |
| 同名的映射 | E 讲 VA/PA 或 IOVA 的翻译与保护；D 讲 Tag/Set/Offset 和副本查找；A/B/C 讲 SRAM Bank；G 讲 PA 到 DRAM 资源；I 讲 LBA 到 Flash 物理位置。不是相互替代的机制。 |
| Cache 一致性、访问顺序与可见性 | D02/D04 建立副本、写权限、Dirty、最新值、维护和可见性的必要语义；详细 MSI/MESI、目录、探查和 CHI/CXL 协议由[互连一致性专题](../series/interconnect/COHERENCE/README.md)负责。CPU 的 LSQ、Store Buffer、内存顺序由微架构 B07 主讲，软件同步与资源交接归编译运行时。 |
| MMU、IOMMU 与设备映射 | E 讲硬件地址翻译、属性和权限；互连讲地址路由、设备标识与事务；编译运行时 E02 讲软件如何 Pin、Map、配权及维护资源寿命。逻辑 KV 分页不等于硬件页。 |
| DRAM 单元、接口与控制器 | F01/F02 解释物理结构产生的行为，F03–F06 解释接口契约及组织，G 解释如何从真实请求生成并选择合法命令。G 不重新推导单元物理，F 不提前引入控制器调度算法。 |
| NAND、SSD 与 HBF | H 主讲介质读编程擦除和磨损，I 主讲设备的地址映射、请求服务、元数据及数据维护。HBF 是近计算 NAND 的系统实现，不与 NAND 介质等价；SSD 和 HBF 是并列阅读分支。 |
| 存储与数据搬运 | C/J 讲存储位置、容量、端口以及交接时的可用/可见等约束；微架构 E/F 讲 DMA 地址生成、描述符和依赖、搬运与计算重叠；编译运行时 C/F 讲布局、Buffer 与静态/动态任务规划。 |
| 芯片系统、封装与新型存储 | J 讲存储拓扑、层次、放置与系统取舍；互连讲 CXL/D2D/PCIe 的传输契约；芯片开发讲制造、封装、测试实现；微架构 I 讲近存/存内计算的计算机制；具体产品归芯片架构实例。 |
| 数据完整性与可靠性 | 器件域解释介质为什么产生错误、需要哪些维护；K 解释通用保护、错误域、隔离与恢复；I04/I06 深入持久性及非易失数据维护。传输 CRC 等协议细节由互连深入。 |
| 存储性能、建模与验证 | 各机制篇随需要计算延迟、占用与流量；L 统一存储特有指标、跨层流量、状态模型、校准及设计权衡。计算微架构 H 和编译运行时 K 的一般方法复用，不重复为通用性能教程。 |

## 四、认知依赖与阅读路线

依赖以知识点组而非整域为单位。强依赖表示解释目标机制需要的前置，关联表示按场景查阅，汇合表示已独立建立的多个机制在实际系统中共同使用。运行时请求经过 MMU、Cache、控制器的顺序不直接等于读者学习顺序。

![十二个专题的总体知识关系](../series/storage-v2/assets/knowledge-map.svg)

### 4.1 知识点组的主要依赖

- **共同基础 A**：数据状态、地址、粒度及请求契约 A01 → 逻辑阵列 A02 → 端口/Bank 及资源竞争 A03；局部性和层次 A04 由 A01 独立展开。A02 的抽象单元先不解释晶体管；实际行列、感测及外围代价由具体介质实例补齐。
- **B SRAM**：半导体的 MOS、反相器、反馈 → B01 保持、读取与写入；B01 与 A02 → B02 物理阵列 → B03 宏接口与时序 → B04 多端口和多 Bank 组织。B 与 F/H 均可独立展开单元机制；掌握宏接口的抽象条件即可进入 C/D 的基础机制，不要求完整 SRAM 电路。
- **C 片上存储**：A02/A03 → C01 RF 访问组织；A01/A04 → C02 SPM/TCM 和显式地址；C02、A03 → C03 资源可达性、共享与并发争用。B04 是实际物理端口成本的按需前置。C02 不要求先读 C01 或 D。
- **D Cache**：A01/A04 → D01 副本、地址查找与读缺失 → D02 写策略、Dirty 状态和维护；D01/D02 和 A03 → D03 在途缺失、合并及资源约束；D04 多级副本组织可直接衔接 D01/D02，非阻塞层级按需参考 D03；D05 预取的收益和资源竞争衔接 D01–D03。使用已给定物理地址及抽象下层内存，避免把 MMU 或完整 DRAM 作为 Cache 基础的强前置。
- **E 地址翻译**：A01 → E01 地址空间、页表及保护 → E02 TLB 与失效；TLB 只需要缓存近期翻译结果的抽象概念，不要求完整 D 专题。E01/E02 与 D01 汇合于 E03，解释虚实地址缓存组织、别名与查找并行。E04 设备翻译、E05 嵌套翻译可分别从 E01/E02 进入；详细设备协议和软件映射不在此重复。
- **F DRAM**：电容存储、泄漏及感测 F01 → 开行、列选择与行状态 F02 → 器件和接口组织 F03；F02/F03 → F04 基本命令与单 Bank 时序；F03/F04 汇合 F05 共享资源、跨 Bank 约束与刷新；F06 比较不同接口家族。不要求先掌握完整 SRAM 或所有 DRAM 产品才能理解命令契约。
- **G 控制器**：共同请求契约和接口粒度 → G01 拆分、映射和返回；G01 及 F04/F05 → G02 合法命令判断与选择策略；G03、G04 分别展开写排空与刷新；G05 结合实际混合流量分析公平和进展。合法性判断是先决条件，调度算法是在合法集合上选择。
- **H 非易失介质**：MOS 阈值和非易失状态 H01 → H02 NOR 或 NAND 阵列；NAND 基本读取、编程擦除限制 H02/H03 → H04 多状态、耐久与保持。H05 为其他非易失介质深化。理解 NAND 不需要先完成 SRAM、DRAM 或 NOR 分支；完整多状态读取不是理解基本 FTL 的必需前置。
- **I 非易失系统**：H02 → I01 SSD 读取；I01/H03 → I02 异地写入及元数据 → I03 回收、磨损和写放大；I04 将接纳、完成、可见及持久语义与 I01/I02 的实际写入机制汇合。I05 HBF 读取从 H02/A03 独立进入，I06 结合 H03/H04 讨论写擦与维护；与 SSD 的职责比较按需回顾 I02/I03，不强制先学完整 SSD。I07 在 HBF 读取及 L01 基础上分析业务性能。HBM/HBF 比较才要求补充 F。
- **J 系统集成**：J01 按目标系统汇合所需机制，不要求全部域；J02 结合物理页放置与多控制器拓扑，J03 组合片上显式存储和外存访问，J04 结合地址空间及互连 CXL 访问语义讨论异构容量，J05 从实际接口与器件形态分析封装后果。系统组织先建立拓扑，再组合 L 的性能分析和选型。
- **K 可靠性**：A01 → K01 错误与保护范围/原理；K02 将编码与具体阵列访问汇合解释初始化、读改写、Scrubbing、测试及修复；K03 随具体拓扑、设备与错误情形解释跨层报告、隔离与恢复。一般 ECC 不要求先了解全部介质，介质特定保护依赖对应机制。
- **L 性能**：A01/A03 → L01 观测边界、资源服务和带宽；L02 结合 J03 等场景分析跨层流量；L03 将已知的具体资源机制变成可执行与验证的模型；L04 校准与独立验证；L05 根据目标、系统拓扑、模型和约束比较候选。L01、L03 可在相关机制后提前进入；不要求模型总是精确到命令级。K、L 均横切各阅读路线。

### 4.2 按阅读目标选择

| 学习目标 | 建议阅读路径 |
| --- | --- |
| 理解存储电路与 SRAM | 半导体相关基础 → A → B；需要可靠性时 K |
| 理解 DRAM/HBM | A → F → G；封装与选型按需 J05、L |
| MCU 存储与实时性 | A → B、C02/C03、H01/H02 → J01；MMU/Cache 按实际设备选读 |
| CPU 存储 | A → D、E → F、G → J01/J02；共享一致性参考互连 |
| GPU/NPU 存储 | A → B/C → F/G → J03、L；Cache、MMU 是否必需由目标架构决定 |
| NAND/SSD/HBF | A → H → I 的 SSD 或 HBF 分支，按需 J、K、L |
| 系统级容量扩展 | A、E 及相关介质服务 → J04；补互连 CXL、所需一致性与可靠性 |
| 存储架构探索 | 相关机制 → L01/L03/L04 → J03/J05、L02/L05；K 按目标约束选择 |

### 4.3 共用观察模型与最小算例

- A、B：从一笔按字节寻址的 4 B 读取，转为一块逻辑阵列、多 Bank 请求；B 再回到 6T 单元的电气状态及宏接口。不假定所有存储器共享固定延迟、位宽或寻址粒度。
- D/E/F/G：继承旧首页的数组相邻整数（4 B、教学 64 B Cache Line、4 KiB 页），D 先以已给定物理地址 0x1000/0x1004 说明命中和填充，E 再建立 0x00403000 到 0x1000 的教学翻译；F/G 用具体构造的 64 B 传输、Rank/Bank/Row 与三笔请求，分别解释介质时序及队列选择。只有在系统篇需要时才把全链路汇合，不能将假设组织当作所有器件规格。
- C/J/L：参考计算微架构 D 专题及编译器 C 专题的小矩阵、权重/激活/部分和例子，分别追踪存储位置、资源可用、真实边界字节和供数时间。软件分块、异步依赖与调度归对应系列；L03 可从双 Bank 存储资源及未来事件建立最小模型。
- H/I：从 NAND 阈值状态与 Page/Block 的约束出发，沿旧文 A/B 页更新的例子解释 FTL、垃圾回收和持久性；HBF 沿 4 KiB 教学请求（例如地址 0x5000）跟踪 host、base die 与 NAND，明确主机访问粒度和介质粒度，采用写作时核验的规范版本；不拼凑产业参数或将理想带宽当实测。
- K：先给单码字错误的教学案例，再在相应阵列、接口或设备路径说明保护边界和故障恢复；无需先完成所有介质。
- 每篇选择能够推进核心问题的最小算例，不强行用一个复杂模型贯穿所有路线。跨层切换时说明对象、地址、状态、资源与接口之间的对应关系。

## 五、文章基线与进度（57 篇）

下表记录已确认的稳定编号、暂定标题、核心范围、主要前置知识、计划文件名和状态。计划文件名只是未来正文路径；本轮不创建文章占位。标记“深化”的三篇仍属于初版覆盖，但不是其他主线的必修前置。

### A. 存储系统共同基础（4 篇）

状态：4/4 篇初稿完成，已完成专题级知识覆盖、依赖和算例一致性检查。

同一笔读写逐渐引入逻辑阵列、独立端口与 Bank，再从访问序列解释层次与局部性。A04 可在 A01 后独立进入。不提前推导真实存储器电路或特定接口。

[专题导读](../series/storage-v2/01-foundations/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| A01 | 一次访存请求，究竟要求存储器做什么？ | 数据、地址、读写请求、访问粒度、接纳与完成 | 无 | `a01-storage-request.md` | 初稿完成 |
| A02 | 大量存储单元怎样组成一块可寻址的存储器？ | 逻辑阵列、深度、位宽、译码、行列选择 | A01 | `a02-addressable-array.md` | 初稿完成 |
| A03 | 四笔存储请求，为什么有时可以同时处理，有时只能排队？ | 端口、Bank、地址映射、资源竞争、访问并发 | A01、A02 | `a03-ports-and-banks.md` | 初稿完成 |
| A04 | 为什么计算机不使用一块又大又快的存储器？ | 局部性、工作集、存储层次、数据放置、复用 | A01 | `a04-memory-hierarchy-and-locality.md` | 初稿完成 |

### B. SRAM 单元与存储宏（4 篇）

状态：4/4 篇初稿完成，已完成专题级知识覆盖、依赖、术语和算例一致性检查。

从 6T 单元的状态出发，随请求扩展到阵列、宏和物理并发。复用旧版的读写过程、地址例与时序；稳定性、工艺和低功耗等深入资料保留在相应正文或选读。

[专题导读](../series/storage-v2/02-sram/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| B01 | 六个 MOS 管怎样保存、读取和修改一个 bit？ | 6T SRAM、双稳态、读扰动、写入及保持 | 半导体与电路基础；A01 的 bit 概念 | `b01-6t-sram-cell.md` | 初稿完成 |
| B02 | SRAM 打开一整行单元，为什么只返回一个 Word？ | 字线、位线、预充、感测、行列译码、局部阵列 | B01、A02 | `b02-sram-array.md` | 初稿完成 |
| B03 | SRAM 在哪一拍接纳请求，数据又在哪一拍可用？ | Macro 接口、时序、读写掩码、同址读写 | B02 | `b03-sram-macro-interface.md` | 初稿完成 |
| B04 | 怎样让一块 SRAM 同时支持更多读写请求？ | 多端口、Banking、复制、时分复用及物理代价 | B03、A03 | `b04-sram-ports-and-banks.md` | 初稿完成 |

### C. 片上存储组织与显式管理（3 篇）

状态：3/3 篇初稿完成，已完成专题级知识覆盖、依赖、术语与算例一致性检查。

分别解释 Register File 和显式存储，再从多请求者、缓冲区及共享资源追踪供数。不要把 TCM、SPM、Cache 都等价为 SRAM 技术；软件布局与执行计划另由相邻系列负责。

[专题导读](../series/storage-v2/03-on-chip-storage/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| C01 | 一条指令需要多个操作数，Register File 怎样同时提供它们？ | 寄存器文件、读写端口、标量与向量组织 | A02、A03；按需 B04 | `c01-register-file.md` | 初稿完成 |
| C02 | 计算单元怎样找到并使用显式放在片上存储中的数据？ | Scratchpad、TCM、Local Memory、显式数据放置 | A01、A04 | `c02-scratchpad-and-tcm.md` | 初稿完成 |
| C03 | 两块缓冲区的地址互不重叠，为什么搬运和计算仍可能争用？ | Shared Memory、Bank Conflict、权重与激活缓冲、多缓冲的资源约束 | C02、A03 | `c03-shared-on-chip-storage.md` | 初稿完成 |

### D. Cache 与多级缓存（5 篇）

状态：5/5 篇初稿完成，已完成专题级知识覆盖、依赖、术语和算例一致性检查。

沿两个相邻整数观察命中、写入、在途缺失、多级副本和预取。先使用物理地址与抽象下层；D02/D04 建立共享权限与可见性所需语义，协议内部不重复。

[专题导读](../series/storage-v2/04-cache/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| D01 | 读取两个相邻整数，Cache 怎样知道第二个数据已经在这里？ | Cache Line、Tag、Set、Way、命中、填充、相联度、替换 | A01、A04 | `d01-cache-lookup.md` | 初稿完成 |
| D02 | 只修改 4 个字节，为什么 Cache 有时还需要取回整条缓存行？ | 写分配、写回、直写、脏数据、写权限与缓存维护 | D01 | `d02-cache-write-policies.md` | 初稿完成 |
| D03 | 一次 Cache Miss 还没有完成，为什么后续读取可以继续执行？ | MSHR、请求合并、非阻塞 Cache、填充与写回缓冲 | D01、D02 | `d03-nonblocking-cache.md` | 初稿完成 |
| D04 | L1 Cache 没有找到数据，为什么不一定需要访问 DRAM？ | 多级缓存、副本关系、私有与共享缓存、跨层流量 | D01、D02 | `d04-multilevel-cache.md` | 初稿完成 |
| D05 | 提前读取下一条缓存行，为什么有时反而让程序变慢？ | 预取、覆盖率、提前量、缓存污染与带宽竞争 | D01–D03 | `d05-cache-prefetch.md` | 初稿完成 |

### E. 地址空间、翻译与保护（5 篇）

状态：5/5 篇初稿完成（常规四篇、深化一篇），已完成专题级知识覆盖、依赖、术语与算例一致性检查。

从进程地址空间到页表和 TLB，再与 D 的缓存查找汇合。设备地址和两级翻译为各自分支，不依赖完整 DRAM 或 CPU 微架构。

[专题导读](../series/storage-v2/05-address-translation/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| E01 | 两个程序访问相同的地址，为什么可以得到不同的数据？ | 地址空间、页、页表、多级翻译、权限、Page Fault | A01 | `e01-address-spaces-and-page-tables.md` | 初稿完成 |
| E02 | 每次读取之前，都需要重新遍历页表吗？ | TLB、Page Walker、ASID、翻译失效、大页 | E01 | `e02-tlb-and-invalidation.md` | 初稿完成 |
| E03 | 地址翻译还没有结束，为什么 L1 Cache 已经可以开始查找？ | PIPT、VIPT、VIVT、地址别名、翻译与查找并行 | E01、E02、D01 | `e03-cache-and-translation.md` | 初稿完成 |
| E04 | 为什么不能总是将 CPU 使用的地址直接交给计算设备？ | 设备地址空间、IOMMU、设备 MMU、地址保护 | E01、E02 | `e04-device-address-translation.md` | 初稿完成 |
| E05 | 虚拟机中的一次访存，为什么有时需要两级地址翻译？ | 嵌套页表、Guest PA、Host PA、VMID | E01、E02 | `e05-nested-address-translation.md` | 初稿完成（深化） |

### F. DRAM 单元、阵列与接口（6 篇）

状态：6/6 篇初稿完成，已完成专题级知识覆盖、依赖、术语与算例一致性检查。

保留电荷共享、整行感测、开关行、资源组织、接口粒度与时序的完整因果关系。实际访问条件及初始化/训练保留在深化内容；F06 对照具体接口，参数必须注明标准、版本与适用对象。

[专题导读](../series/storage-v2/06-dram/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| F01 | 一颗电容怎样保存一个 bit，为什么读取后还需要恢复数据？ | 1T1C、电荷共享、感测恢复、泄漏与刷新 | 半导体与电路基础；A01 的 bit 概念 | `f01-1t1c-dram-cell.md` | 初稿完成 |
| F02 | 只读取几个字节，DRAM 为什么要先打开一整行？ | 行缓冲、列选择、开关行、Bank、内部并行资源 | F01、A02 | `f02-dram-row-and-bank.md` | 初稿完成 |
| F03 | 一次 64 B 读取，为什么可能由八颗 DRAM 一起送出？ | Channel、Rank、Chip、位宽、DDR、Prefetch、Burst | F02 | `f03-dram-interface-organization.md` | 初稿完成 |
| F04 | 同一个 Bank 连续读取三次，为什么等待时间可能不同？ | ACT、RD、WR、PRE、行状态、基本命令时序 | F02、F03 | `f04-dram-commands-and-timing.md` | 初稿完成 |
| F05 | 两笔请求位于不同的 Bank，为什么仍可能互相等待？ | Bank Group、共享资源、跨 Bank 时序、读写切换、刷新约束 | F03、F04 | `f05-dram-shared-resource-timing.md` | 初稿完成 |
| F06 | 同样是 DRAM，为什么 DDR、LPDDR、GDDR 和 HBM 的组织不同？ | 各类接口的设计动机、位宽、速率、功耗及通道组织 | F03–F05 | `f06-dram-interface-families.md` | 初稿完成 |

### G. 内存控制器与请求调度（5 篇）

以请求和目标资源为对象，先判断合法动作再选择策略，从普通读到混合读写、刷新和多请求者。接口已在 F 建立，不重复器件物理；完整性能模型归 L。

[专题导读](../series/storage-v2/07-memory-controller/README.md)

状态：5/5 篇初稿完成，已按贯穿算例复核知识覆盖、依赖、术语及算例一致性。

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| G01 | 控制器收到一笔读写请求，怎样找到目标 Bank 并形成内部事务？ | 地址映射、请求拆分、队列、在途状态、响应跟踪 | A01、F03 | `g01-memory-controller-request-path.md` | 初稿完成 |
| G02 | 为什么 DRAM 控制器有时优先服务较晚到达的读取请求？ | 命令合法性、资源预约、FCFS、FR-FCFS、行策略 | G01、F04、F05 | `g02-command-legality-and-scheduling.md` | 初稿完成 |
| G03 | 写请求不断积压时，控制器应该什么时候暂停读取？ | Write Buffer、Write Drain、读写切换、顺序与转发 | G01、G02 | `g03-write-buffer-and-drain.md` | 初稿完成 |
| G04 | 控制器怎样在满足刷新期限的同时，尽量减少对普通访问的影响？ | 刷新调度、提前与推迟、资源竞争 | F01、F05、G02 | `g04-refresh-scheduling.md` | 初稿完成 |
| G05 | 多个请求者共享内存，怎样避免其中一个长期得不到服务？ | 多主设备仲裁、公平性、优先级、QoS、可预测性 | G02–G04 | `g05-fairness-and-qos.md` | 初稿完成 |

### H. 非易失性存储介质（5 篇）

以掉电保持和擦写限制为核心问题。NOR 与 NAND 从 Flash 单元分别展开；NAND 多状态及其他非易失介质按场景深化，FTL 属 I。

[专题导读](../series/storage-v2/08-nonvolatile-media/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| H01 | 断开电源以后，芯片怎样仍然记住一份启动程序？ | ROM、OTP、Flash 单元、浮栅、电荷俘获 | 半导体与电路基础；A01 | `h01-nonvolatile-cell.md` | 初稿完成 |
| H02 | 为什么 NOR 通常适合直接取指，而 NAND 要先感测一个 Page？ | NOR、NAND 阵列、XIP、Page、Block、Plane | H01、A02 | `h02-nor-and-nand-arrays.md` | 初稿完成 |
| H03 | 为什么 NAND 无法像 SRAM 一样随意覆盖已有的数据？ | NAND 编程、验证、擦除、物理操作约束 | H02 | `h03-nand-program-and-erase.md` | 初稿完成 |
| H04 | 一个存储单元保存更多 bit，为什么会更难正确读取数据？ | SLC、MLC、TLC、QLC、保持与磨损 | H01–H03 | `h04-nand-multilevel-and-endurance.md` | 初稿完成 |
| H05 | 除了电荷，还能利用哪些物理状态保存数据？ | MRAM、ReRAM、PCM、FeRAM、FeFET | A01、H01 | `h05-emerging-nonvolatile-media.md` | 初稿完成（深化） |

### I. 非易失性存储系统（7 篇）

状态：7/7 篇初稿完成。

由 NAND 介质机制分出 SSD 与 HBF。SSD 从读取到异地更新、GC 和持久化；HBF 从读取到写入维护和业务分析，不能将介质非易失等价为完成后必然持久。

[专题导读](../series/storage-v2/09-nonvolatile-storage/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| I01 | 向 SSD 请求一段数据，设备怎样找到并返回它？ | SSD 结构、LBA、FTL 查找、内部并行、读取路径 | H02 | `i01-ssd-read-path.md` | 初稿完成 |
| I02 | SSD 更新 A 页，为什么同一个 Block 中的 B 页不会丢失？ | 异地写入、有效页、无效页、FTL 映射更新 | I01、H03 | `i02-ftl-and-out-of-place-write.md` | 初稿完成 |
| I03 | 主机只写入了 4 KiB，为什么 SSD 实际写入的数据可能更多？ | GC、Wear Leveling、预留空间、TRIM、写放大 | I02；按需 H04 | `i03-garbage-collection-and-write-amplification.md` | 初稿完成 |
| I04 | SSD 已经报告写入完成，突然断电后一定能读到新数据吗？ | 持久化语义、写缓存、元数据、掉电恢复 | I01、I02 | `i04-persistence-and-recovery.md` | 初稿完成 |
| I05 | NAND 的单次读取较慢，HBF 怎样向计算芯片提供高带宽？ | HBF 结构、地址映射、读取路径与并行资源 | H02、A03 | `i05-hbf-architecture-and-read.md` | 初稿完成 |
| I06 | HBF 更新一个 NAND Block 时，谁负责保护仍然有效的数据？ | HBF 写入、擦除、管理责任、维护及可靠性 | I05、H03、H04 | `i06-hbf-write-and-maintenance.md` | 初稿完成 |
| I07 | 将大模型权重放在 HBF 中，什么时候才能真正用上它的聚合带宽？ | HBF 工作负载、地址分布、读取放大、并发和预测 | I05、L01；按需 I06 | `i07-hbf-workload-and-bandwidth.md` | 初稿完成（深化） |

### J. 系统级存储组织与集成（5 篇）

状态：5/5 篇初稿完成，已逐篇复核知识覆盖、依赖、术语与图文一致性。

按 MCU、CPU、GPU、NPU 等实际场景组合相关资源，逐渐加入多通道/NUMA、异构扩展和封装影响。J03 关注系统数据位置，L02 负责定量流量预算。

[专题导读](../series/storage-v2/10-system-integration/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| J01 | 为什么 MCU、CPU、GPU 和 NPU 需要不同的存储层次？ | 四类系统的典型组织及不同需求 | A04；按系统选择相关机制 | `j01-system-memory-hierarchies.md` | 初稿完成 |
| J02 | 增加内存通道或者处理器后，为什么一个地址不能使用全部带宽？ | 多控制器、多通道、NUMA、本地与远端访问 | F03、G01、E01 | `j02-multichannel-and-numa.md` | 初稿完成 |
| J03 | 一份权重在计算芯片的多层存储中，应该放在哪里？ | 私有与共享存储、权重、激活、部分和驻留 | C02、C03、F03、G01 | `j03-accelerator-memory-organization.md` | 初稿完成 |
| J04 | 内存容量不足时，为什么不能直接把新增容量当成同一种内存？ | 异构内存、统一地址、分层存储、CXL 扩展与池化 | J01、E01；按场景补充 | `j04-heterogeneous-memory-and-expansion.md` | 初稿完成 |
| J05 | 为什么采用 HBM、DIMM 或 PoP，会改变整颗芯片的设计约束？ | 封装与集成、互连密度、容量、带宽、散热及成本 | F06、J01 | `j05-memory-packaging-and-integration.md` | 初稿完成 |

### K. 数据完整性与存储可靠性（3 篇）

状态：3/3 篇初稿完成，已逐篇复核知识覆盖、依赖、术语和算例一致性。

错误来源随机制解释，K 统一保护、修复和系统级恢复。K01 从共同基础即可进入，后两篇按实际介质和拓扑补充，不要求先学完整存储体系。

[专题导读](../series/storage-v2/11-reliability/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| K01 | 一个 bit 发生了变化，硬件怎样发现并恢复原来的数据？ | 错误类型、Parity、ECC、SECDED | A01 | `k01-error-detection-and-correction.md` | 初稿完成 |
| K02 | ECC 已经纠正了读出的数据，为什么还需要检查和修复存储器？ | ECC 读改写、Scrubbing、初始化、MBIST、冗余修复 | K01、相关阵列机制 | `k02-scrubbing-testing-and-repair.md` | 初稿完成 |
| K03 | 存储系统报告了错误，怎样确定哪些数据仍然可以使用？ | 多层保护、故障域、错误上报、隔离与恢复 | K01、K02、相关系统组织 | `k03-end-to-end-memory-reliability.md` | 初稿完成 |

### L. 性能分析、建模与设计权衡（5 篇）

状态：5/5 篇初稿完成，已完成专题级知识覆盖、依赖及算例一致性检查。

在一致观察边界下定义指标，逐步建立资源服务预测、跨层流量、事件模型、校准和架构选型。同时记录适用条件、假设、验证数据和误差；不要重复通用硬件或软件性能方法。

[专题导读](../series/storage-v2/12-performance/README.md)

| ID | 暂定标题 | 核心范围 | 主要前置 | 计划文件名 | 状态 |
| --- | --- | --- | --- | --- | --- |
| L01 | 两块存储器的峰值带宽相同，为什么处理同一批请求的时间不同？ | 延迟、带宽、并发、排队、有效带宽、尾延迟 | A01、A03 | `l01-memory-service-and-bandwidth.md` | 初稿完成 |
| L02 | 计算单元使用了多少字节，各层存储就需要搬运多少字节吗？ | 数据复用、传输粒度、多层实际流量、供数预算 | L01、J03 | `l02-hierarchy-traffic-and-bandwidth-budget.md` | 初稿完成 |
| L03 | 怎样把一笔存储访问变成可预测其完成时间的模型？ | 资源状态、事件、队列、时序约束、建模精度 | L01、对应存储机制 | `l03-memory-event-modeling.md` | 初稿完成 |
| L04 | 模型预测与真实硬件存在差距，应该怎样定位和校准？ | Microbenchmark、Trace、性能计数器、模型验证 | L01、L03 | `l04-measurement-and-calibration.md` | 初稿完成 |
| L05 | 扩大 SRAM、增加内存通道，还是换用 HBM，怎样选择更好的方案？ | 容量与带宽预算、能耗、成本、架构探索、Pareto | J03、J05、L01–L04 必要知识 | `l05-memory-design-exploration.md` | 初稿完成 |

## 六、旧版内容迁移清单

旧版共有 102 个 Markdown 文件，其中 15 个系列/专题/章节导读，87 个非 README 正文、兼容入口与参考资料。下面为 87 个非 README 文件逐项记录知识归属，旧版导读及所有配图仍原样保留。

“拟承载”表示写作时吸收、整合或按需保留为深化及参考的目标，不表示旧文章已迁移、已删除或新文章已完成。对原入口或重定向页，不另造重复正文；新版稳定后再讨论原公开地址与锚点的兼容。参考清单、术语、资料链接和自测题按覆盖范围保留，不要求机械改写为独立正文。

### 存储层级与数据路径

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [locality-working-set-data-movement.md](../series/storage/01-memory-hierarchy/01-system-basics/locality-working-set-data-movement.md) | A04、L02 | 保留顺序访问、工作集冲突和显式权重复用算例；统一跨层流量边界 |
| [memory-hierarchy-as-system.md](../series/storage/01-memory-hierarchy/01-system-basics/memory-hierarchy-as-system.md) | A04、C、D、J01 | 分类与角色归 A04，具体组织归 C/D/J |
| [memory-hierarchy-tension.md](../series/storage/01-memory-hierarchy/01-system-basics/memory-hierarchy-tension.md) | A04、L05 | 继承容量/速度/功耗/成本取舍及适用条件 |
| [problem-statement.md](../series/storage/01-memory-hierarchy/01-system-basics/problem-statement.md) | A01、A04、J01 | 将完整请求路径拆为抽象请求和系统汇合 |
| [sram-dram-divergence.md](../series/storage/01-memory-hierarchy/01-system-basics/sram-dram-divergence.md) | A04、B01、F01 | 以两种真实介质说明保持和访问差异 |
| [taxonomy.md](../series/storage/01-memory-hierarchy/01-system-basics/taxonomy.md) | A01、A04、J05 | 保留五维分类，不混淆介质、角色、协议与封装 |
| [cache-dram-coordination.md](../series/storage/01-memory-hierarchy/02-access-paths/cache-dram-coordination.md) | D03、D04、G01 | 保留缺失合并、写回、返回及计数算例 |
| [cache-hit-lookup.md](../series/storage/01-memory-hierarchy/02-access-paths/cache-hit-lookup.md) | D01 | 继承相邻整数、组相联和 tag/offset 例 |
| [cache-vs-scratchpad.md](../series/storage/01-memory-hierarchy/02-access-paths/cache-vs-scratchpad.md) | A04、C02、D02 | 将显式放置与缓存管理、写策略各自归位 |
| [numa-multi-channel-multi-socket.md](../series/storage/01-memory-hierarchy/02-access-paths/numa-multi-channel-multi-socket.md) | J02、G01 | 保留交错、first-touch 与本地远端流量 |
| [sram-vs-dram-access-pattern.md](../series/storage/01-memory-hierarchy/02-access-paths/sram-vs-dram-access-pattern.md) | A03、B04、F05、L01 | 保留不同服务状态、步长与并发对照 |
| [bandwidth-vs-latency-fundamental.md](../series/storage/01-memory-hierarchy/03-performance/bandwidth-vs-latency-fundamental.md) | L01 | 延迟、并发、吞吐及观察边界 |
| [effective-bandwidth-vs-peak.md](../series/storage/01-memory-hierarchy/03-performance/effective-bandwidth-vs-peak.md) | L01、L02 | 区分峰值、实际流量及有效字节 |
| [memory-bound-vs-compute-bound.md](../series/storage/01-memory-hierarchy/03-performance/memory-bound-vs-compute-bound.md) | L02、L05 | 对照微架构性能方法，保留存储瓶颈归因 |
| [activation-buffer-and-double-buffering.md](../series/storage/01-memory-hierarchy/04-npu-case/activation-buffer-and-double-buffering.md) | C03、J03、L02 | 保留活跃数据与共享资源约束；重叠日程链接微架构 F01 |
| [data-movement-first-principle.md](../series/storage/01-memory-hierarchy/04-npu-case/data-movement-first-principle.md) | J03、L02 | 原入口保留，复用实际数据搬运与驻留推导 |
| [npu-memory-hierarchy.md](../series/storage/01-memory-hierarchy/04-npu-case/npu-memory-hierarchy.md) | J03、L02 | 保留三个块、外存和片上流量差异 |
| [on-chip-bandwidth-budget.md](../series/storage/01-memory-hierarchy/04-npu-case/on-chip-bandwidth-budget.md) | C03、L02 | 保留端口供数与各边界带宽预算 |
| [weight-buffer-design.md](../series/storage/01-memory-hierarchy/04-npu-case/weight-buffer-design.md) | C03、J03、L02 | 原入口保留，按关联正文吸收容量和供数 |

### SRAM

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [cache-sram-tag-data-arrays.md](../series/storage/02-sram/applications/cache-sram-tag-data-arrays.md) | D01、B04 | Cache 查询组织与宏物理接口分工 |
| [npu-weight-buffer-activation-buffer.md](../series/storage/02-sram/applications/npu-weight-buffer-activation-buffer.md) | C03、J03 | 保留权重/激活/部分和角色及资源组织 |
| [register-file-as-sram.md](../series/storage/02-sram/applications/register-file-as-sram.md) | C01、B04 | 寄存器功能与实际多端口存储技术区分 |
| [scratchpad-vs-cache.md](../series/storage/02-sram/applications/scratchpad-vs-cache.md) | C02、D02、A04 | 保留原入口与管理责任的对照 |
| [tcm-itcm-dtcm-in-mcu.md](../series/storage/02-sram/applications/tcm-itcm-dtcm-in-mcu.md) | C02、C03、J01 | 保留 TCM 接口、紧耦合路径和实时约束 |
| [6t-cell-bistable-storage.md](../series/storage/02-sram/foundations/6t-cell-bistable-storage.md) | B01 | 保留双稳态、读扰动与写入推导 |
| [read-write-cycle-timing.md](../series/storage/02-sram/foundations/read-write-cycle-timing.md) | B03 | 保留宏接口、边沿与碰撞语义 |
| [single-port-dual-port-multi-port.md](../series/storage/02-sram/foundations/single-port-dual-port-multi-port.md) | B04、C01 | 保留端口组合约束、实现成本及适用条件 |
| [sram-array-organization.md](../series/storage/02-sram/foundations/sram-array-organization.md) | B02、B04 | 保留局部阵列、外围共享及物理负载 |
| [sram-bank-address-mapping-conflicts.md](../series/storage/02-sram/foundations/sram-bank-address-mapping-conflicts.md) | A03、B04、C03 | 保留可计算的步长、Bank 冲突和输出通路 |
| [sram-macro-interface-and-semantics.md](../series/storage/02-sram/foundations/sram-macro-interface-and-semantics.md) | B03 | 原入口保留，正文按已合并的时序篇吸收 |
| [sram-power-leakage-retention.md](../series/storage/02-sram/foundations/sram-power-leakage-retention.md) | B01、B03、L05 | 保存低功耗、保持及唤醒深化资料 |
| [sram-process-scaling-challenge.md](../series/storage/02-sram/foundations/sram-process-scaling-challenge.md) | B02、B04、L05 | 保留工艺缩放、Vmin、稳定性及成本深化 |
| [sram-reliability-ecc-mbist-repair.md](../series/storage/02-sram/foundations/sram-reliability-ecc-mbist-repair.md) | K01、K02 | 保留 ECC、测试、初始化和冗余修复 |
| [wordline-bitline-sense-amp.md](../series/storage/02-sram/foundations/wordline-bitline-sense-amp.md) | B02 | 保留行列选择和位线/感测实例 |

### DRAM

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [1t1c-cell-destructive-read.md](../series/storage/03-dram/foundations/1t1c-cell-destructive-read.md) | F01、F02 | 将电荷共享与开行列读分层解释 |
| [bank-group-prefetch-burst.md](../series/storage/03-dram/foundations/bank-group-prefetch-burst.md) | F03、F05 | Prefetch/Burst 归 F03，跨组资源约束归 F05 |
| [bank-organization-parallelism.md](../series/storage/03-dram/foundations/bank-organization-parallelism.md) | F02、F05 | 保留独立行状态及共享路径 |
| [channel-rank-chip-hierarchy.md](../series/storage/03-dram/foundations/channel-rank-chip-hierarchy.md) | F03 | 保留颗粒 x 位宽、容量、Rank/Channel 组织算例 |
| [dram-process-stacking-trends.md](../series/storage/03-dram/foundations/dram-process-stacking-trends.md) | F01、F06、J05 | 保留电容密度及堆叠/工艺深化 |
| [dram-reliability-retention-rowhammer-ecc.md](../series/storage/03-dram/foundations/dram-reliability-retention-rowhammer-ecc.md) | F01、K02、K03 | 保留保持与扰动成因、错误保护目标及范围 |
| [refresh-the-fundamental-cost.md](../series/storage/03-dram/foundations/refresh-the-fundamental-cost.md) | F01、F05、G04 | 保持机制、接口约束与控制器调度分别归属 |
| [row-buffer-as-cache.md](../series/storage/03-dram/foundations/row-buffer-as-cache.md) | F02 | 保留原入口与行缓冲的准确边界 |
| [row-column-decode-sense-amplify.md](../series/storage/03-dram/foundations/row-column-decode-sense-amplify.md) | F01、F02 | 保留原入口和感测/恢复逻辑 |
| [commands-act-rd-wr-pre.md](../series/storage/03-dram/protocols/commands-act-rd-wr-pre.md) | F04、F05 | 继承同 Bank 三笔读及跨资源约束 |
| [ddr-generation-evolution.md](../series/storage/03-dram/protocols/ddr-generation-evolution.md) | F06 | 保留代际差异的选读与资料 |
| [ddr-lpddr-gddr-hbm-tradeoff-map.md](../series/storage/03-dram/protocols/ddr-lpddr-gddr-hbm-tradeoff-map.md) | F06、J05、L05 | 接口机制归 F06，系统定量比较归 J/L |
| [dram-interface-init-training.md](../series/storage/03-dram/protocols/dram-interface-init-training.md) | F03、F04、F06 | 保留初始化后正常请求的前提，训练和 PHY 深化 |
| [gddr-graphics-bandwidth.md](../series/storage/03-dram/protocols/gddr-graphics-bandwidth.md) | F06、J05 | 保留高速数据接口与系统代价 |
| [hbm-stacked-wide-io.md](../series/storage/03-dram/protocols/hbm-stacked-wide-io.md) | F06、J05 | 保留伪通道/宽接口及集成的不同视角 |
| [lpddr-low-power-mobile.md](../series/storage/03-dram/protocols/lpddr-low-power-mobile.md) | F06、J05 | 保留移动低功耗接口条件和系统组织 |
| [timing-parameters-trcd-trp-tras.md](../series/storage/03-dram/protocols/timing-parameters-trcd-trp-tras.md) | F04、F05 | 原入口保留，参数随机制解释 |
| [why-double-data-rate.md](../series/storage/03-dram/protocols/why-double-data-rate.md) | F03 | 保留 DDR、MT/s 与传输粒度关系 |

### DRAM 控制器

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [address-mapping-channel-rank-bank-row-col.md](../series/storage/04-dram-controller/address-mapping-channel-rank-bank-row-col.md) | G01 | 保留同一地址流的两种资源映射 |
| [command-scheduling-fr-fcfs.md](../series/storage/04-dram-controller/command-scheduling-fr-fcfs.md) | G02、G05 | 保留合法性、访问选择和公平性的算例 |
| [mc-modeling-for-simulation.md](../series/storage/04-dram-controller/mc-modeling-for-simulation.md) | G02、L03、L04 | 保留控制器状态、预约、事件及验证方法 |
| [page-policy-open-close-adaptive.md](../series/storage/04-dram-controller/page-policy-open-close-adaptive.md) | G02 | 原入口保留，页策略与调度共同解释 |
| [qos-multi-master-arbitration.md](../series/storage/04-dram-controller/qos-multi-master-arbitration.md) | G05 | 保留带宽隔离、多请求者与公平算例 |
| [refresh-management-distributed-postponed.md](../series/storage/04-dram-controller/refresh-management-distributed-postponed.md) | G04 | 保留刷新作用域、时限与请求竞争 |
| [why-mc-is-the-real-bottleneck.md](../series/storage/04-dram-controller/why-mc-is-the-real-bottleneck.md) | G01、G02、L01 | 保留事务拆分/响应跟踪及实际性能条件 |
| [write-buffer-write-drain.md](../series/storage/04-dram-controller/write-buffer-write-drain.md) | G03 | 保留读写切换、写排空与同址重叠字节例 |

### HBF

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [01-position.md](../series/storage/05-hbf/01-position.md) | I05、I07、J04 | 将 HBF 定位与机制、性能、系统层次衔接 |
| [02-nand-foundations.md](../series/storage/05-hbf/02-nand-foundations.md) | H01–H04、I01–I03 | 保留 NAND 单元组织及 A/B 更新、异地写入和回收推导 |
| [03-architecture.md](../series/storage/05-hbf/03-architecture.md) | I05、I06 | 保留 host/base die/core die 组织、接口与职责 |
| [04-read-walkthrough.md](../series/storage/05-hbf/04-read-walkthrough.md) | I05 | 保留 4 KiB 教学读取的路径及实际粒度 |
| [05-mapping-and-performance.md](../series/storage/05-hbf/05-mapping-and-performance.md) | I05、I07、L01 | 保留映射、并发度、读取放大及带宽分析 |
| [06-write-and-reliability.md](../series/storage/05-hbf/06-write-and-reliability.md) | I06、I04、K03 | 保留写擦维护职责、持久边界及错误处理 |
| [07-workload-and-modeling.md](../series/storage/05-hbf/07-workload-and-modeling.md) | I07、J04、L03 | 保留 AI 推理约束、数据位置、预取及模型 |
| [08-spec-and-industry.md](../series/storage/05-hbf/08-spec-and-industry.md) | I05、I06、I07（深化资料） | 保留版本与来源；重新核验行业目标，不当通用机制 |
| [09-reference.md](../series/storage/05-hbf/09-reference.md) | I，相关参考资料 | 保留术语、来源及题目，随正文按需引用 |

### 系统集成

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [future-packaging-cxl-near-memory.md](../series/storage/06-system-integration/future-packaging-cxl-near-memory.md) | J04、J05 | CXL 容量扩展/集成；近存计算机制引用微架构 I |
| [hbm-vs-lpddr-for-npu.md](../series/storage/06-system-integration/hbm-vs-lpddr-for-npu.md) | J03、J05、L05 | 保留权重访问路径和选型假设 |
| [dimm-sodimm-traditional-forms.md](../series/storage/06-system-integration/packaging/dimm-sodimm-traditional-forms.md) | J05 | 比较模块化内存的容量、布局及接口代价 |
| [hbm-2.5d-3d-tsv.md](../series/storage/06-system-integration/packaging/hbm-2.5d-3d-tsv.md) | J05、F06 | 原入口保留，封装系统影响与接口机制归位 |
| [pop-mcp-mobile-integration.md](../series/storage/06-system-integration/packaging/pop-mcp-mobile-integration.md) | J05 | 保留移动系统封装组织与约束 |
| [why-hbm-is-expensive.md](../series/storage/06-system-integration/packaging/why-hbm-is-expensive.md) | J05、L05 | 原入口保留，成本与设计权衡按条件比较 |
| [why-systems-choose-different-memory.md](../series/storage/06-system-integration/why-systems-choose-different-memory.md) | J01 | 保留各类处理器的存储需求和组织对照 |

### 查阅与练习

| 旧版文件 | 拟承载 | 迁移要求 |
| --- | --- | --- |
| [cache-scratchpad-introduction.md](../series/storage/reading-and-reference/01-reading/cache-scratchpad-introduction.md) | A04、C02、D | 原入口保留，不重复正文 |
| [first-read-practice.md](../series/storage/reading-and-reference/01-reading/first-read-practice.md) | D01、E01、F03、G01、J03、L02 | 保留 CPU 读整数与 NPU 搬权重练习，按机制拆分与汇合 |
| [learning-roadmap.md](../series/storage/reading-and-reference/01-reading/learning-roadmap.md) | 新版系列与专题导读 | 保留原路线，重建新版阅读关系 |
| [self-test-questions.md](../series/storage/reading-and-reference/01-reading/self-test-questions.md) | A–L 对应知识点，练习索引 | 核对 82 道题的有效知识与适用前提，不因目录改造删除 |
| [dram-debug-checklist.md](../series/storage/reading-and-reference/02-reference/dram-debug-checklist.md) | G、L04，参考资料 | 保留 DRAM 性能排查清单与条件 |
| [first-principles.md](../series/storage/reading-and-reference/02-reference/first-principles.md) | A、J、L，参考资料 | 保留跨层分析要点 |
| [glossary.md](../series/storage/reading-and-reference/02-reference/glossary.md) | A–L 对应知识点，术语索引 | 维护统一术语，不重复立正文 |
| [high-frequency-questions.md](../series/storage/reading-and-reference/02-reference/high-frequency-questions.md) | A–L 对应知识点，参考资料 | 逐项检查有效问答的知识归属，保留原索引 |
| [memory-modeling-template.md](../series/storage/reading-and-reference/02-reference/memory-modeling-template.md) | L03、L04，参考资料 | 保留面向架构探索的模型模板和可验证状态 |
| [sram-design-checklist.md](../series/storage/reading-and-reference/02-reference/sram-design-checklist.md) | B、C、L05，参考资料 | 保留 SRAM 设计与选型清单 |
| [timing-parameter-cheatsheet.md](../series/storage/reading-and-reference/02-reference/timing-parameter-cheatsheet.md) | F04、F05、G，参考资料 | 保留时序速查及其标准适用条件 |

### A 专题旧内容吸收进度

- A01：吸收旧版存储请求路径、地址与访问语义，建立逻辑请求、操作粒度、传输粒度及接纳、响应、可见、持久边界；具体系统路径由 J 继续展开。
- A02：从旧版 SRAM 阵列及宏的地址语义提取通用的字宽、深度、译码和选择模型；物理阵列、感测与宏接口仍由 B、F、H 主讲。
- A03：吸收旧版 SRAM 的交错映射、步长、Bank 竞争、同址访问、端口、共享返回通路及扩并发方式；实际 SRAM/DRAM 时序和资源代价留给 B、F、G，建模留给 L。
- A04：吸收旧版层次动机、局部性、工作集、显式权重复用与五维分类，将算例与 A01–A03 的 4 B 访问统一；Cache 具体映射与替换、接口和封装细节由 D、F、J 深入，跨层性能由 L 展开。

四篇正文已按篇目顺序重新打磨初稿：A01 明确请求、状态和完成边界；A02 逐步推导逻辑存储阵列与共享数据通路；A03 区分资源接纳、Bank 并行和返回通路；A04 统一 64 B 远端容量、16 B 近端块与 4 B 读取的算例，区分远端访问次数、跨层字节量和数据交付量，并补充使用方式与成本边界。正文引用使用读者可理解的文章标题或主题名称。

旧资料路径和正文未改动；上述吸收进度只表示 A 专题的共同基础已覆盖，不代表旧内容涉及的其他专题均已完成。

### B 专题旧内容吸收进度

- B01：重建交叉耦合反相器与两只访问管的推导，统一字地址 5 最低位的读 1、写 0、再读 0 算例，吸收旧版 6T 单元的读扰动、差分感测、写竞争与反馈翻转机制；保持供电、静态与动态裕量的适用条件按需补充。阵列、读写时序、Bank 与物理实现代价仍由后续篇目主讲。

- B02：继承 256 B、64 个 32 bit 字的算例，从 64×32 与 16×128 的阵列折叠推导字地址 5 和 6 的行列选择，吸收旧版共享位线、列 MUX、感测与写驱动、同行半选以及位线电容和局部阵列取舍；明确读出差分与数字输出的区别。宏接口与端口并发留后续篇目。

- B03：沿 256 B、64×32 bit 宏的读字 5 与写字 6 算例，吸收旧版宏信号、字节地址映射、建立和保持时间、接纳间隔、输出有效性、写掩码和读改写保护、同址碰撞及复位规则；区分教学参数与 SRAM22 的真实接口和时序表征，区分宏内访问与上层仲裁及响应缓冲。物理多端口、Bank 和并发代价留 B04。

- B04：从读字 5、写字 6 对单口宏的竞争出发，增加双差分访问路径或隔离读路径，区分 1RW、1R1W、1RW1R、2RW 的条件性端口能力；保留奇偶交错 Bank、同 Bank 竞争、共享返回带宽、复制与时分复用，并用 256 B、2 ns 算例说明资源与时序代价。

四篇正文以同一 256 B 逻辑容量和字地址为主线，由存储节点、物理行列、宏接纳与响应契约，过渡到并发路径及物理资源权衡；区分教学配置与实际宏规格。系统角色与可靠性、跨层性能由 C、D、K、L 承接。旧版的工艺缩放、低功耗与可靠性资料路径及正文均保留。

### C 专题旧内容吸收进度

- C01：继承旧版寄存器文件的独立读写端口、旁路与实际端口需求、奇偶 Bank 冲突、复制写入和时分复用机制。采用计算微架构的 RV32I `ADD x6, x1, x2` 算例，进一步区分寄存器编号、逻辑条目与物理映射，按两条双源指令推导 4R2W 的条件性供数需求；再用四元素向量加法推导宽端口、Lane 分片及 GPU 线程私有状态的组织。多端口电路、重命名、调度与软件分配留给已有相邻正文，显式片上缓冲与多请求者资源竞争由 C02–C03 继续承接。旧版路径和正文保留。

- C02：继承旧版 Cache 与 Scratchpad 的数据放置与访问管理、提前搬运及生命周期，以及 TCM 紧耦合路径、地址范围、可达性和服务时间边界。沿用 2×4 输入与 4×2 权重的 1 B 元素算例，跟踪外层 4 B 权重列到 16 B 本地存储、基址与偏移、数据就绪、四次乘加和结果写出；以 Tenstorrent 的本地地址和 NoC 坐标、Arm Cortex-M7 与 STM32H7 的 TCM 接口、CUDA 的 Shared/Local Memory 区分实际组织与命名。片上共享存储、Bank 争用和双缓冲的资源约束由 C03 继续承接；旧资料和公开路径保留。

- C03：继承旧版 NPU 权重、激活及部分和缓冲的角色与物理实现区别、逐路径预算、Bank 冲突、同址广播及双缓冲资源条件。延续 C02 的 16 B 地址区，把两列 4 B 权重分别放到 `0x2004–0x2007` 与 `0x200C–0x200F`，对照两个 1RW Bank 的交错与连续分组，推导先计算后填入的 12 拍及并行填入的 8 拍；明确请求粒度、X 与结果驻留、写入可见和计时边界。补充 CUDA 的 32-bit 字 Bank 映射、广播与布局填充，NVDLA CBUF 的逻辑分区、实际 Bank、两组权重空间，以及各路径服务能力的下界。
- 专题级复核：三篇正文已覆盖第 06 知识域核心机制。C01 负责 RF 寻址与供数，C02 负责显式放置与可达性，C03 负责多请求者的物理资源竞争；与 A、B 的通用阵列和物理实现相衔接。GPU 可配置 Shared Memory/L1 容量、分布式 Tile Local Memory 及 TCM 最大等待条件已作边界说明；更深入的分层 RF、全系统权重与激活驻留、HBM/片上各边界完整流量及性能建模由 J03、L02 等专题承接。微架构的执行机制、DMA 协同和软件分配/调度不在此重复。旧版目录、公开路径及知识资料保留。

### D 专题旧内容吸收进度

- D01：继承旧版 32 位物理地址、64 B 缓存行、64 组两路和 8 KiB 数据容量的统一算例。承接 A 专题的请求粒度、局部性和工作集，由副本身份与查找成本推导组、路、Tag、Valid 和行内偏移；保留相邻地址跨行反例、LRU 替换及 192 B 工作集的冲突缺失推导，并补充三类缺失与相联度比较。区分逻辑查找与 Tag/Data 阵列的实际访问路径，保留元数据容量算例。旧版缺失处理的写回、在途请求和多级策略由 D02–D04 继续承接。
- D02：保留旧版相邻整数的部分写入、写分配与不写分配、写权限升级及写回责任；沿用 D01 地址和 LRU 序列，推导完整行的其余 60 B 必须正确、Dirty 状态与脏行替换，区分两组写策略维度并补充跨层流量算例。保留 Clean/Invalidate 的基本语义及非一致性 DMA 的可见性边界，详细同步、权限协议和并发实现由相邻系列及 D03–D04 承接。
- D03：吸收旧版两笔 4 B 读取合并一次 64 B 填充、缺失跟踪与写回缓冲重叠的过程，继承 D01–D02 的地址和脏行替换算例。新增两项 MSHR 的逐拍访问，明确 Hit Under Miss、Miss Under Miss、分配与等待者容量、响应顺序、数据暂存及跟踪项释放；区分请求数、合并、跨层行读取及实际资源瓶颈。具体多级副本路径和 DRAM 控制器机制由 D04、G 专题继续承接。
- D04：吸收旧版多级缓存的缺失查找与层间返回路径，以同一数组的五笔 4 B 读取区分各级命中、局部和全局缺失率以及 20/192/128/64 B 的接口数据量。补充包含式、互斥式、非包含非互斥的驻留关系、不同地址容量、反向失效与行交换，区分多级写回责任、私有与共享缓存、最新数据及目录元数据。详细一致性协议和 DRAM 资源服务由互连、F/G 专题承接。
- D05：吸收旧版按需填充与提前取数、局部性和实际跨层流量的有效推导，沿用 64 B 行、4 B 读取、两路组相联和六拍下级服务的模型，建立及时/晚到预取、下一行与步长预测、有用预取、覆盖率/准确率/及时性及流量口径；补充缓存污染、共享服务资源竞争与预取距离及反馈调节。与 DRAM 8n Prefetch、显式 Scratchpad 搬运区分。
- 专题级复核：D01–D05 已覆盖第 07 知识域核心范围。权限及一致性详细协议、CPU 访存执行、地址翻译与 Cache 协作、DRAM 组织及控制器服务分别由原相邻系列及 E/F/G 专题承接；不在此重复，旧版路径和资料保留。

### E 专题旧内容吸收进度

- E01：继承旧版存储首页中 0x00403000 对应 0x1000 的地址翻译及 4 B 读取算例，增加另一进程对应物理页 0x2000 的隔离场景。承接 A01 的请求语义及 A02 的地址分组思路，推导 4 KiB 页、VPN 与页内偏移、页表及两级结构的空间代价；依据 Sv32 规范手算两次 PTE 的物理地址，明确页表权限、Page Fault 与实际数据读取的边界。翻译复用及失效留 E02，与 Cache 的协作留 E03，设备与虚拟化地址翻译留 E04–E05；旧版正文和路径保留。

- E02：承接 E01 的 4 KiB 页和两级 PTE 地址算例，用相邻整数的翻译复用推导 TLB 保存内容、查找与页表遍历器，区分 TLB Miss、Data Cache Miss 和 Page Fault；补充 Page Walk Cache、ASID 上下文及复用、映射和权限变更后的同步失效、多核 Shootdown 与旧页框回收边界。以 Sv32 4 MiB 大页及 32 条翻译记录比较覆盖范围。详细 Cache 查找、设备和虚拟化翻译留 E03–E05；旧版路径保留。

- E03：继承旧版内存首页中页翻译与 Cache 查找、TLB Miss 与数据副本留存的独立关系，汇合 E01–E02 与 D01 的 4 KiB 页、64 B 行、64 组两路模型，从不变的低 12 位推导 VIPT 并行候选查找与物理 Tag 比较，区分翻译、权限、数据身份及交付条件；用教学拍数解释依赖重叠，并比较每路容量、相联度、页大小的约束，补充 PIPT/VIVT 及同名、别名的正常一致性要求。设备与虚拟化翻译留后续篇目，旧版资料及路径保留。

- E04：承接 E01 的 CPU VA 0x00403000 与 PA 0x1000，通过独立 DMA 地址映射推导 IOMMU 的设备身份、翻译上下文、页号与访问权限，补充 IOTLB 复用、翻译异常、设备 MMU 的本地存储地址翻译及 SVA 的共享地址语义；区分映射与复制、缓存一致性及资源生命周期，引用互连和编译运行时已有职责。两阶段地址翻译留 E05，旧版目录及路径保留。

- E05：延续甲的 0x00403004 → 0x1004 算例，将前述物理地址解释为虚拟机 GPA，并增加宿主 HPA 映射；用两阶段各两级的教学模型解释第一阶段页表访问也需第二阶段翻译，推导 8 次 PTE 读与 1 次程序数据读的逻辑数量。依据 RISC-V H 扩展核对 Sv32/Sv32x4、两阶段权限与异常语义、组合翻译、VMID/ASID 及失效边界，不展开虚拟化管理软件或设备协议。
- 专题级复核：五篇正文已覆盖第 08 知识域的进程与设备地址空间、页表与权限、TLB 与失效、Cache 查找协作、地址别名、直接寻址与 MPU，以及大页、两阶段翻译等深化机制。跨系列衔接保留设备映射生命周期、互连接口及存储资源物理映射的分工；旧版正文和路径保留。

### F 专题旧内容吸收进度

- F01：继承旧版 1T1C、感测恢复和刷新正文中的 30 fF、300 fF、±45 mV 电荷共享算例，明确固定极板电位、电子净转移方向、位线预充及释放、交叉耦合感放的正反馈、恢复后先隔离再预充、漏电与周期刷新的区别。补充高电平经过 NMOS 的条件、立体电容的密度动机，以及单元感测与开行后列读取的物理边界。
- F02：继承旧版行列选择、整行感测、行缓冲、局部写入、行命中/关闭/冲突及 Bank 与 Subarray 的共享资源关系；将算例与 A02 的 64 B、4 行 × 128 bit 统一，追踪地址 4、8、20 的三次访问。用真实 x8 DDR4 的 1 KiB 行容量衔接下一篇，区分单器件行容量与实际接口粒度。保留旧版位线负载与感放面积权衡，并明确内部物理组织不等同外部可并行能力。
- F03：继承旧版 x8 器件容量与行大小、8n Prefetch、BL8、DDR 数据率及 Rank/Channel 算例；以 F02 同一 DDR4 器件的 1 KiB 逻辑行，推导 1 GiB/片、8 GiB/Rank、8 KiB 开行与 64 B 全突发。补充逐 Beat 字节分配、DQS 和 CK 的职责、BC4 与 8n 的区别，并用相同 16 GiB 容量的双 Rank 与双 Channel 比较理论峰值，明确不能重复乘器件或预取倍数。对接 A01、D01 的 4 B 请求与 64 B 填充边界。
- F04：继承旧版 DDR4-1600K 的同 Bank 三笔读、提前到达及写恢复算例，区分 ACT、RD、WR、PRE 的外部采样、内部操作与 DQ 窗口，按事件解释 tRCD、CL/RL、tRAS、tRTP、tRP、tRC、CWL/WL、tWR。保持 22/11/33 CK 首数据等待及 PRE 早于前一读首数据的变式；修正独立写入为 ACT0、WR11、DQ[20,24)、PRE36 的自洽时间线，保留取多个下界最大值、AL 及模式边界的深化推导。跨 Bank 的总线竞争及控制器策略留 F05、G。
- F05：继承旧版 Bank 并行、Bank Group、跨 Bank 时序与刷新资源占用，从 F04 的提前 C 算例改为另一 Bank，追踪独立开行与共享 CA/DQ；结合 DDR4-1600K x8 器件资料推导 tRRD、tFAW、tCCD、tWTR、读到写间隔以及普通全 Bank REF 的前置状态、tRFC 和 tREFI。保留四笔访问及名义刷新占用算例，区分未来数据窗口、持续带宽、单 Rank 占用与系统实测性能，明确控制器选择和调度留 G。
- F06：继承旧版 DDR 代际演进、LPDDR 低功耗状态、GDDR 高速接口、HBM 堆叠/伪通道与家族比较。延续 F03–F05 的 64 B 与共享接口例，核对 DDR5 双 32bit 子通道 BL16、LPDDR5 独立 CK/WCK 与 BG 模式突发、GDDR6 双 x16 通道、HBM2E/HBM3 通道及伪通道；按明确观察边界计算峰值并对照 CL 时间。保留 PAM 编码、HBM4、初始化/训练及保持范围的深化边界，区分堆叠容量与对外宽度；以三张静态图贯通接口组织、传输时序和封装数据路径。
- 专题级复核：六篇正文按电荷、单元与感测、行列组织、接口粒度、单 Bank 时序、共享资源与刷新、接口家族递进；已核对贯穿算例及依赖关系。具体控制器调度留 G，封装与系统集成留 J，可靠性留 K，性能建模留 L；细粒度物理实现和初始化训练以选读为主。旧版正文及路径保留。

### G 专题旧内容吸收进度

- G01：继承旧版地址映射、请求到响应与控制器建模中从地址 48 开始的 32 B 跨 Burst 拆分及四 Bank、八列组的 X/Y 映射；扩展为可手算的 16 KiB 逻辑配置，比较连续与固定步长请求、通道交错及可逆 XOR。沿用 F 的 64 B 完整突发和时序，追踪接纳、内部事务、合法命令、DQ 接收记录、子事务乱序服务及按偏移重组、上游标识及反压，补充请求合并、部分写掩码和完成边界。命令选择、行策略、写排空、刷新、公平性及完整事件模型分别留 G02–G05、L；旧版正文和路径保留。

- G02：继承旧版命令选择、到达时间及行策略算例；沿 G01 的 X/Y 映射和 F04/F05 的 DDR4-1600K 参数，比较最老合法候选与列读优先的逐命令轨迹和未来 DQ 窗口，推导 B 差一拍到达、跨 Bank 准备重叠及保留行/提前关行的效果。区分合法性与优先级、内部发令与上游响应、行策略与自动预充；写排空、刷新与公平性留 G03–G05，完整建模留 L。

- G03：继承旧版读写方向转换、两级水位、写进度及重叠字节的转发算例；沿 G01/G02 的 64 B 事务与 F04/F05 的 DDR4-1600K 参数，比较固定交替与成批读写的真实名义 DQ 窗口。追踪写槽接纳、命令发射与数据窗口结束，解释高低水位、滞回和反压，以及低负载和长期等待的服务责任；以 W0/W1 部分覆盖及顺序变化说明字节级数据版本、转发和合并条件。区分写响应、器件约束和可见性，刷新与 QoS 分别留 G04/G05，旧版正文和路径保留。

- G04：继承旧版刷新管理、时限、分散/推迟与局部刷新算例；沿 G03 的写批次和 F04/F05 的 DDR4 时序计算 tWR、tRP 与 REF 期限，区分普通命令当前合法与未来刷新可行。以真实模式允许的刷新提前/推迟范围、独立教学义务计数和三种刷新时机对照，明确 REF 发令、恢复与普通访问边界；核对 DDR5 REFsb 的同编号跨组作用范围、FGR 节奏及共享资源约束。全系统公平性留 G05，完整建模留 L，旧版正文和路径保留。

- G05：继承旧版多请求者竞争、连续服务、优先级、带宽隔离和可预测性；沿 G01/G02 的地址映射及 DDR4 时序推导同行 RD 反复推迟 PRE，并比较保留换行服务前后的 CPU、DMA 延迟、整批耗时与独占比例。区分请求数、有效字节、DQ 与 Bank 服务成本，补充接纳槽、权重、Bank/Channel 隔离、刷新插入和端到端等待条件。明确优先级不替代合法性，避免将单次实验或 P99 当作最坏等待上界。

- 专题级复核：五篇覆盖第 10 知识域的核心机制，G01 的内部事务、响应与地址映射贯穿后续命令级推导，G02 的合法性及共享资源预约被 G03–G05 继承。写入数据版本、刷新义务、进展与 QoS 已衔接；器件原理归 F，CPU/DMA 执行和互连传输归相邻系列，完整模型和设计空间分析归 L，高级应用感知与实时调度作为深化方向。旧版正文及路径保留。

### H 专题旧内容吸收进度

- H01：承接旧 NAND 的电荷与阈值解释，建立非易失状态、浮栅和电荷俘获单元、编程与读取的基本认知；阈值分布及多位编码留 H04。
- H02：继承旧 NAND 的串、通过电压、页缓冲、4 KiB 数据页与物理层次；补 NOR 并联读出及 XIP 条件，区分阵列感测范围、逻辑页与接口传输范围。
- H03：继承旧 NAND 的编程校验、编程抑制及整块擦除约束。用同一 SLC 教学阈值追踪两单元的逐轮 ISPP，以及 A5→3C 的双向 bit 变化和 A/B 原位置重写。区分状态变化方向与器件允许的编程次数/顺序，补平面浮栅擦除与 3D 电荷俘获实例。异地更新、FTL、垃圾回收及掉电恢复留 I，耐久和保留条件留 H04；旧版正文与路径保留。
- H04：继承旧 NAND 的多状态阈值、格雷编码、位页、保持与磨损、读扰动及 pSLC。沿用 H01–H03 的教学阈值与字线读取模型，定量推导单元容量、状态间距、判决余量和读取参考；衔接 ISPP 校验与分阶段编程，解释电荷漂移、绝缘介质缺陷、扰动及读取重试、纠错和刷新如何影响可靠性。系统维护、FTL、磨损均衡留 I，通用 ECC 与恢复机制留 K；旧版正文与路径保留。
- H05：以频繁修改且掉电保持的需求复用 H01 的非易失物理状态模型，使用同一个电阻读出算例比较 STT-MRAM、氧化物细丝型 ReRAM 与 PCM，衔接 1T1C FeRAM 和 FeFET 的极化读出。区分磁化、导电结构、原子排列、剩余极化与实际感测量；补写入、保持、读扰动及铁电电容读后恢复，联系真实器件产品和存内计算，但不重复阵列求值机制。
- 专题级复核：五篇初稿完成。H01–H04 以单元、读出、编程与擦除、密度及可靠性递进，继承旧 NAND 的介质算例；H05 以独立深化路线回到非易失状态，不作为 SSD/HBF 的强制前置。系统层数据管理、持久化和 HBF 留 I，通用纠错和恢复留 K，存内计算留计算微架构系列。旧版正文与访问路径保留。

### I 专题旧内容吸收进度

- I01：继承旧版 NAND 的 A/B 物理页、逻辑地址与 FTL 映射推导，沿 H03 的 4 KiB 页和同擦除块 A/B 算例赋予 LBA 100/101，追踪一次 NVMe 读取的命令接纳、映射查询、Channel/Die/Plane 资源、页感测、列输出、纠错缓冲、DMA 与完成状态。区分逻辑块和物理页粒度、阵列就绪及接口传输、不同地址空间和真实并发条件；异地更新、垃圾回收、持久化和 HBF 专用映射与接口留 I02–I07，旧版正文和路径保留。

- I02：继承旧版 A/B 页及 #ftl 的异地写入三阶段，沿 I01 的 LBA 100/101、Block 12/Page 0/1 和 H03 的 A5→3C 单字节修改，为新版 A 分配已擦除且可编程的 Block 13/Page 0。对比原位置重写，追踪完整逻辑块写请求、DMA、NAND 编程与成功状态、映射切换和旧页失效；区分空闲、有效、无效和待发布新页，补充元数据以及 16 KiB 物理页/4 KiB 逻辑块的条件式读改写。回收、写放大及持久化留 I03–I04，旧资料及路径保留。

- I03：继承旧版 A/B 页的 GC 和 8 KiB ÷ 4 KiB 写放大推导，沿 I02 的 Block 12/13、LBA 100/101 补充四页教学块与两页既有失效数据；将 B 读出纠错并编程到 Block 13/Page 1，切换映射并满足保留及访问条件后才擦除旧块，空闲页由 3 净增至 6。区分同一窗口的主机/NAND 编程量、读取和擦除资源消耗；推广到满块 N 页、V 有效页与完整回收后填充窗口 N/(N−V)，补贪心/冷热数据放置、预留容量及比例口径、TRIM/Deallocate、动静态磨损均衡、坏块及前后台资源竞争，掉电恢复留 I04。旧版正文和路径保留。

- I04：承接 I03 回收完成后的 A/B 映射，再更新 A 的目标字节 3C→5A（版本 2→3），以命令 9 和 Block 12/Page 0 追踪易失写缓存提前应答、重启读取旧版、数据编程与持久恢复记录的不同边界；在教学 checkpoint/log 方案下分析三个断电时刻及恢复版本。补充 Flush 的已完成命令范围、FUA 单命令语义、PLP 的产品条件、正常/掉电原子写及主机文件系统持久化边界。继承旧版 HBF 的持久化及恢复条件，不提前讲解 HBF 具体机制或跨设备事务；旧版正文和路径保留。

- I05：独立从 NAND 阵列、页感测及 Bank 并行认知进入 HBF，继承旧版 16 个主机 Channel、4 KiB 轮转条带、全局地址 0x5000→Channel 5 局部第 0 页的算例。依据 OCP v0.7.0 解释 Host、UCIe/AXI、Base Die、Core Die、两级地址映射、64 B 事务与 4 KiB 页读取、阵列页缓冲及每 Bank 缓存、ECC、ID 与返回状态；通过两个独立通道的教学时序区分单次延迟与聚合带宽，并区分规范表格的接口计算值、厂商目标及实际测量。写擦与数据维护职责及具体负载建模留 I06–I07，旧版正文和路径保留。

- I06：继承旧版 HBF 写入、可靠性及原位 A/B 重写，衔接 I05 的 0x5000→Channel 5 局部第 0 页并明确同块物理 Page 1 的局部地址需按内部交错跨度计算。依据 OCP v0.7.0 追踪 Page 0 写触发自动擦除、Host 排空访问及提前保护完整 A/B、64 B 事务限时收集整页、ECC 编码与 Core Die 编程、按页写序与检查响应；区分写入失败重放、掉电恢复和版本发布。比较应用更新 4 KiB、Host 写入与 NAND 编程均为 8 KiB 的两个放大边界，区分有效数据搬迁与 remap、主机/设备磨损管理职责，并解释保持时间、物理读次数、刷新、CECC/UECC、读取重试、不可用容量和可选上电清除的条件。工作负载带宽与模型留 I07，旧版正文和路径保留。

- I07：继承旧版 HBF 地址映射、并发与工作负载建模，从 100 GiB 权重、0.8 TB/s 假设有效带宽推导迭代供数下界与批内权重复用；延续 I05 的 16 Channel、4 KiB 条带，比较 16 页连续访问和从 0x5000 开始的 64 KiB 步长热点。以 16 个冷页的 64 KiB 介质读取、1 KiB 接口传输与 512 B 应用有效数据区分三边界读取放大及缓存复用；推导 M×S/T、Little 定律约 3906.25 个逻辑读需求和单通道负载约束，并以 A/B 计算与搬运时间线解释预取及资源冲突。结合 OCP v0.7.0 的应用布局、读调度提示、I06 的刷新维护、MoE/多模型/KV 与 H³ 特定混合架构，列出 HBF 专用建模状态、测量指标及能量统计边界；核验规范等级、Sandisk 首代目标、2.2% 仿真条件与研发里程碑，明确产品实测仍需证据。通用事件建模与校准留 L 专题；旧版正文和路径保留。I 专题七篇初稿均完成。

### J 专题旧内容吸收进度

- J01：继承旧版处理器存储需求的比较、启动与实时性、Cache 与显式管理的选择、Grace 的 LPDDR5X 与 TPU v1 软件管理存储等反例。以数据存在时间、响应时限、并发规模、复用范围和管理者为共同观察视角，通过电机控制、数据库索引查询、图像并行处理和矩阵计算四个场景解释 Flash/TCM、主存及多级 Cache、线程寄存器与共享存储、显式数据驻留的设计动机；核验 STM32H743、EPYC 9004、A100、TPU v1 的具体实现。同步明确 TCM 不单独保证截止时间、GPU 并发不缩短单笔访问延迟、显式放置不消除资源竞争及非固定器件映射的边界。多通道与 NUMA、权重的分层驻留、异构扩展、封装及定量分析留 J02–J05 与 L；旧版正文和路径保留。

- J02：继承旧版多通道、NUMA、页放置与 first-touch，承接 F03 的双通道带宽、G01 的 64 B 交错及跨块读取和 E01 的 4 KiB 页映射。以每节点两个通道、16 KiB 物理内存的教学系统，比较连续与 128 B 步长请求、0x1000/0x5000 本地与远端路径、两页串行及分区初始化的映射和 8/4 KiB 数据返回量，明确通道交错与节点页放置粒度的区别、缓存来源与实际资源约束。核验 Linux 本地及交错分配策略、首次写入、AMD EPYC 9004 NPS 等实例；保留共享数据放置、观察拓扑及页分布的旧版认知，定量性能及模型校准留 L；旧版正文和路径保留。

- J03：继承旧版 NPU 存储层次、权重复用、激活及双缓冲、部分和驻留与物理资源约束，沿用 C02/C03 与编译器映射的 2×4 输入、4×2 权重、1 B 元素和两单元按行分工。追踪 W[0,0]=3 经外层地址 0x1000、共享槽 0x2004、广播到 P0/P1，比较共享 4 B 与局部副本 8 B、跨两列保留激活、两批计算的有效权重搬入 16/8 B，以及累加器保留和部分和保存恢复。核验 Tenstorrent NoC 多播、Gemmini Accumulator、NVDLA CBUF/CACC；区分逻辑角色、驻留容量、有效载荷与物理传输，外存接口选型和逐边界流量预算留 J05/L，旧版正文及路径保留。

- J04：继承旧版 CXL 扩展、池化与共享、介质与访问契约及近存计算边界，延续 J02 的 4 KiB 页模型。以本地页 0x1000、CXL 扩展区 0x8000～0x9FFF 及两连续虚拟页，比较实际访问路径、HPA/DPA、System RAM 与 Device DAX 接入；补充 CPU/GPU 共享物理内存与 UVA/Unified Memory、SSD 后备及 HBF 非一致性内存式访问的区别。以两页冷热变化、备用页 0x9000 和 8 KiB 逻辑复制解释分层放置与迁移，比较两主机 P/Q 各128 GiB 区域的扩展、池化和共享，核验 CXL 2.0/3.0 与 Linux/CUDA 官方文档。协议细节引用互连，软件管理引用编译器，性能与封装取舍留 L/J05；旧版正文及路径保留。

- J05：继承旧版 DIMM/SODIMM、PoP/MCP、HBM/LPDDR/GDDR 集成、宽接口、散热及成本算例，延续 J03 的 W[0,0]=3 追踪器件到计算 PHY 的物理返回路径；区分模块、封装、裸片及接口家族，拆分 HBM 堆内三维连接与封装内横向连接。以 512 GB/s 理论峰值门槛、独立有效 DQ 数及接口组数解释宽度、速率、布局和片上路径约束；对比两条 16 GB DIMM 共用或独立通路、四层/八层教学 Stack 固定位宽与速率的容量变化，说明板级升级与共同封装容量配置不同。结合电热、组装测试及 20/0.8=25 的良率成本边界，核验 TI、AMD、Micron、TSMC、Altera 及 Samsung 等资料；协议与制造细节引用对应系列，完整性能选型和架构探索留 L，旧版正文和路径保留。J 专题五篇初稿均完成。

### K 专题旧内容吸收进度

- K01：继承旧版 SRAM/DRAM 的错误类型、码字级 SECDED 保证、读出纠正不等于阵列修复及超出能力后的错误边界，衔接旧版 HBF 中检测、恢复与可用副本的区别。以同一 1011 数据串从无校验、偶校验、三个分组校验推导 Hamming(7,4)，再通过总偶校验建立 Hamming(8,4) 的单错纠正和双错检测；核对单错位置 6 与双错位置 3、5 的综合值，补充 64/72 bit 配置及位容量与访问开销。初始化、部分写入、Scrubbing、MBIST 与冗余修复留 K02；多层保护、错误上报、隔离及恢复留 K03；旧版正文与路径保留。

- K02：继承旧版 SRAM/DRAM 的初始化、部分写读改写、错误纠正回写、Scrubbing、MBIST 及冗余行列修复。沿 K01 的 1011/01100110 码字比较单错残留及累积双错、按需与巡检回写，推导 1024 次读和 4 次回写占用 10000 个单口时隙的比例；用 D2 更新为 1 的算例解释纠正后合并重编码及过时回写覆盖新值，补充有效码字建立、测试状态与故障诊断，以及逻辑地址 5 重定向到备用行的边界。区分 DRAM 刷新、NAND 维护和纠错回写；系统级报告、隔离、恢复留 K03，制造测试细节留芯片开发系列；旧版正文与路径保留。

- K03：继承旧版 DRAM 与 HBF 的片内、接口及系统保护和错误报告、隔离、恢复边界。沿 1011/01100110 的码字追踪内部解码、外部传输位变化及控制器检测，区分 CA 奇偶校验、数据 CRC 与系统 ECC；以字地址 4–7 的请求和 8 B/64 B/4 KiB 粒度对照推导 UE、Poison、页退休与故障域，并以 72 bit 教学组织说明器件失效不同于单 bit 失效。沿 K02 的 1111 更新对比旧版 1011、最新有效副本及镜像覆盖，衔接 SSD/HBF 回收、错误响应与持久性边界。

- 专题级复核：三篇初稿完成，按码字纠错、实际访问及维护、跨层错误处理递进。核心机制覆盖第 13 知识域；介质错误成因留 B/F/H，制造测试、协议细节及持久化分别由相邻系列及 I 专题负责，Chipkill 等深化内容按需引入。旧版正文和路径保留。

### L 专题旧内容吸收进度

- L01：继承旧版带宽与延迟、峰值与有效带宽、访问步长和 HBF 的并发效率推导。沿 A03 的 64 B、4 Bank、4 B 请求及 1 ns 周期模型，比较相同 16 GB/s 峰值下 2/4 ns 响应延迟与 1 ns 接纳间隔、地址依赖、在途上限及 Bank/返回通路等待，并由完整请求在途时间面积引入 Little 定律。区分有限批次与持续带宽、接纳前后延迟、接口实际/有用字节及尾部请求；回连非阻塞 Cache、DDR4 Bank Group 和控制器调度，核验 Little 原始论文、NVIDIA、Beamer、Rixner 与 Intel 资料。多层流量、完整事件模型、校准和方案探索留 L02–L05，旧版正文和路径保留。

- L02：继承旧版 NPU 数据搬运、权重/激活驻留、部分和与片上带宽预算，延续 J03 的 2×4 输入、4×2 权重、两计算单元按行分工及 1 B 输入/2 B 累加与输出。跟踪 16 MAC、32 B 逻辑操作数、外层读 16 B/写 8 B、共享 W 读写各 8 B、广播目的端 16 B、局部 X 写 8 B/读 16 B 与结果缓冲读写各 8 B；比较 X 重装、两批 W 驻留、共享读/多播局部副本、部分和保存恢复及对齐 4 B 读粒度下行列布局。以 1 ns/MAC/单元与稳定的 8 ns/批目标反推逐边界读写预算，区分共享端口服务量下界、独立资源及结果突发；核验 Eyeriss、CUDA、Tenstorrent 和 Gemmini 资料。事件模型、测量校准与多目标设计权衡留 L03–L05，旧文与路径保留。

- L03：继承旧版存储系统架构建模模板及 DRAM 控制器状态/事件模型，沿 L01 的 64 B、四 Bank 按字交错、1 ns 接纳间隔和 2 ns 数据就绪延迟，仅访问 Bank 0/1。记录四笔请求的入口、Bank 接纳、数据就绪、响应交付时刻，对比返回每拍两笔/一笔及在途上限 2，分别得到 3/5/5 ns 完成时间；追踪等待队列、跟踪项和返回反压。建立同刻处理先后、合法动作及更新、未来事件推进（含服务机会及外部状态变化）、无进展报告与守恒检查；衔接 G02 的 DDR4-1600K 命令及未来 DQ 窗口，区分时序合法性与策略，按问题裁剪 SRAM/Cache/DRAM/HBF 模型。核验 gem5、Ramulator 2.0、DRAMsim3 和 SK hynix 资料；测量参数、误差定位及校准留 L04，架构探索留 L05，旧版正文及路径保留。

- L04：继承旧版 DRAM 性能排查清单及建模模板，延续 L03 四笔访问的 3 ns 初始预测与 5 ns 构造参考，区分统一增延迟与逐请求证据；以单笔、同 Bank/不同 Bank 微基准约束 Bank 延迟、接纳间隔和返回能力，比较每拍一笔返回且跟踪能力≥4/2 时相同的响应时刻以及 12/9 笔·ns 在途面积。使用未参与校准的 C/D 地址交换轨迹检查逐 ID 预测与抵消误差，区分执行规则检查、校准与独立验证。连接 SRAM/Cache/DRAM/HBF 的测试形状、请求及字节边界、计数器/Trace、供给/服务/反压、采集扰动和不可观测条件；核验 Intel MLC、STREAM、Nsight Compute、Intel PMU、Ramulator 2.0 与 DATE 2021 实测校准论文。教学参考不作为实测；架构探索和综合设计权衡留 L05，旧版正文及路径保留。

- L05：继承旧版存储层次取舍、NPU/外存选型、功耗/成本及 SRAM 设计清单，沿 J03/L02 的双计算单元小矩阵扩展至四批同 W，明确 4/8/16 B 权重区、16/20/28 B 可用共享 SRAM 与 96/72 B 外层流量、64 次 MAC。按固定无重叠日程与 1/2/4 B/ns 教学服务率计算候选时间 128/104/80/56/104 ns，比较容量与数据驻留、通道与聚合带宽、W 填充瓶颈及共享 1RW 端口的下界。以明确的教学能量系数、背景功率及成本评分示范任务能量、平均功率、约束与 Pareto，补充参数敏感性、真实解码带宽需求、物理集成、可靠性和合法映射联合搜索；核验 Eyeriss、CACTI、Accelergy、Timeloop、Micron HBM3E 与多目标优化资料。旧版正文及路径保留。

- 专题级复核：五篇初稿完成，从接口服务与请求边界、分层流量预算、存储状态及事件模型、测量校准与独立验证递进至容量、带宽及实现代价的设计选择，覆盖第 14 知识域核心机制。四 Bank 示例、加速器矩阵及 DDR4 命令模型与对应前置正文的术语和参数保持一致；通用性能方法、软件调度、协议及工艺实现仍由相邻系列主讲。深化技术和旧版参考资料保留，不把初稿完成视为全部内容已经最终打磨。

## 七、后续正文工作方式与验收

1. 每次先确认本文唯一核心问题；阅读计划、导读、相关已发布前置正文、旧资料和相邻系列实际内容，不把未发表文章当作已有认知。
2. 对照第三节知识分层、第四节依赖和第六节迁移清单，审查知识必要性及术语；若文章目标改变，更新计划及导读，不无故删除对应知识。技术事实、器件参数、规范版本和模型假设依据共同设计规则核查。
3. 正文遵循 What/Why/How 的认知主线，优先短句、必要因果推导和可追踪静态图示。主体不依赖深化阅读；若同一篇承担两个不同的核心问题，审查是否应分篇。
4. 文章写完后，更新专题导读的链接与完成状态、此计划的状态及知识图；新增正文使用真实来源目录及稳定文件名。不修改旧版正文或跨系列未授权范围。
5. 按 [网站构建与维护](../website/README.md) 执行暂存、构建与相关测试，核对文件/标题/正文链接、面包屑、搜索、图解和历史访问路径。同一正文仅在一个主要导航位置出现。
6. 旧版迁移清单需随着写作更新吸收情况和待补内容。新版全部完成初稿后，再按认知路线逐篇审阅；不把完成初稿等同于知识正确性和网站公开结果均已验证。
