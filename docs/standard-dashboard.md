# 用一个原生文本节点运行 Dashboard

## 打开与操作

在仓库根目录执行以下命令。验证环境为 Linux、Python 3.13、Node 24 和 Chromium。[共享构建](../standard/dashboard/shared-font.sh) 直接调用当前工作树的 `standard/build.sh`。语言与显示规则都来自同一提交，构建字体时不读取应用。Dashboard 与计数器使用字节一致的 `dist/standard/Standard.ttf`。

```sh
python3 -m pip install -r requirements.txt
bash standard/dashboard/build.sh
python3 standard/dashboard/serve.py
```

用 Chromium 打开 <http://127.0.0.1:8192/>。要主动禁用 WebAssembly，可用 `--js-flags=--jitless` 启动 Chromium。打开页面后先看依赖和模块进度。标题显示 Dashboard · Ready 且卡片出现后即可点击，随后可以断网操作。请通过 HTTP 打开，模块、Lua 和字体都使用相对地址。新页面只有一个 main 和一个显示文字的 Text，CSP 禁用 Worker。新路径全程不调用 Canvas、离屏图形接口或 Wasm。独立计数器的旧入口和旧测试保留在 standard/ 下。

- 依次点击收入、新客户、收入，核对收入回到 $1,250.00，新客户仍为 1,543。右上日历把四卡统一切到上期，再点击恢复本期。
- 选择 7 天，核对 Dec 25 – Dec 31、桌面 2,025、手机 1,629。在 Documents 勾选前两行。表头半选，此时再点表头会全选，再点一次清空。
- 保持 2 项选中，从 Analytics 进入 Team，再点两次 Back。图表和表格应保留 7 天和 2 项。重复进入同一页不会多压一层历史。Reports 汇总所选项，未选择时汇总全部。Data Library 与首页共用选择。
- 左上按钮在桌面折叠，在手机展开。侧栏还可进入 Lifecycle、Projects、More、公司和个人页。Tab、Shift+Tab 移动焦点，Enter 或空格触发，Esc 清除焦点。R 重置，E 恢复默认程序。粘贴原文或整个打包文件会先尝试新排版，出错时控制台报告模块名并保留上次成功的页面。

### 首载与重试

HTML 自带一个可读的文本节点。网络请求开始前就能显示状态。入口脚本由构建生成的 CSP 哈希授权，并行请求模块、应用原文、字体和探测原文。下载进度是已收到的字体字节数。随后一次执行并解码一个模块，显示完成数和实际总数。探测、进度、错误和正式页面始终复用同一节点。普通状态文字使用系统字体，布局和应用界面仍只用 Standard。应用排版完成后才绑定输入。

依赖连续 45 秒无响应、字体拒载、缺表或首次排版失败时，点击页面或按 Enter 重新加载文档。此操作会重建整个模块图，避免重用本页缓存的失败模块。运行中粘贴错误原文仍保留最近的有效帧。构建脚本给所有依赖和传递导入追加同一内容版本号，改动后需重建。部署时先复制依赖，最后替换 index.html。预览服务器用 Cache-Control 的 no-cache 指令让浏览器每次重新验证入口。此前已打开旧页面的用户需刷新一次。

## 修改应用

[模块清单](../standard/dashboard/lua/modules.txt)的每一行列出一个 Lua chunk 按顺序使用的源文件。可选的 `名:` 前缀只指定传输标识。路径相对清单，省略 `.lua`。构建只在相邻文件之间添加换行。发布的 `app.txt` 以 ASCII RS 分隔记录、US 分隔名称和多行原文。首个模块返回入口函数，其余模块导出显示片段或事件处理器。单独粘贴[计数器](../standard/app.lua)时无需记录头。

修改 [a_data.lua](../standard/dashboard/lua/cards/a_data.lua) 的金额、[samples16.lua](../standard/dashboard/lua/graph/samples16.lua) 的最后一个访问值，或把清单中前两张卡的整行交换。要改变回调，可以在 [range.lua](../standard/dashboard/lua/events/range.lua) 中把 w 的赋值改成 t。先完成一次正常构建，此后只改应用可运行 `SKIP_FONT=1 bash standard/dashboard/build.sh`，刷新或复制完整 `app.txt` 后粘贴。保持 RS、US 不变。更改字体规则需重新完整构建。

### 练习一次离线扩展

[Review 示例](../standard/dashboard/examples/review/page.lua)将已选文档绑定到新页面。编辑 [清单](../standard/dashboard/lua/modules.txt)，将 `events/router events/back` 一行替换成以下四行。这里改了返回行为，保留其余所有路由。

```text
review/back: ../examples/review/back
review/open: events/router ../examples/review/open
review/link: ../examples/review/link nav/link
review/page: framework/view ../examples/review/page
```

重新打包后将 app.txt 粘贴到已断网的原页。打开文档库，勾选前两行，返回首页，再依次点击 Analytics、Review。Review 显示余量 7 和 20 of 27。点 Back 直接回到首页。取消第一行，再打开 Review 应为 3 和 12 of 15。[浏览器回归](../tests/standard-dashboard-layout.mjs)把同样的源码放在末尾，还把图表改为 13 天、三条参考线、割线、反向描边和向上取整。Dec 19 到 Dec 31 合计 6,275，均值上取整为 483。原页的分析、团队和两次返回仍逐级退栈。

### 可复用的 Lua 接口

- [View](../standard/dashboard/lua/framework/view.lua) 以零参调用声明输入，以独立字符串参数调用渲染闭包。每次执行都有新的 Lua 环境。`State` 绑定频道当前值，`Width` 取视口，`Available` 取父项实际提供的宽度，`Measure` 取某个关系的字形推进量。绑定顺序就是参数顺序。用 `active="call"` 让挂载器回送这些值。不要把输入拼进原文。
- [Selection](../standard/dashboard/lua/framework/selection.lua) 将一组可选键、订阅键、全选键和初值封装成闭包。四卡和全局切换共享 month，十行和表头共享 pick。前一值由 `initial` 原样续传，`dataKey` 是发布的成员串，`tag` 是 Lua 计算的额外信号。[Router](../standard/dashboard/lua/events/router.lua) 还把路由标识放入 `label`，由宿主比较标识以恢复焦点与滚动规则。快捷键表支持具名键和带方括号的字符串键。遍历表时使用 `Action` 返回的注册键，独立按钮写法见 [action-fields](../tests/dashboard-lua/action-fields.lua)。
- [Where 和 Keep](../standard/dashboard/lua/framework/records.lua) 以 `active="each"` 订阅每条记录的一列。回调可返回空组、原行引用或新行。团队按第六列姓名筛选，生命周期按第三列状态筛选。[Badge](../standard/dashboard/lua/docs/status.lua) 则直接接收当前行的状态并组合文字和色标。
- [Columns](../standard/dashboard/lua/framework/grid.lua) 用数量、最小列宽和间距均衡行列。[Line](../standard/dashboard/lua/framework/lines.lua) 在文字溢出时取可容纳字数和空格位置，选择断点、跳过分隔符并返回下一起点、基线和高度。[Target](../standard/dashboard/lua/framework/frame.lua) 明确给出相对命中框和子框，十个文档行均以 44 px 响应区容纳 18 px 的勾选符号。
- [Samples](../standard/dashboard/lua/graph/window.lua) 用窗口表和实际样本数求截取长度。[Analytics](../standard/dashboard/lua/graph/analytics.lua) 与 [Share](../standard/dashboard/lua/graph/share.lua) 用 Lua 整数运算求均值和占比，显式处理零分母。[Layers](../standard/dashboard/lua/framework/layers.lua) 把参考线、填充、渐变和描边拆成多条记录，每次由 Lua 指定下一阶段。宿主只按返回的顺序解引用。同一条路径可以多次使用。

### 组件树和调度

[应用](../standard/dashboard/lua/modules.txt)的 98 个模块和[调度库](../standard/dashboard/lua/schedule)共用一种 Lua 源码传输格式。后者独立放在 `schedule.txt`，因此只粘贴一个组件、计数器或一整套应用都能使用同样的调度。调度函数和视图函数一样，通过独立字符串实参调用。每个回复都是完整的原生 Row / Column 记录。把返回的请求按原顺序放在待处理队列前端，当前请求产生的回复先于下一条兄弟记录完成。批量请求引用同一组子请求和不同的实参。每批最多取 20 个索引，跨批仍按原序传输。应用可以在粘贴的记录中增加 `@measure` 等原文覆盖某个同名函数，下一次换源时默认恢复整套库。

对照合流点 53d5a64，过去 JS 在 `open → expand → open`、`place → open / place` 和 `visit → visit` 中主动决定子树的处理顺序。`series.mjs` 为插槽、关系和组件递归调用 `rows / resolve / mount`。当前调用顺序可以在[离线回归](../tests/standard-dashboard-schedule.mjs)和每个画面的 `.json.gz` 中检查。

