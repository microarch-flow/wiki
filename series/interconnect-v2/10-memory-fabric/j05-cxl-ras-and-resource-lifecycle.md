# 内存发生错误或者容量被回收时，系统怎样保持正确？

在[内存池化与 Fabric](j04-cxl-memory-pooling-and-fabric.md)中，主机 H0 为一个动态容量设备预留 64 GiB 地址范围，初始取得 32 GiB，随后又获得 16 GiB。

现在，这些扩展内存已经在被应用使用。某次 CPU Load 从内存设备得到数据，但设备检测到这些数据存在无法纠正的错误，主机应该怎么办？

另一个场景是，H0 不再需要新增的 16 GiB，管理器准备把它分配给 H1。仅修改容量归属和地址译码，能保证旧主机不再使用原来的内存吗？

本篇围绕这两个问题，观察 CXL 的错误报告、故障处置与资源生命周期。它们共同要求系统明确：哪些数据仍然可信，哪些访问仍然有效，何时才允许新使用者使用这份资源。

## 先确定我们要观察哪一段内存 {#example}

延续上一篇的 LD-FAM 动态容量（Dynamic Capacity）算例。H0 已经接受前 48 GiB，最后 16 GiB 尚未授予。设备报告的容量块大小为 256 MiB。

为了追踪同一个错误和稍后的资源回收，这里补充两个教学条件：HPA 窗口从 `0x20_0000_0000` 开始，DPA 从 0 开始；映射不采用跨设备交错。

| 区域 | DPA 范围 | HPA 范围 | 容量 |
| --- | --- | --- | ---: |
| 最初授予 | `0x0`～`0x7_FFFF_FFFF` | `0x20_0000_0000`～`0x27_FFFF_FFFF` | 32 GiB |
| 新增 Extent | `0x8_0000_0000`～`0xB_FFFF_FFFF` | `0x28_0000_0000`～`0x2B_FFFF_FFFF` | 16 GiB |
| 尚未授予 | `0xC_0000_0000`～`0xF_FFFF_FFFF` | `0x2C_0000_0000`～`0x2F_FFFF_FFFF` | 16 GiB |

在新增 Extent 中选择一个 4 B 整数 w，值为 123。它位于 HPA `0x28_0000_1008`，对应 DPA `0x8_0000_1008`。主机使用普通 64 B Cache Line，基本页大小为 4 KiB。

这些是确定地址与容量关系的构造配置，不代表某款设备的实际参数。后续的错误示例与正常回收示例分别从这一状态开始，彼此独立。

## 为什么链路能够重试，返回数据仍然可能是错误的？ {#error-domains}

回顾[Type 3 内存访问](j02-cxl-memory-access-and-hdm-decoder.md)：当主机缓存不能满足对 w 的读取，内存系统需要从设备取得包含 w 的整条缓存行。

本例假设不存在其他可供数的最新缓存副本，并选择基本 HDM-H 内存读取，主机发出 CXL.mem 的 MemRd，设备从 DRAM 取数，再返回 MemData。

这次访问存在两个不同的错误来源。

### 第一种：通信过程中，比特发生了变化

例如，设备 DRAM 返回的是正确的 123，但是数据经过 CXL 链路时，由于传输错误，某个传输单元中的比特发生变化。

在支持相应检错与重放机制的条件下，链路可以检测错误并重传受影响的链路数据，使接收方最终收到发送方的正确内容。

这种保护针对的是**传输是否正确交付**。具体分帧、校验、重放和纠错方式与协商的链路模式有关，详见[链路可靠传输](../04-link-reliability/README.md)。

### 第二种：发送方取得的数据本身就有问题

假设链路没有发生误码，但设备 DRAM 中的某些位已经损坏，且错误超过了该设备 ECC 的纠正能力。

即使随后 CXL 链路完美地传输全部比特，主机取得的数据也可能是错误的。再重传同一批比特，并不会自动恢复原来的 123。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![链路传输出错时通过检错及适用重放机制恢复正确交付；设备媒体错误不可纠正时，即便链路校验通过，设备仍需在相应数据响应中标出Poison，让主机识别内容不可信。](assets/j05-error-domains.svg)](assets/j05-error-domains.svg)

<figcaption>对照两个独立的错误位置。链路保护解决消息传输的问题；媒体和内部数据保护解决信息内容的问题。示例不规定 ECC 强度、重放次数或实际恢复时序。</figcaption>

