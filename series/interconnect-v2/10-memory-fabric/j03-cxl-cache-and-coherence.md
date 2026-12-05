# 设备缓存主机内存时，怎样保证数据副本一致？

在[CXL 的三种访问协议](j01-cxl-io-cache-mem-semantics.md)中，我们考虑了这样一个需求：加速器 A 希望直接读取并缓存主机 H 的数据，而不是每次都发起一次 DMA。

假设主机中有一个 4 B 整数 y，地址为 `0x1008`，初值为 7。A 第一次取得 y 以后，将它保存在自己的 Cache 中。

此时 CPU 把 y 改成 8，A 怎样知道自己缓存的 7 已经不能使用？反过来，如果 A 把 y 改成 9，却还没有写回主机 DRAM，CPU 又怎样取得正确的值？

这篇文章沿这一个整数的变化，观察 CXL.cache 的真实请求、数据、授权、探查与响应，最后回到 CXL.mem，说明设备内存的不同一致性模式。

## 为什么设备长期缓存主机数据，会引入新的责任？ {#device-cache}

继续使用主机 H 的 64 GiB 本地 DRAM。为了单独观察设备缓存主机数据的行为，这里引入一个支持 CXL.io 和 CXL.cache 的 Type 1 加速器 A，不要求它向主机提供额外内存。

本例的 y 位于主机 DRAM，属于 HPA `0x1000`～`0x103F` 的 64 B 缓存行。它占其中的第 8～11 字节。其余字节保持不变。

假设 CPU 内有一个核心 C，主机具有协调这些缓存副本的逻辑角色 HA（Home Agent）。设备 A 内部也有自己的缓存一致性管理逻辑。

[缓存一致性的共同基础](../07-coherent-interconnect/g01-coherence-invariants.md)说明，同一个物理位置可以有多个缓存副本，但必须限制同时可使用的读取和写入权限，并保证新访问者能够取得最新值。

为方便观察，本文用 MESI 状态表示两端缓存对这条行的权限与脏数据责任。

| 状态 | 含义 |
| --- | --- |
| I（Invalid） | 不具有可用副本，即使 SRAM 中可能还残留旧比特。 |
| S（Shared） | 可以读取，不能直接修改该行；其他参与者也可能有读权限。 |
| E（Exclusive） | 独占的干净副本，允许当地修改并转为 M。 |
| M（Modified） | 拥有可写的修改副本；不能不交接最新数据就丢弃该行。 |

这不是对 CPU 内部具体一致性协议的规定。真实主机可以采用自己的协议与缓存组织，HA 代表主机侧协调这一地址的逻辑职责。

### 设备怎样得到可用于 CXL.cache 的地址？

本例直接使用 y 的 HPA。对于设备访问主机内存，[CXL 3.2 §3.2.5.13](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=131) 规定设备通过 CXL.io 的 ATS（Address Translation Services）取得主机物理地址及相关限制，不能把任意 DMA 地址直接当作可缓存的 HPA。

如果 ATS 返回只允许使用 CXL.io 的地址属性，设备不能对此 HPA 发出 CXL.cache 请求。相关地址翻译、授权和失效规则见[设备地址翻译](../../storage-v2/05-address-translation/e04-device-address-translation.md)及[设备虚拟化与地址空间](../09-pcie/i08-pcie-virtualization-and-multi-host.md)。

针对设备自己的 HDM 范围，规范还允许通过设备特定方式取得 HPA，不应将上述主机内存规则扩展为所有 HDM 的访问限制。

以下假设软件已为 A 建立合法访问权限，设备取得有效翻译，主机与设备也已启用对应的一致性访问能力。所有地址和事务编号都是教学取值。

## A 第一次读取 y，怎样获得一个可以保留的副本？ {#shared-read}

初始时 C 已有一条干净的 S 副本，其中 y=7。主机 DRAM 中也是 7，A 尚未缓存这条行，处于 I 状态。

A 想要读取 y，但还希望以后可以在本地重复读取。于是它不是仅仅提出一次不保留数据的 I/O 读取，而是通过 CXL.cache 提出 **RdShared** 请求。

RdShared 请求读取完整的 64 B 行，并获得相应共享缓存权限。这里请求中的地址是行起点 `0x1000`，而不是只指定 y 的字节地址 `0x1008`。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![CPU C 持有 S 副本 7，A 尚无有效副本。A 发 RdShared CQID 0x21，主机返回 H2D Data 和 GO-S，A 取得 S 副本，可在本地读取 y=7。](assets/j03-shared-read.svg)](assets/j03-shared-read.svg)