| 输入或测量结果 | 字体内执行的 Lua | 给宿主的结果 |
| --- | --- | --- |
| 视口和组件的可见性 | [frame](../standard/dashboard/lua/schedule/frame.lua) 发起整帧，[attach](../standard/dashboard/lua/schedule/attach.lua) 决定是否调用组件，[resolve](../standard/dashboard/lua/schedule/resolve.lua) 请求参数和延续 | 按返回顺序收集绑定、调用闭包或跳过隐藏项 |
| 插槽、行及列引用 | [binding](../standard/dashboard/lua/schedule/binding.lua) 分派插槽或单元格，[sources](../standard/dashboard/lua/schedule/sources.lua) 和 [relation](../standard/dashboard/lua/schedule/relation.lua) 选择子查询、逐行映射或区间，[rows](../standard/dashboard/lua/schedule/rows.lua) 生成行和子模板配对 | 实例通过一对从 1 开始的引用取得数据和模板。每 12 对可交回下一页的偏移 |
| 方向、固定宽、伸缩标志及父级需求 | [measure](../standard/dashboard/lua/schedule/measure.lua) 先决定是否延后，再给出展开、测量与汇总的顺序。[order](../standard/dashboard/lua/schedule/order.lua) 给出访问次序 | 分配过的宽度用需求 −1，普通容器用 0，水平行先测固定项用 1，测全部本征宽用 2 |
| 已分配宽度、旧宽是否相同、文字是否溢出 | [place](../standard/dashboard/lua/schedule/place.lua) 指定矩形、轨道、网格、行或列，安排刻度和高度。[constraint](../standard/dashboard/lua/schedule/constraint.lua) 要求重新测量后再放置。[tracks](../standard/dashboard/lua/schedule/tracks.lua) 决定何时把隐藏后的候选集合交回 Lua | 通过字体标尺取约束、字宽和高度。需要换行时由 Line 接收能容纳的前缀及末空格，返回断点与下一行起点 |
| 本项可用的图层 | [paint](../standard/dashboard/lua/schedule/paint.lua) 选择表面、命中、图表、文字和子项的顺序 | 宿主向同一个 Text 追加字形、记录坐标与滚动范围，不自行遍历下一层 |

以 Cover page 为例，[原行](../standard/dashboard/lua/docs/c.lua)和[行组件](../standard/dashboard/lua/docs/row.lua)产生带键 c 的记录。宽表模板先取勾选框 7，测固定列 2、4、5、6，等伸缩列取得剩余宽度后才绑定标题 1。状态徽章另向第三列取值。窄屏换为 [narrow](../standard/dashboard/lua/docs/narrow.lua)，第 10 列带有 Reviewer 前缀。反转测量顺序保留输出位置，单独反转行号会让原行及其命中一起移动。替换单元格选择可以让同一个位置显示另一列。删除命中请求后仍有文字，命中列表为空。

[宿主](../standard/dashboard/flow.mjs)保留一个顺序消费回复的队列、[记录和参数传输](../standard/dashboard/bindings.mjs)、依赖缓存、容量及引用校验、通用测量、定位和命中。普通 OpenType 调用间没有持久可变对象堆，所以对象保留在每次提交的宿主上下文中，Lua 接收索引、数值或是否满足约束。失败不会发布半帧。只有原始 Lua 及全部实参相同才复用该次函数的不可变回复。更换任意调度原文后重新建立应用实例与片段缓存。这里没有按请求执行表达式、拼接实参或解释 Lua 的宿主代码。

### 在断网页面替换四种普通组件

[实测脚本](../tests/standard-dashboard-schedule.mjs)在加载后断网。在原 `app.txt` 中各替换一次下表的 Lua 文件原文，再粘贴整份记录。模块名、事件、数据、调度库、JS 和 TTF 保持不变。每次只替换该文件的内容，保留前后拼接的其他函数。

| 应用原文 | 替换内容 | 可核对的效果 |
|---|---|---|
| cards/metric | [summary-metric](../standard/dashboard/examples/summary-metric.lua) | 第一卡将日期和金额编成一组，日期排在金额上面。点卡片后金额与月份一起更新 |
| nav/menu | [documents-first](../standard/dashboard/examples/documents-first.lua) | 用 Section 复用分组，将 Documents 移到 Home 上方。点新位置的 Analytics 后返回 |
| graph/chart | [stacked-graph](../standard/dashboard/examples/stacked-graph.lua) | 在 930 宽让图例位于标题下面，再左对齐日期选择器。降到 390 宽后将选择器移到标题上方 |
| docs/narrow | [review-row](../standard/dashboard/examples/review-row.lua) | 将审核人移到标题下方，Target 和 Limit 改为两行，勾选框移到右端。点第一行只勾选 Cover page |

`schedule/components.lua.txt` 是完整替换后的源文本。按 `components`、`components-month`、`components-analytics`、`components-team`、`components-return`、`components-back`、`components-week`、`components-phone`、`components-selected` 顺序核对各帧的原图、请求记录和命中。最后两帧用 390 × 3000 的高视口让复选框保持可见。320、390 的普通手机高度、滚动条及旋转由独立滚动与列测试覆盖。

### 图表自定义渲染的边界

字体执行、测量、回读、定位和命中是通用机制。普通组件在 Lua 内选择子项、分组、间距、宽高和排列方向。此处平台能力只负责给定绘图区内的图形。Lua 的 `Chart` 同时构造了常规刻度文字行，只有其中的图形节点在已经分配宽高后才会请求 `plot`。日期、图例、外框和点击区域都由外围组件独立组合。在 930 宽替换外层容器后，调度测试要求绘图区的纵坐标变化，而图形请求和返回的局部坐标记录逐项相等。进入无图表的 Team 不会发起该请求。

原生文本输入是另一类可选的平台能力。当前 Dashboard 没有文本编辑字段，没有创建 HTML input。若应用启用编辑，Lua 负责输入组件的布局、样式、值和业务响应，Web 可用真实 input 对接浏览器编辑、输入法合成、选区和软键盘并回传编辑事件。普通控件和页面布局仍使用同一个字体界面。

[Chart](../standard/dashboard/lua/framework/chart.lua) 创建可放入插槽的双系列组件。下面的程序与 [访客视图](../standard/dashboard/lua/graph/area.lua) 共用 Chart 和 Layers。完整源码见 [文档工作量](../standard/dashboard/examples/workload.lua) 和[页面](../standard/dashboard/examples/workload-page.lua)。

```lua
return Chart("workload", "160", {
  samples="projects", peak="capacity", maximum="5", label=4, spacing=96,
  curve=2, guides=3, grid="tint",
  first=Level("4", "graphite", "ink"),
  second=Level("5", "silver", "mutedPaint")
})
```

- Lua 选择样本关系、峰值关系与度量列串，横轴使用同一关系的第 label 列。spacing 为刻度最小间隔。每个 Level 的列串逐行累加，例如 `"23"` 是第 2、3 列之和。Lua 决定系列、填色、描边、坐标格、曲线类型和绘制顺序。可用宽度由父级分配，绘图区高度由调用方指定。刻度标签仍是布局中的文字。
- 绑定后交给[平台适配](../standard/dashboard/series.mjs)的输入为局部宽高、上限值、网格颜色、累计模式、等长数值向量和画笔，以及有序的路径与画笔请求。路径请求给出路径号、系列下标和曲率。画笔引用已有路径，或指定水平线及渐变平面。所有行、列、日期、路由、事件、组件引用均已在接口外解析。平台没有页面对象或回调。
- 返回本地坐标的平面和轮廓数组，按序写入统一字体显示路径。平面给出偏移、宽高和颜色。轮廓点给出横向偏移、相对基线的四分之一像素纵向偏移、填充高度和笔形索引。纵轴端点包含基线，允许在基线上画一个像素的刻度。换宿主时可替换局部几何计算和平台画笔映射，调用方不需要浏览器、JS 或排版端口知识。
- 断网示例保留原 98 模块的来源，只从 Dashboard 的零参构造中移除 `Page(),`，追加 workload-page 和按 layers、chart、workload 顺序连接的 Lua 源码。点 Toggle completed 通过原 Lua 事件 x 更新 projects。图表上限取第 5 列峰值，曲线分别显示第 4、5 列，样本随下方行数 10 → 6 → 10 变化。测试同时检查边界、真实点击、平台输入与返回记录和独立 ot 的最终字形位置。

绘图区约束覆盖实际墨迹。两端各留 1 像素，零值离底边 2 像素。适配器检查每个两像素线段的两端、描边圆头、填充轮廓下沿的 1 像素接缝和整列填充。渐变按完整的 4 像素色带计入高度。只有明确请求的 1 像素基线刻度可落在底边上。任一画笔越界时，整批拒绝，界面保留上一次提交的程序、显示串、滚动位置和命中。

[边界回归](../tests/standard-dashboard-bounds.mjs)在 390 × 844、DPR 2 下加载后断网。点选筛选后，只把追加模块的两处 `Path(1,height,` 改为 `Path(1,height + 96,`，应收到 `Invalid path bounds`，仍显示 6 行。再次点击恢复 10 行。该测试还比较无图形和合法图形两帧的像素差，用独立 HarfBuzz 回放核验实际字形范围。

### 对照 bee18f3 继续用 Lua 改整页