</figure>

CXL 的 RAS（Reliability、Availability、Serviceability，可靠性、可用性与可维护性）机制需要区分链路与协议错误、设备内部错误及相关系统处置。

[CXL 3.2 §12.1～12.2（第 998 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=998)区分了这些错误类型及报告要求。ECC 的原理和覆盖边界由[存储系统可靠性](../../storage-v2/11-reliability/k03-end-to-end-memory-reliability.md)展开。

如果错误已经被 ECC 正确纠正，设备可以交付正确的数据，并按相应能力报告错误事件。如果设备无法纠正，系统就不能将这些数据继续作为正常可信的内容使用。

## 设备返回了数据，怎样告诉主机这些数据不能正常使用？ {#poison}

现在继续追踪 w 所在的行。假设设备对该行检测到不可纠正的数据错误，而且选择通过对应的读数据响应报告该错误，不涉及严重的全局故障状态。

在正常的 CXL.mem HDM-H 读取中，主机以 M2S Req 发送 MemRd，设备在 S2M DRS（Data Response）中返回 MemData。

在两次独立读取实验中均选择 Tag=`0x16`。响应仍可通过该 Tag 找到原请求，但响应内的 **Poison（毒化）标记**告诉主机，其中的数据含有错误。

| 字段或条件 | 正常读取 | 本例媒体错误 |
| --- | --- | --- |
| 行地址 HPA | `0x28_0000_1000` | 同一行 |
| DPA | `0x8_0000_1000` | 同一行 |
| 响应消息 | MemData | MemData |
| Tag | 0x16 | 0x16 |
| Poison | 0 | 1 |
| 处理 | 取得正确行数据 | 不将错误内容作为正常数据使用 |

表中是两次独立的读取示例，而不是改变同一个在途事务的 Tag。实际 CXL.mem 数据响应的 Poison 字段见 [CXL 3.2 §3.3.10（第 161 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=161)。

Poison 保留了一个重要区别：这笔数据响应可能成功穿过互连、与正确的事务关联，但其内容不能视为正常有效的内存值。

主机需要通过适用的处理器与平台机制传播和处理这类错误。可能的结果包括向软件报告内存错误、阻止相关页继续使用、终止受影响的任务，或更严重的错误处置。

CXL 并不规定每台主机一定表现为同一种 CPU 异常或操作系统信号。规范 §12.2.3（[第 1003 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=1003)）说明已知或疑似损坏数据的毒化处理，并区分更严重的 Viral 状态。

### 设备还可以在 CPU 读取之前发现错误吗？

可以。例如设备后台检查或访问过程中发现错误，按照支持的能力记录相关媒体事件及错误位置。

对于支持相应能力的设备，Get Poison List 可查询指定地址范围内已记录的毒化媒体位置。它返回的记录以设备物理地址 DPA 等信息识别错误，而不直接使用应用虚拟地址。

因此，主机需要结合实际内存区域与解码器配置，确定受影响的主机地址和软件对象。General Media / DRAM Event 等事件日志可提供相关类型及定位信息，与毒化列表查询不是同一个机制。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![设备报告毒化行DPA0x8_0000_1000到0x8_0000_103F，按本例解码映射到HPA0x28_0000_1000到0x28_0000_103F，整数w在行内偏移8。操作系统可能隔离其所在的4KiB页。](assets/j05-poison-address-map.svg)](assets/j05-poison-address-map.svg)

<figcaption>从设备错误记录反向定位主机内存资源。64 B 是本例的毒化行，4 KiB 是教学基本页；二者都不是 DCD 的 256 MiB 分配块大小。操作系统的实际处置粒度与错误范围由平台决定。</figcaption>

</figure>

本例中，毒化行起点 DPA `0x8_0000_1000` 加上主机窗口起点 `0x20_0000_0000`，得到 HPA `0x28_0000_1000`。

这条行的 64 B 对应 HPA `0x28_0000_1000`～`0x28_0000_103F`。它位于 HPA `0x28_0000_1000`～`0x28_0000_1FFF` 的 4 KiB 页中。

存在交错或多主机不同地址映射时，应结合设备、请求者、区域及解码配置进行反向定位，不能直接套用本例的加法。