<figcaption>选定 CXL 3.2 下正常的 RdShared 成功路径。主机返给设备的数据与共享权限分别表示；图中选择数据先到的顺序，并未穷举合法到达顺序。</figcaption>

</figure>

### 为什么返回了数据，还需要另一条消息？

HA 确定这条行的最新值为 7，并按照主机内部一致性机制确认不存在冲突写权限。随后主机可以向 A 返回数据以及授予共享权限的响应。

CXL.cache 为该读事务分别定义数据传递与授权。为了将它们关联到 A 的在途请求，本例给 RdShared 分配 CQID（Command Queue ID）=`0x21`。

| 消息 | 逻辑方向 | 内容或作用 |
| --- | --- | --- |
| RdShared（D2H Req） | A → H | 请求读取并以共享状态缓存行 0x1000，CQID 0x21。 |
| Data（H2D Data） | H → A | 返回 64 B 行，包含 y=7，CQID 0x21。 |
| GO-S（H2D Rsp） | H → A | 表示授予 S 状态，CQID 0x21。 |

D2H 是 Device-to-Host，H2D 是 Host-to-Device。Req、Rsp 和 Data 对应不同的逻辑消息通道，它们不是多条物理线缆。CQID 和下面将看到的 UQID 都是 12 bit，用于关联各自发起端的在途记录，并非内存地址。

GO 是 Global Observation。对于这里的读请求，HA 发出正常 GO-S，表示已经保证设备取得该事务所需的下一次共享读取权限。

数据消息回答“这条行的值是什么”，GO 则回答“设备获得什么缓存状态”。获得数据并不能自行推断可以把行作为长期有效副本，尤其不能由此推断获得了写权限。

[CXL 3.2 §3.2.4.2.8](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=120)定义了 RdShared；[§3.2.5.10](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=131)说明了正常 GO 的语义；[第 112 页的消息字段表](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=112)给出响应及数据的 CQID 匹配规则。

### 如果数据和 GO 不是同时到达呢？

它们可能先后到达。本例在 A 获得正确数据和成功的 GO-S 后，建立可供后续访问的 S 副本。

这并不是说协议规定任何计算都必须等到 GO 才能消费数据。规范允许适用条件下的数据先行消费；设备仍需遵守取得权限、错误处理及探查顺序的规则。

反过来，若 GO 已到但所需数据尚未到达，A 不能使用不存在的数据，而且不能忽略主机对这条行的后续探查。设备需要跟踪已经获得的状态，并在相关协议约束下处理数据与探查。

例如，主机对同一行已发出的探查尚未收到响应及所需脏数据时，不得先向设备发出下一次请求的 GO。先到的是数据时，也不能在 GO 之前发出同址探查。

因此，一个设备缓存不能只为每个请求保存一个“数据到了”标志。它还需要跟踪权限、在途数据及可能的冲突事务。

[CXL 3.2 §3.2.5.2、§3.2.5.14](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=129)描述了这些 Snoop、GO 和 Data 之间的约束。

此时在 A 与 C 内，各存在一个 y=7 的 S 副本。只要仍持有有效读权限，A 后续读取 y 可以由自己的 Cache 服务，无需重复产生 CXL.cache 请求。

若设备只需要一次性读取当前值而不安装副本，CXL.cache 还提供 RdCurr，此操作取得数据但没有 GO。它与上述希望保留共享副本的 RdShared 不同。主机为 RdCurr 协调设备副本时，可使用 SnpCur，通常不改变原缓存状态。

## CPU 要把 y 改成 8，设备中的旧副本怎么办？ {#host-write}

现在 C 要写 y=8。它已有 S 行，但共享状态不允许直接修改数据。

回顾[写入共享缓存行时的权限变化](../07-coherent-interconnect/g02-msi-mesi-transactions.md)：发起者获得冲突写权限前，需要协调其他可用副本。现在这些副本不只是主机内部 Cache，还包括 A 的设备 Cache。

HA 知道 A 可能拥有这条行，于是通过 CXL.cache 向 A 发起失效探查 **SnpInv**。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![CPU C 欲写 y=8；主机发送 SnpInv UQID 0x31，设备 A 将干净 S 副本置 I 并返 RspIHitSE；主机再允许 C 写入，C 为 M、y=8，设备 I、DRAM 仍为7。](assets/j03-host-write-invalidate.svg)](assets/j03-host-write-invalidate.svg)