以下改动可直接应用到上述 Review 示例。用 `SKIP_FONT=1 bash standard/dashboard/build.sh` 重新打包后，只粘贴新的 `app.txt`。浏览器测试将结果保存在 `tracks-bundle.txt`。原版、额外路由和新变体都由已经加载的同一字体和脚本执行。

| 修改点 | bee18f3 中的调用 | 现在的选择与可见效果 |
|---|---|---|
| [Tracks](../standard/dashboard/lua/framework/tracks.lua) | 由脚本依次打开 cards，用 3 号端口分配每个子项，再按需要展开 | Lua 分开指定来源和轨道。`inset=slot` 改为 `inset=cols+1-slot` 可左右镜像。按镜像位置点 A 仍切换 A。宿主按每份计划取字体给的列坐标，按 Lua 引用在最终宽度下打开子项 |
| [Range](../standard/dashboard/lua/framework/ranges.lua) 和 [Selected](../standard/dashboard/lua/framework/selected.lua) | series 为每行编码尾序和所有选中键对，交给固定选择规则 | Lua 取得源键串及当前选择，返回一组从 1 开始、两端都包含的引用。遇到跳号或逆序就结束上一区间。例如传入 `cieadbghjk` 和 `jhgbdaeic` 只生成一个 1 到 9 的引用。逐条生成的版本在语言线 `457a901` 的浏览器组合试验中第九次勾选时未返回起始格。将遍历改成 `for pos = 1, #keys do local i = #keys + 1 - pos`，选中前两行后 Review 先显示目录，再显示封面，合计仍为 20 和 27。不要在同一个选择器里引用自己 |
| [Samples](../standard/dashboard/lua/graph/window.lua) | Lua 给出天数，脚本装配 tail 请求 | Lua 直接返回首尾。将最后一个区间替换为 `Range(stop-days+2,stop), Range(stop-days+1,stop-days+1)`，13 天窗口的首尾由 Dec 19、Dec 31 变成 Dec 20、Dec 19。这一改法要求至少两条样本 |
| [Trace](../standard/dashboard/lua/framework/layers.lua) | 在首次着色时按调色板序号隐式生成同号路径 | Lua 分开发出建路径与使用路径的命令。交换两条 Trace 的第二个参数即可交换数据来源，保持文字、量程和绘制顺序。图层继续通过 initial 给出下一批工作，`cap` 控制每批的行数，行数乘以序列数不能超过 12 |

早期实现通过 `get → resolve → rows → mount` 递归解引用。现在 [Lua 调度库](../standard/dashboard/lua/schedule)决定下一批工作，宿主仅为这些请求读取引用和度量并转发实参。列索引由端口 23 转换。朝向、内边距、字形度量、滑动邻点、插值、轮廓和命中矩形继续走原有通用 OpenType 原语。尝试过让 Lua 对每张卡做两次像素整除。在 1143 宽、四卡的实验里独立 ot 能结束，Chromium 对逐项算边界的版本读不到完整首格。在 1450 宽收起侧栏后，将计列和分配合并在一次调用中仍可能没有起始格。现在 Metrics 先返回带有新实参的 active="call" 记录，下一次用 assign、数量和列数调用同一函数，分配源和轨道。同一列数可跨宽度复用。相同输入的循环会被拒绝。没有增加按页面识别的字体规则。

### 对照 4bf5e6f 自定义布局和图表

默认的四卡、图表与文档数据保持原样。在加载后的页面断网，改以下 Lua 源码并粘贴重新打包的 `app.txt`，浏览器无需更新脚本和字体。

* [Metrics](../standard/dashboard/lua/dashboard.lua) 的 `extra=0` 改为 `extra=1`。双列时右侧卡片占两份，加上中间的一份间距，右边界不变。Lua 指定总单位数 `cap`、逻辑列 `inset` 以及占用的首尾单位 `shift` 和 `high`，省略的端点沿用逻辑列。端口 3 度量等分边界，宿主校验引用并取回区间。视觉列数和行高仍由 `grid` 和各卡高度决定。换成 `hidden="monthB"` 条件后，点 B 可移走 A，再点原 A 的位置会恢复 A。只按下但没有松开时，旧位置换成其他目标也不会触发新目标。
* [Plot](../standard/dashboard/lua/graph/area.lua) 把 `Level("23", "silver", "mutedPaint")` 改成 `Level("3", "silver", "mutedPaint")`。第二条曲线会从总量变成移动端单量，仍使用原峰值、日期、图例和描边。原来各列的累加顺序由端口 15 固定。现在 Lua 给出每一层的度量串，`active="levels"` 将每个已度量的值作为独立一行传给同一缩放原语。旧程序仍可传入增量。
* [日期引用](../standard/dashboard/lua/graph/reductions.lua) 从 `Measure("samples",0)` 取得活动窗口长度。原来的 first 和 last 选择规则改为 Lua 返回的行区间。13 天的变体把 `local index = 1` 改成 `local index = 2` 会把标题起点从 Dec 19 移到 Dec 20，底层曲线仍有 13 个采样点。
* [文档筛选](../standard/dashboard/lua/docs/filter.lua) 把条件 `Keep(status ~= "Done")` 改成 `Keep(status ~= "In progress")`。筛选后保留 Table of contents 并隐藏 Cover page。Projects、Reports 和已完成计数共用第三列的绑定。硬编码比较改成 Lua 谓词后，宿主只透传原行或空结果，标签和点击动作随原行移动。

卡片的像素除法仍需通用标尺。在 03faaa7 组合版中，逐列在 Lua 中计算两次边界会耗尽预算。改成只求一次商并用加法传递余数，普通 ot 能完整读出四卡，Chromium 161 在 `assign,4,4,1143` 仍读到零宽首格。采用区间引用后，在 7a504b9 隔离版又发现用 `View(Column{…}, Metrics)` 会在每次分配时构造整页。相同输入 `assign,4,4` 和 `assign,5,3` 均无起始格。现在只有零参调用构造页面，带参调用直接进入 Metrics。两个输入在组合版上分别返回 90 和 102 字节，均有完整起止格。

### 让组件按视口或列宽隐藏

给 [Metric](../standard/dashboard/lua/cards/metric.lua) 返回的根节点加 `minWidth="1400"`，有效视口宽度达到 1400 时显示。只想让某一张卡受限，可以在打包后的 `app.txt` 中只替换第一处 `port="cards", bind=` 为 `port="cards", minWidth="1400", bind=`，断网粘贴。要按实际分给组件的宽度决定，则改用 `above="720"`。两种下限都包含等号。

[Metrics](../standard/dashboard/lua/dashboard.lua) 先用全体候选数选择列数。第二次调用通过 `Measure("cards",0)` 读取当前候选数，列数仍用第一步的值。宿主先检查每个来源和列引用，再按 Lua 给的列序试放。字体端口 1、20、21 允许根节点返回空。被隐藏的组件不占列，下一项在这个空位的实际宽度下测试。若有隐藏项，仅在本次调用里缩小候选集，将新数量交回同一个 Lua 函数。每次重试至少移走一个来源。其他视图、换宽和收放侧栏仍从完整来源开始。固定引用列表没有测量实参时沿用原列序。无效引用、未取到的单元格及多节点结果仍中止提交，保留上一帧。

例如有效宽 1300、侧栏展开时，四张卡先选两列。隐藏第一张后 Lua 收到 `assign,3,2`，依次将 B、C、D 分配到第 1、2、1 列。新宽度、文字和命中矩形一起提交。按下时可见的卡片若在松开前消失，旧代次的事件不能触发同位置的另一张卡。重新出现的组件有新的命中代次，原业务状态保留。[断网测试](../tests/standard-dashboard-tracks.mjs) 将完整 Lua、真实输入及显示串保存到 `test-results/standard-dashboard/tracks/`，与上面的路由和图表变体一起交给 HarfBuzz 重放。

## 执行和显示

1. [通用字体](standard.md)每次执行一个完整的多行 Lua chunk。一次使用一个独立的有界环境。[Metric](../standard/dashboard/lua/cards/metric.lua)、[Document](../standard/dashboard/lua/docs/row.lua)、分组、快捷入口等复用源码。组件使用函数、局部绑定和闭包。对照 [4189 源码](../shaper/browser/site/dashboard.lua)，这里把单文件重构为多个可独立求值的片段，保留四卡两期、92 天、十行记录及十个入口。大于 127 的原始读数和尺寸可以用十进制文本表示。
2. `port` 注册同名片段，`slot` 按原顺序挂载。频道的 `listen` 给出事件键。命中时宿主将上次返回的状态和键送给 Lua。空状态使用 Action 入口。路由压栈、同页去重、快捷映射、切换、整组选择与空/半/全选信号由 Lua 实现。订阅 `bind` 的模块在激活时收到 Y，执行其 Lua 回调。每次换源重建实例、状态和回调缓存。只沿用上一份成功程序中逐字相同的模块的冻结初始回读字节，重新解码成新节点。旧程序显式请求栈或集合操作时仍可使用旧协议。测试在粘贴兼容用例前确认原应用从未请求端口 7、27。
3. [回读端口](../standard/dashboard/port.mjs)把原文、事件及控制码写入同一个 Text，用 Range 测量独立的前缀字符。每次回到浏览器事件循环之前都会把节点恢复成已提交的显示串。[应用入口](../standard/dashboard/app.mjs)在首次执行和替换程序时分批让出主线程。解析失败时保留上一次成功的文字、命中区、滚动位置及焦点。有效程序仅在排版完成后提交。
4. [通用布局](../standard/dashboard/flow.mjs)接收视口及字体输出的边界条件、布局记录、图标号、事件键与标签。[字体内的排版规则](../font/standard/layout.py)用这些输入计算固有尺寸、间距、字形度量、绝对命中矩形和图元位置。宿主沿模块树回填这些结果。坐标在宿主侧与已显示的矩形比较。事件按输入顺序处理，提交时检查目标代次。中途消失的键即使再次出现，也不会接收旧点击。切换路由时同步把文字和滚动位置切到新页。
5. 侧栏会压缩可用宽度，滚动条还可能占用额外空间。[标题栏](../standard/dashboard/lua/header.lua)在可用宽度小于 275 时省略分隔线。[图例](../standard/dashboard/lua/graph/legend.lua)在内宽小于 240 时上下排列标签与数值。两个判断均使用通用排版约束。

