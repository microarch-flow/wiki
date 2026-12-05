# 一个多播分支被阻塞，其他分支还能继续吗？

在[上一篇](e01-multicast-distribution.md)中，T0 将同一块 64 B 数据 X 发送给 T2、T6、T7。一个包经过 R0、R1，到达 R2 后才分为三个分支。

假设现在 R2 的南向分支暂时不能继续发送，但本地和东向分支有接收空间。R2 能不能先把数据交给这两个分支？

如果 T2 先收到完整的 X，它是否可以立即使用数据，而不用等待 T6 和 T7？

要回答这两个问题，不仅要知道多播树的路径，还要追踪数据目前保存在哪里、每个分支需要什么资源，以及谁在等待谁。

## 当一个分支停下来时，数据保存在哪里？

继续采用上一篇的 80 B 包：H 为 16 B 包头，B1、B2、B3、T 为四个 16 B 数据 Flit，T 同时表示包结束。R2 从西向 W 接收，每个 Flit 最终要被复制到三个输出。这里只用 H 标记各分支的包头，不要求分支包头的目标字段相同。

| R2 输出 | 后续路径 |
| --- | --- |
| L（Local，本地） | R2 → T2 |
| S（南） | R2 → R6 → T6 |
| E（东） | R2 → R3 → R7 → T7 |

沿用[交换节点内部](../02-switching-architecture/b02-switch-node.md)的输入槽、输出槽和交换结构。先让 R2 的 W 输入及三个输出各只有一个 Flit 槽。三个输出之间不竞争同一物理链路。

为了能够逐沿复算，明确本例的交接规则：

- Eₙ 表示第 n 个上升沿，图表中的状态为对应沿之后的状态。各有向链路每周期最多交付一个 16 B Flit。
- R2 的输入槽可以向一个或多个空输出槽交付数据。已占用的槽，即使本沿将腾出，也不能在同一沿再填入；新接收的 Flit 最早下一沿才能继续传输。
- R3、R6、R7 使用简化的直接逐跳交接模型，各有至少两个接收槽；允许旧 Flit 发出时在另一个原本空闲的槽接纳新 Flit。能够连续每周期交付一个 Flit，不增加额外交换流水级。
- R1 在 W 有空槽时即可提供下一个 Flit；R6 在 E₁ 至 E₁₂ 不接纳来自 R2 的 Flit，从 E₁₃ 起恢复。其余链路、仲裁及端点均能及时提供服务。
- 采用直接接纳条件，不再另加信用反馈的往返周期。暂不考虑错误、重传、其他包竞争和额外控制消息。

这是教学用硬件模型。真实路由器可能有额外流水、信用延迟、虚通道及不同的槽位复用规则。

E₀ 沿后，H 已经在 R2 的 W 输入槽中，三个输出槽均为空。H 携带目标集合，R2 已得到相应的输出需求。

E₁ 时，H 被复制到三个输出槽，W 释放。E₂ 时，本地和东向输出的 H 各自完成一次交接，南向输出的 H 因 R6 停收而保留。此时 W 刚接纳新的 B1。

现在 B1 已经准备好向三个输出进行复制，但 S 仍被 H 占据。

## 一种选择：每个 Flit 必须同时交给全部分支

如果 R2 的交换分配器要求本次复制的所有输出同时可接纳，B1 必须等 L、S、E 三个输出都具有可用槽位，并获得相应的交换许可。

E₃ 时，L 和 E 已经为空，但 S 仍没有空间。B1 无法进行这次交换。W 中的 B1 不能释放，R1 也不能再向 W 交付 B2。

虽然 T2 和 R3 都能够继续接收数据，但它们所需要的 B1 尚未进入对应输出槽。这就是慢分支通过共享输入影响快分支的原因。

这种不允许将一次扇出分成多次服务的方式，可称为同步扇出复制（No Fan-out Splitting）。本例中的同步发生在 **R2 的输入到输出槽的交接**，而不是所有 Tile 的数据到达时刻。

事实上，H 已在 E₂ 到达 T2 和 R3，却还留在 S 槽里。即便输入到输出必须同步复制，独立输出槽也可以在不同时间向下一跳交付。

## 另一种选择：先交给能够接收的分支