<figcaption>设备曾经读到 7 并不构成永久的读取权限。HA 取得相应失效响应后才允许冲突写权限按所选实现转移。本例 CPU 写回缓存，尚未更新 DRAM。</figcaption>

</figure>

### 为什么需要设备返回失效结果？

SnpInv 由主机发起，原请求中的 UQID（Unique Queue ID）用于定位主机侧的探查跟踪记录。本例选择 UQID=`0x31`。

A 收到探查后，必须按协议使相应行的缓存副本失效。本例 A 中存在干净的 S 副本，故返回 **RspIHitSE**，其含义是击中干净行并已将其置为无效。

若 A 在探查前已丢弃这条行，可以返回 RspIHitI 表示没有找到有效副本。两种结果都能告诉主机，A 已不再持有这条行的有效缓存副本。

因为本场景中 A 的副本干净，数据并没有比主机中已有的行更新，所以所选 RspIHitSE 不需要另行回传 64 B 数据。

这些消息和合法响应组合见 [CXL 3.2 §3.2.4.3（第 125 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=125)及 [Table 3-26（第 127 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=127)。

### CPU 写入后，数据一定已经到了 DRAM 吗？

HA 在获得必要的失效结果之后，可以按主机内部协议让 C 获得写权限。C 把行中的 y 改为 8，并成为 M 状态。

假设此时没有发生写回。那么 C 的缓存中 y=8，A 为 I，主机 DRAM 中的 y 仍然是 7。

一致性不要求所有实际存储介质在每一时刻都保存相同的位模式。它要求其他端点不能继续把无权使用的旧副本作为有效数据，并且最新数据必须由某个具有相应责任的组件保存。

如果 A 现在再次执行读取，它不能命中旧副本。主机需要从正确的数据来源提供 8，而不是直接从仍为 7 的 DRAM 取出旧值。

## A 自己要修改 y，怎样获得写权限与最新值？ {#device-write}

继续上一节的状态。A 希望把 y 从 8 改为 9。

这次只修改缓存行中的 4 B，其余 60 B 必须保留。因此 A 需要先取得整行现有数据及写权限，才能在 Cache 内合并自己的修改。

A 发起 **RdOwn**，并为新的在途请求选择 CQID=`0x22`。它和 RdShared 的区别在于，请求目标是取得可写状态的完整缓存行。

在正常成功路径中，RdOwn 通常取得 GO-E 或 GO-M。GO-E 表示独占干净行；GO-M 则表示取得已经修改的唯一脏数据副本，同时承担保存和交还该数据的责任。

[CXL 3.2 §3.2.4.2.7](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=120)描述了 RdOwn；[§3.2.5.1（第 129 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=129)明确了 GO-M 的责任。

这里选取主机不必先写回 DRAM 的路径：HA 按主机内部协议从 C 取得最新的 8，并撤销其副本权限，再向 A 返回 Data 与 GO-M。

此时 A 获得先前的脏数据及修改责任。在获得必要数据和写权限后，A 在 Cache 内将 y 改成 9，仍保持 M 状态。

如果 HA 已先将脏数据写回、取得干净行，可以选择合法的 GO-E 响应，随后由 A 的本地写入使状态变为 M。GO-M 不能简单当成所有 RdOwn 的固定响应，也不能用于并未相对后备内存修改的数据。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![A 发 RdOwn CQID 0x22，HA 收回 CPU C 的脏行8和权限，并返回 Data8、GO-M；A 在 M 状态写9。随后 CPU Load 触发 SnpData UQID 0x32，A 降级为 S，返回 RspSFwdM 及64B脏数据9；主机取得正确值、负责保存最新数据。](assets/j03-device-own-and-forward.svg)](assets/j03-device-own-and-forward.svg)

<figcaption>沿同一行追踪两次交接。图中的主机内部事务是抽象的功能过程，并非要求 CPU 使用与 CXL.cache 相同的消息编码。最终选定的实现把新值写回 DRAM；向 CPU 供数不必先等物理 DRAM 写入完成。</figcaption>

</figure>

### 为什么不能只申请写权限，然后覆盖 4 B？

规范还提供 RdOwnNoData 等操作，可在适用场景取得独占权限而不读取整行。例如设备准备完整覆盖一条缓存行，就可能不需要旧数据。

但对于本例的局部 4 B 修改，如果设备没有完整数据，并且后续需要在 Cache 内形成可写的整行，就不能把未取得的其他 60 B 当作有效数据。

