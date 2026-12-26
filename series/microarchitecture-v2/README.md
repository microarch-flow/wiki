# 计算微架构

同样一个点积，芯片可以用一个乘加单元逐项累加，也可以让四个单元各算一项。多给三个单元，结果能早几拍到？这取决于操作数能否同时送达，也取决于谁把四份结果加起来。计算微架构研究的就是这些硬件怎样分工、连接和配合。

## 从共同基础到不同计算架构

先用纸笔算一遍。第一组数是 2、1、3、4，第二组是 3、5、2、1。把相同位置的两个数相乘，再把四个乘积相加：

**2 × 3 + 1 × 5 + 3 × 2 + 4 × 1 = 6 + 5 + 6 + 4 = 21**

如果只用一个乘加单元（MAC），每拍能把一份乘积加到已有的和里，部分和就依次变成 6、11、17、21。第 2 拍为什么能用上第 1 拍的 6？顺着[累加器的反馈线](01-foundations/a03-multiplication-and-accumulation.md#mac)就能找到它。

如果四对数能同时送到四个单元，一拍后得到的是 6、5、6、4。假设有额外的加法器，每层加法用一拍。第 2 拍同时算出 11 和 10，第 3 拍才能得到 21。单元增加到四个，这个点积只早了一拍。

若有四个独立的点积要算，还可以让[四个单元各自负责一个输出](04-compute-arrays/d01-macs-and-array-data-paths.md#parallel-macs)。假设每个单元每拍都能取到一对输入，4 拍就能一起交付四个点积。

所以，比较两套硬件时，先分清要让**第一个结果更早到**，还是要让**同样长的时间内交付更多结果**。若还得从内存取数，第一拍要用的四对数能同时送到吗？

## 九个专题的知识关系

<figure class="micro-v2-map micro-v2-map-wide" markdown="1">

[![九条阅读路线的关系：共同计算基础分别衔接 CPU、GPU、计算阵列、数据搬运与其他计算范式；计算及搬运机制汇入多资源协作，进一步分析系统性能；GPU 与计算阵列还关联专用和稀疏计算。](assets/knowledge-map.svg)](assets/knowledge-map.svg)

<figcaption>箭头表示知识衔接，虚线指向可选拓展，并非必须逐条完成的先修顺序。理解多资源协作不要求先学完 CPU、GPU、阵列和 DMA 四条路线。性能分析贯穿所有专题。点击可查看大图。</figcaption>
</figure>

九个专题共 37 篇正文。可以按表中顺序阅读，也可以直接从[手头的工程问题](#按学习目标选择)进入。

| 专题 | 核心问题 | 建议先了解 | 篇数 |
| --- | --- | --- | ---: |
| A · [共同计算基础](01-foundations/README.md) | 怎样把逻辑门和寄存器组织成能够持续执行运算的硬件？ | 逻辑门、触发器、时钟 | 8 |
| B · [指令执行与 CPU](02-cpu/README.md) | 硬件怎样在保持程序语义的前提下并行执行指令？ | 数据通路、流水线与依赖 | 8 |
| C · [并行执行与 GPU](03-parallel-execution/README.md) | 多个通道和执行上下文如何共同使用硬件资源？ | 执行机制；指令接口基础 | 3 |
| D · [计算阵列与数据流](04-compute-arrays/README.md) | 多个乘加单元怎样传递、驻留和复用数据？ | 乘加、数据通路与流水线 | 3 |
| E · [数据搬运与处理引擎](05-data-movement/README.md) | 独立引擎怎样生成数据请求、处理返回并改变数据格式？ | 控制与握手；存储及互连接口 | 3 |
| F · [多执行实体与资源协作](06-resource-cooperation/README.md) | 数据和资源何时可用，多个计算及搬运引擎怎样协作？ | 计算或搬运引擎的工作过程 | 3 |
| G · [专用计算与稀疏计算](07-specialized-compute/README.md) | 怎样用专用资源处理复杂运算，又怎样避免无效运算？ | 乘加与数据通路，按需了解阵列和搬运 | 2 |
| H · [性能分析与设计权衡](08-performance/README.md) | 增加资源为何不一定更快，怎样权衡性能、面积与能耗？ | 执行机制和资源协作 | 2 |
| I · [其他计算范式](09-compute-paradigms/README.md) | 改变计算资源、计算位置或数值载体，会怎样改变计算过程？ | 按需了解阵列与存储 | 5 |

## 按学习目标选择

- **已有逻辑门和触发器，谁决定何时换一组输入？** 先看[电路如何按状态更新数据](../semiconductor-foundations/digital-control/README.md#datapath-control)，再看[四组数怎样共用乘法器](01-foundations/a01-state-and-control.md#select-decode)。如果下游突然停住，接着读[握手与反压](01-foundations/a07-handshake-and-backpressure.md)。
- **一条指令停住，后面的工作能先算吗？** 先读 [CPU 怎样选择就绪指令](02-cpu/b03-dynamic-issue-and-out-of-order-execution.md)，再比较 [GPU 怎样切换就绪线程组](03-parallel-execution/c02-simt-and-warp-scheduling.md)。两者可以提前做的工作不同。
- **阵列在等输入，先加带宽还是加缓冲？** 在 [H100 的双缓冲时间线](../chip-architectures/nvidia-h100-sxm/README.md#双缓冲能重叠多少时间)上找出哪一刻缺少空槽。再把[两个槽放在同一个存储端口后面](06-resource-cooperation/f01-overlap-and-buffer-reuse.md#shared-port)，看问题怎样改变。
- **算力翻倍，推理为什么没有快一倍？** 从[矩阵乘法里的 48 ns 等待](08-performance/h01-task-time-and-bottlenecks.md#execution-timeline)找出供数空档。接着看[一行注意力分数怎样做 Softmax](07-specialized-compute/g01-specialized-functions-and-reduction.md)。加速矩阵乘法后，其他工作仍需单独计时。
- **换一种计算方式能减少多少数据移动？** 对照[近存和数字存内计算](09-compute-paradigms/i02-near-memory-and-digital-cim.md)的读写路径，再看[模拟存内计算](09-compute-paradigms/i03-analog-computing-in-memory.md)需要哪些转换电路。

## 与相邻系列的分工

操作数从哪里来，怎样交到计算单元手上？可以读[存储系统](../storage/README.md)和[芯片与系统互连](../interconnect/README.md)。

如果想从一次推理往下看，先从[算法与模型](../workload/README.md)确定计算内容，再看[推理运行时](../inference-runtime/README.md)如何安排执行。本系列接着解释硬件收到任务之后的工作。

## 版本说明

[旧版资料](../microarchitecture/README.md)仍按原地址保留。需要了解具体接口和建模细节，可以继续查阅 [DMA 与异步数据搬运](../microarchitecture/05-dma/README.md)及[存内计算](../microarchitecture/08-in-memory-computing/README.md)。