[CXL 3.2 §8.2.10.9.4.1（第 732～734 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=732)定义了毒化列表查询；[第 734 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=734)定义了 64 B 单位及列表状态标记。

特别是，设备报告列表溢出或媒体扫描仍在进行时，返回的列表可能不完整。没有在列表中看到某个地址，并不能在这些条件下证明该位置没有错误。

### 把错误位置隔离，原来的值就恢复了吗？

没有。系统可以不再分配已损坏的位置，也可能从可靠副本、持久日志或其他存储恢复数据，但 Poison 标记本身不会恢复原来的 123。

例如 CXL 的 Clear Poison 在适用条件下使用替换数据写入相应地址。即使毒化标记被清除，也不能据此推断原始用户数据已经被恢复。参见 [CXL 3.2 Table 8-157（第 737 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=737)，其中包含替换的 64 B 数据。

Linux 的 [hwpoison 内存错误处理](https://docs.kernel.org/mm/hwpoison.html)说明了一些平台可以针对报告损坏的页采取隔离或向受影响进程报告错误的措施。并不是所有页类型、任务与硬件错误都能够透明恢复。

如果故障丢失的是唯一的脏副本，例如[设备缓存一致性](j03-cxl-cache-and-coherence.md)中缓存持有了最新值而 DRAM 仍旧，那么后备内存也可能没有正确的最新数据。

一致性协议描述正常运行时怎样保存和移交最新值，不保证在负责组件故障丢失数据后一定能够重建该值。

## 设备报告错误与整个互连失联，有什么区别？ {#containment}

上面的例子假设主机收到了可关联的 MemData，错误信息也能正常传播。可是设备复位、链路失联或交换节点故障时，某些事务可能根本无法取得正常响应。

系统需要分别观察故障所在的位置及影响范围。

| 情形 | 应关注的对象 |
| --- | --- |
| 可恢复的链路传输错误 | 链路纠错、重放与事务是否最终正常完成。 |
| 已知的媒体错误 | 数据可信性、错误地址、隔离及应用恢复。 |
| 设备内部严重错误或协议错误 | 相关 RAS 错误状态、事务终止和故障域。 |
| 设备或路径失联 | 旧映射是否仍然有效、未完成请求的处置、资源能否重新初始化。 |

CXL.io 侧可使用 PCIe AER（Advanced Error Reporting）等机制报告相应错误，CXL.cache/mem 也定义专门的 RAS 错误及状态。根端口或交换端口的特定协议错误可经 PCIe 报告机制上报，但不代表所有媒体 Poison 都必然使用 AER。

例如 [PCIe 链路生命周期](../09-pcie/i05-pcie-link-lifecycle-and-reliability.md)已经说明，链路重新进入可通信状态，不代表原代际事务和设备资源配置一定仍然有效。

如果设备复位导致原访问状态失效，必须按照相应的恢复流程重新确认资源、映射和数据状态。不能因为设备重新枚举成功，就假定之前正在使用的内存可以被应用继续透明访问。

同样，如果共享区域中某个主机失联，也需要通过适用的系统机制处理其访问权限、可能遗留的脏数据以及其他主机等待的事务。具体能恢复到哪一步取决于故障和系统设计。

## 为什么撤回一段容量，不能只修改设备中的分配记录？ {#release-problem}

现在进入独立的正常回收实验。假设内存没有发生错误，H0 已经使用前 48 GiB 动态容量，管理器准备收回刚刚新增的 16 GiB，交给需要扩容的 H1。

H0 可以仍有应用映射这段内存，也可能有系统中的设备对这些页面建立 DMA 访问关系。CPU Cache 和设备端队列中还可能存在与这些地址相关的数据和在途事务。

如果 FM 此时直接将该容量交给 H1，新旧两套使用关系就可能同时影响同一份后备资源。

例如，在抽象的对照中，假设 H0 尚有一笔旧写回等待服务，H1 却已经获得容量并写入了新数据。如果旧写回后来又被错误地接受，就可能破坏新使用者的数据。

实际 CXL 设备应按协议检查访问授权、事务状态与配置；这个反例不是某个真实设备必然允许非法请求，而是说明资源回收必须建立什么安全条件。

[运行时 Buffer 管理](../../compiler-runtime/06-execution-runtime/f03-runtime-buffer-management.md)已经解释相同的基本问题：旧使用者交还空间之前，新使用者不能安全覆盖同一资源。

这里的使用者不仅是某个软件任务，还包括主机页分配器、CPU、设备 DMA、地址翻译及缓存等多个层次。

### 为什么“停止新请求”还不是安全退出？

停止新业务使用只能减少未完成请求。已有的读取可能还要取得数据，已有的写入可能仍在链路或控制器队列中，缓存还可能持有尚未交接的脏行。

此外，停止单个应用并不必然撤销其他软件、设备和内核持有的引用。

因此，安全退出需要一个完整的生命周期：阻止新的业务占用，处理已有使用者，完成必要的数据迁移、映射撤销、在途事务和缓存处理，最后才交还容量。

## 一次正常的 DCD 容量释放，需要哪些参与者协作？ {#graceful-release}

下面继续使用 CXL 3.2 下的 LD-FAM DCD。我们选择普通的协商式释放，不使用 Forced Removal（强制释放）。

FM 可以向设备发出 Initiate Dynamic Capacity Release，要求从 H0 回收一段已分配容量。

设备将相应的 Release Capacity Event Record 放入动态容量事件日志，并按配置通知主机。主机读取事件后，获得请求释放的具体范围。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![FM请求释放新增16GiB，设备发Release Capacity Event给H0；H0停止新业务占用、处理迁移与映射、排空事务和缓存；若仍有无法迁移的页则不完成归还；准备完毕后发Release Dynamic Capacity，设备撤销对应容量授权，完成必要清理，FM验证后才可分配给H1。](assets/j05-release-lifecycle.svg)](assets/j05-release-lifecycle.svg)

