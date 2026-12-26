# 存储系统（新版）

处理器连续读两个整数，各要 4 B。第一笔却取回了 64 B，第二笔连一条外存命令都没有发。多出来的 60 B 去了哪里？换成加速器反复读取同一列权重，又是谁决定哪些数据可以留下？

## 从共同基础进入不同存储机制

**跟一笔读请求。** 从[地址和大小](01-foundations/a01-storage-request.md)开始。看[缓存怎样留下 64 B](04-cache/d01-cache-lookup.md)，再把第二个整数挪到下一条缓存行，试着判断原来的推论是否还成立。

**跟一列权重。** 先看[两个单元如何共用一份权重](10-system-integration/j03-accelerator-memory-organization.md)。再数[外存、共享 SRAM 和乘加单元各收到多少字节](12-performance/l02-hierarchy-traffic-and-bandwidth-budget.md)。如果读写卡在同一个端口，接着看[双缓冲怎样映射到 Bank](03-on-chip-storage/c03-shared-on-chip-storage.md#buffer-and-bank-mapping)。

**跟一次断电。** 主机收到写入完成，数据就能熬过掉电吗？从[SSD 的写入确认和恢复](09-nonvolatile-storage/i04-persistence-and-recovery.md)反查哪些内容必须持久保存。想从晶体管看起，可先读[半导体与电路基础](../semiconductor-foundations/README.md)。

## 十二个专题的知识关系

<figure class="micro-v2-map micro-v2-map-wide" markdown="1">

[![A 建立共同存储基础；SRAM、显式片上存储、Cache、地址翻译、DRAM 和非易失介质可分别衔接；DRAM 衔接控制器，非易失介质衔接非易失存储系统；相关机制按系统汇合，可靠性与性能分析贯穿各路线。](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示主要认知衔接，虚线表示按问题补充。系统级组织按场景选择前置；不需要完整掌握所有分支。K、L 为贯穿各路线的分析专题。点击可查看大图。</figcaption>

</figure>

以下 12 个专题共 57 篇初稿，含 3 篇深化阅读。图中的字母对应表格第一列，方便对照。

| 专题 | 核心问题 | 建议先了解 | 篇数 |
| --- | --- | --- | ---: |
| A · [存储系统共同基础](01-foundations/README.md) | 怎样描述存储状态、寻址、请求和共享资源？ | 基本数字表示 | 4 |
| B · [SRAM 单元与存储宏](02-sram/README.md) | SRAM 怎样保持、读写数据并向系统提供访问能力？ | MOS 管、反馈、A 中的逻辑阵列 | 4 |
| C · [片上存储组织与显式管理](03-on-chip-storage/README.md) | 寄存器文件、Scratchpad 和 TCM 怎样提供本地存储访问？ | A；物理实现按需 B | 3 |
| D · [Cache 与多级缓存](04-cache/README.md) | 怎样自动查找、填充和管理数据副本？ | A 的地址、局部性与访问契约 | 5 |
| E · [地址空间、翻译与保护](05-address-translation/README.md) | 怎样找到实际地址并限制非法访问？ | A 的地址；Cache 协作按需 D | 5 |
| F · [DRAM 单元、阵列与接口](06-dram/README.md) | 为什么 DRAM 的访问需要开行、列选择、命令和时序？ | 电容、感测与 A 的阵列知识 | 6 |
| G · [内存控制器与请求调度](07-memory-controller/README.md) | 控制器怎样将读写请求转换为合法命令并安排资源？ | A 的请求、F 的接口与时序 | 5 |
| H · [非易失性存储介质](08-nonvolatile-media/README.md) | 如何断电保持数据，以及读、编程、擦除有何限制？ | MOS 管、阈值与 A 的阵列知识 | 5 |
| I · [非易失性存储系统](09-nonvolatile-storage/README.md) | SSD 与 HBF 怎样在介质约束下提供访问和管理数据？ | H 中的 NAND 机制、A | 7 |
| J · [系统级存储组织与集成](10-system-integration/README.md) | 怎样组合不同资源，形成满足计算需求的完整系统？ | 按目标系统选择相关分支 | 5 |
| K · [数据完整性与存储可靠性](11-reliability/README.md) | 怎样发现、纠正、隔离并处理存储错误？ | A；按错误场景补充具体资源 | 3 |
| L · [性能分析、建模与设计权衡](12-performance/README.md) | 怎样预测、测量及比较存储资源与系统的性能？ | A；按被测对象选择机制 | 5 |

## 按学习目标选择

- **存储单元**　从 [SRAM 单元](02-sram/README.md)和 [DRAM 电容](06-dram/f01-1t1c-dram-cell.md)比较保存一个比特的方式，再看怎样把它们组织成阵列。
- **CPU 访问内存**　从[地址翻译](05-address-translation/e01-address-spaces-and-page-tables.md)找到物理地址。若各级缓存都缺失，再查[控制器](07-memory-controller/README.md)如何安排[开行和读写](06-dram/f04-dram-commands-and-timing.md)。跨处理器时补充[多通道与 NUMA](10-system-integration/j02-multichannel-and-numa.md)。
- **SSD 与 HBF**　先了解 [NAND 的读写限制](08-nonvolatile-media/README.md)，再比较[返回一页数据](09-nonvolatile-storage/i01-ssd-read-path.md)和[并行供给权重](09-nonvolatile-storage/i05-hbf-architecture-and-read.md)各需要哪些资源。
- **架构选型**　先明确[出错时要保证什么](11-reliability/README.md)，再用[测量结果校准模型](12-performance/l04-measurement-and-calibration.md)，最后比较[扩容、加通道和更换接口](12-performance/l05-memory-design-exploration.md)。

## 与相邻系列的分工

[计算微架构](../microarchitecture-v2/README.md)负责指令执行、数据搬运与计算资源协作；[芯片与系统互连](../interconnect-v2/README.md)负责事务传输、路由、流控及详细一致性协议；[编译器与运行时系统](../compiler-runtime/README.md)负责数据放置、缓冲分配与软件执行计划。本系列负责存储介质、资源组织和硬件访问服务本身。

[芯片开发与实现](../chip-development/process/README.md)讲工艺、封装和测试流程，本系列只解释这些技术条件怎样影响存储行为与系统取舍。

## 版本说明

新版独立建设，原版[存储系统资料](../storage/README.md)仍可正常阅读，旧版源码、公开路径与锚点保持不变。重构期间不删除旧资料，待新版稳定后再讨论归档和兼容方案。

完整知识域、文章基线、旧内容迁移清单及协作约定见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/storage-v2-plan.md)。