### 分开执行、回读与显示

每次把已放置的长串写回同一 Text，浏览器会重新排版。特别是等下一次输入时的局部提示、吸附滚动和重排中的让出，都会反复提交选择符及坐标。这些输入里已经没有 Lua 原文。为此，[通用字体](../font/standard/native.py)把已有的四个末端连字查找也列入 `DPLY`。没有新造字形、查找表和页面规则。默认 `calt` 仍包含完整的 1703 次查找，普通排版和独立回放照旧。

- [适配器](../standard/dashboard/port.mjs)先用一个零推进命中标记实测。若操作数未合并，会多出 65 px，继续用完整路径。仅绝对定位显示串可选择 `DPLY` 并关闭 `calt`，GPOS 仍处理位置。源文、事件、布局和度量都先恢复默认特性，WebKit 原生分行继续用原路径。所有字形由原字体输出。
- [Lua 调度](../standard/dashboard/lua/schedule/order.lua)将相邻访问合成闭区间。比如三项逆序测量只返回一个 `Row {column=3, high=1, shift=-1}`。宿主按给定顺序传引用，检查端点、方向和步长，仍接受单个 `column`。仅文档筛选需要 Selected，按行引用图表数据的模块只加载 Range。
- 首次点击可能触发较长的同步 Lua 执行。进入回调前先画局部提示，提交后给浏览器留出一个完整刷新间隔，再允许下一次输入借走节点。连续点击的语义结果、命中和实际画面分别检查。每次同步的字体调用本身仍无法打断。

[回放](../tests/dashboard_positions.py)逐项核对默认与显示路径的字形、簇、推进量和偏移。[反证](../tests/standard-dashboard-disable.py)逐项停用 35 个显示族，双路径必须同时失效，独立布局请求仍须工作。Chromium 还在相同 Text 上分别截取两条路径的完整首屏，比对 RGBA。

### 滚动与焦点

[展开菜单](../standard/dashboard/lua/nav/menu.lua)和[折叠菜单](../standard/dashboard/lua/nav/mini.lua)声明 `viewport="sticky"`。它们的最小高度取可视视口的高度。原有的 `viewport=1` 仍只规定布局视口的最小高度。右侧的标题栏随正文滚动。空间不足时，菜单先随页面滚动，直到账号完整出现，再沿下缘移动。向上滚到页首可以重新看到品牌。没有内层滚动区。

布局器记录吸附子树在显示串中的范围，以及这段文字的字形、标签和命中矩形。设子树顶端为 y，超出视口的高度为 d。纵向偏移取可视视口的页面坐标减去 y 和 d，最小为 0，最大为子树底部到父容器内底边的距离。位置按 GPOS 的 1/4 px 精度量化。各吸附区可以并列，不支持嵌套。普通滚动用同一 Text 的 `replaceData` 更新区间，前后用零宽的 U+2060 分隔。无需重新执行 Lua、查询 Range 或重排图表数据。

浏览器合成线程可能先移动旧画面，再通知主线程。旧版用 ScrollTimeline 补偿两次采样的差值。320 宽、有滚动条且展开侧栏时，从页首直接跳到 879 像素，旧版可短暂显示空帧。现在有吸附区的页面由 body 承载原生滚动长度，唯一的 main 使用视口固定定位，整段文字和吸附区一起按本次采样的偏移更新。原生滚动条、滚轮和触摸手势仍由浏览器处理。按下时记录目标、代次和当时的屏幕边界。松手仍在这个范围内时，原有队列校验目标代次。即使正文滚动，原地松手仍作用于按下的控件。拖出范围松手会取消点击，起点和终点都不触发。Tab 只在焦点离开可视区域时滚动，切页仍回到页首。

改变窗口尺寸时，待计算的视口还没有命中记录。用户仍看见上次提交的文字，因此按下时从那一帧读取键、代次和屏幕边界。即使中间发生重排，松手也不会把旧坐标交给新帧重新命中。空隙仍为空，按下后拖出原边界会取消。事件排到队首时，只有键和代次都保留的目标才会收到一次回调。控件消失再出现或换源都会更换代次。若最新一次重排失败，保留上次提交，等下一次实际输入时再尝试测量，避免观察器自行反复重试。

为避免浏览器缩小超长动画图层后再放大，合成范围裁到本次提交的视口。完整显示串及文档高度保留。取证请在各滚动位置截取真实视口，浏览器的整页截图可能留白。`scrollbar-jumps.json` 记录连续六次往返的合成帧和去除滚动条后的深色像素数。

### 从原文到显示串

实际输入可在浏览器 DevTools 中给 [port.mjs](../standard/dashboard/port.mjs) 的 `node.data` 赋值处加断点，也可以在验收文件 `native.json` 中检查。用 `document.querySelector('main').firstChild.data` 读取当前提交的文字。以 64 CSS px 排 1024 UPM 的 TTF，1 字体单位等于 1/16 CSS px。

| 阶段 | 送进 Text 的内容 | 读出的结果 |
| --- | --- | --- |
| Lua | U+01B2/01B3 共 320 格，原文，U+0100，事件串，U+01B0 × 字体预算 | 宽度 129 开始，每次读取一对数位，130 结束 |
| 带参 Lua | 同一原文后接 U+01B4，每个实参以 U+01B5 开头，UTF-8 每字节 b 映到 U+1E00+b，末尾 U+01B6 和预算补位 | 0–8 个字节串，零参与一个空串含义不同。起止格同上 |
| 状态、行选择、商、格式化 | U+E811/E814 共 130 格，U+E800，操作码及操作数，U+E801 | 相同的起止符、索引或字符 |
| 排版 | U+E811/E814 前缀，U+F9100 加端口号，U+F9000 加七位数位，U+E813 补位 | 同样的起止符，每两个输出字节组成一个有符号字段 |
| 自然宽度和合计 | 字母、图标或 U+EA00 加单项量的字符序列 | Range 直接读 hmtx 累计推进量 |
| 呈交 | 每个字形之前带定位码。默认连续排版，逐码传输用原生行列承载纵向位置 | GPOS 二维偏移与 COLR/CPAL 彩色轮廓 |

换行、回车、制表、纵向制表和换页按顺序一对一传成 U+01A0–01A4，避免 HTML 分行。保留空格，用 `white-space:pre` 和 `text-rendering:geometricPrecision`。首个查找删除预算字符 U+01B0 和 U+E813。GSUB 计算产生的许多字形共享一个源簇，Range 无法直接逐一访问。[字体](../font/standard/native.py)让前缀的每个原字符轮流取走一个输出标记，保留各自的簇和独立推进量。容量不足时可增加前缀直至 4096 格，缺首尾标记或精度异常会拒绝整帧。实际可用长度仍受浏览器排版预算限制。

短探测使用 2,048 个预算字符。探测完成后用 Range 读 U+E815 的 hmtx 推进量，单位为 1,024 个字符。该码复用已有的数量字形。普通执行批次返回 1，带有更长执行批次的字体返回 16。这个设置只影响后续原文输入的补位长度，排版指令仍有独立的补位。与 2381eb5 组合时，在 Chromium 161 以 320 格读取 cards/a 模块，2,048 与 4,096 补位的首格均为 0，8,192 补位才读到完整的 202 字节。较大字体的普通 Action 沿用该语言版本的 16,384 预算。

第二格开始交替使用普通格与加权格。GSUB 展开加权格，GPOS 令其宽度变为原宽的 128 倍加 2，保留单格接口。两个七位数位的总宽度为 `131 + low + 128 × high`。130 只表示独立结束格，最后一对的高位为 129 时表示奇数个字节。原文不变。浏览器测试保留实际前缀和读数，同时用普通 ot 重排成对和单格两种输入。

若探测原文的首格为零，使用第二种逐码传输重试。将可打印 ASCII 的码值统一加 512，字体 cmap 直接映射回相同字形，控制符和事件保持原样。此举避免 WebKit 对标点和空格的分段。宿主不分析任何关键字或字面量。

