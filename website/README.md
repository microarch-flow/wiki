# 网站构建与维护

Wiki 与博客的共同写作和设计要求见 [Wiki 与博客设计规则](../docs/wiki-blog-design-rules.md)。

本网站使用 MkDocs Material。首页汇集技术系列。主仓原有十一域的文章按计算微架构、存储系统、芯片与系统互连、芯片开发与实现分配主导航；FAB 与芯片开发流程在同一系列。“算法与模型”的维护位置是本仓库的 `series/workload/`。`website/prepare.py` 将正文复制到 `.site-build/docs/`，然后 MkDocs 生成静态网站。导航按专题、章节和文章展开，当前页面高亮显示。文章开头的面包屑根据同一导航层级生成；已有上级页面可以点击，没有首页的分组显示为文本。

导航由 `website/hooks.py` 根据目录与 Markdown 标题生成。章节首页中，如果“阅读顺序”或“接下来怎么读”包含指向同一目录文章的编号列表，导航优先使用该顺序；未列出的文章按文件名排序。网站构建时，如果文章开头的“上级”链接与面包屑中的上级页面相同，会在网页中省略该行；不同的链接和原始 Markdown 均保留。

`website/ownership.py` 指定原有文章和芯片开发流程文章的主系列和主专题。按更具体的文件规则处理 HBM、FAB 良率等例外。文章可以从多个导读链接，但只能在主导航出现一次；构建会拒绝重复的主导航条目。新增文章时，检查其路径是否落在正确的规则内，并核对面包屑与阅读链接。

「半导体与电路基础」的导读、文章和配图位于 `series/semiconductor-foundations/`，发布在 `foundations/`。侧栏按系列导读中“文章知识关系”表格的编号排列十三篇正文，链接文字兼作短标题。旧“阅读顺序”锚点保留在表格之前。早期综合文章的旧网址按小节跳转到对应正文，已有配图保留原地址。第十三篇的离线实验位于 `pvt-and-path-delay/experiment.html`，系列配套 HTML 的发布清单见 [prepare.py 中的 FOUNDATION_COMPANIONS](prepare.py)。

门延迟与翻转能量合并后，旧的 `switching-energy-and-power/` 指向 `fanout-and-wire-delay/#energy`。供电压降与去耦合并后，旧的 `ir-drop-and-decoupling/` 指向 `supply-voltage-and-frequency/#supply-loop`。两个旧目录分别保留 GitHub 迁移说明和网站跳转页。带旧小节的书签会转到对应位置，原供电回路图也保留原网址。《从硅到门电路》的六个历史小节地址仍由构建脚本生成。

Workload 的十二个专题及七条源码移动映射维护在 `website/workload.py`。专题导读的“阅读顺序”编号链接决定侧栏正文顺序与短标题。“历史入口”下的编号链接单独形成可展开的子目录，七个兼容页从搜索排除。构建检查遗漏、重复、越界和目标存在性。源码按当前专题组织，已移动的文章继续使用历史公开路径，新旧源码引用均映射到同一页面。新增正文须加入对应导读，标题调整时保留旧锚点。

Workload 与推理系列共用本地 KaTeX 渲染。`website/tests/fixtures/workload-legacy.json` 记录首次重构前 70 个公开路径及 610 个正文锚点。`workload-foundation-anchors.json` 记录后续 86 页相对首份清单增加的 451 个锚点。`test_workload_refinement.py` 对照两份基线检查旧入口，并检查正文链接、导航、搜索和源码映射。`test_workload_examples.py` 用 Python 标准库复算基础与系统算例，可单独运行，也随完整网站测试执行。历史出处保存在 `docs/archive/workload/`。

微架构的正文按机制维护在 `series/microarchitecture/`：`00-overview/` 是系列导读，`01-datapath/` 至 `09-power-implementation/` 是九个技术专题，`reading-and-reference/` 收拢路线、指标与建模。系列首页只在该目录的 `README.md` 维护，封面由网站钩子生成。DMA、CIM 的九章与十章保留，源码省去旧的 `wiki/` 层。

`website/source-layout.json` 的 `microarchitecture` 条目按文件映射到原 COMPUTE、DMA、CIM 发布路径；新主题使用 `microarchitecture/` 路径。`prepare.py` 检查来源覆盖、目标冲突和主归属，并在构建目录生成来源到发布路径的导航元数据。`microarchitecture_navigation.py` 按源码目录组织侧栏，使用每个目录首页的编号“阅读顺序”决定顺序和短标题，要求覆盖该目录的全部文章及子目录首页。不能根据公开 URL 推断源码所在专题。

