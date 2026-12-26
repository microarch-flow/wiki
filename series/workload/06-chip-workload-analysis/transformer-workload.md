# Transformer 工作负载：prefill、decode 与 KV 容量

上级：[专题导读](README.md)

<span id="transformer-workload" class="workload-legacy-anchor"></span>
<span id="这页在回答什么问题" class="workload-legacy-anchor"></span>
<span id="为什么必须先把-transformer-拆成两个阶段" class="workload-legacy-anchor"></span>
<span id="分阶段的逐算子画像" class="workload-legacy-anchor"></span>
<span id="可建模参数" class="workload-legacy-anchor"></span>
<span id="硬件连接" class="workload-legacy-anchor"></span>
<span id="archax-建模" class="workload-legacy-anchor"></span>
<span id="一句话理解" class="workload-legacy-anchor"></span>
<span id="workload-characterization" class="workload-legacy-anchor"></span>


用同一层 Transformer 处理四个输入位置，再多算一个位置。新位置数少了四分之三，权重读取量也会少四分之三吗？

这取决于权重从哪里来。下面固定一个全因果的自回归解码器，分开数**运算量、需要保留的数据、跨过指定接口的字节**。ViT、双向编码器和一次性轨迹预测也能用 Transformer，执行时未必有下面两个阶段。

## 阶段改变了矩阵形状