两种传输都从 320 格起读，避免在慢速排版器上反复读取 64 和 128 格的前缀。逐码模式的 Action 传输使用 256 格预算。以 256 格验证时，合计 45,724 和手机 20,514 的占比计算不能完成。读满后前缀翻倍并复核前缀。普通 HarfBuzz 独立检查各组输出。无起始格或无结束格均视为失败。Chromium 161 以 8,192 补位运行 replay.lua 的 24rr 时首格为 0。12,288 和 16,384 均有完整记录，显示页面 0。长读取在格子之间用唯一节点显示已读字节数。

在 macOS WebKit 27.2 上，Latin 探测原文用 2,048 个补位可读到 129，用 16,384 个读到 0。dc7cd87 的同一节点在带参调用 `frame("393")` 时用 27,648 个补位也读到 0。Latin 传输遇到带参首格为零时，从头重读相同源码和参数，仅将尾部补位减至 2,048。必须读到完整终止格才采用这个长度。非零错误、已开始的记录或其他传输不走该路径。WebKit 测试保留输入、补位数、每个实测返回值和断网点击前后像素，并用独立 ot 核对完整返回。

独立实参默认补位 27,648，给浏览器单次排版保留原文与读回前缀的空间。在 03faaa73 组合字体上，折叠侧栏会使内容宽度变为 1,345。以 app.txt 中的原文调用 `dashboard("1345", "4")`、`graph/analytics("3654", "7", "1345")` 和 `graph/analytics("45724", "90", "1345")`，Chromium 161 在 16,384 补位下首格均为 0，26,500 和 27,648 均读到完整帧。将网格除法改为循环又在宽度 1,096 和 5 个子项时失败。保留 Lua 计算，滚动测试逐次检查提交错误和折叠前后命中位置。更长的自定义模块仍有可能超出容量，此时拒绝不完整的帧并保留上次提交。

在 5404aca 上，65 ms 首次让出和 34 ms 停留会把整页的忙碌透明度显示出来。现在只保留忙碌属性和光标。在节点和曲线分段之间，首次可让出时检查 125 ms，后续 140 ms。恢复原串后由端口 8 按当前目标框给出局部提示，仍写回同一 Text。滚动时提示跟随目标，提交或回滚后去掉。排队动作之间留出一次呈现机会。单个 Range 仍同步。整页截屏或旋转可能短暂报告 1 px 视口，尺寸通知跨两帧合并。真实输入和换源在派发时直接采样。页面根元素用 overflow-y: scroll 预留原生滚动条，首次提交按根元素的 clientWidth 排版，避免在 1440 与 1425 之间跳动。Chromium 的 scrollbar-gutter: stable 即使隐藏滚动条也会预留 15 px，因此不采用。

### 字体决定哪些值

[排版编译器](../font/standard/typeset.py)只读取固定的通用算法。构建时从通用字库读取 hmtx 度量，不读取视口、应用模块或任何页面测量结果。算法源码使用受限的整数表达式、分支、循环、输入和输出。[GSUB 生成器](../font/standard/compositor.py)将它们编码成字体内部的多重替换、上下文替换和 GDEF 过滤集合。入口在排版时展开，指令、进位和暂存器都留在字形序列里。宿主无法逐条读取或调度指令。与 Lua 共享同一 calt 特性，在 Lua 输出之后重用已结束的内部暂存字形。[查找表打包](../font/standard/packing.py)只合并调用位置已限定输入范围、键互斥的嵌套替换，保留原查找编号。

| 端口 | 字体读入 | 字体决定并返回 |
| --- | --- | --- |
| 1–2 | 视口和容器宽、阈值、内边距、子项和实测字宽 | 显隐、作用域、测量需求、自然宽度 |
| 3–5 | 分配宽、方向、间隔、Lua 给出的列数、伸缩标志、实测子项高度 | 子项引用、重新测量、起点与宽度、同排等高、对齐与吸附上限 |
| 6 | 行宽、样式与字符、行高、基线 | 前缀容量与末空格位置，或无需回调时的默认行记录 |
| 7、20 | 集合与成员关系 | 20 返回可见性与订阅事件。7 仅供旧协议使用 |
| 8–10 | 组件颜色、焦点、图标、宽高、半径、设备倍率 | 叠放顺序、边和角的位置、字形页与偏移、每块的位置与索引 |
| 11–12、18 | 倍率、宽高 | 透明色带分块位置、字形组、色阶、纵向位置 |
| 13–17 | 刻度间距和字宽、峰值、各层原始读数、曲线、配色 | 标签索引和起点、横坐标、累计高度、弦和描边编号、填充深度、画笔字形组 |
| 19 | 事件键、父原点、已排子框 | 有效命中的键和两个绝对角点，合成两个无墨迹字形 |
| 21–23 | 可见性、引用、记录作用域、列、模板数量 | 跳过、挂载、取单元格、继承底色、选择子投影、行与模板配对、度量列索引 |
| 24 | 层标志、子项数 | 可用的背景、命中、序列、文字和子项，调度层选择访问顺序 |
| 25 | 字体样式编号、字符 | 字形组、每个字的十六分之一像素起点和总宽 |
| 26 | 样本数、曲线模式 | 端点与相邻点的有符号索引、重复长度、模式 |
| 27 | 旧协议回调返回的操作字段 | 状态操作、是否为栈、是否计入路由、是否传值 |

端口号与入口函数的关系见 `layout.py` 中的 `PORTS`。输入、输出的有符号整数由低、高两个七位数位组成。补位让排版引擎为较长的计算预留预算。扩容数值包时逐字节复核原前缀。例如端口 19 输入 `65 20 3 7 5 45 21`，输出 `65 27 8 72 29`。无效尺寸不产生目标。端口 16 输入两个横坐标、两个高度、邻点和曲线号，首字为 1 时将剩余字段每七个一组依次送回同一端口。首字为 0 时第二字和末字给出整批的水平起点与步长，中间每三个字段给出相对基底的四分之一像素偏移、实色深度和轮廓索引。

### 历史对照 · 5ae4920 至合流点 53d5a64

对照 main 的 5ae4920 和后续 5404aca，本次同时升级 Lua、TTF、入口和传递依赖。新旧版本不可混用。

- [模块](../standard/dashboard/modules.mjs)原先按动作分派，再由专用规则做栈和集合更新。现在 step 只查订阅并传回参数，project 建立信号索引。更新逻辑和投影结果从 Lua 返回，端口 20 仍给出可见性和订阅键。
- [布局](../standard/dashboard/flow.mjs)原先沿每棵子树执行 children、box、place，再依据分配宽重走 grow 子树。现在 open 向 1 请求本征测量需求。返回 −1 表示暂缓展开，0 表示无需本征宽，1 只请求固定子项，2 需要所有子项。3 返回有序三元组，负引用表示以获批宽度重新打开该项。4 选定视口高度策略。24 仅在需要访问子树时派发 −5，5 一次返回引用、纵坐标、高度与吸附上限。测量阶段不会触发未获批宽度上的插槽。可复现例见 [deferred](../tests/standard-dashboard-layout.mjs)，1367 宽度先扣除 1000，剩余 367 不应尝试展开仅在 650 以上可见的缺失插槽。
- [数据](../standard/dashboard/series.mjs)原有六个投影函数。现在 21 同时决定来源、目的集合、列与继承颜色。22 产生模板和行引用，普通子项、单标签、刻度、汇总和序列共用一次挂载过程。端口 23 继续区分完整列号和度量串。
- 原来 15 逐点缩放，16 每跨八个节距由 JS 追踪两个子段，17 由宿主读取嵌套指令。现在 15 接受多行，26 用带符号的基址选择两个向量。16 在 GSUB 操作数流上压入右子段，按序返回至多 32 个节距的结果或后续请求。17 只给出字形组表。原有的图层调度已从 GSUB 删除，绘制阶段和共用轮廓来自 Lua。图表样本、端点处理、切线、尺寸与曲率均在运行时给出。
- [文字与图元](../standard/dashboard/text.mjs)原来用 Range 测每个字符和整串，将字宽拆成两部分再送两次。6 和 25 现在用与 hmtx 相同的数据将样式与字符展开。25 返回整串宽度和绝对起点，超过 512 像素时发出续页标记。6 给出容量，Lua 决定断行，宿主把行首移到统一原点。10 和 12 输出每个色块的位置与字形操作数，每批最多 48 个重复块，宿主只回送尾部游标。实色深度的负向原点也在字体里确定。
- [原生适配](../standard/dashboard/port.mjs)直接将加权格对读为有符号字。原文、关系、事件仍用字节。宿主保留对象引用、按引用遍历、参数序列化、通用图元输出、设备像素取整、滚动、命中和队列。独立排版调用没有共享的对象堆。单次下发完整组件树会遇到数据依赖和执行上限。把 8184 宽、16 上限、5 步长的透明色带一次读完会超过普通 ot 的工作预算，分批回送能连续覆盖全部宽度。首个同步调用本身无法中断，交互期间只在恢复原有 Text 后让出主线程。

以下输入可单独检查宿主仍参与哪些步骤。复验时保留同一个字体与同一 Text。