<figcaption>选定的正常释放流程及失败分支。主机内部处理表示必须满足的条件，而不是所有 CPU、操作系统和设备都采用完全相同的指令顺序。</figcaption>

</figure>

### 1. 阻止新增业务使用

假设 H0 已将相关区域纳入软件内存管理。收到释放请求后，系统首先需要阻止这部分容量被继续分配给新的使用者。

如果某些软件仍在读写它，应按照相应接口结束这些访问或迁移仍需要的数据。已经开始的任务和维护过程可能还必须完成一些必要的读写，因此不能无条件切断所有物理访问就期望数据迁移成功。

### 2. 让旧映射和访问者退出

为了保留仍然需要的数据，操作系统可以在满足条件时将相关页面迁移到其他内存位置，并撤销旧物理页的访问映射。

还需要处理在对应路径上使用旧地址的 CPU 地址翻译缓存，以及设备 IOMMU、ATS 等翻译及访问状态。具体机制见[地址翻译与失效](../../storage-v2/05-address-translation/e02-tlb-and-invalidation.md)及[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)。

Device DAX 中的用户映射也可能仍被占用，不能仅依据普通页分配器的状态推断所有使用者都已退出。

### 3. 处理在途请求及缓存中的数据

对于已经在途的请求，需要根据平台协议完成或以明确、安全的方式终止，确保它们不会在交接后继续作用于旧区域。

如果某个组件仍持有脏行，需要按该区域的数据保持、迁移或清除要求处理其责任，并完成必要的一致性操作。能够继续访问旧缓存行的权限也必须按相应流程撤销。

例如旧主机仍可命中一条 Cache Line 时，仅禁止它发出新的 CXL.mem 请求并不能证明所有旧访问关系都已消失。

这里的目标不是要求每条脏行无条件写回原 DRAM，而是保证仍需保留的数据已获得正确处理、不再保留能破坏后续使用的旧访问与写回责任。

### 4. 确认下线，再向设备交还容量

CXL 3.2 规定，主机软件必须先使相关容量下线，并完成必要的一致性管理操作，才能发出 **Release Dynamic Capacity** 命令，准确报告已释放的 Extent。

见[规范 §9.13.3 的释放流程（第 847 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=847)及[主机前置条件（第 848 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=848)。

注意，主机也可以在允许的情况下主动释放容量，而不是每次都等待设备发送释放事件。

如果存在不能迁移的页面、仍被固定的 DMA Buffer 或无法完成的使用关系，主机不能把尚未退出的范围当作已归还的容量。

一次释放请求可以只完成其中部分容量，也可以暂时没有可释放的容量。规范允许主机分多次报告实际释放的 Extent；请求回收的 16 GiB 不等于已经完成回收的 16 GiB。

### 5. 设备与管理器确认新归属

