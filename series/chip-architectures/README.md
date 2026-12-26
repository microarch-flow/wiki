# 芯片架构实例

从张量、像素或脉冲出发，看芯片怎样接收数据、执行计算和交换结果。本系列收录数据中心和端侧产品，也介绍用于验证新计算机制的研究芯片。文章按器件及代际说明机制，实验、标称规格和教学算例各自注明条件。

## 数据中心 GPU

1. [NVIDIA H100 SXM](nvidia-h100-sxm/README.md)。TMA 已经空闲，下一组输入为什么还不能搬？看 Tensor Core 何时用完旧数据。
2. [AMD Instinct MI300X](amd-instinct-mi300x/README.md)。区分软件可见的逻辑 GPU、HBM 内存域和单分区显存。

## 数据中心专用 AI 加速器

1. [AWS Inferentia2](AWS-NeuronCore/README.md)。用一个分块矩阵乘理解 NeuronCore-v2 的 SBUF、PSUM 和多引擎协作。
2. [AWS Trainium2](aws-trainium2/README.md)。用共享 HBM 上的张量切片理解两个 NeuronCore-v3 怎样组成一个逻辑核。
3. [Google TPU v4](google-tpu-v4/README.md)。比较 MXU 的规则计算与 SparseCore 的索引查表，再看芯片如何组成 Pod。
4. [Meta MTIA 1 与 2i](Meta_MTIA/README.md)。观察推荐模型的激活缓冲、embedding 和权重怎样使用片上 SRAM。
5. [Microsoft Maia 100](microsoft-maia-100/README.md)。看两级控制、信号量和缓冲可用性怎样共同约束计算命令。
6. [Groq 第一代 TSP](groq-tsp/README.md)。跟踪操作数和指令在预定时刻经过功能切片。
7. [Graphcore GC200](Graphcore_IPU/README.md)。跟踪独立 tile 的局部计算、同步屏障和数据交换。
8. [Tenstorrent Wormhole n150s](tenstorrent-wormhole-n150s/README.md)。跟读 TT-Metalium 单核算例，查看读、算、写怎样通过环形缓冲交接。
9. [Cerebras WSE 与 CS](Cerebras/README.md)。区分晶圆上的任务激活与系统侧的权重广播。
10. [SambaNova SN40L](SambaNova/README.md)。从一个算子子图理解空间流水、布局转换和三级内存。
11. [七款数据中心 AI 加速器对照](云端推理芯片架构横向对比报告.md)。按计算、存储、调度与互连对照 2026 年 6 月报告选定的七款器件。

## 可编程逻辑与计算阵列

1. [AMD Versal VC1902](amd-versal-vc1902/README.md)。跟踪 VCK190 上的两个输入流，理解可编程逻辑怎样把 DDR 数据交给 AI Engine。

## 端侧 NPU

1. [STM32N657 Neural-ART](stm32n657-neural-art/README.md)。用量化视觉子图解释 NPU 与 CPU 的分工、缓冲占用和软件回退。
2. [Eyeriss v2](eyeriss-v2/README.md)。端侧加速器研究设计。跟踪 PE 怎样直接读取压缩的激活和权重，再更新部分和。

## 神经形态加速器

1. [Intel Loihi 2](intel-loihi-2/README.md)。跟踪整数脉冲怎样更新神经元状态，再由阈值决定是否发放。

## 传感器内推理

1. [Sony IMX500](sony-imx500/README.md)。用官方相机示例查看传感器内推理、主机解析和图像叠加的分工。

## 存内计算加速器

1. [IBM HERMES](ibm-hermes/README.md)。跟踪 PCM 阵列怎样形成部分和，数字单元怎样归并，以及测试板怎样转运层间激活。

## 光子计算

1. [MIT FICONN](mit-ficonn/README.md)。跟踪光场怎样连续经过三层网络，再核对元音分类的实机结果和片上光路时延。

## 按问题查阅

- **矩阵计算怎样供数？** 同样算一个 64 × 64 输出块，[H100 的例子](nvidia-h100-sxm/README.md#双缓冲能重叠多少时间)把部分和留在寄存器，[Inferentia2 的例子](AWS-NeuronCore/README.md#两段乘法共用一个累加缓冲)用专门的 PSUM。两例的求和长度不同，适合比较数据存放位置。
- **应用怎样看到芯片的计算资源？** 对照 [Trainium2 的逻辑核](aws-trainium2/README.md)与 [MI300X 的逻辑 GPU](amd-instinct-mi300x/README.md)，看物理资源如何分组以及应用可用的内存。
- **推荐模型怎样做查表？** 对照 [TPU v4 的 SparseCore](google-tpu-v4/README.md#索引驱动的查表交给-sparsecore) 与 [MTIA 2i 的共享 SRAM 划分](Meta_MTIA/README.md#为什么共享-sram-分成缓存和暂存区)。
- **谁决定何时计算和交换？** 比较 [Groq 的编译期安排](groq-tsp/README.md#一个编译期安排示例)、[Graphcore 的 BSP 屏障](Graphcore_IPU/README.md#两个-tile-如何交换中间结果) 和 [Cerebras 的 wavelet 触发](Cerebras/README.md#晶圆内的消息怎样启动计算)。
- **数据就绪后，缓冲何时可以复用？** 先跟读 [Wormhole 的环形缓冲](tenstorrent-wormhole-n150s/README.md)，再看 [Maia 100 的命令依赖](microsoft-maia-100/README.md)。
- **一帧图像在哪里推理？** 对照 [IMX500 的传感器内推理](sony-imx500/README.md)与 [STM32N657 的 NPU 算子放置](stm32n657-neural-art/README.md)。
- **遇到零值能省掉哪些工作？** 对照 [Eyeriss v2 的压缩域取数](eyeriss-v2/README.md)和 [Cerebras 的稀疏消息](Cerebras/README.md#为什么稀疏权重可以少发消息)。
- **工作集超出片上容量怎么办？** 看 [SN40L 的外存分层](SambaNova/README.md#从单-rdu-的三层存储到系统)、[CS 的外部权重流](Cerebras/README.md#外部系统怎样供给训练权重) 和 [端侧模型的内存预算](stm32n657-neural-art/README.md#一个中间张量占多少内存)。

## 原始资料

五篇迁入文章和原始图表可在来源仓的固定版本中查看。本站使用自绘教学图和已注明出处的文字。 [来源仓固定提交](https://github.com/microarch-flow/chip-architecture-wiki/tree/3086204c049a762eb59033f8141fba9e91f4c669) · [图片来源台账](https://github.com/microarch-flow/wiki/blob/main/docs/migration/chip-image-provenance.md)
