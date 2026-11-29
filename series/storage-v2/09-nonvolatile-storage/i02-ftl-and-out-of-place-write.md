# SSD 更新 A 页，为什么同一个 Block 中的 B 页不会丢失？

[上一篇](i01-ssd-read-path.md)中，主机通过逻辑块地址 LBA 100 读取了 A 的 4 KiB 数据。A 和 B 位于同一个 NAND 擦除块中，B 对应 LBA 101。

现在想把 A 中的一个字节从 `0xA5` 改成 `0x3C`，其余数据保持不变。如果要在 NAND 中原来的物理页完成这次修改，可能需要把包含 A 和 B 的整个 Block（擦除块）擦掉。

可是，我们每天使用 SSD 修改文件时，都不需要先备份同一个 NAND Block 中的其他数据。为什么？

常见 NAND SSD 可以把更新后的数据保存到另一个物理位置，再修改逻辑地址与物理位置的映射。这种更新方式称为**异地写入（Out-of-place Write）**。下面继续追踪 A 和 B，看看数据的位置和版本怎样随一次写入发生变化。

## 主机修改一个字节，SSD 收到的是什么请求？ {#host-write-request}

沿用上一篇的教学配置：主机的一个逻辑块为 4 KiB，NAND Page（数据页）的有效载荷也是 4 KiB。初始映射如下，两个物理页都位于 Channel 1、Die 0、Plane 0。

| 逻辑地址 | 物理位置 | 当前内容 |
| --- | --- | --- |
| LBA 100 | Block 12 / Page 0 | A，目标字节是 0xA5 |
| LBA 101 | Block 12 / Page 1 | B，不需要修改 |

应用程序只需要修改一个字节。但是，常见 NVMe SSD 的普通块写入命令只能按整数个逻辑块描述数据范围，不能直接用一个 LBA 加字节掩码写入逻辑块中的任意一个字节。

因此，假设主机软件已经持有 A 的 4 KiB 数据，只改变其中指定的一个字节，便可准备好完整的新 A。如果缺少 A 中需要保留的字节，主机还需先取得它们。这些工作由软件和相应缓存完成。

此时，SSD 收到的是一笔写入完整逻辑块的请求，而不再是仅包含 `0x3C` 的单字节请求。

| 信息 | 本例的内容 |
| --- | --- |
| 操作 | 写 |
| 目标逻辑地址空间 | 与上一篇相同的 Namespace |
| 起始 LBA | 100 |
| 写入长度 | 1 个逻辑块，即 4 KiB |
| 数据来源 | 主机内存中的完整新 A |
| 命令标识 | 同一提交队列中用于识别这笔在途命令的 ID，例如 8 |

主机希望以后再读 LBA 100 时，可以取得修改后的 A；再读 LBA 101 时，取得的仍是原来的 B。至于 NAND 中哪个物理页保存这些数据，主机无需重新指定。

## 为什么不直接在 Block 12 中改写 A？ {#why-out-of-place}

