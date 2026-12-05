# 系统级内存互连（CXL）

从一笔主机或设备内存访问出发，说明 CXL 的协议职责、地址解码、内存扩展、缓存一致性及跨主机资源组织，并解释维护这些资源的正确访问状态所需的过程。

## 贯穿算例与阅读边界

主机 H 连接 64 GiB 本地 DRAM，并直接连接具有 64 GiB DRAM 的 Type 3 设备 M。扩展区域 HPA 为 `0x20_0000_0000`～`0x2F_FFFF_FFFF`；CPU 读取位于 `0x20_0000_1008` 的 4 B 整数 x（初值 42），所在缓存行 64 B。沿首次缺失和再次命中区分主机缓存和 CXL.mem 路径，随后深入 HDM Decoder、地址交错及设备内存服务。

内存扩展访问篇令 `VA 0x0040_4008` 映射到原先的 x；缺失行 `HPA 0x20_0000_1000` 经路由及端点解码得到 `DPA 0x1000`，以 HDM-H 的 MemRd、MemData 和 Tag 0x15 追踪请求和返回。独立扩展配置中 M0、M1 各提供 64 GiB，以 256 B 两路交错把 128 GiB HPA 区域映射到两个设备，x 位于 M0 的 DPA 0x808。

设备缓存分支保持 H 不变，引入加速器 A 与主机本地地址 `0x1008` 的整数 y（初值 7），观察设备访问及缓存副本权限；A 通过 RdShared 得到 7，CPU 撤销设备权限写 8，A 通过 RdOwn 取得脏行并改为 9，CPU 以 SnpData 获取最新数据。再对照 HDM-H/D/DB 的协调机制，不要求先学完整内存扩展译码。上述地址与容量均为教学假设。

池化篇新增 H1，H0/H1 各需 96/32 GiB 扩展容量；M0 的 64 GiB SLD 与 M1 两个 32 GiB LD 经 VCS 绑定满足需求。对照独立 HPA/DPA 空间、FM 管理、DCD 64 GiB 窗口中 32→48 GiB 增容，以及 G-FAM 中两个主机的 HPA 映射到同一 DPA。

可靠性及回收篇延续 DCD：新增 16 GiB 的 DPA 从 `0x8_0000_0000` 开始，HPA 从 `0x28_0000_0000` 开始；以其中的 w=123 区分链路错误、Poison 及页隔离，再在独立正常实验中追踪 48→32 GiB 的释放、旧使用者退出及安全重新分配，区分数据可见性和持久化。

这里研究内存资源的互连访问和系统组织，不将 CXL 简化为缓存一致性协议。Cache 副本事务归一致性互连，内存介质与页放置由存储系统负责；驱动与软件分配策略归编译器与运行时系统；具体能力必须注明协议版本及设备类型。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![本专题知识关系：CXL 协议与角色衔接内存扩展与解码；CXL 协议与角色衔接设备缓存与一致性；内存扩展与解码衔接内存池与 Fabric；内存池与 Fabric衔接RAS 与资源回收](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

初版规划 5 篇（5 篇常规、0 篇深化）；五篇常规正文首轮重构完成，覆盖协议职责、内存扩展与地址译码、设备缓存与一致性、VCS/MLD、FM、DCD、G-FAM 池化与共享，以及 RAS、资源回收和持久化边界。建议按问题及前置认知选择阅读，深化不是基本主线的必修。编号仅供规划与阅读定位，具体篇数可以按认知密度合并或拆分。

| 编号 | 文章计划 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| J01 | [从 PCIe 到 CXL，为什么需要新的内存访问语义？](j01-cxl-io-cache-mem-semantics.md) | CXL.io、CXL.cache、CXL.mem 的角色、方向、语义及设备类型；区别普通 MMIO 与内存访问机制，明确协议版本、配置和支持边界。 | 认识 PCIe 设备发现与 MMIO，理解读写事务、内存访问及缓存的基本含义。 | 已发布 |
| J02 | [一次 CPU Load 怎样访问 CXL 内存扩展设备？](j02-cxl-memory-access-and-hdm-decoder.md) | Host Physical Address、Device Physical Address、HDM Decoder、交错映射和地址路由；主机到扩展内存的请求、控制器服务及返回；基本 Type 3 扩展场景。 | 理解 CXL 的访问协议职责和一般内存地址映射，不必先学完整缓存一致性协议。 | 已发布 |
| J03 | [设备缓存主机内存时，怎样保证数据副本一致？](j03-cxl-cache-and-coherence.md) | CXL.cache 及与内存访问相关的一致性模式；Host/Device 的副本权限、探查、响应、完成与可见性；注明支持条件与一致性域。 | 理解 CXL.cache 的使用场景、缓存副本、权限及失效消息；认识完成与可见性的区别。 | 已发布 |
| J04 | [内存扩展设备怎样从专属容量变成共享资源池？](j04-cxl-memory-pooling-and-fabric.md) | 内存扩展、池化及共享的区别；CXL Switch、Fabric Manager、路由、跨主机资源分配、动态容量及多级网络；多主机并发访问按具体支持模式。 | 知道扩展内存的地址解码和返回路径，理解交换网络；共享机制按情况补一致性知识。 | 已发布 |
| J05 | [内存发生错误或者容量被回收时，系统怎样保持正确？](j05-cxl-ras-and-resource-lifecycle.md) | 内存 RAS、Poison/Error、故障隔离与回收；停止接纳、排空、映射更新、持久性边界；Linux CXL Region、NUMA、动态容量作为实例或深化。 | 认识 CXL 内存资源、地址映射与池化；理解错误报告及在途事务的处置。 | 已发布 |

## 从哪里来，接下来往哪读

按需要从[主机与设备 I/O 互连（PCIe）](../09-pcie/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[缓存一致性与一致性互连](../07-coherent-interconnect/README.md)、[Chiplet 与封装内互连](../08-die-to-die/README.md)、[互连性能分析、建模与设计权衡](../18-performance/README.md)。

## 既有学习资料

- [旧版：一致性与内存互连：缓存副本如何协调，设备内存如何接入？](../../../series/interconnect/COHERENCE/README.md)
- [旧版：系统 I/O 互连：从发现设备到完成一次 DMA](../../../series/interconnect/PCIE/README.md)

这些既有资料用于深入学习和后续重构核查，不等同于新版已发布正文。

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