[CXL 3.2 §3.2.4.2.10](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=120)明确了这一约束。因而本例采用 RdOwn，再在设备内合并写入。如果设备原本持有 S 状态的完整行，可以通过 RdOwnNoData 升级权限，不必重复读取旧数据。

## CPU 需要读取 y=9，数据不在 DRAM 怎么办？ {#device-dirty-forward}

现在 C 已经没有有效副本，A 持有 M 行，y=9。主机 DRAM 仍保存 7。

CPU 再次执行普通 Load。HA 必须通过已有一致性跟踪信息，处理 A 中可能存在的最新缓存副本。它向设备发送 **SnpData**，本例选择 UQID=`0x32`。

SnpData 常用于请求者希望取得可缓存数据的探查。当设备具有脏副本时，必须提供最新数据，并按协议降级到共享或置为无效。

本例选择 A 从 M 降为 S，返回 **RspSFwdM**，并在 D2H Data 通道上返回与该探查关联的 64 B 最新数据。响应及数据使用原探查的 UQID，使主机匹配到正确的跟踪记录。

| 消息 | 作用 |
| --- | --- |
| SnpData，UQID 0x32 | 主机要求协调设备副本以取得可缓存数据。 |
| RspSFwdM，UQID 0x32 | 设备击中脏行，选择降级为共享，并需转发脏数据。 |
| Data，UQID 0x32 | 返回包含 y=9 的完整 64 B 行。 |

主机收到所需数据与响应，才能在本例的路径中落实完整交接，由主机侧承担保存最新值的责任，并向 C 提供正确的 9。

这与干净副本失效不同：只有响应而尚无最新 64 B 数据，不能认为脏数据交接已经完成。不能因为 A 已经降级，就随意使用 DRAM 中陈旧的 7。

设备也可以选择将 M 行置 I，并在 SnpData 下返回 RspIFwdM 与对应数据。若主机需要独占写权限，则可以使用 SnpInv，脏命中时设备需失效并返回 RspIFwdM 与数据。

数据与响应没有固定的先后抵达顺序。需要脏数据转发时，探查的完整完成必须以两者都已收齐为条件。参见[规范 Figure 3-17（第 126 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=126)。

具体允许的探查与响应见 [CXL 3.2 §3.2.4.3.5–.6（第 125～126 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=125)和[第 127 页的 Table 3-26](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=127)。

在选定的教学实现中，主机最终将这次转发的脏数据写回 DRAM，使 C 和 A 各持有 S 副本 9，DRAM 中也是 9。实际主机可以通过其他合法缓存或写缓冲组织实现该责任交接。

### 四次交接之后，最新值在哪里？

只观察这四次事务各自稳定完成后，以及相应的本地写入之后的状态：

| 阶段 | CPU C | 设备 A | DRAM 中的 y | 最新值 |
| --- | --- | --- | ---: | ---: |
| 初始 | S，7 | I | 7 | 7 |
| A 共享读取 | S，7 | S，7 | 7 | 7 |
| CPU 获权并写入 | M，8 | I | 7 | 8 |
| A 获权并写入 | I | M，9 | 7 | 9 |
| CPU 读取并由主机最终写回 | S，9 | S，9 | 9 | 9 |

数据 7、8、9 的变化没有要求每次写操作都经过 DRAM。HA 与设备的协议共同保证了冲突权限的交接，以及最新值不会在交接过程中被丢弃。

## 为什么设备不能直接丢弃已经改过的缓存行？ {#dirty-evict}

假设 A 持有 M 行、y=9 时，并没有 CPU 正在读取它，但 A 的 Cache 空间不足，准备替换这条行。

它不能直接删除自己的数据，否则主机仍保留旧值 7。对于主机附加内存中的脏行，CXL.cache 定义了 **DirtyEvict** 事务。

不考虑并发探查的正常成功情形：

1. A 发出 DirtyEvict，标识要驱逐的 64 B 行。
2. H 返回 GO_WritePull，提供相关主机记录标识。A 按该响应交还探查所有权并按指定方式送出脏数据。
3. H 接收数据并承担该数据的保存责任。

这与前面的 SnpData 脏数据转发不同：此处是设备自己主动提出驱逐，而不是主机为另一笔访问发出探查。

[CXL 3.2 §3.2.4.2.15（第 122 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=122)定义了 DirtyEvict 的基本流程。