旧页面锚点由正文中的 `micro-legacy-anchor` 元素保留。`website/tests/data/microarchitecture-legacy-pages.json` 保存迁移前 173 页及正文锚点的基线；测试验证旧路径、锚点、搜索和唯一导航。历史 `wiki.old/`、`seed/`、写作任务和旧网站首页保存在 `docs/archive/microarchitecture/`，不参与发布。相邻文章只更新受迁移影响的源码链接。

存储系统的源码和导航按相同的六个专题组织，省略 RAM、HBF 等来源名称造成的重复层级。HBM 器件与接口文章位于 DRAM 命令与接口的阅读顺序中；HBM 的封装、成本与选型文章属于系统集成专题，两者通过正文链接关联。源码已迁入 `series/storage/` 下对应的专题目录；原发布网址保持不变。

“存储层级与数据路径”的导航按 `website/storage_navigation.py` 中的四组和阅读顺序生成。“系统基础”“访问路径与数据管理”“性能分析与瓶颈”“NPU 数据路径与存储组织”分别对应 `01-memory-hierarchy/` 下的 `01-system-basics/`、`02-access-paths/`、`03-performance/`、`04-npu-case/`。跨专题阅读路线、自测和参考资料位于 `series/storage/reading-and-reference/`，在网站中作为“查阅与练习”展示，不是第七个技术专题。根目录的总导读及 `01-reading/`、`02-reference/` 两组分别对应网站首页、阅读路线与自测、参考资料与工具；原 RAM 路线兼作阅读分组入口，并保留历史章节。页面路径和顺序由 `website/storage_navigation.py` 与 `website/source-layout.json` 共同维护。

“存储系统集成与选型”的专题导读、系统选型、封装子章、NPU 选型和 CXL/近存计算按 `website/storage_navigation.py` 的顺序展示。源码的 `06-system-integration/packaging/` 对应封装子章；CXL 文章位于专题根目录，仍发布在其历史网址下。调整或新增页面时，须同时更新源码映射、导航条目和来源位置校验。

其他 RAM 章节和 HBF 专题的文章目录使用编号阅读列表中的链接文字作为短名称。完整文章标题保留在正文、辅助技术标签与悬停提示中。章节首页可在 Markdown 中添加 `<!-- nav-title: 短名称 -->`，为侧边导航和上级面包屑指定短名称。没有短名称时，继续使用文章标题。

侧边导航由 `website/assets/javascripts/navigation.js` 补充交互：当前章节首页的标题可以展开或收起其目录，其他标题仍跳转到对应页面；长标题在可悬停设备上显示省略号并提供完整标题提示。触屏设备保留换行，以便查看完整名称。

## 仓内来源与发布路径

原有专题的源码位置由 `website/source-layout.json` 指定，暂存时映射回原发布路径。存储系统的六个源码目录依次为 `01-memory-hierarchy/`、`02-sram/`、`03-dram/`、`04-dram-controller/`、`05-hbf/`、`06-system-integration/`；共享图片位于 `assets/`。系列首页由 `series/storage/README.md` 维护。历史维护资料保存在 `docs/archive/storage/`，不参与发布。

芯片与系统互连的系列首页维护在 `website/interconnect.md`，仓库内的专题入口维护在 `series/interconnect/README.md`。九个专题的正文都位于 `series/interconnect/`，各专题以根目录的 `README.md` 为正文入口。`website/prepare.py` 将专题内容暂存到原有的 `专题名/wiki/` 发布路径，并为旧源码路径注册站内链接映射。BUS 原专题仓库说明保存在 `docs/archive/interconnect/BUS/README.md`，仍发布在原来的 `BUS/` 入口；其余互连历史资料不参与发布。专题源码位置由 `website/source-layout.json` 指定，主归属由 `website/ownership.py` 决定。侧栏直接展示专题首页及其章节；CPO 的章节按技术、产业、查阅和维护分组。未列入分组的新章节仍会显示，维护时应为它选择合适分组。