如果允许分批扇出（Fan-out Splitting），R2 可以先完成 B1 到 L 和 E 的内部交接，把 S 留到以后。

但下一沿如果直接把 B1 从 W 移出，S 将永远收不到它。若保留 B1 却再次向全部输出发送，快分支又会收到重复的 B1。

因此，除了包头确定的输出集合，还需要跟踪**当前 Flit 尚未交付的输出集合**。

例如，B1 刚进入 W 时，其待交付集合为 {L, S, E}。只有当相应输出槽实际接纳这一份 Flit 时，才将对应输出从集合移除。获得仲裁许可本身还不足以清除状态。

<figure class="micro-diagram" style="max-width:900px; margin:1.2rem auto" tabindex="0" aria-label="同步扇出与分批扇出在 R2 的单槽缓冲状态对照" markdown="1">

[![E3 时同步扇出仍将 B1 留在 W，L 和 E 为空，S 保持 H；分批扇出已经将 B1 写入 L 和 E，W 中仍保存 B1 且待交付集合只剩 S。E4 快分支完成交接，但两个实现的 W 均占用，R1 不能继续发送 B2。](assets/multicast-branch-blocking.svg)](assets/multicast-branch-blocking.svg)

<figcaption>相同的有限缓冲和停收条件，只改变扇出控制规则。待交付集合描述当前 Flit 尚需完成的内部交接，不是目的端已经收到整包的集合。</figcaption>

</figure>

| 采样沿 | 同步扇出 | 分批扇出 |
| --- | --- | --- |
| E₂ | W 接纳 B1；L/E 交付 H；S 保留 H。 | 相同。 |
| E₃ | B1 留在 W，等待全部输出。 | B1 交给 L/E，W 保留 B1，待交付集合只剩 S。 |
| E₄ | B1 仍在 W，L/E 未收到 B1。 | L/E 各交付 B1；W 仍等待 S。 |
| E₅–E₁₂ | S 仍满，W 仍占用。 | S 仍满，W 仍占用。 |
| E₁₃ | S 中的 H 被 R6 接纳，S 腾空。 | 相同。 |
| E₁₄ | B1 复制到 L/S/E，W 释放。 | B1 只交给 S，W 释放。 |
| E₁₅ | 三个输出交付 B1，W 接纳 B2。 | S 交付 B1，W 接纳 B2。 |

这两种实现中，W 保存的都是 B1 的一份数据。不同之处是，分批扇出允许 B1 提前交给部分输出，还能记住剩余责任。

包头建立的输出映射与当前 Flit 的待交付集合是两类状态。前者需要为后续 Flit 保留，后者在各次成功内部交接后改变，直到全部输出接纳，才允许 W 中的数据被覆盖。

### 这样就可以让两个分支独立收齐数据吗？

还不行。分批扇出让 T2 在 E₄ 收到 B1，而不用等到 E₁₅，但 W 仍被 B1 占据，因而 B2、B3 和 T 都无法继续通过 R2。

T2 此时只取得 X 的前 16 B，还没有满足读取完整 X 的计算任务。

这与[队首阻塞](../02-switching-architecture/b04-switch-buffers.md)有关。只要唯一输入槽中的 Flit 还存在一个未完成的分支责任，后续 Flit 就不能占用这个槽。

在采用[信用流控](../03-routing-and-flow-control/c03-credit-backpressure.md)的实现中，W 的接收责任未解除，不能提前把相应空间作为新信用提供给上游。已向两个输出送出副本，并不等于输入槽已经可以回收。

所以，部分输出提前交付一个 Flit，与整条快分支提前完成一个多 Flit 包，是两个不同的能力。

## 能不能给慢分支更多独立空间？

如果 R2 的 S 输出能够保存五个 Flit，而 L、E、W 仍各只有一个槽，就能把一整份 80 B 包暂存在南向输出队列中。

不必等 R6 来接收 H，R2 就可以将 W 中接下来的 B1 交给 S 的下一个空槽，并释放 W。只要 S 还有空间，其他分支也能继续得到后续 Flit。

保持相同的初始状态和停收时间。为了单独观察缓冲容量的作用，这次甚至可以仍然使用同步扇出。