如果驱逐发出之后、GO_WritePull 到达之前，这条行又被探查，设备必须继续按规则处理冲突。规范在改变副本状态的探查命中待驱逐数据时，要求相应的 D2H Data 使用 Bogus 字段标记已失效的驱逐数据，避免旧数据再次覆盖最新值。参见[规范 §3.2.5.4（第 130 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=130)。

所以发出驱逐请求不表示设备马上可以忘掉有关状态。请求跟踪、探查责任、数据发送以及资源回收有各自的边界。

## 主机内存与设备内存的一致性机制相同吗？ {#hdm-modes}

刚才 y 一直在主机 DRAM 中，我们讨论的是设备 A 使用 CXL.cache 访问主机内存的情形。

在[Type 3 扩展内存读取](j02-cxl-memory-access-and-hdm-decoder.md)中，数据 x 则位于设备 M 的 DRAM。主机通过 CXL.mem 访问该内存，并可以缓存相应数据。

如果设备本身只是被动地为主机提供内存，主机处理自己的缓存副本即可。可是如果设备内还有计算单元主动访问其 DRAM，设备也需要知道主机是否持有相关副本。

CXL 3.2 §3.3.1 将通过 CXL.mem 提供的 HDM 区域分为三种一致性模型。它们描述的是内存区域的协调责任，而不是新的设备类型。

<figure class="micro-diagram" style="max-width:720px; margin:1.2rem auto" markdown="1">

[![三种 HDM 一致性模式：HDM-H Type3 由主机协调缓存并使用 CXL.mem 访问设备；传统 HDM-D Type2 使用 CXL.cache 协调设备内存访问；HDM-DB Type2或Type3 在支持的模式下通过 CXL.mem Back-Invalidate Snoop 协调主机副本。](assets/j03-hdm-coherence-modes.svg)](assets/j03-hdm-coherence-modes.svg)

<figcaption>针对同一方向的设备内存暴露，主机和设备可以采取不同的协调方式。箭头表示所选模式中的主要访问或协调方向，不是完整事务图。</figcaption>

</figure>

| 模式 | 适用设备及协调方式 |
| --- | --- |
| HDM-H（Host-only Coherent） | Type 3；主机负责自身的一致性，简单被动设备主要服务 CXL.mem 请求。 |
| HDM-D（Device Coherent） | 传统 Type 2；设备内存的一致性协调依赖 CXL.cache。 |
| HDM-DB（Device Coherent using Back-Invalidate） | 支持相应能力的 Type 2 或 Type 3；设备可通过 CXL.mem 的 Back-Invalidate 协调主机缓存副本。 |

[CXL 3.2 §3.3.1（第 134 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=134)定义了这些模型。主机与设备必须对同一 HDM 区域的模式有一致的配置认识。

### HDM-D 为什么需要 Bias？

考虑传统 Type 2 加速器。它内部有自己的高带宽 DRAM，CPU 也能访问其中配置为 HDM-D 的区域。

当 CPU 正在访问并缓存设备中的一条行时，设备计算单元如果直接读写自身 DRAM，就可能绕过主机侧缓存中的最新副本。

传统 HDM-D 为此提供与 Host Bias（偏向主机）和 Device Bias（偏向设备）相关的协调机制。在 Host Bias 下，设备对该区域的相关访问通过主机侧一致性路径协调。

在 Device Bias 下，相关行的主机缓存副本必须已按规则处理，设备才能不经主机侧一致性引擎而直接访问相应设备内存。

Bias 可以由设备按页粒度跟踪，例如 4 KiB 页；这不同于前面 Cache Line 的权限管理粒度。Bias 不是软件简单设置一个“优先访问”标志。状态转换必须保证原本持有的权限和最新数据得到正确交接。

参见 [CXL 3.2 §2.2.2（第 73～75 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=73)。本文只说明传统兼容模式的职责，不展开具体 Bias Flip。

### HDM-DB 怎样避免绕回 CXL.cache 进行协调？

CXL 3.0 引入的 Back-Invalidate（BI）机制，让设备能在 CXL.mem 协议中发起反向探查，即 S2M BISnp（Subordinate-to-Master Back-Invalidate Snoop）。

例如，设备需要对自己的 HDM-DB 区域取得冲突访问权限，可能需要让主机处理其缓存副本，并通过 M2S BIRsp（Master-to-Subordinate Back-Invalidate Response）报告相应结果。

当主机有需要交回的脏数据时，还需根据具体协议流程完成对应数据传递。不能把 BIRsp 自身等同于数据已经写回。