CPO 保留 101 个页面及 `CPO/wiki/` 公开路径。侧栏按技术与工程、产业与公司、学习与查阅、维护与模板四组展示；分组维护在 `website/hooks.py`，知识地图使用相同顺序。各目录首页的编号“阅读顺序”维护同目录文章及直接子目录的顺序和短标题；子目录通过其 `README.md` 链接排序。章节的 `nav-title` 注释用于侧栏和手机抽屉，正文及当前页面面包屑保留完整标题。更改标题时保留旧锚点，并检查全部页面的来源、导航、搜索和链接。

封装内芯粒互连的侧栏分组、短标题和顺序维护在 `series/interconnect/D2D/SUMMARY.md`。基础文章位于 `01-foundations/`，新接口案例位于 `02-interfaces/`，系统集成文章位于 `03-system-design/`，产品与系统案例位于 `04-product-cases/`；既有接口案例保留原源码与公开路径，通过知识地图归入“接口与案例”。新增文章时须将其列入一个分组；构建会检查遗漏、重复和无效链接。

旧源码路径映射只用于生成博客。指向 GitHub `main` 分支旧源码路径的链接不会自动跳转；固定历史提交中的旧路径仍可访问。

PCIe 的八章源码目录与侧栏章节对应。各章 `README.md` 的“推荐阅读顺序”同时维护顺序与文章短标题；完整标题保留在正文、当前页的面包屑和悬停提示中。知识地图提供全部文章索引，不作为另一套导航配置。标题调整后的旧锚点由正文中的 `pcie-legacy-anchor` 元素保留。若兼容锚点位于一级标题之前，须在 front matter 中同步声明 `title`，避免网页标题退回文件名。测试检查原公开路径、锚点、网页与搜索标题、搜索收录及阅读列表覆盖。新增文章须同时加入所属章的阅读列表和知识地图。

SerDes 的九章正文和查阅资料与源码目录对应，各章 `README.md` 的“阅读顺序”维护文章顺序和侧栏短标题，`nav-title` 注释维护章节短标题。正文标题和当前页面面包屑保留完整名称。既有页面继续发布在 `SERDES/wiki/`；修改标题时保留原有锚点，新增文章须加入阅读列表并检查导航和搜索。教学 SVG 位于专题 `img/`，窄屏显示规则维护在 `site.css`。

加速器互连的六章与 `series/interconnect/SCALEUP/` 的六个编号目录对应，仍发布在 `SCALEUP/wiki/` 下。各章 `README.md` 的“阅读顺序”维护文章顺序与短标题。专题目录收录 30 页，包含两机四卡 AllReduce 的逐方向算例。原 CUDA／HIP 对端访问页按书签转到访问语义章的合并正文。根导读保留原标题和三个小节锚点，图解使用专题内 SVG。新增文章须同步加入阅读列表，并通过覆盖、导航、搜索、源码链接和旧锚点测试。

系统网络的七章与 `series/interconnect/NETWORK/` 的七个编号目录对应，继续发布在 `NETWORK/wiki/` 下。各章 `README.md` 的“阅读顺序”维护文章顺序与短标题。目录收录 33 页。另保留 RDMA 完成篇的旧网址，按书签进入 TCP 与 RDMA 缓冲区主文的对应小节。根导读沿用原标题锚点和三个原小节锚点，机制图位于专题内 `img/`。新增文章须更新阅读列表，并验证正文、导航、搜索、源码链接、图形及旧入口。

一致性与内存互连的六章由 `website/hooks.py` 的 `COHERENCE_CHAPTERS` 关联源码目录和章节导读。各章“阅读顺序”维护文章顺序与短标题，`nav-title` 注释维护章节短标题。第四章沿用根目录的 `cxl-host-memory.md` 作为导读，文章位于 `04-cxl/`；构建通过专用 `Page` 子类将导读识别为章节首页，不改变其文件名、公开 URL 或 canonical URL。构建检查各章正文是否恰好归入导航。合并后的 MSI 旧址保留分节跳转，退出导航与搜索。测试核对现行页面、阅读顺序及历史链接。图解使用专题内 SVG，不依赖运行时图形库。

NoC 的十个阅读分组、文章短标题和顺序维护在 `series/interconnect/NOC/SUMMARY.md`，网站通过 `website/noc_navigation.py` 读取暂存的知识地图。九个原章节导读归入“查阅与练习 → 原章节入口”。新增文章时，须在知识地图中将它列入一个分组；构建会检查页面是否遗漏或重复。文章的“上级”指向当前阅读分组，历史导读链接标为“原章节”；面包屑也显示当前分组。部分历史源码目录名与阅读分组不同，归属以知识地图为准，发布路径仍保持原状。