| 宿主操作 | 可复现边界与采用的方案 |
| --- | --- |
| 按引用展开对象，回送已分配的宽度 | 上述 1367 宽例子在旧实现报 `Unknown port absent`。只有 3 号端口分配完兄弟项才能知道目标宽度。改为依次执行负引用，在 367 宽下只挂载 Granted。 |
| 提供列数据、成员与数值的推进量 | `column=10` 的筛选传单个参数，度量串 `"23232"` 不能作为单个 14 位字段传输。以 23 的索引拼度量串并交给 hmtx，样例读回 19 和 45。可清空 21 或 23 的映射验证。 |
| 解引用向量，按字形组送出已有的点 | 一个 28 节距段在 1024 补位时输出不完整。16 负责分段，宿主按 26 的索引回送参数，只展开固定步长。停用 16、17 或 26 会分别失去轮廓、图层表或邻点索引。 |
| 将文字起点和图元位置换成统一坐标 | 六种样式的可打印字符逐一与 hmtx 比对。16 分之一像素的起点跨 512 px 时会溢出有符号字段，25 用负数标记续页。10 和 12 同样分批返回位置。停用 GPOS 后定位失效。 |
| 维护滚动、命中、缓存与输入顺序 | 用 320 宽跳滚复现滚动补偿错帧。用 `feedback` 在切图中滚动并点击，再等换源后检查同名键没有收到旧事件。商的数字反转曾改写缓存，使相同请求交替返回正反序。现在冻结回读结果，复制后再调整顺序。 |

[显示串生成](../standard/dashboard/text.mjs)只调度通用图元。以横纵坐标各加 8 为起点，负向余量留给焦点框。U+F800 编码两个方向的 1024 px 块，U+F340 编码 1/16 px 横向和 1/4 px 纵向小数，U+F440、U+F640 编码 32 px 步长。以上四组为零时可省略。U+F400 和 U+F600 总是给出各自低五位，随后是实际字形字符。GPOS 通过 GDEF 过滤各轴的标记，PairPos 叠加位移，链式 SinglePos 抵消带定位码的文字和图标的自然推进量。整串共用 50 px 的基线，不为控件设置 CSS。底色和边框按二的幂拼接，圆角用 1–16 px 的象限字形，曲线由原有斜边、填充条及渐变字形组成。字库生成只读通用规则、Geist 及图标轮廓，不依赖 Lua 文件。

### 长串分段与字距

整页测试顺序为 30 天、7 天、滚动、前两行、Analytics、Team、两次 Back。Linux Firefox 162.0.1 在 1440 × 820 实跑旧版时，独立 ot 的位置与命中正确，返回后也能复现相同截图。但 Analytics 最后部分向右偏了 203 px，表格中两个 Target 数字所在的矩形全白。读取 Analytics 的原生 Range 得到 203 px 额外宽度。首个非零推进量出现在 UTF-16 偏移 73539，正好离上一个 U+2060 有 65520 个码元。未与选择符合成的 U+EACB 本来就有 203 px 的 hmtx 字距。

现在在约 4096 个码元后找下一个完整的字形选择符及两个操作数，在其后插入 U+2060。它本身不移动光标。分段发生在缓存片段拼好之后，记录吸附区边界之前。滚动时对被改写的范围单独分段。原生分行路径保持独立。整页测试会逐帧验证普通绝对定位串的总推进量为零，并且逐个检查可见文字框内的明暗差、图表与勾选像素。使用 `ENGINE=firefox` 执行下方整页流程可复验。

### 加速绘制与字形顺序

在 macOS 默认 GPU 下可复现旧版的遮挡。先放一个 256 px 的白色底块，再放小字和图标，底块内的字会消失。将底块拆为十六个 64 px 的同色方块后，字和图标出现。相同输入的 Chromium 软件绘制可以按原顺序显示两种组合。不能以 Range、命中区或状态机通过来判定实际像素正确。

排版器限制色块、渐变和填充条每个方向最多 64 CSS px。设备像素比乘以 visualViewport.scale 超过 3 时改用最多 16 px。双指缩放跨过阈值时重新拼接，命中坐标仍依据 CSS 像素。这个分档来自实测，浏览器没有承诺统一的栅格化阈值。字体为同一批轮廓同时提供 COLR v1 实色绘制及等价的 v0 图层，避免 Firefox 在旧版大量彩色字形下的绘制停顿。字形和调色板都与应用无关。

### 非整数倍率下的接缝

相邻字形独立栅格化。在同一设备像素上，若两边各覆盖一半，依次合成后仍会透出四分之一的底色。独立取整还会让边界两侧落在不同的像素上。可在展开侧栏、813×763、DPR 2.7625 时查看日历按钮下缘、第一张白卡、侧栏选中项和百分比徽章。

- 实色矩形的相邻块在内部搭接 1 CSS px，短尾块从远边向内延伸。字体在实色字形地址上增加 0x3000、0x6000 或 0x9000，分别选择从右、从下或从右下反向生长的轮廓。沿同一外边的字形共用一个栅格原点。圆角的弧线只在圆内延续，半径最多为短边的一半。中心条贯通上下，两侧条向内延伸，外框、阴影、命中区均保留原尺寸。
- 半透明渐变不能叠印。字体提供宽 1–63 px 的相同色阶字形（U+FE000 加色阶编号乘 64 加宽度），64 px 仍用原字形。排版器按当前倍率选取末端最接近下一设备像素边界的宽度，并将起点就近对齐。跨过大小分档时立即重排，其余双指缩放在停止约 120 ms 后更新。任意倍率仍受字形定位精度与浏览器抗锯齿影响。

### 分段排版的数据与造型

[Lua 数据源](../standard/dashboard/lua/docs/sources.lua)通过 `source` 引用上一个片段，`selectBy` 指定操作。宿主按列号绑定字体已经输出的字段。通用[记录规则](../font/standard/records.py)用 GSUB 把操作名、行号及操作数变成要挂载的行号序列。排版器只按返回的顺序装配行。

- `first`、`last` 取首尾。`equal`、`except` 比较逐字节配对的文本。这些选择器保留独立排版和浏览器对照，项目筛选、日期、团队分组与状态徽标使用 Lua 回调。选中汇总和图表窗口使用下述行区间。旧的 `member` 与 `tail` 字体入口保留独立回放和浏览器对照，应用不再发送这些请求。
- 单元格、坐标轴标签和文本筛选的 `column` 是完整列号，从 1 开始。[窄版文档](../standard/dashboard/lua/docs/narrow.lua)的 `column=10` 交给端口 21，返回单元格引用 `2, 9`。文本筛选把整列号作为一个操作数传给端口 23。
- 度量的 `column` 按数字逐列引用，0 表示单位推进量。合计取对应度量字形串的排版宽度。[访问量片段](../standard/dashboard/lua/graph/reductions.lua)指定 `column="23"`，即测量第 2、3 列的堆叠。`highest` 按 12 个二进制位从高到低淘汰较小者，再取首个并列项。峰值数字、日期和坐标轴共用同一个返回行。
- `divisor` 选择分母的度量列。`shift` 指定分子十进制移位。商来自字体内的[十进制标尺](../font/standard/ruler.py)。`summary` 指定 `number` 或 `percent`，千位分隔与百分号由字体输出。 Dashboard 的平均数和百分比已移入 Lua，标尺留给使用 divisor 的旧程序。
- [图表 Lua](../standard/dashboard/lua/graph/area.lua)选择高度、层、调色板、曲线和网格数。[通用轮廓](../font/standard/plots.py)只提供字库。Lua 定义每层使用哪些列，字体按实测峰值缩放到四分之一像素。曲线 1 在累计高度上取相邻同号差值中绝对值较小者为切线，异号处取零，用三次 Hermite 二分插值。曲线 2 使用割线。短区间最多细分五次，长区间返回子段。每条弦按连接点量化。相比旧版逐层浮点插值，曲线拐点和个别边缘像素会有变化。没有路径绘制、像素写入、叠加控件或旧引擎回退。

只改 Lua 即可验证下列变化。将 Dec 31 的桌面访问量从 355 改成 755，30 天最忙日从 Dec 17 的 821 变为 Dec 31 的 1,016。把 [filter.lua](../standard/dashboard/lua/docs/filter.lua) 的排除条件从 Done 改成 In progress，Projects 过滤后应保留 Table of contents 并隐藏 Cover page。把 `curve=1, guides=5` 换为 `curve=2, guides=3` 可以切换到直线和三根网格线。

## 复验与边界

```sh
python3 tests/standard-dashboard.py
python3 tests/standard-dashboard-layout.py --control
npm ci
npx playwright install chromium
node tests/standard-dashboard.mjs
node tests/standard-dashboard-scroll.mjs
node tests/standard-dashboard-resize-input.mjs
node tests/standard-dashboard-direct.mjs
node tests/standard-dashboard-film.mjs
node tests/standard-dashboard-reuse.mjs
node tests/standard-dashboard-layout.mjs
node tests/standard-dashboard-tracks.mjs
node tests/standard-dashboard-schedule.mjs
node tests/standard-dashboard-bounds.mjs
node tests/standard-dashboard-composition.mjs
node tests/standard-dashboard-feedback.mjs
node tests/standard-dashboard-columns.mjs
```