设备处理有效的释放命令后，更新相应 Extent 的分配与访问状态。FM 根据实际容量状态及相关管理结果，确认能否重新分配相应资源。

如果容量要交给不同使用者，还需要检查对应的数据隔离和清理策略。不能把所有 Release 命令解释成已经自动擦除了旧内容。

CXL 3.2 的 Initiate Dynamic Capacity Release 提供 Sanitize on Release 选项，用于支持相应能力的设备在释放后清理相关容量；共享资源要考虑最后一个主机完成释放的条件。

参见[规范 Table 7-71（第 386 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=386)。局部容量清理与全设备 Sanitize 的影响范围不同，不应将它们视为同一操作。

只有在旧使用关系已结束、必要的数据处理和访问隔离条件满足之后，才能把该资源交给新的使用者。

## H0 的 64 GiB 地址窗口需要整体删除吗？ {#extent-reuse}

不一定。回到 DCD 的设计：最大潜在容量可以提前建立 decoder 窗口，Extent List 另外描述目前哪些设备容量已经分配给某个主机。

在本例中，H0 原来获得 48 GiB，现在完整释放新增的 16 GiB。

| 状态 | H0 已授予容量 | H0 预留窗口内未授予 | 需要处理的后备容量 |
| --- | ---: | ---: | --- |
| 释放前 | 48 GiB | 16 GiB | 新增的 16 GiB 仍归 H0。 |
| 释放尚未完成 | 取决于实际完成的范围 | 取决于实际完成的范围 | 未退出部分不能用于重新分配。 |
| 正常完整释放后 | 32 GiB | 32 GiB | 已释放 16 GiB 经过必要验证后可再分配。 |

256 MiB 块为本例给定参数。因此完整释放 16 GiB，即归还 64 个块；H0 仍有 128 个块（32 GiB）处于授予状态。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![H0的64GiB预留窗口原先包含48GiB已授予和16GiB未授予；安全释放[32,48)GiB后H0实际拥有32GiB，新增16GiB完成归还和必要清理后另行向H1授予并建立合法映射。](assets/j05-extent-reallocation.svg)](assets/j05-extent-reallocation.svg)

<figcaption>这是一次独占容量的资源交接。H0 可以继续保留用于潜在容量的解码窗口，但其对已释放范围不再具有有效授予。H1 接入同一后备容量时可以使用自己的 HPA 和 DPA 映射。</figcaption>

</figure>

DCD 即使仍有 decoder 匹配原 HPA，也需检查 DPA 是否仍处于当前授权范围。按 CXL 3.2 §9.13.3（[第 846 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=846)），未授予 DPA 的写入应被丢弃并返回相应 NDR，读取按地址译码错误规则处理。

[Table 8-27（第 567 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=567)区分是否启用译码错误 Poison 等条件，不能假定所有失效访问都以 Poison 表示。未启用该 Poison 选项时，特定错误读取可返回全 1 数据；这些译码错误结果不能视为成功读取的正常值。该检查只作用于实际到达设备的请求，仍不能替代主机本地 Cache 的退出处理。

不要将重新分配给 H1 理解为只需让 H1 使用与 H0 相同的地址数字。对于 LD-FAM，每个逻辑设备具有自己的 DPA 空间；物理后备资源如何转交，由设备实现及新的分配配置决定。

若使用的是 CXL 2.0 SLD 或 MLD 绑定回收，可能还涉及整个设备或逻辑设备的移除、解绑和重新枚举。它不同于保持潜在动态容量窗口并撤销某些 Extent。

### 如果管理器必须强制收回容量呢？

CXL 还定义了 Forced Removal。在强制释放过程中，设备可以立即禁止主机对对应容量的访问，并报告 Forced Capacity Release Event，不等待主机完成正常的释放命令。

这是另一种异常或管理策略路径。不能据此推断主机的旧任务已经顺利结束、所有需要保留的数据已经迁移、缓存状态已通过正常流程交接，或者应用没有观察到错误。

如果事件日志溢出，主机还需依据规范重新获取相应容量列表，以同步实际的授予状态。具体见 [CXL 3.2 §9.13.3（第 848 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=848)。

因此，强制撤权与优雅结束旧使用者不是同一个结果。后续归属和错误恢复需要考虑旧请求及数据的处置、隔离和必要的清理条件。