电路与时序文章及其图片目录也在 `website/source-layout.json` 中配置。调整源码目录或添加存储系统文章时，应同步检查映射和文章的导航归属；暂存目录中的旧路径保持不变。存储层级与数据路径的文章映射按文件记录，因此新增文章时需明确选择公开路径，并更新 `website/storage_navigation.py`。构建会检查来源覆盖、路径边界、导航分组和发布路径冲突，避免遗漏或重复发布文件。

跨专题的历史评审记录保存在 `docs/reviews/`，构建时暂存到 `reviews/`，保留原公开地址。评审页面不出现在网站导航和站内搜索结果中。目录中的 Markdown、第三轮盲测脚本和参考数据仍可通过原地址访问。评审结论对应当时的正文基线；打磨文章时，应结合当前正文和资料重新核对。

暂存时，构建根据实际复制的文件，将源码中指向其他已发布源码的相对链接转换到对应暂存路径；原文件不变。网站首页等模板中的 HTML URL 按最终站点路径编写，不执行此转换。改动链接或目录后，应分别检查仓库源码链接与生成网站链接。

`website/series.json` 可以为仓内系列分别指定源码目录和发布路径。例如，Workload 的源码是 `series/workload/`，发布路径仍为 `external/workload-wiki/`。芯片开发流程从 `series/chip-development/process/` 暂存，FAB 由十一域映射单独暂存。修改源码目录不必改变公开地址。仓内来源必须有唯一的 `README.md` 或 `index.md`；文章和图片留在所选目录内。构建会拒绝符号链接、路径越界及输出冲突，并排除 `AGENTS.md`、`task.md`、`wiki-plan.md`、`raw/`、`wiki.old/`、`seed/` 和非文章／图片附件。其他 Markdown 仍可能发布，加入仓内系列前必须逐项检查其公开范围。`series/` 是正文维护位置，`.site-build/` 是生成目录。

芯片开发与实现沿用流程与 FAB 两组源码。归属由 `website/ownership.py` 维护，侧栏的顺序和短标题来自章导读中的编号阅读列表。跨专题文章显示在主归属中，原章节导读可继续提供正文链接。源码目录的首页不属于当前专题时，侧栏直接显示其中相关的文章。`website/tests/fixtures/chip-development-legacy.json` 保存 144 个公开路径和 1,756 个旧正文锚点。改名或合并小节后，把兼容锚点放在同页对应的阅读位置，并随网站测试检查旧链接及搜索。

新版计算微架构的正文与专题导读维护在 `series/microarchitecture-v2/`，通过 `website/series.json` 的本地系列配置发布到 `microarchitecture-v2/`。首页与顶栏进入新版；旧版 `series/microarchitecture/` 保持历史 URL，在同一系列的「旧版资料」分组中可访问。新版九个编号目录按目录顺序导航，正文文件名使用计划书中的稳定编号前缀；专题导读中的未发布条目是纯文本，实际发表后再加链接。知识关系图使用 SVG（可直接查看），同目录下的 Graphviz `.dot` 源可用于更新图形：`dot -Tsvg knowledge-map.dot -o knowledge-map.svg`。重构依据见 [计算微架构重构计划书](../docs/microarchitecture-v2-plan.md)。

新版存储系统的正文与专题导读在 `series/storage-v2/` 独立建设，发布路径为 `storage-v2/`。重构期间 `prepare.py` 单独暂存新版，`hooks.py` 在原存储系列首页及导航中提供新版入口；八个主系列的登记与旧版存储源码、历史公开路径均保持不变。十二个专题按编号目录顺序导航，未发布的计划条目只使用纯文本，发表正文后再添加链接。静态知识关系图采用 SVG，并保留 `.dot` 源。重构依据见 [存储系统重构计划书](../docs/storage-v2-plan.md)；`test_storage_v2_guides.py` 检查新旧入口及新版导读的导航、搜索、图解和站内链接。

新版芯片与系统互连的正文及专题导读在 `series/interconnect-v2/` 独立建设，发布路径为 `interconnect-v2/`。重构期间，`prepare.py` 单独暂存新版，`hooks.py` 在原互连系列首页和导航中提供新版入口；八个主系列的登记、旧版互连源码及历史公开路径保持不变。各专题按编号目录导航，未发布的文章计划不添加正文链接，真实正文发布后再更新导读及计划。重构依据见 [芯片与系统互连重构计划书](../docs/interconnect-v2-plan.md)；`test_interconnect_v2_guides.py` 检查新旧入口、导读与发布链接、导航和搜索。