浏览器命令也可追加一个以斜杠结尾的实页 URL。最后再执行以下命令，把记录的真实输入交给普通 HarfBuzz 的 `ot` shaper，逐簇核对每项读数和全部 GPOS 坐标。

```sh
python3 tests/standard-dashboard-native.py
python3 tests/standard-dashboard-direct.py
python3 tests/standard-dashboard-layout.py --tracks --schedule --bounds
python3 tests/standard-dashboard-disable.py
node tests/standard-dashboard-cost.mjs
node tests/standard-dashboard-profile.mjs
```

验收目录为 `test-results/standard-dashboard/`。

- `film/film.json` 用可信点击和 CDP 合成帧验证静止侧栏、局部反馈和每次提交。只改变 aria-busy 不计为已看到反馈。
- `direct.json` 和 `direct-replay.json` 对照字符串参数、旧 Action、两种表键写法的点击顺序、原始格宽和最终命中。
- `feedback.json` 记录真实滚轮、切页和换源时的可信点击。旧点击不能跨来源改变同名计数器。
- `composition.json` 记录首次切图期间注入的 ABA、五卡和三卡换源、旧目标失效、719/720 边界和重置。
- `single-rule.json` 逐项清空指定入口的 MultipleSubst 序列或指定显示组的 LigatureSet，验证该请求失效且旁路样例仍可用。
- `standard-dashboard-profile.mjs URL 目录名` 记录导航后的实际资源耗时、每串首次 Range（含同步重排）、其余 Range、长任务、可信按下到忙碌状态和提交后的双动画帧。双动画帧是可见时机的近似，不测物理屏幕。首次 Range 包含同步排版和第一次读数。用 `ROUNDS=1` 交替运行各个 URL，`ENGINE=firefox` 切到 Firefox，`TOUCH=1` 在 Chromium 390×844、DPR 2 记录首屏与首次轻触，`REFLOW=1` 单独保留原生滚动条并重复测量 1440 → 1370 → 1315 → 1440 窗宽。每次新开上下文，首屏后断网。卡片和勾选交替四轮，末三轮各测一次卡片和两个复选框。末尾同批派发的 ABA 用来测队列和提交，不能证明实际屏幕按序显示。
- `ENGINE=chromium node tests/standard-dashboard-burst.mjs URL` 用可信鼠标触发首次和热 ABA，中间单步重放建立三张对照图。第二击在看到忙态或首步完成后发出。按 `burst.json` 中各次按下、提交、对应合成帧和图片逐项复核，输出目录可用 `SHOTS` 指定。Firefox 也可执行，帧时间按首帧对齐，包含采集误差。另用 Chromium 的无损合成帧测试验证连续操作中每个可见像素。
- `layout-inputs.json` 保留 1367×851、DPR 1.25 的实际输入、前缀、输出和测量。只改 Lua 调换卡片、改网格与间距、改长短文案、设 17 天窗口、把最后两天改成双零和双 1023，再触发改过的回调。独立脚本用 ot 重放所有包，再排五条终态显示串，逐个核对字形和命中。它不运行 JS，也不自行从 Lua 求解整棵树。对照字体只从 calt 跳过排版入口，保留 Lua 与 GPOS。结果见 `layout-controls.json` 和 `layout-replay.json`。
- `standard-dashboard-cost.mjs` 可传多个独立服务 URL，对每版开三个新上下文。按实际响应统计全部脚本，内联从首个代码行算到末行换行。active 排除空行和整行 // 注释。首帧取导航起点到首次有效 presentation，后六列取 A、B、A、30、90、7 点击前到有效提交的毫秒数。可将 eae75b0 和侧栏提交分别用 git archive 导出到独立目录，各运行构建与独立端口服务。

- [滚动测试](../tests/standard-dashboard-scroll.mjs)使用 1450×838、DPR 2，断网后以滚轮和触摸连续往返。对 Chrome 实际合成的 PNG 逐帧比较左栏像素，检查正文确实在移动。滚动中激活使用 CDP 连续原生滚轮手势。记录真实按下时的位置，须严格位于 120 和 460 之间。另测菜单与复选框拖出取消、控件内轻微移动、按住时滚动、触摸命中、Tab 焦点、切页返回、矮窗口、窄屏和缩放。`scroll/scroll.json` 记录每帧时间、滚动量、侧栏哈希及操作结果。设置 `SAVE_FILM=1` 可保存全部合成帧。
- 改变视口会触发整页重新排版。`scroll/scroll.json` 的 `resizes` 记录每次变更后的累计读数和提交时间。累计值包括实际读到的 Lua 记录次数、不同排版请求数和不同测宽串数。连续 10 秒没有新增读数或提交即失败，单次等待上限 60 秒。提交后核对实际布局宽度和前两行的选择状态。点击、按键和缩放仍须在 10 秒内提交。
- [重排中的输入](../tests/standard-dashboard-resize-input.mjs)使用带原生滚动条的 Chromium、1440×820 和 DPR 1。断网选七天和前两行，进入 Analytics、Team 并两次返回。分别切到 1370 和 1315 宽，在重排让出期间按下 Analytics，再按 Tab。检查可信事件与三次提交的顺序，随后覆盖跨帧移动、拖出、空隙、消失、滚动、换源和测量故障恢复。拖出与空隙用例在同一 CDP 会话内按序发出鼠标事件，两次按下之间不等待渲染进程逐条应答。两次按下都必须命中旧帧，第二次按下处必须是空隙。新帧中同一位置为 A，松开时不得激活它，后续 Tab 应聚焦到 8。等待指定焦点超时也保存事件和提交帧。滚动用例在首次进入重排忙碌状态时滚到 240 px。等浏览器位置和旧帧粘性区域都移动到位后发出真实鼠标点击，检查按下时仍显示 1425 px 的旧帧，提交新宽度后再切页并聚焦。唯一故障注入是让一次 Range 读取抛错，不提供替代宽度。`resize-input/input.json` 和同目录原图可对照按下时的命中、提交后的代次与焦点。
- `browser.json` 记录 Chromium 版本、响应哈希、CDP 实际字体、输入点、状态、截图文件名和两次动画帧后的延迟。`recovery.json` 包含重排、滚动、切页时的错误粘贴和有效宽 305 px 的实测。
- `initial.json` 和 `native.json` 保存原文、控制码、探测格数、预算字符数、回读结果与中间记录。`display.txt` 是初次呈交的完整文字。`operations.json`、`glyphs.json` 和 `advances.json` 是独立排版与删除 GSUB 对照。`replay.json`、`clusters.json`、`placements.json` 保存复算结果。
- `boundaries.json` 复现混用脚本、长表和分页的差别。`controls.json` 记录关字体、去 GSUB、去 GPOS、去 COLR 时的首格宽度与实际字体。去 GSUB 后最终三字符记录不能合字，也不能执行新输入。去 GPOS 后首格仍可读，加权和二维定位失效。
- [浏览器拦截](../tests/standard-dashboard-audit.mjs)在导航前安装。新会话以 `--jitless` 禁用 WebAssembly，拦截画布和离屏对象的创建与方法，并在创建 Worker 时直接失败。每个动画帧核对原节点与最近提交的文字。另按 [standard.md](standard.md) 跑旧计数器回归。可从基线 `a29c15b` 单独构建原 Dashboard，用该版本的测试重放 4191。

保持上面的本地服务器运行，以下命令测试首载及恢复、独立绘制样例、桌面与移动缩放。绘制、接缝和 WebKit 测试省略网址时，会从 dist/standard-dashboard 启动独立的本地 HTTP 服务，等系统分配端口并开始监听后再打开页面。传入网址可直接验证已部署的版本。先运行标准 Dashboard 的 Python 测试生成去表字体。在 macOS 上也可用 ENGINE=chrome 测试已安装的 Chrome。macOS 的 Chrome 与 Chromium 测试要求开启 GPU 栅格化。软件绘制只作对照。

```sh
npx playwright install chromium firefox webkit
node tests/standard-dashboard-startup.mjs http://127.0.0.1:8192/
node tests/standard-dashboard-probe.mjs
ENGINE=chromium,software,firefox node tests/standard-dashboard-paint.mjs
MOBILE=1 ENGINE=chromium SHOTS=test-results/paint/mobile node tests/standard-dashboard-paint.mjs
ENGINE=chromium,chrome node tests/standard-dashboard-seams.mjs http://127.0.0.1:8192/
node tests/standard-dashboard-webkit.mjs http://127.0.0.1:8192/
ENGINE=webkit SHOTS=test-results/full-webkit node tests/standard-dashboard-paint.mjs
```

[首载测试](../tests/standard-dashboard-startup.mjs)记录 393×852、DPR 3、弱网、刷新、故障注入和重试。结果在验收目录的 startup 子目录。[绘制测试](../tests/standard-dashboard-paint.mjs)在 1447×838、DPR 2 折叠侧栏并进入 Acme Inc.，检查图标、标题、标签、数值、快捷行、图表和点击后金额区变化，原图与指标放在 test-results/paint 下。[小样](../tests/standard-dashboard-probe.mjs)分离垂直定位、遮挡与源文分段。