## Linux 中看到 CXL 设备，为什么不能判断所有容量都能收回？ {#linux-lifecycle}

回顾[内存扩展的配置过程](j02-cxl-memory-access-and-hdm-decoder.md)。从设备发现，到应用可用内存，还存在多个软件和硬件对象。

| 对象或状态 | 主要含义 |
| --- | --- |
| Memdev | 已发现的设备及相应容量、管理能力。 |
| Decoder / Region | 定义地址范围、目标以及实际内存区域的组织。 |
| Dynamic Extent | 动态容量系统中已授予的设备容量范围。 |
| Device DAX | 按适用接口映射供显式使用的设备内存区域。 |
| System RAM | 已接入内核物理页管理、满足相应分配条件的内存。 |

Linux 的 CXL、DAX、memory-hotplug 等组件分别承担这些角色。当然，DCD 的具体访问及管理接口还需要核查实际内核版本和平台支持，不能要求所有内核都以完全相同的对象操作它。

例如 [Linux DAX Driver Operation](https://docs.kernel.org/driver-api/cxl/linux/dax-driver.html)说明，CXL 内存可作为 Device DAX 提供给应用，也可在适用配置中经 dax_kmem 和内存热插拔接入页分配器。

### 进入 System RAM 后，能够随时下线吗？

不一定。即使内存已经上线，某些页可能因长期固定、设备引用或其他原因无法迁移，导致相关内存块无法正常下线。

Linux 的 [Memory Hot(Un)Plug](https://docs.kernel.org/6.16/admin-guide/mm/memory-hotplug.html)说明了下线和迁移的限制。Linux 的 [CXL Memory Hotplug](https://docs.kernel.org/driver-api/cxl/linux/memory-hotplug.html)说明了两种重要的内存区配置：

- ZONE_NORMAL：可用于较广泛的内核和应用分配，但未来可能无法安全热移除。
- ZONE_MOVABLE：主要用于可迁移分配，从而尽量保留未来热移除的可能性，但并不保证任何时刻都能下线。

热插拔的 Memory Block Size 是操作系统的管理粒度，不等于 CXL.mem 的 64 B 行，也不一定等于 DCD 的 256 MiB Region Block Size。

所以若系统设计目标是经常调整内存容量，应在资源接入时考虑以后怎样释放，而不是只在需要缩容时才发现无法迁移。

### 内存加入 NUMA 节点，有什么意义？

NUMA 节点帮助软件识别不同处理器与内存资源的访问关系，进而应用相应的分配和迁移策略。

CXL 扩展内存常具有不同于本地 DRAM 的距离、带宽和服务特性。实际拓扑、节点归属、内存策略和 Zone 设置决定了应用何时使用这部分容量。

但 NUMA 归属不等于 CXL 资源已经绑定完成，也不意味着节点中所有内存都可安全回收。参见[多通道与 NUMA](../../storage-v2/10-system-integration/j02-multichannel-and-numa.md)及 [Linux CXL Page Allocator](https://docs.kernel.org/driver-api/cxl/allocation/page-allocator.html)。

## 数据已经可被读取，是否意味着故障后能够恢复？ {#persistence}

本篇一直使用易失性 DRAM。它可以提供容量、普通内存访问语义以及适用的一致性机制，但这不表示其内容断电后能够保持。

回顾[设备缓存和一致性](j03-cxl-cache-and-coherence.md)：设备可以持有最新的脏数据，而后备 DRAM 仍为旧值。即使另一消费者可以通过一致性机制取得最新数据，节点失效后该数据仍然可能丢失。

现在考虑一个独立的扩展例子：设备使用具有持久能力的存储介质。若系统希望一笔修改在设备重启后仍可恢复，需要把数据推进到指定的**持久化域（Persistence Domain）**。

持久化域是系统保证在规定故障或重启条件下能够保留数据的范围。它可能包含某些受保护的缓冲，而不一定只有最终存储介质；具体由平台和设备定义。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![从CPU Store、缓存中对其他消费者可见，到写回及互连或设备侧事务确认，再到数据进入平台定义的持久化域，是不同的事件；易失DRAM并不因此具有断电保持能力。](assets/j05-visibility-persistence.svg)](assets/j05-visibility-persistence.svg)

<figcaption>独立的持久内存示例。各层的箭头表示可能的数据推进过程，并不规定所有平台中事件的固定时间顺序。持久域内是否包含受保护缓冲，需要依据平台定义。</figcaption>

</figure>

因此，至少需要区别如下几个事件：

| 事件 | 不能直接推断的保证 |
| --- | --- |
| Store 被 CPU 接纳或完成 | 数据已经离开主机缓存。 |
| 一致性机制使其他消费者可读 | 数据已经进入断电保护范围。 |
| 事务传输或设备侧完成 | 任意中间队列都属于持久化域。 |
| 数据按契约进入持久化域 | 整个应用事务具备崩溃一致性。 |

相关写回、顺序保证与持久化操作由处理器、平台及持久介质访问契约共同确定。即使某个缓存行已持久，也不能因此认为多行数据的原子更新或应用恢复协议已经完成。

### CXL 的 Global Persistent Flush 起什么作用？

CXL 定义了 GPF（Global Persistent Flush，全局持久刷新），用于在相应场景中将缓存及内存缓冲的数据推进到持久化域，例如系统预知即将发生非正常关机。

在 CXL 3.2 §9.8 的基本两阶段流程中，第一阶段停止注入新的 CXL.cache 事务（必要写回除外），并处理主机及设备缓存写回；满足主机协调的阶段屏障后，第二阶段让持久内存设备刷新本地写缓冲至持久化域。已经进入路径的事务仍需按协议推进。

这可以避免设备仍不断收到新的数据，却同时尝试完成最终的持久刷新。具体配置、例外和平台事件触发机制见[规范第 807～809 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=807)。

对于持久内存设备，规范还定义了相关写缓冲和异常关机处理。例如[第 718 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=718)规定持久区域已在链路上完成但仍位于设备易失缓冲的写入，需要按适用的复位、GPF Phase 2 或意外断电流程处理。

阶段成功、超时或能量不足的具体后果依赖设备与系统契约（参见[规范第 810 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=810)），不能仅以某个响应推断所有数据已真正写入介质。

GPF 不是每一笔普通 Store 的必经事务，也不能将易失 DRAM 变成持久介质。它需要对应系统具有受支持的持久内存、平台协调及适用故障条件下的完成保障。

## 回到整个 CXL 内存互连的问题 {#summary}

本专题从扩展容量的内存访问语义开始，逐步跟踪了地址、数据、缓存权限、设备与主机之间的资源分配关系。

最终需要为一段内存同时确认以下几个问题：

- **数据在哪里？** 地址映射、互连路由和设备控制器是否能正确找到相应资源？
- **数据是否可信？** 链路、媒体保护及错误报告能否区分正常值和损坏内容？
- **谁有权使用数据？** 缓存副本、一致性域与软件访问授权是否仍然成立？
- **什么时候可以交给下一位使用者？** 旧任务、映射、缓存责任及在途事务是否已经按规定退出？
- **故障后能否恢复？** 最新数据是否仍然存在，在适用情况下是否已经满足持久化与应用恢复契约？

CXL 将内存容量扩展到更灵活的物理连接和资源组织中，而正确性仍来自每一层都满足自己的访问、权限、事务及资源管理约束。

[返回系统级内存互连（CXL）导读](README.md) · [上一篇：内存扩展设备怎样从专属容量变成共享资源池？](j04-cxl-memory-pooling-and-fabric.md)

## 参考资料

- [CXL Consortium：Compute Express Link Specification, Revision 3.2](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf)，§3.3.10、§7.6.7.6.6、§8.2.10.9.4、§9.8、§9.13.3、Chapter 12。
- [Linux Kernel：CXL Memory Hotplug](https://docs.kernel.org/driver-api/cxl/linux/memory-hotplug.html)、[DAX Driver Operation](https://docs.kernel.org/driver-api/cxl/linux/dax-driver.html)、[Page Allocator](https://docs.kernel.org/driver-api/cxl/allocation/page-allocator.html)。
- [Linux Kernel：Memory Hot(Un)Plug](https://docs.kernel.org/6.16/admin-guide/mm/memory-hotplug.html)；[hwpoison](https://docs.kernel.org/mm/hwpoison.html)。
- [既有 Wiki：内存错误与生命周期](../../interconnect/COHERENCE/05-performance-reliability/memory-errors-and-lifecycle.md)、[Linux CXL Region 与内存接入](../../interconnect/COHERENCE/04-cxl/cxl-linux-regions-and-memory.md)。