当前生产配置只使用本仓库的正文，不需要检出或联网读取旧来源仓库。仓内内容变更随主仓 `main` 推送发布。

## 可选：增加来自其他仓库的技术系列

网站使用 `website/series.json` 配置系列。系列可以用 `group` 填写所属阅读问题，以 `background` 写明建议阅读基础；两个字段均可省略。系列仍可从首页进入。若以后确需从其他仓库构建，可以在 `series` 数组中添加一个对象，例如：

```json
{
  "title": "示例系列",
  "description": "这个系列的一句简介。",
  "source": {
    "slug": "example-series",
    "repository": "example-owner/example-repository",
    "ref": "main",
    "directory": "docs/blog"
  }
}
```

这是配置格式示例，不代表已接入该仓库。`repository` 使用 GitHub 的 `owner/repository` 格式。`ref` 可以是分支、标签或完整提交 SHA；使用分支时，每次构建读取该分支当前版本，构建日志会记录实际取得的提交。`directory` 是相对于仓库根目录的目录。`slug` 是系列的稳定标识，只能使用小写英文字母、数字和连字符，不能与其他系列重复。系列标题不能重复。外仓系列的保留名称有“首页”“系列”“计算微架构”及旧称“微架构”。

构建时，`website/prepare.py` 获取指定版本，只将所选目录复制到临时构建目录。网站在首页和系列目录生成入口，并把文章加入统一导航、面包屑和搜索索引。其他仓库不需要单独发布 GitHub Pages。文章位于 `external/<slug>/` 下；**修改 slug 会改变该系列的 URL**。现有 Wiki 文章的路径不变。

选定的目录必须有且只有一个 `README.md` 或 `index.md` 作为系列首页。文章使用小写 `.md` 扩展名。子目录可以按同一方式设置首页；章节首页的编号阅读列表可决定同目录文章的导航顺序。请把文章引用的图片和其他文件放在选定目录内，并检查指向目录外文件的链接。外部 `source` 的跨仓库或目录外链接不会自动改写。构建时会拒绝符号链接，不会复制 `.git` 元数据；如果源文件与 Markdown 生成的页面占用同一输出路径，也会报错。

**公开范围以整个所选目录为准**：其中的文章和资源都可能发布。接入前应先确认目录内容适合公开；不要把密钥或不应公开的资料放入该目录。来源不可访问、目录缺失或首页不符合要求时，构建会失败，不会静默省略该系列。

配置外部 `source` 时，构建从 GitHub 通过 HTTPS 获取公开仓库。本地预览也可以使用已检出的目录，避免联网：

```text
本地来源目录/
├── example-series/          # 上述 slug 对应的仓库检出目录
└── another-series/          # 如果配置了第二个来源
```

```sh
python website/prepare.py --source-root /path/to/本地来源目录
mkdocs serve
```

使用 `--source-root` 时，每个外部系列都必须有对应的本地检出目录；构建使用目录中的实际文件，包括未提交的修改，不校验其是否与 `ref` 一致。正常发布流程则按 `ref` 从 GitHub 获取版本。私有仓库需要另外配置有读取权限的检出步骤和凭据，再让构建使用这些本地检出目录；当前 workflow 没有自动配置私有仓库凭据。

每个系列对象必须有 `title`、`description`，以及 `local`、`source`、`page`、`url` 中恰好一个。`page` 指向已放入构建目录的本地 Markdown 页面；`url` 指向独立网站的 HTTPS 地址。独立网站仍可添加入口，但其文章不会自动进入本网站的搜索索引。

总入口继续使用当前 `/wiki/` 路径。站点名称在 `mkdocs.yml` 的 `site_name` 中修改。

## 本地预览