| Flit | 进入 W 的沿 | 向三输出复制的沿 | 交付 T2 / R3 的沿 | S 槽占用（复制后） |
| --- | ---: | ---: | ---: | ---: |
| H | E₀ | E₁ | E₂ | 1 |
| B1 | E₂ | E₃ | E₄ | 2 |
| B2 | E₄ | E₅ | E₆ | 3 |
| B3 | E₆ | E₇ | E₈ | 4 |
| T | E₈ | E₉ | E₁₀ | 5 |

E₉ 沿后，R2 已经完成该包向三个输出队列的全部内部复制，W 可以释放。S 保存着完整的五个 Flit，但还没有一个 Flit 被 R6 接纳。

到 E₁₃，R6 开始接收。因为 S 中已有完整包且 R6 有连续接纳能力，S 可以在 E₁₃ 至 E₁₇ 逐沿送出 H、B1、B2、B3、T。

<figure class="micro-diagram" style="max-width:940px; margin:1.2rem auto" tabindex="0" aria-label="单槽同步复制、单槽分批复制和五槽南向缓冲的逐分支交接时序对照" markdown="1">

[![单槽同步复制的 L/E 交付沿为 2、15、17、19、21，单槽分批复制为 2、4、17、19、21，两者的 S 交付沿均为 13、15、17、19、21；五槽 S 时 L/E 交付沿为 2、4、6、8、10，S 交付沿为 13、14、15、16、17。](assets/multicast-branch-timeline.svg)](assets/multicast-branch-timeline.svg)

<figcaption>统计的是 R2 各个输出向下一处实际交付 Flit 的采样沿，不是由输入写入输出槽的时刻，也不是所有目的端最终写入完成的时刻。三种情况的 R6 停收区间相同。</figcaption>

</figure>

| 方案 | T2 接纳包尾 | R3 接纳包尾 | R6 接纳包尾 |
| --- | ---: | ---: | ---: |
| S 一槽，同步扇出 | E₂₁ | E₂₁ | E₂₁ |
| S 一槽，分批扇出 | E₂₁ | E₂₁ | E₂₁ |
| S 五槽，同步扇出 | E₁₀ | E₁₀ | E₁₇ |

单槽方案中，快分支确实可以提前收到 B1，但只有等慢分支恢复后才能收到剩余 Flit。五槽方案则让快分支在南向链路停收期间继续交付完整包，后面会看到 T2 和 T7 也能在停收区间内收齐 X。

这里新增了四个 16 B 槽，即 64 B 的数据存储，以及队列指针、容量管理等控制资源。两者的差异来自可以保存尚未交付的副本，而不只是复制逻辑变得更加灵活。

### 如果还想进一步减少复制缓冲的成本呢？

独立输出 FIFO 是一种实现；也可以将一个包保存在共享存储中，让每个分支独立记录下次需要读取的位置。

假设 S 仍未发送 H，而 L 已发到 T。共享存储必须保留 S 将来仍需读取的数据，直到相关分支都安全取得各自的副本。只存一份载荷不等于没有空间和读端口竞争。

使用这种方式，各分支可以有不同的推进位置，却仍受共享容量、读取带宽、端口仲裁和下游接纳的约束。独立的逻辑队列并不保证所有物理资源也独立。

无论采用哪一种结构，有限缓冲都只能吸收有限的停顿。例如 S 保存了整个包后，如果紧接着又来一个同样的多播包，而 R6 仍不接纳，就会再次出现等待。

因此，一条分支是否能够独立推进，要检查每一级实际的复制责任、可用存储、发射许可和下一跳。如果多个分支或多个包共享 VC，还需要考虑包级资源的分配与释放，而不只统计 Flit 槽。

## 先收到数据的 Tile 可以开始计算吗？

继续观察五槽方案。这次把视角从 R2 的输出移到三个最终消费者。

为明确任务的启动条件，假设端点按序接收完整包，收到尾 Flit 的采样沿即完成 X 的本地写入，并发布与这次分发匹配的就绪状态。此处不另加写入或通知流水。

T2 直接接 R2，E₁₀ 收到包尾。T7 的包尾先在 E₁₀ 被 R3 接纳，再于 E₁₁ 到达 R7，E₁₂ 被 T7 接纳。T6 的包尾在 E₁₇ 到达 R6，E₁₈ 被 T6 接纳。