用[“红杯在”的例子](../generative-models/autoregressive-generation.md#一次生成的步骤)。起始标记和三个字共四个输入位置。提示处理（prefill）结束，用最后一行的分数选出了“桌上”。此时已知五个 token，但各层缓存只写入了**前四个位置**。

接着把“桌上”送入模型做一次增量生成（decode）。这一轮只新算第五行。在每个注意力层，第五行的查询要和前四行及自己的键比较，再用相应的值做加权求和。第五行的键和值也会写入缓存，供下一轮复用。

这里仅统计推理前向。训练还要做反向传播，通常需要保留部分中间结果，或在反向时重新计算。推理省去了反向传播，跨轮使用的 KV 仍然占用存储。

## 同一层的两次前向

先看一个请求的一层。输入每行有 64 个数。4 个查询头各用 16 维，两个查询头共用一组键和值，所以只有 2 个 KV 头。权重和 KV 都用 FP16，每个数 2 B。前馈网络（FFN）用两层线性变换，宽度从 64 扩到 128，再回到 64。

**第一步，数每个位置重复做的乘加。** 每个位置都要经过六次线性投影，各次投影的输入来自不同的计算步骤。一个权重参与一次乘加（MAC），按 2 FLOP 记。

| 用途 | 权重形状 | 元素总数 |
| --- | --- | ---: |
| 查询 Q、输出投影 | 各 $64\times64$ | 8,192 |
| 键 K、值 V | 各 $64\times32$ | 4,096 |
| FFN 的两次投影 | $64\times128$ 与 $128\times64$ | 16,384 |
| 合计 | 每个输入行都要用到 | 28,672 |

每个新位置用 $28{,}672\times2=57{,}344$ FLOP。先忽略偏置、归一化、位置处理、softmax、激活和词表投影。

**第二步，数每个查询能看到的位置。** 在[注意力](../01-foundation-model-components/attention-and-transformer.md)中，一对可见位置在一个头上需要 16 次乘加求分数，再用这个位置的权重对 16 个值分量做乘加。四个查询头共 $4\times(16+16)\times2=256$ FLOP。

注意，两个查询头即使共用同一个键，它们提出的查询也不同。这里仍要算四份点积。

| 一层、单请求 | 四位置 prefill | 下一位置 decode |
| --- | ---: | ---: |
| 新输入矩阵 | $[4,64]$ | $[1,64]$ |
| 有效因果位置对 | $1+2+3+4=10$ | 5（含当前） |
| 投影与 FFN | 229,376 FLOP | 57,344 FLOP |
| 注意力有效矩阵乘 | 2,560 FLOP | 1,280 FLOP |
| 以上合计 | **231,936 FLOP** | **58,624 FLOP** |
| 读取已有 KV / 追加新 KV | 0 / 512 B | 512 B / 128 B |

**第三步，指定在哪个接口数字节。** 在持久 KV 缓冲区，每个位置保存 K、V 各一份，每份有 2 个头，每头 16 个数，共 $2\times2\times16\times2=128$ B。

假设历史项各读一次，新项各写一次，当轮的新数据直接送给计算单元。第五行计算开始前有 512 B 历史。结束时保存 640 B。前者是这轮读出的历史数据量，后者是此刻的有效容量。

上表计有效因果位置对。若内核先做完整 $4\times4$ 的两次乘法再屏蔽上三角，注意力部分实际执行 4,096 FLOP。分块、KV 头复用与缓存命中都可能改变跨内存边界的字节数。此处的手算给出了核对执行图的基准。

## 权重流量与 KV 流量分开

这层的 28,672 个权重恰好占 **56 KiB**。假设每轮都要从外存读一遍，轮内可以把同一批权重用于所有新位置。四行一起算时，平均每行分摊 14 KiB。只算第五行时，这一行要承担全部 56 KiB。新位置少了四分之三，整轮读取权重的字节数没变。

现在让历史长度 $T$ 改变，其他条件不变。假设历史 KV 也都来自外存。只比较这两项读取，不含新增 KV 的写入、激活或其他流量。

| 执行前的历史位置数 | 每轮权重读取 | 历史 KV 读取 |
| ---: | ---: | ---: |
| 4 | 56 KiB | 512 B |
| 448 | 56 KiB | 56 KiB |
| 896 | 56 KiB | 112 KiB |

为什么是 448？一行 128 B，$56\times1024/128=448$。**这个交点只表示两项读取字节数相等。** 若把四条等长请求合成一批、共享一次权重读取，历史又互不共享，交点就移到每条 112 个位置。若部分权重常驻片上，跨外存接口读到的权重更少。

只看单个 FP16 线性层，每个权重读一次、做一次乘加，计算强度约 1 FLOP/B。若 $B$ 行共享这次读取，只计权重时强度就变成 $B$ FLOP/B。加入激活、缓存和额外读写后，要按[同一存储接口](../../storage-v2/12-performance/l02-hierarchy-traffic-and-bandwidth-budget.md)重新计数。哪一项最终让执行单元等待，还要看重叠和有效带宽。

<span id="kv-cache同时压垮容量和带宽的状态" class="workload-legacy-anchor"></span>

## KV 容量的明确例子

换一个较大的例子。假设每层都保留完整历史，每个请求单独存放，所有层的配置相同。下面的 $T$ 是观察时已经保存的位置数，$B$ 是请求数。

$$
C_{KV}=2LBT h_{kv}d_hs
$$

$L$ 为层数，$T$ 为每条序列长度，$s$ 为每元素字节数。构造 $L=32,B=1,T=4096,h_{kv}=8,d_h=128,s=2$，得到 512 MiB；若 KV 头为 32，则为 2 GiB。分页碎片和量化元数据另计。

这个公式不适用于所有压缩 KV 或混合架构。SSM 层和 attention 层应分别计量，见 [SSM 工作负载](ssm-workload.md)。

## 算法结构与内核实现分开

[FlashAttention](https://arxiv.org/abs/2205.14135) 通过分块避免把完整分数矩阵写回 HBM。[GQA](https://aclanthology.org/2023.emnlp-main.298/) 让查询头共享 K/V，改变上面每行的字节数。[分页](../../compiler-runtime/07-model-execution/g05-paged-kv-cache.md)改变缓存怎么分配。三项收益不能简单相乘。

显式 attention 分数容量也不等于实际峰值内存。norm、布局变换、采样和内核启动虽 FLOPs 较小，仍可能出现在关键路径中。

<span id="参考来源" class="workload-legacy-anchor"></span>

## 测量与跨专题边界

记录输入长度、输出长度、batch/并发、权重和 KV 精度、设备、内核及缓存策略。服务指标还要区分首 token 延迟、后续 token 间隔与总请求时间。

本页负责模型工作量和存储规模；调度、前缀复用和服务 SLO 的主要入口是[推理运行时](../../inference-runtime/README.md)。Pope 等论文的测量来自其 TPU 配置，不能直接作为所有 GPU/NPU 的固定瓶颈结论。

## 来源与延伸

- [Efficiently Scaling Transformer Inference](https://arxiv.org/abs/2211.05102)
- [FlashAttention](https://arxiv.org/abs/2205.14135)
- [GQA](https://aclanthology.org/2023.emnlp-main.298/)