需要 Python 3.11 或 3.12，以及可访问 Python 包仓库的网络。首次运行：

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-site.txt
python website/prepare.py
mkdocs serve
```

根据命令输出打开本地地址。编辑正文、存储系统系列首页、`website/home.md`、`series/microarchitecture/README.md`、`website/series.json`、`website/visuals.md` 或网站资源后，重新执行 `python website/prepare.py`，再启动或刷新预览。如果用本地检出替代配置中的外仓 `source`，重新执行时也要带上 `--source-root`；仓内 `local` 来源不需要该参数。`.site-build/` 是可重新生成的构建目录，不要直接在其中维护正文。

要只生成静态文件：

```sh
python website/prepare.py
mkdocs build
```

输出目录为 `.site-build/site/`。中文搜索使用 `jieba`；Mermaid 代码块由主题处理。没有联网的读者也可以使用已加载的网页和本地资源，实际离线能力仍取决于浏览器缓存与访问方式。

搜索保留中文分词，并关闭英文词干化。Material 对普通查询会追加前缀通配符；若索引先把 `UCIe` 词干化为 `uci`，搜索完整名称反而可能漏掉该词。关闭词干化后，协议名按原词和前缀匹配；英文单复数等词形不会自动归并，必要时分别搜索。

构建时，`website/hooks.py` 会根据自定义 CSS 和 JavaScript 的内容生成版本参数，避免新页面继续使用浏览器缓存的旧资源。

推理运行时、Workload、新版互连，以及显式标记的编译器文章中的数学公式使用仓内 KaTeX 渲染，不依赖运行时访问外部 CDN。窄屏下的长公式可以横向滚动，并可通过键盘聚焦。其他系列的 Markdown 解析保持原有方式。

推理运行时的源码按九个专题维护。`website/inference.py` 保存 15 篇旧文的源码到公开路径映射；正文移动后仍发布到原 `series/inference-runtime/topics/` 地址。每个专题首页的编号“阅读顺序”决定侧栏顺序与短标题，构建拒绝漏列、重复或放错专题的文章。新增文章直接使用专题路径，不创建第二份旧文正文。

`website/tests/fixtures/inference-legacy.json` 记录重组前 18 个页面及 277 个实际 DOM 锚点；正文中的 `inference-legacy-anchors` 将旧片段定位到相关说明。`test_inference_refinement.py` 检查旧 URL、锚点、全文链接、导航、搜索和唯一发布位置。`series/inference-runtime/examples/verify_examples.py` 另外运行 9 项公式与教学事件模型检查；这些不属于 GPU 性能验收。Python 示例通过 GitHub 源码链接提供，不作为网站正文发布。

编译器与运行时系统新版在 `series/compiler-runtime/` 独立建设，计划见 `docs/compiler-runtime-plan.md`。重构期间，`prepare.py` 在暂存旧推理运行时的同时暂存新版目录，`hooks.py` 在旧系列首页和导航中提供新版入口，不改变八个主系列的登记及现有 URL。`test_compiler_runtime_guides.py` 核对文章基线、旧文迁移清单及新导读的链接、图解、导航和搜索。新版稳定并确认退役方案后，再统一切换主系列入口及链接兼容策略。

芯片架构实例的系列首页按芯片类别列出产品。每组的编号列表同时维护侧栏顺序和短标题，构建检查全部文章是否各出现一次。产品目录的 `README.md` 在组内按文章显示，沿用该目录的公开地址。面包屑中的类别链接指向系列首页的对应小节。测试用 `website/tests/fixtures/chip-architecture-legacy.json` 核对已发布的页面和锚点。

构建完成后，可以运行 `python -m unittest discover -s website/tests`，检查各页面的当前导航项和面包屑链接。

## 发布到 GitHub Pages

仓库管理员在 GitHub 仓库的 **Settings → Pages → Build and deployment → Source** 中选择 **GitHub Actions**。将网站配置和内容提交并推送到 `main` 后，`.github/workflows/pages.yml` 会构建并部署；也可以在 Actions 页面手动运行该 workflow。检查运行结果，以 GitHub 显示的部署地址为准。

主站的日常发布由本仓库 `main` 推送或手动运行 Pages workflow 触发。旧 Workload 仓库的通知工作流和主站的 `content-updated` 监听均已退役。旧仓的修改不会进入主站；请直接修改主仓内的正文。若以后配置新的外部来源，必须另外设计并审核其更新方式。

当前配置的预期地址是 `https://microarch-flow.github.io/wiki/`。若更换仓库或使用自定义域名，应调整 `mkdocs.yml` 中的 `site_url` 和 `repo_url`，并按 GitHub 的方式配置发布与域名。GitHub Pages 网站可能公开可访问，发布前请确认内容适合公开。

## 内容和图解

