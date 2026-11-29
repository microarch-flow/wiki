# 向 SSD 请求一段数据，设备怎样找到并返回它？

假设主机要从 SSD 取回一段已经保存好的 4 KiB 数据，比如模型权重文件中的一部分。假设主机软件已经根据文件位置确定了需要读取哪些 SSD 逻辑块，且需要实际向设备发出请求。它知道这段数据在 SSD 地址空间中的位置，却不知道数据被保存在哪颗 NAND 芯片中。

NAND 芯片需要知道目标 Page（页）的位置才能读取。如果 SSD 里有许多 NAND 裸片，每颗裸片又有许多擦除块和页，谁来确定该从哪一页取数据？取出的数据又怎样进入主机内存？

**SSD（Solid-State Drive，固态硬盘）**利用控制器和非易失性存储介质，为主机提供数据读写服务。本文以常见的 NAND SSD 为例，沿着一次读取请求，看看控制器怎样找到数据、安排介质操作，并交付结果。

## 主机怎样描述自己需要的数据？ {#logical-block-address}

使用[存储系统的访问请求](../01-foundations/a01-storage-request.md)中的思路，我们需要先说明想读取什么数据，以及读取的数据要交给谁。

不同于直接按字节访问普通内存，常见 SSD 向主机提供一个按固定大小的**逻辑块（Logical Block）**编号的地址空间。每个逻辑块的编号称为 **LBA（Logical Block Address，逻辑块地址）**，从 0 开始。

逻辑块的大小由设备所提供的格式决定，例如 512 B 或 4 KiB。它不是 NAND 的擦除 Block，也不规定 NAND 的物理读取粒度。

