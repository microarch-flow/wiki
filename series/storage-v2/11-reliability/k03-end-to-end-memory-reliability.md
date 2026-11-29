# 存储系统报告了错误，怎样确定哪些数据仍然可以使用？

处理器向内存发出一笔读取请求。数据已经送回，但控制器报告其中有不可纠正的错误。处理器能不能继续使用其余数据？出错的位置是否需要永久停止使用？还有没有办法恢复原来的值？

前两篇已经说明，ECC 可以在一定范围内纠正读出的码字，后台巡检可以减少阵列中错误的积累，测试与冗余资源还可以帮助发现和替换有缺陷的存储资源。

这一次，我们把同一个码字放进完整的存储访问路径，观察不同位置的错误怎样影响最终结果。

## 一份数据经过多层电路时，谁负责检查它？ {#protection-path}

回忆[上一篇](k02-scrubbing-testing-and-repair.md)的算例。逻辑字地址 5 要保存的数据为 1011，用八位 SECDED 码字 01100110 表示。

现在不再把存储器视为一个整体。假设编码和解码逻辑在内存控制器中，数据还需要经过器件接口才能到达实际存储阵列。

写入时，控制器生成系统码字，并将它交给存储器件。读取时，器件取出相应内容，经外部数据通路返回控制器，再由控制器检查系统码字。

器件也可以在自己的内部，为收到的数字信息另外生成校验位。这样，即使没有跨出器件，也能在内部发现并纠正一定范围的错误。

### 器件内部已经有 ECC，为什么控制器还可能需要 ECC？

假设器件内部检查成功，向外输出了正确的系统码字 01100110。本例未启用能在系统 ECC 之前处理这次错误的外部传输保护。但在从器件到控制器的外部数据通路上，第 6 位变成了 0。

控制器收到的是 01100010。器件内部的 ECC 已经完成检查，无法再纠正发生在其外部通路上的这次错误。