- 系列正文位于 `series/`。`wiki.old/`、`task.md`、`seed/` 和 `docs/archive/` 不在网站构建范围内。
- 首页序章、技术层次导读与推荐阅读路径维护在 `website/home.md`，技术层次图位于 `website/assets/images/inference-system-map.svg`，知识关系图位于 `website/assets/images/knowledge-map.svg`。「八个系列分别研究什么」使用 `website/series.json` 中的 `group` 与可选的 `background`，按阅读问题生成系列概览表。问题和各组内的系列均按配置中首次出现的顺序排列。旧地址 `/series/` 通过 `website/series-redirect.html` 跳转到首页的 `#series`。新版计算微架构系列首页维护在 `series/microarchitecture-v2/README.md`，旧版资料仍在 `series/microarchitecture/`；存储系统系列首页维护在 `series/storage/README.md`。精选文章列表维护在 `website/articles.md`，互动图解维护在 `website/visuals.md`，图形与脚本位于 `website/assets/`。精选文章直接引用现有正文，后续可逐篇修改原文。
- 各系列首页的封面由 `website/hooks.py` 结合标题、导语和配图生成。该文件指定配图的发布路径、替代文字和图注。「半导体与电路基础」复用《从硅到门电路》目录中的硅共价键图，其余封面图位于 `website/assets/images/series-covers/`。
- DRAM 图解只表示一次显式 PRE 读流程的逻辑阶段，不给出周期数或替代器件规格。
- 双缓冲图解假设搬运和计算各占一个周期，且资源访问不冲突。它不代表实际设备的实测性能。
- 电路与时序文章维护在 `series/microarchitecture/02-pipeline/electrical-timing-foundations.md`，原理图位于其相邻的 `img/`。暂存后仍使用原根文章和 `img/` 路径。公式区和路径卡片使用文中的 HTML 及 `site.css` 样式；构建时 `website/hooks.py` 只为该页添加阅读布局容器。公式不依赖外部脚本。
- 6T SRAM 文章通过 `website/hooks.py` 在正文标记处插入读写图解；模板位于 `website/partials/sram-demo.html`，状态与控制逻辑位于 `website/assets/javascripts/sram.js`。结构图和操作步骤都是教学示意，不是电路仿真。
- RAM 概览通过正文标记插入 cache miss 与后续复用图解；模板为 `website/partials/ram-overview-demo.html`，状态与控制逻辑为 `website/assets/javascripts/ram-overview.js`。图解采用文章中的两次顺序读取示例；路径示意图分别提供桌面和窄屏版本。
- 修改图解时，同步检查状态文案、相关约束、链接，以及键盘操作和减少动态效果的设置。

## 专题目录与排程实验

新版存储、互连和编译器的专题导读在源码中保留五列表格。网页构建时，`website/hooks.py` 按原顺序生成纵向目录，保留每篇的目标、前置知识和深化标记。文章链接仍由 Markdown 和 MkDocs 处理。结构不同的表格保持原样。

两列矩阵的排程实验嵌在[静态调度](../series/compiler-runtime/03-mapping-and-planning/c03-static-execution-planning.md)的 `column-schedule` 标记处。控件位于 `partials/column-schedule.html`，时间计算在 `assets/javascripts/visuals.js`。无脚本时直接读文中的四行对照。每次调整要同步核对单槽与双槽、写回次序和共享端口的约束。

## 文章评论

具体文章底部的 Giscus 评论由 `website/comments.py` 在静态 HTML 生成后添加，不参与正文、目录和搜索索引。系列首页、专题导读、知识地图、归档和未加入主导航的旧页面不加载评论组件。需要临时关闭某篇文章的评论时，可在该篇 Markdown 的 YAML 元数据中设置 `comments: false`。

Giscus 使用 `mkdocs.yml` 的 `extra.comments` 配置。启用前需要为公开仓库开启 Discussions、安装 [Giscus GitHub App](https://github.com/apps/giscus)，并从 [Giscus 配置页](https://giscus.app/zh-CN) 获取真实的 `repo_id`、`category` 和 `category_id`。启用时将 `enabled` 设为 `true`，若配置不完整，构建会明确报错。关闭评论功能只需将 `enabled` 改为 `false`，GitHub 中既有讨论不会因此删除。

讨论按 `site_url` 对应的公开文章 URL 路径匹配，标题或仓库内的源码目录变化不会产生新的讨论；如果确需改变公开 URL，须保留原讨论映射（或迁移 GitHub 中对应讨论）。读者接近文章底部时加载评论框，发表评论需要 GitHub 账号。
