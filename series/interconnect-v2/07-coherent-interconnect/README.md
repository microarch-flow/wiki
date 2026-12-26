# 缓存一致性与一致性互连

以缓存行的所有权、最新副本及消息为观察对象，理解一致性协议如何让不同端点以正确的权限访问共享数据，并区分一致性、跨地址内存顺序和完成语义。

## 贯穿算例与阅读边界

两个核心最初从下层存储填充同一条 64 B 缓存行（0x1000–0x103F），其中 x 位于 0x1008，初值为 0：核心 A 取得写权限后写入 1，核心 B 随后读取或申请写入 2。再扩展到八个端点，对照广播和目录，观察同一行的并发访问、暂态与伪共享；再加入另一行的发布标志并引入 DMA 设备，区分内存顺序和 I/O 可见性，最后比较真实 ACE/CHI 互连的消息路径。

本专题负责跨端点的副本与权限事务，不重复存储系统的 Cache 组织、替换策略和地址翻译；CPU 内部存储缓冲与指令执行归计算微架构，软件同步归运行时，CHI 的网络通用路由与流控由共同机制专题负责。

## 知识关系

<figure class="micro-v2-map" markdown="1">

[![本专题知识关系：副本与权限衔接MSI/MESI 事务；MSI/MESI 事务衔接目录与并发；MSI/MESI 事务衔接顺序与 I/O 一致性；目录与并发衔接ACE/CHI 真实事务](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>实线表示相应知识的主要认知衔接，虚线表示按场景参考；并非必须读完上游全部内容。 点击可查看大图。</figcaption>

</figure>

## 阅读顺序 {#计划阅读顺序}

先在纸上画两份相同的缓存行。一个核心申请写入时，给每份副本标出还能做什么。把第二个地址加进来，再看即使副本一致，程序为什么仍可能看到意料之外的顺序。

| 编号 | 文章 | 读完应理解什么 | 建议先了解 | 状态 |
| --- | --- | --- | --- | --- |
| G01 | [两个核心缓存同一地址，怎样保证读到正确的数据？](g01-coherence-invariants.md) | Cache Line、副本、Dirty、所有权、访问权限、最新数据及责任节点；单写者多读者的典型一致性约束，缓存一致性的范围和非一致性访问的边界。 | 理解缓存行、缓存副本与写回，并能区分请求接纳和数据可用。 | 已发布 |
| G02 | [一个核心写入共享缓存行时，其他副本怎样变化？](g02-msi-mesi-transactions.md) | MSI/MESI 状态、读写缺失及权限获取、探查、失效、确认、脏副本供数、写回和替换；跟踪同一缓存行的状态与消息。 | 已经认识缓存一致性的副本、所有权和最新数据责任。 | 已发布 |
| G03 | [核心越来越多，怎样定位副本并处理并发访问？](g03-snoop-directory-transients.md) | Snooping、Directory、Sharer、Owner、Home Node；并发访问的序列化、协议暂态与竞争处理，False Sharing；MOESI/MESIF、目录压缩、Snoop Filter 为选读。 | 掌握基本 MSI/MESI 事务和消息；认识多笔请求竞争有限资源。 | 已发布 |
| G04 | [缓存一致性已经得到保证，为什么执行结果仍可能不符合预期？](g04-coherence-ordering-and-io.md) | 区分同址一致性、跨地址内存顺序、原子性、屏障和软件消费条件；非一致性 DMA、I/O 一致性、Cache 维护及可见性；不展开 CPU 或操作系统实现。 | 了解缓存副本及权限变化、读写完成与可见性的区别；不必先学完整 CPU 内存子系统。 | 已发布 |
| G05 | [一致性事务怎样经过真实的片上互连？](g05-ace-chi-coherent-interconnect.md) | ACE/CHI 的定位；CHI 的 RN/HN/SN 和 Req/Rsp/Snp/Dat 通道关系、消息相关性、Credit、Retry、返回、完成及前进性；区别于特定平台的网络拓扑。 | 能跟踪一致性消息、目录与暂态，理解网络的通道、信用和反压；按需了解内存顺序。 | 已发布 |

## 从哪里来，接下来往哪读

按需要从[互连共同基础](../01-foundations/README.md)、[路由、仲裁与流控](../03-routing-and-flow-control/README.md)中补足相应的前置认知；不要求先学完整专题。

理解本专题的相关机制后，可以按研究问题继续阅读[系统级内存互连（CXL）](../10-memory-fabric/README.md)、[Chiplet 与封装内互连](../08-die-to-die/README.md)。

## 既有学习资料

- [旧版：一致性与内存互连：缓存副本如何协调，设备内存如何接入？](../../../series/interconnect/COHERENCE/README.md)

返回[新版芯片与系统互连导读](../README.md)。原有[芯片与系统互连](../../interconnect/README.md)继续保留。

完整知识域、文章基线与协作进度见[重构计划书（仓库）](https://github.com/microarch-flow/wiki/blob/main/docs/interconnect-v2-plan.md)。