如果控制器收到的系统码字满足[单错纠正的前提](k01-error-detection-and-correction.md#secded)，就可以恢复正确的 01100110，再向处理器交付数据 1011。

<figure class="micro-diagram" style="max-width:460px; margin:1.2rem auto" markdown="1">

[![控制器生成系统码字01100110，器件内部采用独立校验，读取时器件输出正确系统码字。外部数据通路的位置6发生翻转，控制器收到01100010，经系统ECC纠正后交付1011。](assets/k03-protection-path.svg){: style="min-width:0"}](assets/k03-protection-path.svg)

<figcaption>教学路径只表示各次编码和检查的相对位置，不表示真实 DRAM 的内部码字布局、位宽或校验模式。</figcaption>

</figure>

芯片内部的纠错通常称为 **On-die ECC**，由芯片自身的存储及外围电路实施。控制器生成和检查、覆盖外部存储路径上指定数据的 ECC，这里称为系统级 ECC。

例如 [Micron 的 DDR5 新特性白皮书](https://tw.micron.com/content/dam/micron/global/public/products/white-paper/ddr5-new-features-white-paper.pdf)描述了一种 128 bit 数据加 8 bit 内部校验信息的机制。

这 136 bit 组成器件内部的码字，读取时在输出数据之前进行单错纠正。它不提供第一篇所讲的完整 SECDED 双错检测保证，也不能自动覆盖器件外部的数据传输。

而在 [AMD Zynq UltraScale+ 的 DRAM 系统 ECC 实现](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Error-Correcting-Code)中，控制器按配置的一组 32 或 64 bit 数据生成、检查校验信息，保护数据通路，不覆盖命令和地址通路。

内部码字与系统码字可以具有不同的大小、组成、物理分布和纠错能力。因此，不能简单把两层的纠错位数相加，作为系统能够纠正的错误数。

### 如果问题不是 bit 翻转，而是读取了错误的地址呢？

仍然请求逻辑地址 5，但假设地址传输发生错误，器件选中了另一个位置。那个位置中也可能存有一个完整的合法码字。

例如地址 6 保存数据 1111，它的系统码字为 11111111。即使这个码字经过各级检查都没有发现错误，仍然不是本次应该交付的 1011。

为什么会这样？此前的系统 ECC 校验位只从数据生成，不包含它应当对应的地址。检查只能判断码字是否满足校验关系，无法确认选中了哪个位置。

所以，除了数据，还需要根据实际系统设计检查命令、地址和响应关联关系。

例如部分 DDR 系统可以采用命令与地址奇偶校验（Command/Address Parity），检测被覆盖字段上的错误。[AMD PG456 的 Address Parity](https://docs.amd.com/r/en-US/pg456-integrated-mc/Address-Parity)描述了 DDR5 RDIMM 的 RCD 接收命令与地址时的校验。

但这种机制不能自动发现所有译码故障或生成校验之前已经出现的地址错误，也不能推导出所有出错命令都能重试成功。

### 接口上的 CRC 又解决什么问题？

假设接口采用 CRC 检查数据传输。发送方根据当时要发送的数据生成校验信息，接收方根据收到的内容检查。

若检测到不匹配，而且协议允许重放、发送方仍持有可重发的信息，就可能通过再次发送完成交付。这个过程不需要从校验位直接推断原来的每个数据 bit。

但如果发送方提供的内容本来已经错误，只是给错误值重新生成了匹配的校验信息，接收方仍可能检查通过。重发同一份错误数据也不能找回正确值。

不同接口的保护方向和对象并不相同。例如 [Micron 的 DDR4/DDR5 功能对照表](https://www.micron.com/products/memory/dram-components/ddr5-sdram)列出了 DDR4 的写 CRC 和 DDR5 的读写 CRC 支持。

对这样的 DDR 数据 CRC，写方向由控制器生成、器件检查；读方向由器件生成、控制器检查。只有实际配置启用了相关功能，才具有相应的传输保护。并非所有 DDR 访问都会执行读 CRC，也不能仅凭 CRC 的存在断定接口具备自动重放能力。

关于有重放能力的接口怎样保留、确认和再次发送数据，见[跨芯粒链路出错后怎样检测和重放？](../../interconnect/D2D/03-system-design/link-reliability.md)。

至此，我们可以把每一层提供的保护用几个问题描述清楚。

| 机制 | 主要观察对象和边界 |
| --- | --- |
| 器件内部 ECC | 器件内部定义的码字 |
| 接口数据 CRC | 所启用方向中规定的传输字段 |
| 命令与地址校验 | 被纳入校验关系的命令和地址字段 |
| 系统级 ECC | 系统编码端至解码端之间规定的系统码字 |
| 请求和响应跟踪 | 响应对应哪一笔请求、如何结束及状态是否有效 |

对于一条真正的端到端路径，还要注意编码之前、解码之后以及不同保护层之间是否存在尚未覆盖的环节。检查通过只表示当前检查没有发现错误，不等于数据身份、版本和全部物理状态都已被验证。

## 如果存储器报告错误，返回的值还能用吗？ {#error-reporting}

回到逻辑地址 5。假设系统码字 01100110 中的位置 3 和位置 6 都发生了错误，控制器读出 01000010。

按照第一篇的三个分组检查关系，综合值为 101，总偶校验通过。在最多两位出错的假设下，可以确定这组码字存在双错，但不能确定原来的数据是什么。

这时即使数据线上已经出现某组 bit，控制器也不能像正常读取一样，把这些 bit 交给依赖原值的计算。

### 错误事件应该包含哪些信息？

为了让后续处理者采取不同的动作，至少要能够区分这次检查是否在自身能力内成功恢复了数据。

| 检查结果 | 含义及本层职责 |
| --- | --- |
| 未发现错误 | 在该检查范围内未报告错误 |
| CE（Corrected Error / Correctable Error） | 报告已纠正或可纠正错误；数据能否交付要结合该次纠正和接口状态 |
| UE（Uncorrectable Error） | 当前机制报告存在不能纠正的错误，不能把未恢复的数据作为正确结果 |

这些是常见的错误分类，具体命名、状态位及交付语义由设备定义。CE 不等于阵列已经修复，UE 也不意味着整个系统必然停止。

报告还需要让处理者知道本次错误影响的范围：例如观察到错误的地址、保护粒度、报告来源、访问类型和错误状态。器件可能同时提供校验综合值和累计计数。

假设控制器报告“逻辑字地址 5，系统 ECC 检测到不可纠正错误”。这说明与地址 5 的读取关联的数据无法通过本层纠错恢复，但不保证实际选中的物理位置就是地址 5 原本对应的位置。

但错误可能发生在阵列、外部通路或检查范围内的其他电路。报告者不一定是故障源，报告地址也不必然能指出具体坏掉的单元。

还要注意，持续性故障可能在多次读取时重复产生 CE；器件内部纠正的某些错误也不一定逐次报告到主机。因此，CE 计数不能直接当作坏单元数或全部物理错误数。

有些 DDR5 器件支持内部错误检查与清理（Error Check Scrub，ECS）以及相关错误统计。这些信息有助于观察介质状态，但不等同于控制器对每次读请求的系统 ECC 检查结果。

例如 [Linux EDAC](https://docs.kernel.org/next/driver-api/edac.html) 将已纠正、未纠正、延迟处理和不可恢复的严重错误等事件分开，使后续管理软件能够根据事件性质采取不同措施。

### 如果错误数据还需要经过几级缓冲呢？

设控制器发现错误，但返回接口需要保持约定的数据传输和完成行为。此时可能仍有 bit 随响应返回，甚至暂存在接收方的数据缓冲中。

一种系统设计方法是让数据同时携带错误状态，或者附带表示已知不可信的标记。后续接收者必须尊重这一状态，不能只检查数据是否已经到达。

例如 AXI 的读数据通道提供 RRESP，表示读传输的响应状态。读突发可以包含错误响应，发起者应根据接口规则处理，而不是将最后一拍收到等同于读取成功。[AXI Response 与错误路径](../../interconnect/BUS/03-on-chip-protocol-families/axi-response-error-path.md)

一些系统把已知错误的数据标记为 **Poison**。标记可以在支持的路径上随数据传递，使后续使用者知道这份数据不能作为正常结果使用。

[CXL 3.1 的 RAS 白皮书](https://computeexpresslink.org/wp-content/uploads/2024/08/An-Overview-of-RAS-for-Compute-Express-Link-3.1-Whitepaper.pdf)给出了这种场景：内存设备将带有错误标记的数据交给主机，CPU 消费该数据时触发相应错误处理。

若返回的数据先进入缓存，真实消费可能发生在稍后。标记和独立的错误事件使系统有机会延迟处理或提前隔离，而不是继续将已知坏数据当作正常值传播。

Poison 的具体传播、报告及清除规则由协议和系统决定。清除错误标记本身不会产生原来缺失的数据。

## 一个码字出错，为什么可能需要隔离更大的区域？ {#error-granularities}

### 错误保护范围与请求范围是同一个概念吗？

此前只访问逻辑字地址 5。现在假设请求者一次读取逻辑字地址 4、5、6、7 对应的四个字，每个字独立使用一个八位码字保护。

假定只有地址 5 的码字发生双错，控制器报告该字 UE，其他三个码字的检查均未报告错误。

<figure class="micro-diagram" style="max-width:460px; margin:1.2rem auto" markdown="1">

[![教学请求读取地址4、5、6、7的四个字，地址5的码字01000010发生双错，其余检查未报告错误。请求按完整交付契约失败；若管理粒度为同一页，则可能隔离含四个字的整个区域。](assets/k03-error-granularities.svg){: style="min-width:0"}](assets/k03-error-granularities.svg)

<figcaption>教学例子把四个字视为一个受管页区域，并假设读取请求要求完整交付。这不是现实系统的页大小或通用响应格式。</figcaption>

</figure>

对于这个假设的系统，地址 5 对应的码字无法恢复。其他三个字是否能够单独使用，还要看实际访问契约是否允许分开交付有效结果。

如果接口规定整笔请求要么交付完整有效数据，要么报告失败，那么这笔请求不能成功结束。不能从一个失败的响应中自行选取看起来正常的部分，当作已成功读取的值。

这不表示地址 4、6、7 都发生了错误。若故障确实局限在字 5，系统仍可能通过其他符合契约的访问取得其余数据。

### 为什么操作系统可能不再使用整个物理页？

回顾[地址空间与页表](../05-address-translation/e01-address-spaces-and-page-tables.md)。操作系统通常按页管理一组连续的地址，而不是单独为每一个 bit 或 ECC 码字建立资源分配记录。

例如，在一个采用 64 bit 数据 ECC 码字、64 B 读块和 4 KiB 页的教学组织中：

| 粒度 | 该例中的有效数据范围 |
| --- | --- |
| 一组独立保护的码字 | 8 B，不含校验位 |
| 一笔完整的 64 B 读取 | 8 个码字 |
| 一个 4 KiB 物理页 | 64 个 64 B 块，共 512 个码字 |

如果某个码字报告不可纠正错误，系统可能需要对它所在的物理页采取隔离措施，以防后续请求再次使用该区域。这称为页下线或页退休（Page Offlining / Retirement）。

[Linux 的 hwpoison 机制](https://docs.kernel.org/mm/hwpoison.html)可以针对平台报告的受损物理页进行处理，避免继续分配受影响资源。应用在某些情况下会收到 SIGBUS 等通知，具体取决于平台和恢复条件。

隔离 4 KiB 物理页并不意味着其中 512 个码字全部发生了错误。只是资源管理粒度比独立纠错的粒度大。

系统也可能根据反复报告的可纠正错误预防性地退出一页容量，以减少未来发生不可纠正错误的可能性。例如 Linux 的 [soft-offline 说明](https://docs.kernel.org/next/admin-guide/sysctl/vm.html#enable-soft-offline)描述了针对可纠正错误页的迁移。触发条件取决于平台策略和诊断信息，没有通用的 CE 次数阈值。

页下线也不等于恢复原内容。系统需要阻止该区域被继续分配或访问，并按平台规则处理已有的页表映射、CPU 缓存、DMA 和在途事务。

能够确认有效的数据可能迁往其他健康区域；已经丢失的内容不能假定迁移成功。若无法完成安全隔离或恢复，可能需要终止受影响任务，甚至停止系统。关于共享容量退出的约束，参见[内存错误、复位与容量移除](../../interconnect/COHERENCE/05-performance-reliability/memory-errors-and-lifecycle.md)。

页退休使受影响资源不再用于后续分配；重映射则可以在替代资源可用时改变逻辑地址对应的物理位置。与[上一篇的冗余修复](k02-scrubbing-testing-and-repair.md#redundancy-repair)一样，两者都不会自动恢复已丢失的原数据。

### 故障可能同时影响哪些资源？

如果问题来自某一个存储单元，错误可能局限在少数数据位。但如果是共享字线、整个器件、接口数据通路或控制器发生故障，影响范围可能大得多。

具有共同失效原因、可能被同一故障影响的资源范围，可以视为一个**故障域（Fault Domain）**。

例如，[DDR4 的通道组织](../06-dram/f06-dram-interface-families.md)中，多个 DRAM 器件并行提供数据。构造一个加入额外校验位的教学接口：九颗 x8 器件共同提供一个 72 bit 码字，其中 64 bit 为有效数据。

<figure class="micro-diagram" style="max-width:460px; margin:1.2rem auto" markdown="1">

[![九颗x8器件共同提供72位教学码字，其中一颗器件故障可能影响该码字中的8位。单错纠正双错检测并不等于可以恢复整颗器件的故障。](assets/k03-chip-fault-domain.svg){: style="min-width:0"}](assets/k03-chip-fault-domain.svg)

<figcaption>假设这一次并行传输的 72 位属于同一系统码字。真实 ECC 组织可以跨多次传输分组，数据位与器件的映射由系统设计决定。</figcaption>

</figure>

若其中一颗器件发生故障，它负责提供的八个 bit 都可能受到影响。虽然它们属于一个器件故障，却不一定只是一个 bit 错误，可能直接超出 SECDED 的保证范围。

因此，保护粒度、访问粒度、报告粒度、管理粒度和实际故障域并不相同。报告粒度是硬件能在错误事件中标明的范围；系统仍需判断是否还有其他地址或共享资源受到影响。

若无法确定故障范围，不能仅凭一个错误地址就认为隔离一个页之后，其他所有容量都已经恢复可靠服务。

<details markdown="1">
<summary>补充：怎样设计能承受更大范围故障的 ECC？</summary>

一种设计方向是考虑数据位与物理器件之间的映射。例如通过交错，使同一物理故障产生的多个错误分布到不同的保护码字中。

也可以采用适合由多个 bit 组成的符号进行纠错的编码，让纠错能力与器件故障形态相匹配。Chipkill 等系统级保护方案面向包括某些整颗存储器件故障在内的失效目标。例如 AMD AMDC 白皮书讨论了第二代 EPYC 在 x4 ECC DIMM 配置下的单器件纠错能力。

但方案名称不能直接说明能承受哪一种故障。需要同时看编码、码字布局、器件宽度、错误数量及系统的具体保证。

</details>

## 已经隔离的存储资源中，数据还能怎样恢复？ {#recovery}

### 如果另一份数据检查通过，就能直接用它恢复吗？

回到最初的数据 1011。上一篇曾将 D2 修改为 1，得到新的数据 1111。现在假设这次正常写入已经按系统约定完成，后续应该读取新版本。

如果出错的是一个干净缓存副本，并且系统能够确认下级存储仍保存正确的所需版本，就可能在协议允许的情况下丢弃坏副本并重新填充。

但如果采用写回 Cache，最新数据可能只保存在一个尚未写回的脏缓存行中，下一级存储仍保存旧版本 1011。这种状态见[Cache 的写入与写回责任](../04-cache/d02-cache-write-policies.md)。

假设这个唯一保存 1111 的副本发生了不可纠正错误，或者所在设备失效而无法读取。下级存储中的 1011 仍然能够通过所有校验检查。

可以将 1011 当作 1111 恢复吗？不可以。ECC 并没有保存数据版本之间的关系；旧版本的码字合法，并不能证明它是当前需要的值。

<figure class="micro-diagram" style="max-width:460px; margin:1.2rem auto" markdown="1">

[![数据从1011合法更新为1111。若唯一最新副本不可用，旧备份1011即使校验通过也无法透明恢复1111；若存在另一份可确认有效的最新副本1111，则可按恢复规则写入健康资源。](assets/k03-recovery-versions.svg){: style="min-width:0"}](assets/k03-recovery-versions.svg)

<figcaption>两种恢复情况独立比较。最新版本、正确内容与可访问的健康资源都是恢复所需的条件。</figcaption>

</figure>

如果还存在另一份可确认正确、具有所需版本的副本，就可以在隔离故障、停止相关并发更新、确定恢复版本后，把它写入健康资源，再按系统规则恢复地址映射与数据访问。

这也是内存镜像（Memory Mirroring）的基本思想：维护可供故障切换的另一份数据。例如 [Intel S2600GZ/GL 的 Channel Mirroring Mode](https://cdrdv2-public.intel.com/840669/s2600gzgl_tps_r2_4.pdf) 描述了镜像通道在一侧报告不可纠正错误后使用另一侧继续服务的模式。

内存通道镜像只保护已经按规则写入镜像范围的内容。尚未写回的唯一脏缓存行不会因此拥有最新数据的副本。

镜像需要为同一份有效数据提供额外容量，并承担更新和检查的开销。如果两份副本都被同一个故障影响，则未必还有有效数据可用。

所以，副本的数量以及它们所在的故障域都很重要。正常的缓存一致性负责协调同址共享副本和修改的可见性；跨地址访问顺序还需遵循相应内存模型和同步规则。这些都不自动提供能够承受故障的独立副本。

### 如果没有最新副本，是否还有其他恢复方法？

某些数据可以从其他仍有效的信息重新得到。例如，推理芯片中的只读模型权重可以从经验证的原始模型文件重新加载；尚未交付的计算结果可能从仍有效的输入重新计算。

但重新执行需要满足任务的语义。如果任务已经产生外部副作用，或者所需的输入和状态已经丢失，就不能简单地将所有请求重新执行一遍。

对加速器任务，还需要确认失败的任务和设备访问已按约定结束，才能回收或重新使用受影响的缓冲区。这与[设备完成与异常处理](../../compiler-runtime/05-device-driver/e04-completion-and-error-handling.md)中的资源生命周期有关。

对于非易失性存储，系统还需要确认恢复时使用哪一版数据和地址映射。NAND 的[读取重试](../08-nonvolatile-media/h04-nand-multilevel-and-endurance.md#read-retry-ecc-refresh)可以改变感测条件并重新读取，而非仅重发旧读出值。重试、纠错和异地重写可以配合维护数据，但仍需遵循设备的写擦和映射规则。

在[SSD 的异地更新过程](../09-nonvolatile-storage/i02-ftl-and-out-of-place-write.md#mapping-update)中，旧物理页可能仍然存在，新版本由当前映射确定。旧页读取得到一个合法码字，不代表它可以代替新版本。

若 [SSD 回收旧块](../09-nonvolatile-storage/i03-garbage-collection-and-write-amplification.md#garbage-collection)时不能取得仍需保留的数据，就不能把这次搬迁当作成功，再直接擦除承载这些数据的旧块。

[OCP HBF v0.7 规范](https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/)的 11.5.1 节也区分了不可纠正、重试和容量不可用等读取状态。针对部分不可纠正错误，规范建议主机利用备份，并按相应粒度刷新数据。

若设备报告一段容量因故障不可用，主机需要停止使用该范围。具体刷新、重映射和重写约束取决于设备规范；不能仅凭一种错误状态推导所有 HBF 的恢复方法。

如果要求掉电后恢复，数据及相关元数据还必须满足系统的持久化规则。ECC 通过、普通访问完成和掉电后新版本仍然有效，是不同的保证。详见[SSD 的持久化语义与掉电恢复](../09-nonvolatile-storage/i04-persistence-and-recovery.md)。

系统也可以按约定回滚到某个有效的历史版本。但这是明确的恢复策略，不能称为透明找回了已经丢失的最新值。

## 回到最初的问题

一笔读取即使已经返回 bit，也不一定已经提供了一份能使用的数据。存储系统还要结合错误状态、请求范围、故障范围及可恢复版本作出判断。

| 遇到的情况 | 应当确认什么 |
| --- | --- |
| 本层纠错成功 | 本次结果是否可交付，错误是否还需要维护 |
| 传输校验失败 | 是否存在可重放的数据及有效的重试规则 |
| 检测到不可纠正错误 | 影响范围、错误传播与上报方式 |
| 存储资源需隔离 | 隔离粒度、已有访问者、共享故障域 |
| 需要恢复原数据 | 是否存在正确的所需版本、副本或重算依据 |

可靠性不只是让一份数据更难出错。当错误真的发生时，还需要让系统知道哪些结果不能使用、哪些资源应停止服务、可恢复的内容怎样回到正常的访问路径。

这些能力通常属于系统的 RAS（Reliability、Availability、Serviceability，可靠性、可用性与可维护性）设计。继续研究维护流量、访问延迟和资源开销，可进入[性能分析、建模与设计权衡](../12-performance/README.md)。

## 参考资料

- [Micron，DDR5 New Features 白皮书](https://tw.micron.com/content/dam/micron/global/public/products/white-paper/ddr5-new-features-white-paper.pdf)，On-Die ECC：内部 128+8 bit 单错纠正、系统级保护及内部错误检查统计。
- [Micron，DDR5 DRAM 产品页](https://www.micron.com/products/memory/dram-components/ddr5-sdram)：DDR4/DDR5 读写 CRC 功能对照。
- [AMD UG1085，Error Correcting Code](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/Error-Correcting-Code)：系统 ECC 的数据保护范围与命令、地址通路边界。
- [AMD PG456，Address Parity](https://docs.amd.com/r/en-US/pg456-integrated-mc/Address-Parity)：DDR5 RDIMM 的 RCD 命令地址校验和处理条件。
- [Linux Kernel，EDAC Devices](https://docs.kernel.org/next/driver-api/edac.html)：内存错误分类、器件宽度和错误报告。
- [Linux Kernel，hwpoison](https://docs.kernel.org/mm/hwpoison.html)：物理页错误处理和应用通知。
- [CXL Consortium，An Overview of RAS for CXL 3.1，CPU Consumption of Poisoned Data](https://computeexpresslink.org/wp-content/uploads/2024/08/An-Overview-of-RAS-for-Compute-Express-Link-3.1-Whitepaper.pdf)：错误事件、Poison 传播、消费及页下线。
- [Intel Server Board S2600GZ/GL Technical Product Specification，Channel Mirroring Mode](https://cdrdv2-public.intel.com/840669/s2600gzgl_tps_r2_4.pdf)：一种真实内存镜像及失效切换实现。
- [AMD，Advanced Memory Device Correction (AMDC) for Servers](https://www.amd.com/content/dam/amd/en/documents/epyc-business-docs/white-papers/advanced-memory-device-correction.pdf)：特定 x4 ECC DIMM 组织的单器件纠错能力。
- [OCP，High Bandwidth Flash Specification v0.7.0，§11.5.1](https://www.opencompute.org/documents/ocp-hbf-architecture-specification-v0-7-0-final-pdf/)：读取错误、备份恢复、刷新及容量退出的部分设备契约。