回顾[NAND 的编程和擦除机制](../08-nonvolatile-media/h03-nand-program-and-erase.md#one-way-program)。在前面的 SLC 教学模型中，将 A 的目标字节由 A5 改成 3C，包含如下位变化：

| 数据 | b7 | b6 | b5 | b4 | b3 | b2 | b1 | b0 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 旧值 0xA5 | 1 | 0 | 1 | 0 | 0 | 1 | 0 | 1 |
| 新值 0x3C | 0 | 0 | 1 | 1 | 1 | 1 | 0 | 0 |

其中 b4、b3 需要从 0 变为 1。在本例的 NAND 中，普通编程不能直接完成这种反向变化；通常需要擦除，而擦除的单位是整个 Block。

仍假设 Block 12 中只有 A、B 两页需要保留。若坚持让新 A 留在 Page 0，就需要先在块外保存新 A 以及原来的 B，再擦除 Block 12，然后将两页重新编程到原位置。

根据[此前的原位置重写算例](../08-nonvolatile-media/h03-nand-program-and-erase.md#overwrite-example)，只修改 A 中一个字节，却需要重写两页共 8 KiB 有效载荷，还需要执行整块擦除。

但我们再想想，主机真正要求的是什么？它只是要求 LBA 100 能读到新 A，而不是要求新 A 必须占据 Block 12 的 Page 0。

[逻辑地址映射](i01-ssd-read-path.md#flash-translation-layer)已经使主机地址与实际物理位置分离。如果设备还能找到另一个处于擦除状态、允许编程的物理页，就可以先在那里保存新 A，再让 LBA 100 指向它。

如此一来，本次更新便无需擦除 Block 12。B 所在的 Page 1 不需要被读取、搬迁或重新编程。

## 怎样让后续读取找到新 A？ {#mapping-update}

假设 FTL（Flash Translation Layer，闪存转换层）知道同一 Plane 的 Block 13 已在此前完成擦除，而且 Page 0 目前符合器件规定的编程顺序和其他条件。

这个 Page 是可以使用的物理空间。控制器可以将其分配给新 A，而不去修改原来的 A 或 B 所在的物理页。

本文先选择一条简单的成功路径：没有并发访问、没有断电，不从易失写缓存提前报告写入成功，并且全部数据写入 NAND 后才更新供后续读取使用的映射。

在这个模型中，需要经过三个阶段。

1. **写入前。** LBA 100 指向 Block 12 / Page 0，LBA 101 指向 Block 12 / Page 1。Block 13 / Page 0 尚未分配。
2. **将新 A 编程到另一页。** 把完整新 A 写入 Block 13 / Page 0，等待 NAND 返回编程成功。这时映射尚未切换，当前的 A 仍是 Block 12 / Page 0 中的旧版本。
3. **更新映射。** 将 LBA 100 的映射改为 Block 13 / Page 0。此后读取 LBA 100 应从新位置取得数据；LBA 101 的映射不需要改变。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![三个阶段：写入前 LBA 100 指向 Block 12 的 Page 0，LBA 101 指向 Page 1；在 Block 13 的 Page 0 写好新 A 后，映射仍指向旧 A；切换 LBA 100 的映射后，新 A 成为当前版本，旧 A 失效，B 在原位置保持有效。](assets/i02-mapping-transition.svg){: style="min-width:0"}](assets/i02-mapping-transition.svg)

<figcaption>同一 Channel 1、Die 0、Plane 0 中的两个擦除块。只展示参与本次更新的页。三个阶段均未擦除 Block 12，映射切换后旧 A 的物理数据仍保留。</figcaption>

</figure>

| 时刻 | LBA 100 的当前映射 | LBA 101 的当前映射 |
| --- | --- | --- |
| 写入之前 | Block 12 / Page 0，旧 A | Block 12 / Page 1，B |
| 新页编程成功但映射尚未切换 | Block 12 / Page 0，旧 A | Block 12 / Page 1，B |
| 映射已经切换 | Block 13 / Page 0，新 A | Block 12 / Page 1，B |

在这个简化过程中，只有在目标页已经有可用的新数据后，才切换读取映射。假如新页编程失败，就不能把它当成正确的新 A 交给读取路径。

例如，控制器可以保留原映射、按设备规则处理失败的物理位置，并选择别的可编程页重试；如果最终无法完成写入，就需要报告错误。这里不假定所有出错情况都必然能恢复旧数据。

实际设备可能在写缓存中持有更新后的数据，让后续读取先从缓存取得新版。上面的顺序用于解释一次直接写入 NAND 的过程，并不规定所有 FTL 的缓存和并发实现。

## 为什么旧 A 不能立即当成空闲页使用？ {#validity}

映射切换之后，NAND 中实际保存了三份数据：旧 A、新 A 和 B。但从主机的逻辑地址空间看，LBA 100 只需要返回新 A，LBA 101 仍返回 B。

为了知道哪些数据还不能丢弃，FTL 需要区分物理页的使用状态。在本例的页级映射模型中，可以用三种稳定状态理解它们。

| 状态 | 含义 | 本例 |
| --- | --- | --- |
| 有效页（Valid Page） | 保存当前逻辑映射所引用的数据 | Block 13 / Page 0 的新 A；Block 12 / Page 1 的 B |
| 无效页（Invalid Page） | 已保存的数据不再是当前逻辑地址需要的版本 | Block 12 / Page 0 的旧 A |
| 空闲可编程页（Free Page） | 已擦除、尚未分配且可按器件要求编程的位置 | 分配前的 Block 13 / Page 0 |

新 A 编程完成、但尚未发布映射的中间阶段，也需要由控制器记录其占用情况。它已经不是空闲页，却还没有成为 LBA 100 所指向的当前页。

这里的有效和无效描述的是数据版本与映射的关系，不是纠错结果。一个已无效的旧页仍可能读出正确的旧数据；一个有效页也可能因介质错误而需要纠错。

将旧 A 判定为无效并不会改变 NAND 中的电荷状态。因此，旧 A 不再需要保留，并不意味着 Block 12 / Page 0 已经恢复为可编程的空白页。

地址映射表，以及用于追踪物理页占用、有效性等信息的记录，都是 SSD 管理数据所需的**元数据（Metadata）**。它们与 A、B 的有效载荷不同，描述的是数据的位置和状态。

例如，FTL 可以通过当前映射判断某个物理页是否仍被引用，也可以额外维护物理页所属的逻辑地址或有效性记录，帮助快速检查。实际记录的结构、存放位置和同步方法由实现决定。

## 一笔写请求怎样从主机到达 NAND？ {#write-path}

现在把主机提交的命令 8 与刚才的三阶段更新连起来。与[一次 SSD 读取的返回路径](i01-ssd-read-path.md#host-completion)相比，需要反过来观察载荷的搬运方向。

在普通 NVMe over PCIe 的写入过程中，主机准备数据缓冲区，把写命令放入提交队列。控制器取得命令后，通过 DMA 从主机内存取得完整的新 A。

控制器分配 Block 13 / Page 0，并可对写入数据生成 ECC（纠错码）所需的校验信息。然后通过 NAND Channel 向目标器件发送页编程所需的命令、地址和数据。

NAND 将输入数据暂存于内部寄存器，按[页编程与校验机制](../08-nonvolatile-media/h03-nand-program-and-erase.md#program-verify)执行编程。把数据传入 NAND 的寄存器，与数据已经成功编程到单元，是两个不同的事件。

器件报告编程成功后，控制器按照本例的映射切换规则，使 LBA 100 指向新页。于是，在正常工作条件下，后续读取该地址就能找到新 A。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![命令 8 的写入路径：主机提交写 LBA 100 一块数据的命令；SSD 通过 DMA 从主机缓冲区取得完整新 A，选择可编程的 Block 13 / Page 0，准备校验信息并向 NAND 编程，检查编程成功后发布新映射，最后给主机返回成功完成记录。](assets/i02-write-path.svg){: style="min-width:0"}](assets/i02-write-path.svg)

<figcaption>本例采用等待 NAND 编程成功并切换可见映射后才报告写入成功的教学路径。图中省略并发、缓存提前应答和持久化协议，不规定所有实际设备都采用这种固定时序。</figcaption>

</figure>

最后，控制器向主机的完成队列发布命令 8 的完成记录。主机检查相应的完成状态后，才能知道这笔写请求是否成功。

如果 SSD 启用了易失写缓存，且命令的持久化要求允许，数据可能先保存在该缓存中，主机也可能在 NAND 编程完成之前收到成功响应。因此，写入命令完成、数据对后续读取可见，以及断电后仍然能够恢复该数据，是不同的条件。

本文只讨论正常工作时怎样维护当前数据版本，不由这个教学时序推断断电持久性。怎样恢复数据及其映射，留到后面单独讨论。

## 如果主机写入的数据比 NAND Page 小呢？ {#partial-page-write}

为什么本例不需要 SSD 先读取旧 A？因为主机已经提供了整个 4 KiB 逻辑块，而本例的 NAND 数据页也是 4 KiB。新 A 中包含所有需要保留的字节，控制器可以直接形成完整的新页数据。

但[上一篇](i01-ssd-read-path.md)也提到，主机逻辑块与 NAND 数据页的大小不一定相等。

改变一个教学条件：现在 NAND 的数据页为 16 KiB，而逻辑块仍是 4 KiB。假设旧物理页依次保存四个相邻逻辑块的数据 A、B、C、D，并且设备以完整物理页为映射和重写单位。

这和前面的 A、B 分别占一个物理页不同。仍然只更新 LBA 100 的 A 时，新的完整 16 KiB 物理页应该包含什么？

| 旧物理页中的数据 | 主机提供的数据 | 构成新页的数据 |
| --- | --- | --- |
| A、B、C、D，各 4 KiB | 新 A，4 KiB | 新 A、原 B、原 C、原 D，共 16 KiB |

若控制器还没有其他三个逻辑块的数据，就需要先从原页取得它们。把主机送来的 4 KiB 新 A 与仍需保留的 12 KiB 数据合并，再编程到另一个物理页，并按需要更新映射。

这种为了保留未覆盖的数据而先读取、再合并和重写的过程称为**读改写（Read-Modify-Write，RMW）**。

如果这些数据已在缓存中，或后续请求正好提供了其余数据，就可能免去从旧页读取的步骤。其他 FTL 也可能按更细的单位记录映射、将多个小写入合并到同一个新页，再分别保存对应的位置。

因此，不能仅根据 NAND Page 的大小断定某次逻辑块写入一定会读改写。还要看 FTL 的映射与写入组织，以及需要保留的数据是否已经可用。

## 回到最初的问题

对于最初的 4 KiB 页算例，SSD 通过异地写入让 LBA 100 指向新的物理页。因为本次更新不需要擦除 Block 12，LBA 101 指向的 B 仍然完好地保存在该块的 Page 1。

不过，原来保存 A 的 Page 0 已经失效，却不能直接重新用于普通页编程。每次更新都消耗新的可编程空间。当可用页越来越少时，设备怎样重新获得空间？

如果需要擦除 Block 12，B 又必须怎样处理？下一篇将继续研究[垃圾回收与写放大](i03-garbage-collection-and-write-amplification.md)。

## 参考资料

- [Gupta 等，DFTL: A Flash Translation Layer Employing Demand-based Selective Caching of Page-level Address Mappings，ASPLOS 2009](https://cs.uwaterloo.ca/~brecht/courses/856-Topics-In-Computer-Systems-2009/Possible-Readings/io/dftl-flash-asplos-2009.pdf)：引言及第 2 节，FTL 的页映射、异地写入和旧页失效。
- [Arpaci-Dusseau 等，Operating Systems: Three Easy Pieces，第 44 章 Flash-based SSDs](https://pages.cs.wisc.edu/~remzi/OSTEP/file-ssd.pdf)：第 7～8 节，页级映射、异地写入及后续回收问题。
- [Agrawal 等，Design Tradeoffs for SSD Performance，USENIX Annual Technical Conference 2008](https://www.usenix.org/legacy/events/usenix08/tech/full_papers/agrawal/agrawal_html/index.html)：第 3.1 节，FTL 与映射粒度的组织取舍。
- [NVM Express，NVM Command Set Specification，Revision 1.2，2025](https://nvmexpress.org/wp-content/uploads/NVM-Express-NVM-Command-Set-Specification-Revision-1.2-2025.08.01-Ratified.pdf)：第 2.1、3.3.6 节，逻辑块寻址及 Write 命令、完成与持久化的接口条件。
- [Fareed 等，PAPA: Partial Page-aware Page Allocation in TLC Flash SSD for Performance Enhancement，MSST 2020](https://msstconference.org/MSST-history/2020/Papers/18.PAPA.pdf)：第 I、III 节及图 2、图 4，大物理页与部分页写入、读改写开销及写入组织。
- [Micron，TN-29-19: NAND Flash 101，2010 Rev. B](https://www.terpconnect.umd.edu/~blj/CS-590.26/micron-tn2919.pdf)：页编程、状态及块擦除，具体器件的编程限制仅作为示例。