[CXL 3.2 §3.3.3（第 137 页）](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=137)明确区分 HDM-D 的 CXL.cache 与 HDM-DB 的 BISnp 协调路径，并定义同址请求及写数据通道的前进约束。

因此，一个支持 HDM-DB 的 Type 3 设备不必因为能够反向探查主机缓存，就被认为实现了 CXL.cache。这是 CXL.mem 的另一种一致性能力。

对于 HDM-DB，设备到主机的该区域一致性协调应使用 CXL.mem 的 BISnp，而不是 CXL.cache 的 D2H Req。CXL 3.2 §2.2.1 要求实现 256 B Flit 模式的设备支持 HDM-DB，HDM-D 流程用于兼容 68 B Flit 模式。

这些高级模式需要对应的协议版本、设备一致性引擎、主机、路径及区域配置支持。不能只凭“Type 3”或者“CXL 3.x”推断设备已具备跨主机一致缓存共享能力。

## 一笔一致性事务完成，应用就可以使用全部结果了吗？ {#visibility}

前面所有变化都围绕 y 所在的同一缓存行。它们解释了谁有权使用或修改副本，以及下一次合法访问如何取得正确值。

然而，实际任务可能还包含描述符、数据缓冲和完成标志。CPU 写好描述符再通过 CXL.io Doorbell 通知 A，或者 A 写好结果再发 MSI，都涉及不同地址和不同协议的事件。

对于读事务，正常 GO 表示下一次行所有权，而 Data 表达该读取相对于其他事务的排序；对于写事务，正常 GO 同时表达下一次行所有权和相应排序。它仍不等于任意多个写入自动按程序所需顺序发布，更不等于加速器任务结束。

例如 CXL 3.2 §3.2.5.14 明确要求：设备需要自行维持相关 D2H 访问与后续 CXL.io MSI 的必要顺序，不能假设主机按收到请求的先后顺序处理所有 CXL.cache 请求。参见[第 131～132 页](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf#page=131)。

[缓存一致性与内存顺序](../07-coherent-interconnect/g04-coherence-ordering-and-io.md)已经用数据和完成标志两条行说明这个区别。CXL 可以提供相应的一致性访问机制，但应用仍须按照平台和设备契约定义同步、完成、访问授权和缓冲区生命周期。

也不能把一致性事务的结束、主机缓存中数据可见、脏行写回 DRAM 或持久化介质的保持性视为同一个事件。

## 回到最初的问题 {#summary}

A 可以保留主机数据的副本，不是因为它曾经取得过正确数据，而是因为它取得了由一致性协议管理的访问权限。

当 CPU 写入 y=8 时，主机探查并清除 A 的旧权限。当 A 写入 y=9 时，它先取得最新的 8 与写权限。当 CPU 再读 y 时，即使 DRAM 仍为 7，也能从设备中的负责组件取得 9。

这正是 CXL.cache 不同于普通 I/O 数据搬运的关键：除了数据传输之外，还定义了协调缓存副本、授权和转移最新数据责任的机制。

另一方向的 CXL.mem 则负责主机访问设备内存；更复杂的 HDM 一致性模式需要分别识别协调双方及协议。共享物理资源不代表所有参与者自动成为同一个一致性域。

接下来将增加多个主机和 CXL Switch，讨论[内存扩展设备怎样从专属容量变成共享资源池？](j04-cxl-memory-pooling-and-fabric.md) 具体区分容量池化与同时访问同一数据。

[上一篇：一次 CPU Load 怎样访问 CXL 内存扩展设备？](j02-cxl-memory-access-and-hdm-decoder.md) · [返回系统级内存互连导读](README.md)

## 参考资料

- [CXL Consortium：Compute Express Link Specification, Revision 3.2](https://computeexpresslink.org/wp-content/uploads/2024/11/CXL-Specification_rev3p2_ver1p0_2024October2_evalcopy.pdf)，§2.2、§3.2.3–3.2.5、§3.3.1–3.3.3、§3.5.1。
- [CXL 3.0 规范](https://computeexpresslink.org/wp-content/uploads/2024/02/CXL-3.0-Specification.pdf)，§2.2.1、§3.5.1，Back-Invalidate。
- [Linux：Devices and Protocols](https://docs.kernel.org/driver-api/cxl/devices/device-types.html)，设备类型及协议角色。
- [既有 Wiki：CXL.cache 与设备内存](../../interconnect/COHERENCE/04-cxl/cxl-cache-and-device-memory.md)，作为本篇的既有知识来源。
