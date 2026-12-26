---
title: 首页
description: 从一次 AI 回答的等待说起，沿着计算、数据和时间，读懂从模型到硅片的八个系列。
hide:
  - navigation
  - toc
---

<div class="portal-page" markdown="1">

# 第一个字出现之前

你问了一个问题，光标闪了几下，答案才开始往外冒。后来换了台机器，第一个字出现得更早，整段话却更晚才写完。这两件事怎么会同时发生？

先把等待分成两段。**第一段等模型给出开头，第二段等它接着往下写。** 两段时间可以分别测，也可以分别优化。

[跟一次回答往下看](#system-overview)　·　[查八个系列](#series)　·　[看知识关系](#knowledge-map)　·　[按问题选文章](#reading-paths)

## 一次 AI 推理背后的技术世界 {#system-overview}

假设用一个逐词生成的语言模型续写“红杯在”。为了看清每一步，我们把起始标记、“红”、“杯”、“在”各算作一个 **token**，也就是模型处理的一个单位。实际分词可能不同，一个 token 也可能对应几个字或一个字的一部分。

四个输入都已知，模型可以在一次前向计算里处理它们。最后一个位置给出接下来各种写法的分数。假设这次选出了“桌上”。到这里，模型已经给出了第一段续写。

<div class="token-trace" role="group" aria-label="同一条请求的两次计算">
  <div><strong>第一次</strong><span>起始　红　杯　<strong>在</strong></span><span>选出 <b>桌上</b></span></div>
  <div><strong>第二次</strong><span>复用前四个位置，输入 <strong>桌上</strong></span><span>选出 <b>。</b></span></div>
</div>

有个容易漏掉的先后关系。**选出“桌上”时，模型还没把它当作输入算过。** 想接着写，才需要把它送回模型。前面四个位置留下的键和值可以复用，这些存下来的数据叫 KV 缓存。于是，第二次只送入一个新 token，仍然能参考前文。

这就是普通自回归推理中的[提示处理和增量生成](series/compiler-runtime/07-model-execution/g02-prefill-and-decode.md#next-token)。如果只要一个输出 token，选出“桌上”就可以停。屏幕何时显示它，还要看排队、传输和客户端怎样凑齐一段可显示的文字。

回头看开头的问题。假设两台机器都返回 5 个 token，客户端逐个收到。甲等 100 ms 收到第一个，之后每隔 20 ms 收到一个。乙只等 60 ms，但后面每个间隔都是 40 ms。

**甲用 100 + 4 × 20 = 180 ms，乙用 60 + 4 × 40 = 220 ms。** 乙早开口 40 ms，最后却晚了 40 ms。只要 3 个 token 时，二者恰好打平。这些数字是为说明[计时方法](series/compiler-runtime/11-performance/k01-performance-metrics.md)构造的。

## 为什么整理这些笔记

我曾在芯片公司做架构，也做过 AI 编译器和模型部署。部署时，我想知道手里的芯片还能跑多快。做模拟器时，我想在芯片造出来之前，先算清楚换一种设计能省下多少时间。

每逢模型跑得比预期慢，我会先问三件事。

**要算多少？** 第一轮同时处理四个位置，第二轮只算一个新位置。输入矩阵从四行变成一行，同一层用的权重却没变。顺着[一层 Transformer 的两次前向](external/workload-wiki/06-chip-workload-analysis/transformer-workload.md#同一层的两次前向)，可以分别数出乘加次数和要保存的字节数。

**要搬多少数据？** 两个乘加单元同时用到权重 3。如果从片上存储读一次，再把它送给两个单元，源头只读一份，两端各收到一份。[沿着这一个数往回找](storage-v2/12-performance/l02-hierarchy-traffic-and-bandwidth-budget.md)，就能看出在哪个接口上该算几份。

**谁在等谁？** 搬运引擎明明空闲，下一块权重却还不能搬。上一块数据有人在读，覆盖它会算错。多给一个位置能解决吗？可以先[试着排一张时间表](series/compiler-runtime/03-mapping-and-planning/c03-static-execution-planning.md#schedule-lab)，再看 [H100 双缓冲的例子](series/chip-architectures/nvidia-h100-sxm/README.md#双缓冲能重叠多少时间)。

模型规定要得到什么结果。编译器把计算分给硬件，安排数据放在哪里。运行时等输入和资源就绪，再让任务执行。继续追问一个数据何时可用，最终会追到一条连线上的电压能否及时改变、寄存器能否在时钟边沿采到正确的值。

<figure class="portal-system-map">
  <a href="assets/images/inference-system-map.svg"><img src="assets/images/inference-system-map.svg" alt="一次 AI 推理涉及的技术层次：用户输入、算法与模型、编译器与运行时、计算微架构与存储和互连、半导体与电路基础。" width="560" height="486"></a>
  <figcaption>从模型到电路的技术抽象层次，而非实际执行的时间顺序。点击图可查看大图。</figcaption>
</figure>

## 八个系列分别研究什么 {#series}

想按专题查阅，可以直接打开下表中的系列。优先跟着算例读，可以从[存储系统新版](storage-v2/README.md)、[芯片与系统互连新版](interconnect-v2/README.md)或[编译器与运行时系统](series/compiler-runtime/README.md)进入。旧版文章和书签仍然可用。

<nav aria-labelledby="series" id="common-foundations">
<!-- site-series -->
</nav>

## 八个系列的知识关系 {#knowledge-map}

理解芯片可以从两个方向出发。

一种是从物理原理出发，逐步理解器件、电路和硬件系统；另一种是从实际计算需求出发，理解算法、软件以及它们需要怎样的硬件支持。

两条路线最终在芯片架构设计和系统执行中相遇。

<figure class="portal-knowledge-map">
  <div class="portal-knowledge-map-scroll" tabindex="0" role="region" aria-label="八个系列的知识关系图，窄屏可横向滚动">
    <img src="assets/images/knowledge-map.svg" alt="半导体与电路基础支撑计算微架构、存储系统和芯片与系统互连；算法与模型提供执行需求，推理运行时结合硬件机制组织执行；芯片架构实例与芯片开发与实现综合应用这些知识。" width="760" height="423">
  </div>
  <figcaption>箭头表示主要知识衔接和应用关系，不表示必须完成上游系列才能阅读下游。计算、存储与互连相互影响；工艺、功耗和封装等实现约束也会反过来影响架构选择。窄屏可横向滑动查看全图。</figcaption>
</figure>

## 从哪里读起 {#reading-paths}

**想从电路开始。** 先看[半导体与电路基础](foundations/README.md)。读到触发器后，试着让电路逐位接收数据，收齐四位再一起更新四盏灯。如果中间停了一拍，寄存器该保持什么，控制电路又该数哪几拍？[第 6、7 篇](foundations/README.md#文章知识关系)用同一组输入回答这两个问题。接着看[计算微架构](microarchitecture-v2/README.md)，把灯换成一条指令要更新的数据。

**想算一笔推理。** 从[算法与模型](external/workload-wiki/README.md)里的[错位预测](external/workload-wiki/generative-models/autoregressive-generation.md#模型学习什么)开始，再去[推理运行时](series/inference-runtime/README.md)看[三条请求怎样轮流执行](series/inference-runtime/09-measurement-and-cases/trace-and-event-model.md#只改变每轮预算)。总时间相同，哪位用户更早看到了回答？

**想设计一颗加速器。** 先给[同一块矩阵分配乘加单元](microarchitecture-v2/04-compute-arrays/d01-macs-and-array-data-paths.md#single-mac)，再从[存储系统](storage.md)核算供数。扩到多卡时，沿[芯片与系统互连](interconnect.md)追踪[四块 GPU 哪个出口最忙](SCALEUP/wiki/04-software-and-collectives/four-gpu-allreduce-egress.md)，最后用[芯片架构实例](series/chip-architectures/README.md)检验手里的假设。

**想看芯片怎样交付。** 从[芯片开发与实现](series/chip-development/README.md)跟踪一次设计。若关心架构选择怎样影响实物，可以先看[内存封装如何改变布线和供电条件](storage-v2/10-system-integration/j05-memory-packaging-and-integration.md)。

这些笔记还会一边学、一边补。文中附有我用到的公开资料。哪里理解得不对，欢迎指出来。

</div>