沿用[此前讨论 NAND 编程与擦除时的 A、B 两页](../08-nonvolatile-media/h03-nand-program-and-erase.md#overwrite-example)。每页保存 4 KiB 数据，其中 A 有一个字节的值是 `0xA5`，B 保存另一份需要保留的数据。

在本例中，假设 SSD 的一个逻辑块也是 4 KiB，A 对应 LBA 100，B 对应 LBA 101。主机只想把 A 的 4 KiB 读到一个已准备好的主机内存缓冲区。

以普通 NVMe SSD 为例，一笔读取命令包含下列信息。NVMe（Non-Volatile Memory Express）定义主机怎样向设备提交这样的存储命令、取得其结果。

| 信息 | 本例的内容 |
| --- | --- |
| 操作 | 读 |
| 目标逻辑地址空间 | 主机选定的一个 Namespace（命名空间） |
| 起始 LBA | 100 |
| 读取长度 | 1 个逻辑块，即 4 KiB |
| 数据返回位置 | 主机为本次读取提供的缓冲区 |
| 命令标识 | 在同一提交队列中用于识别这笔在途命令的 ID，例如 7 |

这里的 Namespace 是设备为主机提供的一组可独立寻址的逻辑块。本文只观察其中一个，不讨论它如何创建。表中的长度表示要读的块数，而不是命令字段的二进制编码。

命令中的 LBA 和主机缓冲区地址属于不同的地址空间。前者指定**从 SSD 读取的内容**，后者指定**将数据写入主机内存的位置**。

以 NVMe over PCIe 为例，驱动先准备好可供设备访问的接收缓冲区，再把读命令放入提交队列（Submission Queue，SQ），通知 SSD 有新命令。控制器取得命令后，才开始处理这笔读取。

## 为什么 SSD 需要记录逻辑地址和物理位置的关系？ {#flash-translation-layer}

现在看 SSD 内部。回顾 [NAND 的阵列组织](../08-nonvolatile-media/h02-nor-and-nand-arrays.md#nand-organization)：一颗 Die（裸片）可以包含多个 Plane（阵列分区），一个 Plane 内有多个 Block（擦除块），一个 Block 内有许多 Page。

如果主机直接指定某颗 Die 的某个物理页，也能读取该位置的数据。但如果 A 以后需要换到另外一个物理页保存，主机原先记录的位置就不能再用于寻找最新的 A。

为什么数据可能换位置？因为[常见 NAND 不能随意覆盖已经编程的数据](../08-nonvolatile-media/h03-nand-program-and-erase.md)。例如，想改变 A 中的一个字节，若坚持在原位置完成，可能需要先擦除包含 A 和 B 的整个块。

如果另有可以保存新版 A 的物理页，SSD 就可以改变 A 的存储位置。我们希望主机仍然读取 LBA 100，而不是在每一次位置变化后都修改主机记录的地址。

除了内容更新，介质也可能因为出现错误而需要更换数据的存放位置。SSD 因此需要记住：当前 LBA 100 的数据存放在哪里？LBA 101 的数据存放在哪里？

一种常见实现是维护一张逻辑地址到 NAND 物理存储位置的映射表。负责处理这种映射以及相关介质管理的机制，通常称为 **FTL（Flash Translation Layer，闪存转换层）**。

在本例中，假设 FTL 已经建立了以下映射：

| 逻辑块 | 当前物理位置 | 数据 |
| --- | --- | --- |
| LBA 100 | Channel 1 / Die 0 / Plane 0 / Block 12 / Page 0 | A，4 KiB |
| LBA 101 | Channel 1 / Die 0 / Plane 0 / Block 12 / Page 1 | B，4 KiB |

Channel（通道）是 SSD 控制器连接 NAND 器件的一组命令、地址和数据传输资源。同一 Channel 可以连接多颗 NAND 裸片。上表使用一种简化的资源编号方式，不代表真实器件的地址编码。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![逻辑地址空间中相邻的 LBA 100 和 101，经 FTL 取得 Channel 1、Die 0、Plane 0、Block 12 中的 Page 0 与 Page 1，分别保存 A 与 B。](assets/i01-lba-mapping.svg){: style="min-width:0"}](assets/i01-lba-mapping.svg)

<figcaption>教学映射。A、B 分别占据一个 4 KiB 数据页，恰好在同一个擦除块中。映射记录的是数据当前所在的位置，不意味着逻辑地址相邻的数据在物理上必然相邻。</figcaption>

</figure>

当控制器收到读 LBA 100 的请求时，利用这张映射查找 A 所在的物理页。此时还没有从 NAND 阵列读取 A 的内容；控制器只是得到了下一步需要访问的位置。

这与 DRAM 控制器在[固定地址布局下选择 Channel、Bank 和行列](../07-memory-controller/g01-memory-controller-request-path.md)有所不同。常见 SSD 中，逻辑地址对应的物理位置可以随数据管理过程改变，仅按 LBA 的某些位拆分地址，通常不足以找到当前数据。

实际 SSD 可以将映射信息保存在 NAND 中，并将常用映射记录缓存在控制器可快速访问的存储器中。查找不到缓存的映射记录时，可能需要先读取对应元数据。映射的组织、缓存大小及存储位置因设备而异。

### 一个 LBA 一定对应一个 NAND Page 吗？

本例恰好让二者的有效数据大小相等，以便追踪一次读取。如果改用 512 B 逻辑块，连续八个逻辑块就表示 4 KiB 数据。

另一方面，假设设备依然使用 4 KiB 逻辑块，但 NAND 数据页为 16 KiB。如果四个逻辑块共同保存在一页中，定位其中一个逻辑块时还需知道页内偏移。即使只需要 4 KiB，普通阵列读取仍会覆盖整页，但接口不一定要输出整页。

映射的实际管理单位也可能由多个逻辑块组成。因此，FTL 不一定为每个 LBA 单独保存一条完整的物理页地址；它只需要能够确定请求数据当前所在的位置与范围。

## 找到物理位置后，控制器怎样从 NAND 取到数据？ {#nand-read}

继续追踪命令 7。假设 A 已经保存在 NAND 中，读取请求没有命中 SSD 的数据缓存，所需映射可直接取得，且没有并发更新改变 A 的位置。

映射给出了 Channel 1 的 Die 0，后者的 Plane 0、Block 12、Page 0。但控制器不能只把这组数字送到裸片就立即取得数据。还要安排读命令、等待阵列读出以及使用通道返回数据。

回顾 [NAND 的页感测与列选择](../08-nonvolatile-media/h02-nor-and-nand-arrays.md#page-and-column-address)，一次普通页读取有几个不同的阶段：

1. 控制器在 Channel 1 上选择目标器件，向 NAND 发送读取命令、定位 Page 0 的行地址以及起始列地址。
2. NAND 内部选择相应的阵列区域，设置读取偏置，感测该页的单元，把判决得到的数字结果保存在内部页缓冲或数据寄存器中。从启动阵列读取到内部读出数据就绪的时间通常记为 tR。
3. 目标器件通知或允许控制器查询读取就绪状态后，控制器通过 NAND 接口取得所需的页内数据。本例从第 0 字节开始，需要 A 的完整 4 KiB 有效载荷以及相应的错误保护信息。

因此，阵列完成感测与 4 KiB 数据已经离开 NAND 是不同的事件。在第 2 步，数字结果已经在 NAND 内部，但还没有经过 Channel 回到 SSD 控制器。

### 为什么 SSD 中会有多个 Channel 和 Die？

刚才读取 A，不需要读取同一擦除块中的 B。假如主机又发出一笔读取 B 的请求，FTL 告诉控制器 B 在同一 Block 的 Page 1。两次读取需要使用同一个 Plane 的阵列等资源，并共享 Channel 1 的接口。

控制器必须根据器件所支持的操作安排这两笔请求，不能因为它们有不同的 LBA，就假定可以同时完成阵列感测和数据输出。

如果另一笔读取位于同一 Channel 的另一个可独立执行操作的 NAND 单元，控制器就可能在一个单元进行阵列感测时，向另一个单元发送命令。这能利用原本不传输数据的等待时间，但二者仍要轮流使用共享的数据总线。

若两笔请求位于不同 Channel，则可以使用不同的接口；如果 NAND 器件支持对不同 Plane 的并行操作，也可在满足命令和地址约束的条件下重叠部分内部工作。

在 ONFI（Open NAND Flash Interface，开放 NAND 闪存接口）规范中，独立执行命令并报告状态的单位称为 LUN（Logical Unit）。它不是主机所见的逻辑块。本文简化为每颗 Die 对应一个 LUN，实际器件的组织需查阅其资料。

这些并行机会解释了 SSD 为什么要设置多个 NAND 通道和裸片。但正如[多 Bank 存储的共享返回通路](../01-foundations/a03-ports-and-banks.md)一样，并行的阵列数量和最终同时交付数据的能力并不相等。控制器、内部缓冲和主机接口也可能成为限制。

## NAND 已经返回数字数据，为什么还不能立即报告读取成功？ {#ecc-and-buffer}

在[多位 NAND 的阈值与可靠性](../08-nonvolatile-media/h04-nand-multilevel-and-endurance.md#read-retry-ecc-refresh)中，我们知道阈值状态可能随时间、擦写和读取扰动发生变化。感测得到的 bit 有可能与当初保存的 bit 不同。

为帮助恢复正确的数字数据，设备可以在保存数据时生成并保留额外的校验信息。在读取时，借助数据和对应的校验信息检测错误，并在一定能力范围内纠正读错的 bit。这称为 **ECC（Error-Correcting Code，纠错码）**。

本文采用常见外部控制器管理裸 NAND 的方式：NAND 输出的数字数据连同必要的校验信息交给 SSD 控制器，控制器的纠错逻辑对相应数据进行处理。真实实现也可能在 NAND 内部执行部分纠错。

控制器可以使用内部缓冲暂存收到的数据、保存处理结果并衔接两侧传输速率。这个缓冲与 NAND 芯片内部用来保存感测结果的页缓冲是两个位置，不一定需要独立的 DRAM 芯片。

假设本次读取的 A 通过了必要的检查，或错误已经成功纠正。这样，控制器便获得了可以交付给主机的 4 KiB 数据。ECC 的校验信息通常不作为这 4 KiB 主机数据的一部分返回。

若检测到普通读取结果中的错误超过纠错能力，设备可能采用读取重试等方法再次取得并检查数据。重试后仍无法恢复时，应报告读取错误，而不是报告成功。ECC 也不能保证检测并纠正所有错误。

## SSD 怎样把 A 交给主机，并告诉主机读取完成？ {#host-completion}

到目前为止，A 已由 NAND 进入控制器的数据通路。命令 7 指定的目的地却是主机内存。因此还需要一次跨设备的数据传输和一个明确的完成状态。

下面把提交命令、查找映射和取得数据的过程连起来，再看如何返回读取结果。

<figure class="micro-diagram" style="max-width:480px; margin:1.2rem auto" markdown="1">

[![命令 7 从主机提交队列进入控制器，经 FTL 映射找到 Channel 1 的 Die 0 和目标物理页；NAND 感测后从内部页缓冲输出，控制器纠错并暂存数据，通过 DMA 写回主机缓冲区，最后发布对应命令的完成状态。](assets/i01-read-path.svg){: style="min-width:0"}](assets/i01-read-path.svg)

<figcaption>一次未命中 SSD 数据缓存的成功读取。箭头表示命令、数据和完成状态的流向，图中省略具体链路协议与控制器内部流水。</figcaption>

</figure>

控制器利用 DMA（Direct Memory Access，直接内存访问）把 A 传入先前指定的主机内存缓冲区，无需主机 CPU 逐个复制数据字节。对于主机来说，这是一次 SSD 读取；对于 SSD 的 DMA 引擎来说，却是向主机内存写入数据。

控制器还需要通过完成队列（Completion Queue，CQ）发布这笔命令的完成记录。记录包含用于关联原始命令的信息以及执行状态；主机可以通过中断通知或轮询发现新的记录。

对于成功完成的普通 NVMe 读命令，所请求的载荷已经按接口要求传输。驱动按照系统的内存可见性和同步规则处理完成状态之后，才能允许上层使用接收缓冲中的数据。

所以，从一次请求的观察视角，需要区分若干事件：

| 事件 | 此时知道了什么？ |
| --- | --- |
| 控制器取得命令 7 | 已知道主机需要 LBA 100，但数据还没有交付 |
| NAND 阵列读就绪 | 感测结果可从 NAND 内部读出 |
| 控制器取得并纠错成功 | 取得可用于交付的 A |
| 主机侧数据传输与成功完成记录 | 主机可按完成规则使用命令 7 返回的 A |

若请求包含多个逻辑块，控制器可能需要读取多处物理页，并根据命令和逻辑偏移组合出完整的数据范围。不能把其中一个 NAND 页准备好，直接当成整个主机读命令已经完成。

关于命令队列、数据位置描述、DMA 及完成的具体传输过程，可进一步阅读[一次 NVMe over PCIe 读取的队列与数据路径](../../interconnect/PCIE/06-workloads-case-studies/nvme-queue-data-path-case-card.md)。本文关注这些接口事件对应的存储工作。

## 回到最初的问题

从主机看到的 LBA 100，到 NAND 中保存 A 的物理位置，中间需要 SSD 的控制器维护并查找映射关系。知道物理位置之后，控制器还要组织实际的 NAND 读取、取得数据、检查及纠正错误。

在本例的成功路径中，A 最终经数据搬运进入主机指定的缓冲区，主机通过对应命令的完成状态知道结果。若 SSD 已经持有有效的数据副本，则可能直接从缓存取得数据，省去本次 NAND 阵列访问。

现在我们已经能解释 SSD 怎样读取同一 Block 中的 A 和 B。下一篇将改变一个条件：A 中的字节 `0xA5` 需要变为 `0x3C`，但 B 必须保持不变。

如果主机仍然使用 LBA 100 来访问 A，控制器能否让新 A 保存到另一个物理页，同时不擦除 B 所在的 Block？下一篇将研究[SSD 的异地写入与映射更新](i02-ftl-and-out-of-place-write.md)。

## 参考资料

- [NVM Express，NVM Command Set Specification，Revision 1.2，2025](https://nvmexpress.org/wp-content/uploads/NVM-Express-NVM-Command-Set-Specification-Revision-1.2-2025.08.01-Ratified.pdf)：第 3.3.4 节，Read 命令的起始逻辑块、块数和数据位置。
- [NVM Express，NVMe over PCIe Transport Specification，Revision 1.3，2025](https://nvmexpress.org/wp-content/uploads/NVM-Express-NVMe-over-PCIe-Transport-Specification-Revision-1.3-2025.08.01-Ratified.pdf)：第 3.4 节及图 8，命令提交、取命令、完成队列及通知。
- [Agrawal 等，Design Tradeoffs for SSD Performance，USENIX Annual Technical Conference 2008](https://www.usenix.org/legacy/events/usenix08/tech/full_papers/agrawal/agrawal_html/index.html)：第 3 节，SSD 的接口、缓冲、Flash 访问资源和逻辑到物理位置映射；论文中的组织是具体研究模型。
- [Peng 等，ScalaCache: Scalable User-Space Page Cache Management with Software-Hardware Coordination，USENIX ATC 2024](https://www.usenix.org/system/files/atc24-peng.pdf)：图 2 及 SSD 背景介绍，Channel、Die、Plane 与 FTL 映射。
- [Micron，TN-29-19: NAND Flash 101，2010 Rev. B](https://www.terpconnect.umd.edu/~blj/CS-590.26/micron-tn2919.pdf)：页读取、行列地址、内部寄存器及输出时序；器件容量与时序仅为示例。
- [ONFI 3.2，Open NAND Flash Interface Specification](https://onfi.org/files/onfi_3_2-gold.pdf)：第 3 章及读取命令相关章节，NAND 寻址、LUN、普通读取及受约束的多 Plane 操作。
- [Micron，Choosing the Right NAND](https://www.micron.com/products/storage/nand-flash/choosing-the-right-nand)：裸 NAND、内置 ECC NAND 与受管理 NAND 的功能分工。