[接缝测试](../tests/standard-dashboard-seams.mjs)为每个倍率创建独立的触摸会话，检查 GPU 栅格状态、实际 DPR 与 PNG 宽度。DPR 覆盖 1.25、1.5、2.625、2.7625 和 3.125。按像素中心到圆角矩形的距离排除轮廓的抗锯齿过渡带与文字图标，内部及外侧取样区的红通道最大偏差不得超过 2。另查按钮底边、边框、阴影、图表、离线滚动和 1.25 倍双指缩放。原图及度量保存至 `test-results/paint/seams/`。Linux 无硬件设备时可用 `SWIFTSHADER=1` 做诊断，macOS CI 直接使用浏览器默认 GPU。

完整 Dashboard 已在 Linux 和 macOS 的 Chromium、Firefox 实测。macOS WebKit 27.2 的结论只限于下面明确验证的范围。macOS 上长串逐格读取非常慢，使用 320 格和 2048 个预算字符的版本在 1385 秒内只完成 19/98 个模块。[macOS WebKit 检查](../tests/standard-dashboard-webkit.mjs)验证完整应用至少读完第一个模块，再用同一入口单独挂载原有收入卡和月份回调，断网点击并断言金额区像素变化。检查还核对根模块原文和返回记录的起止格。首模块及单卡读取共用 300 秒无进展超时。只有收到新的完整带参返回、完成更多模块、切到更长的回读前缀或在同一前缀下读到更多字节，才算读取前进。重复播报同一进度不会续期。

613b643 的 macOS WebKit 在首模块之前超时，日志只记录到 Checking font layout。启动探测使用完整 Lua 调度，曾经一直占用主线程。现在它和正式布局一样在批次之间让出，在同一 Text 上显示进度。测试要求在探测的多条带参返回之间观察到进度，随后仍检查实际根模块和金额变化。webkit.json 分开记录启动和单卡进度，checkBatches 保存每次探测让出时已取到终止格的带参调用数，reads 保留原生 Range 采样，采样本身不延长时限。这个检查不代表全页通过。上述最后一条命令另跑全页断言。Linux WPE 27.2 的同卡复现和分行协议见下文。完整页面优先使用 Chromium 或 Firefox。

手机为触摸与 DPR 模拟。未验证实体手机、系统 Safari、系统缩放与辅助技术。可见内容是私用区排版串，原生复制和读屏无法直接还原语义。此路径要求支持 Range、自定义字体、GSUB、GDEF、GPOS 和 COLR/CPAL。字体加载失败时无备用渲染器。冷启会逐个运行 98 个 Lua 模块，首次激活多项仍会停顿。加载后断网可继续操作，离线刷新需另行提供静态文件。

保留标准 Lua 子集的词法、数值和调用边界。原始单文件 Dashboard 仍需要旧实现。新应用有独立的模块堆，通过显示记录和状态频道组合。坐标范围为 [−8, 8184) CSS px。单次投影至多 128 行，窗口上限 127，单项度量 0–1023，排名量 0–4095，整除结果限四位，事件键限大小写字母和数字。

数值包使用有符号 14 位字段，寄存器中间值也受此约束。单次展开上限为 28,672 步，常规构建每轮 128 步，扩展语言构建每轮 512 步。当前设备倍率按 1024 倍定点传输，范围小于 8。图表的斜边覆盖 ±192 px，测试的高度是 144 和 192。超出覆盖的高度、极端文本长度或超过预算的输入不在验证范围内。没有 JS 几何求解器兜底。第一次处理新的窗口或曲线需要较多同步 Range 回读，交互可能停顿。

### 复现 Linux WPE 的字形定位

在 WebKit 27.2 上，旧版与 Chromium 的收入卡提交相同的字形串，独立 ot 的二维位置正确。用同一字体在三个位置写 A，目标基线分别为 26、102、178 CSS px。DPR 2 时 Chromium 顶部墨迹行分别为 32、184、336，WPE 三处都在 80。加入空格、零宽空格和 WORD JOINER 仍会重叠。Range 能读到正确的 Lua 字节，不能证明最终像素正确。

单修纵向定位后，Ubuntu 26.04 上可以读出金额，但 Ubuntu 24.04 CI 的同一串中，同一行的字形全部重叠。用对应 24.04 构建和 HarfBuzz 8.3 复现，三个 A 的左沿均在 0。给同一 WPE 构建改用本机系统库，左沿变为 33、233、433。这是两个环境的观察，未用 UA 或系统库版本分支。

原文探测需要逐码传输时，同时选用原生行定位。保持一个原生 Text 和原有字体，纵向操作数 50 将 GPOS 纵向偏移归零。每个换行前进 1/4 CSS px。横向使用原有 U+EA00 加整数的空白计量字形，hmtx 给出推进量。仅余半像素以内的修正交给 GPOS。在忽略偏移的引擎上，实际位置可能与独立重放相差半像素。向上或同一行向左时切到下一列，补齐余下的行并在横向计量中减去列宽。列宽 1 px，行缩进与横向偏移相互抵消。带推进量的行在分栏时保留 64 px 的字体行框，上下各留一半行框外加 16 px 容纳圆角，滚动高度仍取原帧。只在同一次同色填涂内排序，保留跨层顺序。吸附区在该路径更新原始记录后再对同一个节点编码。普通路径仍用 replaceData。

```sh
npx playwright install --with-deps webkit
node tests/standard-dashboard-webkit.mjs
python tests/standard-dashboard-webkit.py
```

可用 `WK` 指定 Playwright 的 WPE 启动器。检查包括原页根模块、断网点击前后真实收入卡的标题、徽章、金额、趋势、底部文案、留白和边框，以及独立 ot 对字形、基线与命中矩形的重放。分行串会显著增加字符数。长页在可视区边缘仍可能裁掉锚点位于区外的色块，分行路径使用短纵向块缩小影响。WebKit 部分版本每次 Range 都重做整个排版，页面可见的模块和字节进度只表示读取进展。

### 从原始 Lua 复验整页

单卡和整页分别在新进程内启动。后者默认使用 WebKit，`ENGINE=chromium` 或 `ENGINE=firefox` 可运行同一脚本。浏览器测试可追加真实 IP 地址，运行目录的 `dist/standard-dashboard` 要和实页一致。以下两个命令使用同一个 `SHOTS` 输出目录。

```bash
export SHOTS=test-results/full-webkit
node tests/standard-dashboard-full.mjs
python3 -u tests/standard-dashboard-full.py
```

[整页操作](../tests/standard-dashboard-full.mjs)从网络加载全部 98 个模块、字体和脚本，禁止 Wasm 与绘图，记录每次有进展的模块或原生 Range 格号。10 分钟没有新读数或新呈现会保留最后进度并失败。大字体可能被 WebKit 检查器逐出，因此测试进程单独下载同 URL 的对照文件算哈希，页面收不到该副本。首帧之后浏览器断网。依次点击 30、7 天，滚到表格勾选前两行，回顶依次进入 Analytics、Team 并两次返回，再核对滚动后的表格。每个状态都有原始截图、命中框、实际 Text 和输入记录。

[独立重放](../tests/standard-dashboard-full.py)仅在浏览器结束后读取记录。按真实前缀和补位重放每段源码、回调、字宽和排版查询，核对首尾格与全部中间读数。对使用分行传输的引擎，普通 ot 分别排每条非空行，加上浏览器测得的列步长、行距、缩进和滚动偏移。按实际点击顺序核对命中字形，并检查文字区域对比度、两次换图及两处勾选带来的像素变化。离开前和返回后的两张首页图、两张表格图分别要完全相同。缺失整页记录或只完成单卡不会通过这些断言。

### 排查与组合验证

- 端口 16 的输入 `86 93 536 358 672 232 1` 在早期逐条运算实现中，Chromium 以 4096 补位回读第 0 格为 0，增加到 8192 才能完成。将加法拆成两组数位替换、分块展开并二分长段后，本版共享中点后使用 768 补位，测试检查首段 `0 172 -536 128 186`。端口 13 曾在窄轴长序列时超过 6144 步，现在允许 28,672 步。预算耗尽不会得到有效结束格。
- 数值包扩容曾使监测器丢失此前读过的格子。端口 10 的 `248 0 1024 1` 只留下后 29 个输出字节。现在扩容重新验证每一格。空序列的端口 14 输出空表，单样本只给原点。端口 18 对 145 px 高的最后一个 4 px 色带限制为第 47 号，避免访问未分配的第 48 号。
- #19 联调时，固定语言版本 03faaa7 加四个显示文件共 64,583 字形。合流后可直接运行 `bash standard/dashboard/build.sh`，用 `cmp dist/standard/Standard.ttf dist/standard-dashboard/Standard.ttf` 核对两个入口使用的字体。修改共享字体时记录实际 SHA-256、字形数和 LookupList 偏移，并对同一份字体运行完整应用和计数器。应用回归与官方 Lua 用例分别计数。

- 端口 16 输入 `0 28 552 244 552 182 1`，Chromium 以 1024 补位读得首对宽度 2，1536 时恢复。统一水平步长后，超过八个节距的请求预留 2048。端口 6 在 220 个宽字符换行时也需增加补位，现按长度预留。