| Tile | 本地 X 可用 | 若只依赖本地 X，最早启动 | 假设计算 3 周期，结果可用 |
| --- | ---: | ---: | ---: |
| T2 | E₁₀ | E₁₀ 沿后 | E₁₃ |
| T7 | E₁₂ | E₁₂ 沿后 | E₁₅ |
| T6 | E₁₈ | E₁₈ 沿后 | E₂₁ |

假设三者各自计算矩阵乘法的不同输出行，所需的其他操作数、计算资源和结果空间已经就绪。那么 T2 在 E₁₀ 沿后就可以启动计算，不需要等待其他 Tile。

这与[多个计算单元协作](../../microarchitecture-v2/06-resource-cooperation/f03-multiple-compute-units.md#split-one-tile)中的任务切分一致：每个计算单元的输入依赖是本地的一份 X，而不是所有 Tile 的数据接收状态。

<figure class="micro-diagram" style="max-width:940px; margin:1.2rem auto" tabindex="0" aria-label="五槽南向缓冲下三个 Tile 本地就绪与等待全组再计算的对照" markdown="1">

[![T2、T7、T6 的本地数据分别在 E10、E12、E18 可用；若各自独立计算三周期，则分别在 E13、E15、E21 产生结果。若所有 Tile 都等待组完成且假设 E18 就能观察到它，则三个计算均在 E18 到 E21 执行。](assets/multicast-local-completion.svg)](assets/multicast-local-completion.svg)

<figcaption>在给定任务依赖与端点资源的条件下，局部启动让 T2 和 T7 的结果更早可用。本例三个等长计算任务的最后完成时刻仍为 E₂₁；如果后续工作可以消费早到的结果，便可能获得进一步的执行重叠。</figcaption>

</figure>

不过，目标端的网络接口收到尾 Flit 并不普遍等于 X 可读。真实端点还需要完成前序数据的写入，保证所需的顺序和可见性，并让消费者观察到正确的一轮就绪事件。

另外，即使本地数据已经可读，如果计算引擎还在忙、缺少其他操作数，或者没有结果空间，也不能启动任务。[任务控制与同步](../../microarchitecture-v2/06-resource-cooperation/f02-task-control-and-synchronization.md)将这种数据依赖与资源依赖分开处理。

如果程序本身要求所有参与者完成分发后才能进入下一阶段，或者硬件只提供全组完成通知，那么在没有其他就绪证据的情况下，也不能擅自提前启动。

## 全组完成与 Barrier 是同一个事件吗？

若约定本次多播需要让三份 X 都正确且可见，可以为每个目的端定义本轮的局部完成状态。三者都满足时，整个分发操作才达到这个全组完成条件。

在本例的简化写入和通知假设下，三个局部完成事件发生在 E₁₀、E₁₂、E₁₈，所以全组条件在 E₁₈ 成立。

但 **E₁₈ 是实际全组条件成立的时刻**，不表示 T0 已经知道全组完成。源端要观察这个条件，可能需要各目的端生成完成确认、由控制节点汇集状态，或者采用其他明确的协议保证。

例如，源端可以针对一次分发保存目标集合和相应的完成集合。每次收到有效且匹配的目的端通知，才记下该目的端已完成。本轮目标集合全部被确认后，源端才能发布全组完成事件。

实现也可以使用计数器，但要保证参与者、事务和轮次匹配，每个目标恰好被计入一次，不能直接把任意三个到达的通知当作本轮全组完成。

[同步屏障（Barrier）](../../microarchitecture-v2/06-resource-cooperation/f02-task-control-and-synchronization.md#local-and-global)则是参与者之间的同步约定。例如规定一组计算任务都进入指定的同步点以后，才允许各自通过。

它等待的是参与者到达同步点，不一定只等待 X 的传输；是否同时保证之前写入的可见性，应由相应的内存与同步契约规定。参与者通过屏障的实际时刻也可以不同。例如 MPI 的组内 Barrier 要求所有成员都已进入该调用，才允许各成员返回。

全组分发完成可以作为某个任务的前置条件，但不是所有多播天然具有的屏障。反过来，一个只等待参与者到达的屏障，也不能在缺少相应契约时证明 X 的远端写入已经完成。

## 源缓冲区和网络资源什么时候可以释放？

回到 E₉ 沿后：R2 的 W 已将最后一个 Flit 交给各输出槽，S 中仍有五个 Flit。此时没有理由继续为该 Flit 占用 W，但不能将 S 中的数据释放。

不同资源有不同的所有权和回收条件。

| 资源 | 安全释放所依赖的事件 |
| --- | --- |
| R2 的 W 输入槽 | 当前 Flit 已被全部需要的输出接纳，或后续交付责任及数据已由其他安全存储接续。 |
| R2 的 S 队列槽 | 对应 Flit 实际交接给具有接纳责任的下一处；本例 E₁₃–E₁₇ 逐槽释放。 |
| 包关联、VC 等控制资源 | 视具体协议，包尾完成相应层次的交接，所需的下游释放通知已经生效。 |
| T0 的源数据缓冲 | 网络接口或其他读者已完成必要读取，剩余发送、重放等责任不再引用该缓冲。 |
| 本次分发的完成记录 | 契约要求的通知、确认或错误处置完成，不再需要该记录匹配在途事件。 |
| T2、T6、T7 的目标数据槽 | 本地最后一个消费者不再需要此数据，且相关访问已经完成。 |

源数据可能很早就被复制到独立的发送缓冲区，源 SRAM 因而可以提前复用；也可能需要源 SRAM 一直提供后续发送或重传所需的数据。

仅知道某条网络链路已经发出包头、源 NI 接纳命令，或者某一个目标已经收到 X，都不足以确定 T0 何时可以覆盖原数据。

本例的计时从 H 已到达 R2 开始，没有描述 T0 的读取、发送缓冲、确认或可靠性状态。因此不根据 E₉、E₁₀ 或 E₁₈ 猜测源缓冲区的释放时刻。

这些关系与[虚通道的槽位及包级资源释放](../03-routing-and-flow-control/c05-virtual-channels.md)、[任务资源生命周期](../../compiler-runtime/01-foundations/a05-task-and-resource-lifecycle.md#ownership-and-lifecycle)相互衔接。链路确认的含义同样由各层契约确定，不能把局部可靠交付自动解释为远端可见。

### 慢分支一定只是暂时停顿吗？

前面的算例明确给出 R6 在 E₁₃ 恢复，因此只是有限等待。

如果改变任务规则，让 T6 必须看到全组完成信号才允许接收 X，而这个信号又必须等 T6 完成接收后才产生，就会形成环形等待。在没有其他接纳空间或解除条件的构造中，增加复制带宽也无法解除这种等待。

[前进性](../03-routing-and-flow-control/c07-forward-progress.md)需要检查端点和网络共同形成的资源依赖。多播路径本身是一棵树，并不足以证明带有共享缓冲和任务同步的整个系统不会死锁。

## 真实硬件提供怎样的保证？

Eyeriss 加速器的 ISSCC 2016 论文描述了一种层次广播总线。匹配目标 ID 的 PE 只有全部准备好接收时，相关数据才会发出。这是一个真实的共同接纳条件，但该结构不是本文的 Mesh，不能将其行为泛化为所有多播。

另一类实现允许分批扇出。Prabhakar 等人的交换调度研究明确区分一次服务所有目标和保留尚未服务的输出集合。Konstantinou 等人的 NoC 研究也分析了共享输入 VC 的队首阻塞，以及用额外读取通路允许分支分别推进的成本。

这些研究支持前述机制上的区别，其中 SmartFork 研究主要分析单 Flit 多播包，不能将其性能和前进性结论直接套用于这里的多 Flit 包。本文的时序由教学模型推导。

Tenstorrent 的 [Wormhole B0 NoC 计数器文档](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/Counters.md)则提供了实际的完成边界实例。对于非 inline 写，源端完成数据读取、目标网络接口接收最后一个数据 Flit，以及目标写入完成后产生确认（在请求要求响应时），分别是不同的事件。

在该芯片的 PCIe Tile 中，[Ordering 文档](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/Ordering.md)还说明，不同 posted 配置对应不同的 AXI 写确认条件。非 posted 广播需要等每个接收者的写确认，posted 情况则在写数据进入 NoC 时即可返回确认。该配置可能弱化原有的排序保证，这里只用来对比不同的完成契约。

这说明即使使用相同的底层网络，也必须根据具体事务模式解释完成，不能仅凭计数器名称或一条确认来推断所有目标的状态。

TT-Metalium 的[矩阵乘法多播实验](https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tt_metal/labs/matmul/lab3/lab3.html)展示了一个完整的生产者与消费者协作案例：

- 目的端先为下一块数据预留接收缓冲并通知源端。源端等所有接收者就绪，才发起本轮多播。
- 目标端等待本地 `tile_sent` 标志有效后，以 `cb_push_back` 将输入缓冲发布给本地消费者。
- 源端等待相应的异步写完成，才回收本轮源数据所在的缓冲槽。

实验用 `noc_async_writes_flushed` 保证数据多播先于通知进入 NoC。还需要该实验采用的同一 NoC 和写入排序契约，才能保证目标端观察到通知时对应数据已经写入。

仅保证命令进入 NoC 的顺序不足以保证目标可见。在其他操作模式下，该实验文档指出可能需要额外的写完成等待。

它的 `noc_async_write_barrier` 是当前 Tensix 核心在指定 NoC 上相应在途异步写操作的等待接口，而不是多个计算参与者共同进入的 Barrier。该实例也没有证明 Wormhole B0 内部所有多播分支都能独立展开本文的逐 Flit 模型。

## 接下来怎么读

多播树只描述数据送往哪里；实际何时到达，取决于每个分支如何取得资源，以及仍未交付的数据由谁保存。计算任务何时可以启动，则取决于它需要的输入、可见性与其他执行条件。

现在把通信方向反过来：T2、T6、T7 各自完成一部分计算，产生需要交给 T0 的数据。如果 T0 需要的是这些数据的逐元素求和，是否还必须将三份完整的结果全部发送给 T0，再进行计算？

下一篇[《为什么可以在互连中直接合并多个端点的数据？》](e03-in-network-reduction.md)将从数据分发的多播树进入数据汇集与网内归约。

- [上一篇：同一份数据送往多个目的端，必须发送多份吗？](e01-multicast-distribution.md)
- [返回多端通信与网内计算](README.md) · [新版系列导读](../README.md)

## 参考资料

- Balaji Prabhakar, Nick McKeown, Ritesh Ahuja, [Multicast Scheduling for Input-Queued Switches (IEEE JSAC, 1997)](https://web.stanford.edu/~balaji/papers/97multicastscheduling.pdf)，§II：扇出分批服务、未服务的剩余输出集合与输入排队。
- Dimitris Konstantinou et al., [Multicast-enabled network-on-chip routers leveraging partitioned allocation and switching (Integration, 2021)](https://gdimitrak.github.io/papers/integration2021.pdf#page=2)，§2：多播输入 VC 的队首阻塞、并行分支与独立读取资源；该研究主要针对单 Flit 多播包及其特定路由器模型。
- Yu-Hsin Chen et al., [Eyeriss: An Energy-Efficient Reconfigurable Accelerator for Deep Convolutional Neural Networks (ISSCC, 2016)](https://dspace.mit.edu/bitstream/handle/1721.1/101151/eyeriss_isscc_2016.pdf#page=2)，Fig. 14.5.4：配置式层次广播及目标共同接纳。
- Tenstorrent, [Wormhole B0 NoC Counters](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/Counters.md)、[Ordering](https://github.com/tenstorrent/tt-isa-documentation/blob/main/WormholeB0/NoC/Ordering.md)：数据读取、接收、写入和确认的计数边界，以及具体模式的写完成约定。
- Tenstorrent, [TT-Metalium Lab 3: Multicast for Improved Data Reuse in Multi Core Matrix Multiplication](https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tt_metal/labs/matmul/lab3/lab3.html)、[noc_async_write_barrier](https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tt_metal/apis/kernel_apis/data_movement/noc_async_write_barrier.html)：接收空间预留、通知顺序、本地消费者就绪和源缓冲复用。
- MPI Forum, [MPI 4.1 §7.3 Barrier Synchronization](https://www.mpi-forum.org/docs/mpi-4.1/mpi41-report/node119.htm)：组内屏障的参与者进入与通过条件。
- 既有 Wiki：[广播、多播与复制](../../interconnect/NOC/06-ai-noc-specifics/broadcast-multicast-tree.md)、[反压与前进性](../../interconnect/SCALEUP/02-fabric-architecture/backpressure-and-progress.md)。
