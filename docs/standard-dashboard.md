# 用一个原生文本节点运行 Dashboard

## 打开与操作

在仓库根目录执行以下命令。验证环境为 Linux、Python 3.13、Node 24 和 Chromium。构建先运行[标准字体与计数器的原构建](../standard/build.sh)，再将同一份 TTF 复制给 Dashboard。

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

[模块清单](../standard/dashboard/lua/modules.txt)的每一行列出一个 Lua chunk 按顺序使用的源文件。路径相对清单，省略 `.lua`。构建只在相邻文件之间添加换行。发布的 `app.txt` 以 ASCII RS 分隔记录、US 分隔名称和多行原文。首个模块返回入口函数，其余模块导出显示片段或事件处理器。单独粘贴[计数器](../standard/app.lua)时无需记录头。

修改 [a_data.lua](../standard/dashboard/lua/cards/a_data.lua) 的金额、[samples16.lua](../standard/dashboard/lua/graph/samples16.lua) 的最后一个访问值，或把清单中前两张卡的整行交换。要改变回调，可以在 [range.lua](../standard/dashboard/lua/events/range.lua) 中把 w 的赋值改成 t。先完成一次正常构建，此后只改应用可运行 `SKIP_FONT=1 bash standard/dashboard/build.sh`，刷新或复制完整 `app.txt` 后粘贴。保持 RS、US 不变。更改字体规则需重新完整构建。

添加一页时可参考 [More](../standard/dashboard/lua/pages/more.lua)。用新的单字符页号注册一个 `port="pages"` 的流，以 `visible="pageX"` 订阅页号 X。按 [导航链接](../standard/dashboard/lua/nav/link.lua) 添加与之配对的标题和菜单，选用未占用的事件键，在 [Router](../standard/dashboard/lua/events/router.lua) 的调用模块中注册映射并更新 listen。把这些模块加入清单。单个模块若已接近容量上限，允许同一频道使用多个不重叠的键集。

## 执行和显示

1. [通用字体](standard.md)每次执行一个完整的多行 Lua chunk。一次使用一个独立的有界环境。[Metric](../standard/dashboard/lua/cards/metric.lua)、[Document](../standard/dashboard/lua/docs/row.lua)、分组、快捷入口等复用源码。组件使用函数、局部绑定和闭包。对照 [4189 源码](../shaper/browser/site/dashboard.lua)，这里把单文件重构为多个可独立求值的片段，保留四卡两期、92 天、十行记录及十个入口。大于 127 的原始读数和尺寸可以用十进制文本表示。
2. `port` 注册同名片段，`slot` 按原顺序挂载。频道的 `listen` 给出事件键。命中时宿主将键送入处理模块，由字体执行 Action 并返回频道和变更。第二次[标准排版](../font/standard/strip.py)用前一状态和变更完成单选、单项/整组切换、压栈去重或返回。状态仅存在内存中。宿主回填各频道和集合成员关系，字体选择可见性、订阅事件和空/半/全选状态。订阅 `bind` 的模块在激活时收到 Y，执行其 Lua 回调。每次换源重建模块缓存。字宽和完整数值包的测量结果仅依赖当前字体和原始输入，可跨程序复用。
3. [回读端口](../standard/dashboard/port.mjs)把原文、事件及控制码写入同一个 Text，用 Range 测量独立的前缀字符。每次回到浏览器事件循环之前都会把节点恢复成已提交的显示串。[应用入口](../standard/dashboard/app.mjs)在首次执行和替换程序时分批让出主线程。解析失败时保留上一次成功的文字、命中区、滚动位置及焦点。有效程序仅在排版完成后提交。
4. [通用布局](../standard/dashboard/flow.mjs)接收视口及字体输出的边界条件、布局记录、图标号、事件键与标签。[字体内的排版规则](../font/standard/layout.py)用这些输入分配尺寸、网格、换行和命中矩形。宿主沿模块树回填这些结果。坐标在宿主侧与已显示的矩形比较。事件按输入顺序处理，提交时检查目标代次。中途消失的键即使再次出现，也不会接收旧点击。切换路由时同步把文字和滚动位置切到新页。
5. 侧栏会压缩可用宽度，滚动条还可能占用额外空间。[标题栏](../standard/dashboard/lua/header.lua)在可用宽度小于 275 时省略分隔线。[图例](../standard/dashboard/lua/graph/legend.lua)在内宽小于 240 时上下排列标签与数值。两个判断均使用通用排版约束。

### 滚动与焦点

[展开菜单](../standard/dashboard/lua/nav/menu.lua)和[折叠菜单](../standard/dashboard/lua/nav/mini.lua)声明 `viewport="sticky"`。它们的最小高度取可视视口的高度。原有的 `viewport=1` 仍只规定布局视口的最小高度。右侧的标题栏随正文滚动。空间不足时，菜单先随页面滚动，直到账号完整出现，再沿下缘移动。向上滚到页首可以重新看到品牌。没有内层滚动区。

布局器记录吸附子树在显示串中的范围，以及这段文字的字形、标签和命中矩形。设子树顶端为 y，超出视口的高度为 d。纵向偏移取可视视口的页面坐标减去 y 和 d，最小为 0，最大为子树底部到父容器内底边的距离。位置按 GPOS 的 1/4 px 精度量化。各吸附区可以并列，不支持嵌套。普通滚动用同一 Text 的 `replaceData` 更新区间，前后用零宽的 U+2060 分隔。无需重新执行 Lua、查询 Range 或重排图表数据。

浏览器合成线程可能先移动旧画面，再通知主线程。旧版用 ScrollTimeline 补偿两次采样的差值。320 宽、有滚动条且展开侧栏时，从页首直接跳到 879 像素，旧版可短暂显示空帧。现在有吸附区的页面由 body 承载原生滚动长度，唯一的 main 使用视口固定定位，整段文字和吸附区一起按本次采样的偏移更新。原生滚动条、滚轮和触摸手势仍由浏览器处理。按下时记录目标、代次和当时的屏幕边界。松手仍在这个范围内时，原有队列校验目标代次。即使正文滚动，原地松手仍作用于按下的控件。拖出范围松手会取消点击，起点和终点都不触发。Tab 只在焦点离开可视区域时滚动，切页仍回到页首。

为避免浏览器缩小超长动画图层后再放大，合成范围裁到本次提交的视口。完整显示串及文档高度保留。取证请在各滚动位置截取真实视口，浏览器的整页截图可能留白。`scrollbar-jumps.json` 记录连续六次往返的合成帧和去除滚动条后的深色像素数。

### 从原文到显示串

实际输入可在浏览器 DevTools 中给 [port.mjs](../standard/dashboard/port.mjs) 的 `node.data` 赋值处加断点，也可以在验收文件 `native.json` 中检查。用 `document.querySelector('main').firstChild.data` 读取当前提交的文字。以 64 CSS px 排 1024 UPM 的 TTF，1 字体单位等于 1/16 CSS px。

| 阶段 | 送进 Text 的内容 | 读出的结果 |
| --- | --- | --- |
| Lua | U+01B2/01B3 共 320 格，原文，U+0100，事件串，U+01B0 × 字体预算 | 宽度 129 开始，每次读取一对数位，130 结束 |
| 状态、行选择、商、格式化 | U+E811/E814 共 130 格，U+E800，操作码及操作数，U+E801 | 相同的起止符、索引或字符 |
| 排版 | U+E811/E814 前缀，U+F9100 加端口号，U+F9000 加七位数位，U+E813 补位 | 同样的起止符，每两个输出字节组成一个有符号字段 |
| 自然宽度和合计 | 字母、图标或 U+EA00 加单项量的字符序列 | Range 直接读 hmtx 累计推进量 |
| 呈交 | 每个字形之前带定位码，所有记录首尾相接，无换行 | GPOS 二维偏移与 COLR/CPAL 彩色轮廓 |

换行、回车、制表、纵向制表和换页按顺序一对一传成 U+01A0–01A4，避免 HTML 分行。保留空格，用 `white-space:pre` 和 `text-rendering:geometricPrecision`。首个查找删除预算字符 U+01B0 和 U+E813。GSUB 计算产生的许多字形共享一个源簇，Range 无法直接逐一访问。[字体](../font/standard/native.py)让前缀的每个原字符轮流取走一个输出标记，保留各自的簇和独立推进量。容量不足时可增加前缀直至 4096 格，缺首尾标记或精度异常会拒绝整帧。实际可用长度仍受浏览器排版预算限制。

短探测使用 2,048 个预算字符。探测完成后用 Range 读 U+E815 的 hmtx 推进量，单位为 1,024 个字符。该码复用已有的数量字形。普通执行批次返回 1，带有更长执行批次的字体返回 16。这个设置只影响后续原文输入的补位长度，排版指令仍有独立的补位。与 2381eb5 组合时，在 Chromium 161 以 320 格读取 cards/a 模块，2,048 与 4,096 补位的首格均为 0，8,192 补位才读到完整的 202 字节。较大字体沿用该语言版本的 16,384 预算。

第二格开始交替使用普通格与加权格。GSUB 展开加权格，GPOS 令其宽度变为原宽的 128 倍加 2，保留单格接口。两个七位数位的总宽度为 `131 + low + 128 × high`。130 只表示独立结束格，最后一对的高位为 129 时表示奇数个字节。原文不变。浏览器测试保留实际前缀和读数，同时用普通 ot 重排成对和单格两种输入。

若探测原文的首格为零，使用第二种逐码传输重试。将可打印 ASCII 的码值统一加 512，字体 cmap 直接映射回相同字形，控制符和事件保持原样。此举避免 WebKit 对标点和空格的分段。宿主不分析任何关键字或字面量。

逐码传输从 64 格起读，尾部保留 256 格预算。读满后前缀翻倍，重新验证已读前缀。普通 HarfBuzz 独立检查增长前后的每组输出。此路径中一次模块回读超过一秒时，加载器在格子之间交还主线程，用同一节点显示本条记录实际读回的字节数。该时间只决定何时显示进度。读取结束仍须验证末格，未完成时没有可交互目标。每次 Range 仍同步。排版在节点和曲线分段之间检查耗时，约 260 ms 后恢复上一条显示串并让出主线程。加载阶段继续更新进度，交互阶段使用同一表面的忙碌状态和指针。单次查询或初次挂载可能超过这个间隔。

### 字体决定哪些值

[排版编译器](../font/standard/typeset.py)只读取固定的通用算法。构建阶段没有视口、应用模块或实测字宽。算法源码使用受限的整数表达式、分支、循环、输入和输出。[GSUB 生成器](../font/standard/compositor.py)将它们编码成字体内部的多重替换、上下文替换和 GDEF 过滤集合。入口在排版时展开，指令、进位和暂存器都留在字形序列里。宿主无法逐条读取或调度指令。与 Lua 共享同一 calt 特性，在 Lua 输出之后重用已结束的内部暂存字形。[查找表打包](../font/standard/packing.py)只合并调用位置已限定输入范围、键互斥的嵌套替换，保留原查找编号。

| 端口 | 字体读入 | 字体决定并返回 |
| --- | --- | --- |
| 1–2 | 视口和容器宽、阈值、内边距、子项和实测字宽 | 显隐、作用域、测量需求、自然宽度 |
| 3–5 | 分配宽、方向、间隔、网格最小宽、伸缩标志、实测子项高度 | 子项引用、重新测量、列数、起点与宽度、同排等高、对齐与吸附上限 |
| 6 | 行宽、样式与字符、行高、基线 | 每行的起止索引、基线和总高 |
| 7、20 | 栈和集合长度、成员关系 | 当前值长度、能否返回、三态、可见性、订阅事件 |
| 8–10 | 组件颜色、焦点、图标、宽高、半径、设备倍率 | 叠放顺序、边和角的位置、字形页与偏移、每块的位置与索引 |
| 11–12、18 | 倍率、宽高 | 透明色带分块位置、字形组、色阶、纵向位置 |
| 13–17 | 刻度间距和字宽、峰值、各层原始读数、曲线、配色和网格数 | 标签索引和起点、横坐标、累计高度、弦和描边编号、填充深度、绘制次序 |
| 19 | 事件键、父原点、已排子框 | 有效命中的键和两个绝对角点，合成两个无墨迹字形 |
| 21–23 | 可见性、引用、记录作用域、列、模板数量 | 跳过、挂载、取单元格、继承底色、选择子投影、行与模板配对、度量列索引 |
| 24 | 层标志、子项数 | 背景、命中、序列、文字和子项的访问顺序 |
| 25 | 字体样式编号、字符 | 字形组、每个字的十六分之一像素起点和总宽 |
| 26 | 样本数、曲线模式 | 端点与相邻点的有符号索引、重复长度、模式 |
| 27 | 回调返回的操作字段 | 状态操作、是否为栈、是否计入路由、是否传值 |

端口号与入口函数的关系见 `layout.py` 中的 `PORTS`。输入、输出的有符号整数由低、高两个七位数位组成。补位让排版引擎为较长的计算预留预算。扩容数值包时逐字节复核原前缀。例如端口 19 输入 `65 20 3 7 5 45 21`，输出 `65 27 8 72 29`。无效尺寸不产生目标。端口 16 输入两个横坐标、两个高度、邻点和曲线号，首字为 1 时将剩余字段每七个一组依次送回同一端口。首字为 0 时第二字和末字给出整批的水平起点与步长，中间每三个字段给出相对基底的四分之一像素偏移、实色深度和轮廓索引。

### 对照 5ae4920 的实页调用路径

本次同时升级 TTF、入口和传递依赖。新旧版本不可混用。Lua 原文和模块清单未变。

- [模块](../standard/dashboard/modules.mjs)原先先建立名称表，再二次遍历注册端口。现在每个模块持有独立的原文、回调和事件缓存。端口 7 给出 Back、Empty、Mixed、Full 的实际字符，20 一并给出可见性和订阅键，27 保持频道操作的选择权。
- [布局](../standard/dashboard/flow.mjs)原先沿每棵子树执行 children、box、place，再依据分配宽重走 grow 子树。现在 open 向 1 请求本征测量需求。返回 −1 表示暂缓展开，0 表示无需本征宽，1 只请求固定子项，2 需要所有子项。3 返回有序三元组，负引用表示以获批宽度重新打开该项。4 选定视口高度策略。24 仅在需要访问子树时派发 −5，5 一次返回引用、纵坐标、高度与吸附上限。测量阶段不会触发未获批宽度上的插槽。可复现例见 [deferred](../tests/standard-dashboard-layout.mjs)，1367 宽度先扣除 1000，剩余 367 不应尝试展开仅在 650 以上可见的缺失插槽。
- [数据](../standard/dashboard/series.mjs)原有六个投影函数。现在 21 同时决定来源、目的集合、列与继承颜色。22 产生模板和行引用，普通子项、单标签、刻度、汇总和序列共用一次挂载过程。端口 23 继续区分完整列号和度量串。
- 原来 15 逐点缩放，16 每跨八个节距由 JS 追踪两个子段，17 由宿主读取嵌套指令。现在 15 接受多行，26 用带符号的基址选择两个向量。16 在 GSUB 操作数流上压入右子段，按序返回至多 32 个节距的结果或后续请求。17 给出字形组表与定长图层记录，填色、色带与描边次序以及共用轮廓由字体指定。图表样本、端点处理、切线、尺寸与曲率均在运行时给出。
- [文字与图元](../standard/dashboard/text.mjs)原来用 Range 测每个字符和整串，将字宽拆成两部分再送两次。6 和 25 现在用与 hmtx 相同的数据将样式与字符展开。25 返回整串宽度和绝对起点，超过 512 像素时发出续页标记。6 决定换行，宿主把行首移到统一原点。10 和 12 输出每个色块的位置与字形操作数，每批最多 48 个重复块，宿主只回送尾部游标。实色深度的负向原点也在字体里确定。
- [原生适配](../standard/dashboard/port.mjs)直接将加权格对读为有符号字。原文、关系、事件仍用字节。宿主保留对象引用、按引用遍历、参数序列化、通用图元输出、设备像素取整、滚动、命中和队列。独立排版调用没有共享的对象堆。单次下发完整组件树会遇到数据依赖和执行上限。把 8184 宽、16 上限、5 步长的透明色带一次读完会超过普通 ot 的工作预算，分批回送能连续覆盖全部宽度。首个同步调用本身无法中断，交互期间只在恢复原有 Text 后让出主线程。

[显示串生成](../standard/dashboard/text.mjs)只调度通用图元。以横纵坐标各加 8 为起点，负向余量留给焦点框。U+F800 编码两个方向的 1024 px 块，U+F340 编码 1/16 px 横向和 1/4 px 纵向小数，U+F440、U+F640 编码 32 px 步长。以上四组为零时可省略。U+F400 和 U+F600 总是给出各自低五位，随后是实际字形字符。GPOS 通过 GDEF 过滤各轴的标记，PairPos 叠加位移，链式 SinglePos 抵消带定位码的文字和图标的自然推进量。整串共用 50 px 的基线，不为控件设置 CSS。底色和边框按二的幂拼接，圆角用 1–16 px 的象限字形，曲线由原有斜边、填充条及渐变字形组成。字库生成只读通用规则、Geist 及图标轮廓，不依赖 Lua 文件。

### 加速绘制与字形顺序

在 macOS 默认 GPU 下可复现旧版的遮挡。先放一个 256 px 的白色底块，再放小字和图标，底块内的字会消失。将底块拆为十六个 64 px 的同色方块后，字和图标出现。相同输入的 Chromium 软件绘制可以按原顺序显示两种组合。不能以 Range、命中区或状态机通过来判定实际像素正确。

排版器限制色块、渐变和填充条每个方向最多 64 CSS px。设备像素比乘以 visualViewport.scale 超过 3 时改用最多 16 px。双指缩放跨过阈值时重新拼接，命中坐标仍依据 CSS 像素。这个分档来自实测，浏览器没有承诺统一的栅格化阈值。字体为同一批轮廓同时提供 COLR v1 实色绘制及等价的 v0 图层，避免 Firefox 在旧版大量彩色字形下的绘制停顿。字形和调色板都与应用无关。

### 非整数倍率下的接缝

相邻字形独立栅格化。在同一设备像素上，若两边各覆盖一半，依次合成后仍会透出四分之一的底色。独立取整还会让边界两侧落在不同的像素上。可在展开侧栏、813×763、DPR 2.7625 时查看日历按钮下缘、第一张白卡、侧栏选中项和百分比徽章。

- 实色矩形的相邻块在内部搭接 1 CSS px，短尾块从远边向内延伸。字体在实色字形地址上增加 0x3000、0x6000 或 0x9000，分别选择从右、从下或从右下反向生长的轮廓。沿同一外边的字形共用一个栅格原点。圆角的弧线只在圆内延续，半径最多为短边的一半。中心条贯通上下，两侧条向内延伸，外框、阴影、命中区均保留原尺寸。
- 半透明渐变不能叠印。字体提供宽 1–63 px 的相同色阶字形（U+FE000 加色阶编号乘 64 加宽度），64 px 仍用原字形。排版器按当前倍率选取末端最接近下一设备像素边界的宽度，并将起点就近对齐。跨过大小分档时立即重排，其余双指缩放在停止约 120 ms 后更新。任意倍率仍受字形定位精度与浏览器抗锯齿影响。

### 分段排版的数据与造型

[Lua 数据源](../standard/dashboard/lua/docs/sources.lua)通过 `source` 引用上一个片段，`selectBy` 指定操作。宿主按列号绑定字体已经输出的字段。通用[记录规则](../font/standard/records.py)用 GSUB 把操作名、行号及操作数变成要挂载的行号序列。排版器只按返回的顺序装配行。

- `tail` 比较末端序号与 Lua 的 `cap`。`first`、`last` 取首尾。`equal`、`except` 比较逐字节配对的文本。`member` 判断键是否属于回填的频道。筛选、状态徽标、分组、选中汇总均使用这一协议。
- 单元格、坐标轴标签和文本筛选的 `column` 是完整列号，从 1 开始。[窄版文档](../standard/dashboard/lua/docs/narrow.lua)的 `column=10` 交给端口 21，返回单元格引用 `2, 9`。文本筛选把整列号作为一个操作数传给端口 23。
- 度量的 `column` 按数字逐列引用，0 表示单位推进量。合计取对应度量字形串的排版宽度。[访问量片段](../standard/dashboard/lua/graph/reductions.lua)指定 `column="23"`，即测量第 2、3 列的堆叠。`highest` 按 12 个二进制位从高到低淘汰较小者，再取首个并列项。峰值数字、日期和坐标轴共用同一个返回行。
- `divisor` 选择分母的度量列。`shift` 指定分子十进制移位。商来自字体内的[十进制标尺](../font/standard/ruler.py)。`summary` 指定 `number` 或 `percent`，千位分隔与百分号由字体输出。
- [图表 Lua](../standard/dashboard/lua/graph/area.lua)选择高度、层、调色板、曲线和网格数。[通用轮廓](../font/standard/plots.py)只提供字库。排版时由 GSUB 累加各层，按实测峰值缩放到四分之一像素。曲线 1 在累计高度上取相邻同号差值中绝对值较小者为切线，异号处取零，用三次 Hermite 二分插值。曲线 2 使用割线。短区间最多细分五次，长区间返回子段。每条弦按连接点量化。相比旧版逐层浮点插值，曲线拐点和个别边缘像素会有变化。没有路径绘制、像素写入、叠加控件或旧引擎回退。

只改 Lua 即可验证下列变化。将 Dec 31 的桌面访问量从 355 改成 755，30 天最忙日从 Dec 17 的 821 变为 Dec 31 的 1,016。把 [filter.lua](../standard/dashboard/lua/docs/filter.lua) 的排除条件从 Done 改成 In progress，Projects 过滤后应保留 Table of contents 并隐藏 Cover page。把 `curve=1, guides=5` 换为 `curve=2, guides=3` 可以切换到直线和三根网格线。

## 复验与边界

```sh
python3 tests/standard-dashboard.py
python3 tests/standard-dashboard-layout.py --control
npm ci
npx playwright install chromium
node tests/standard-dashboard.mjs
node tests/standard-dashboard-scroll.mjs
node tests/standard-dashboard-layout.mjs
node tests/standard-dashboard-composition.mjs
node tests/standard-dashboard-feedback.mjs
node tests/standard-dashboard-columns.mjs
```

浏览器命令也可追加一个以斜杠结尾的实页 URL。最后再执行以下命令，把记录的真实输入交给普通 HarfBuzz 的 `ot` shaper，逐簇核对每项读数和全部 GPOS 坐标。

```sh
python3 tests/standard-dashboard-native.py
python3 tests/standard-dashboard-layout.py
python3 tests/standard-dashboard-disable.py
node tests/standard-dashboard-cost.mjs
node tests/standard-dashboard-profile.mjs
```

验收目录为 `test-results/standard-dashboard/`。

- `feedback.json` 记录真实滚轮、切页和换源时的可信点击。旧点击不能跨来源改变同名计数器。
- `composition.json` 记录首次切图期间注入的 ABA、五卡和三卡换源、旧目标失效、719/720 边界和重置。
- `single-rule.json` 逐项清空指定入口的 MultipleSubst 序列或指定显示组的 LigatureSet，验证该请求失效且旁路样例仍可用。
- `standard-dashboard-profile.mjs URL 目录名` 记录导航后的实际资源耗时、每串首次 Range（含同步重排）、其余 Range、长任务、可信按下到忙碌状态和提交后的双动画帧。双动画帧是可见时机的近似，不测物理屏幕。
- `layout-inputs.json` 保留 1367×851、DPR 1.25 的实际输入、前缀、输出和测量。只改 Lua 调换卡片、改网格与间距、改长短文案、设 17 天窗口、把最后两天改成双零和双 1023，再触发改过的回调。独立脚本用 ot 重放所有包，再排三条终态显示串，逐个核对字形和命中。它不运行 JS，也不自行从 Lua 求解整棵树。对照字体只从 calt 跳过排版入口，保留 Lua 与 GPOS。结果见 `layout-controls.json` 和 `layout-replay.json`。
- `standard-dashboard-cost.mjs` 可传多个独立服务 URL，对每版开三个新上下文。按实际响应统计全部脚本，内联从首个代码行算到末行换行。active 排除空行和整行 // 注释。首帧取导航起点到首次有效 presentation，后六列取 A、B、A、30、90、7 点击前到有效提交的毫秒数。可将 eae75b0 和侧栏提交分别用 git archive 导出到独立目录，各运行构建与独立端口服务。

- [滚动测试](../tests/standard-dashboard-scroll.mjs)使用 1450×838、DPR 2，断网后以滚轮和触摸连续往返。对 Chrome 实际合成的 PNG 逐帧比较左栏像素，检查正文确实在移动。另测菜单与复选框拖出取消、控件内轻微移动、按住时滚动、触摸命中、Tab 焦点、切页返回、矮窗口、窄屏和缩放。`scroll/scroll.json` 记录每帧时间、滚动量、侧栏哈希及操作结果。设置 `SAVE_FILM=1` 可保存全部合成帧。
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

完整 Dashboard 已在 Linux 和 macOS 的 Chromium、Firefox 实测。WebKit 27.2 不在完整通过范围内。macOS 上长串逐格读取非常慢，使用 320 格和 2048 个预算字符的版本在 1385 秒内只完成 19/98 个模块。[macOS WebKit 检查](../tests/standard-dashboard-webkit.mjs)验证完整应用至少读完第一个模块，再用同一入口单独挂载原有收入卡和月份回调，断网点击并断言金额区像素变化。这个检查不代表全页通过。上述最后一条命令另跑全页断言。Linux WebKit 27.2 的 WPE 和 GTK 在小样里忽略纵向偏移，WPE 中收入卡各行叠在一处。建议使用 Chromium 或 Firefox。

手机为触摸与 DPR 模拟。未验证实体手机、系统 Safari、系统缩放与辅助技术。可见内容是私用区排版串，原生复制和读屏无法直接还原语义。此路径要求支持 Range、自定义字体、GSUB、GDEF、GPOS 和 COLR/CPAL。字体加载失败时无备用渲染器。冷启和换源会逐个运行 98 个 Lua 模块，首次激活多项仍会停顿。加载后断网可继续操作，离线刷新需另行提供静态文件。

保留标准 Lua 子集的词法、数值和调用边界。原始单文件 Dashboard 仍需要旧实现。新应用有独立的模块堆，通过显示记录和状态频道组合。坐标范围为 [−8, 8184) CSS px。单次投影至多 128 行，窗口上限 127，单项度量 0–1023，排名量 0–4095，整除结果限四位，事件键限大小写字母和数字。

数值包使用有符号 14 位字段，寄存器中间值也受此约束。单次展开上限为 28,672 步，常规构建每轮 128 步，扩展语言构建每轮 512 步。当前设备倍率按 1024 倍定点传输，范围小于 8。图表的斜边覆盖 ±192 px，测试的高度是 144 和 192。超出覆盖的高度、极端文本长度或超过预算的输入不在验证范围内。没有 JS 几何求解器兜底。第一次处理新的窗口或曲线需要较多同步 Range 回读，交互可能停顿。

### 排查与组合验证

- 端口 16 的输入 `86 93 536 358 672 232 1` 在早期逐条运算实现中，Chromium 以 4096 补位回读第 0 格为 0，增加到 8192 才能完成。将加法拆成两组数位替换、分块展开并二分长段后，本版共享中点后使用 768 补位，测试检查首段 `0 172 -536 128 186`。端口 13 曾在窄轴长序列时超过 6144 步，现在允许 28,672 步。预算耗尽不会得到有效结束格。
- 数值包扩容曾使监测器丢失此前读过的格子。端口 10 的 `248 0 1024 1` 只留下后 29 个输出字节。现在扩容重新验证每一格。空序列的端口 14 输出空表，单样本只给原点。端口 18 对 145 px 高的最后一个 4 px 色带限制为第 47 号，避免访问未分配的第 48 号。
- 与并行语言分支组合时，先用 `git merge-tree --write-tree HEAD origin/experiment/standard-lua-branches` 生成临时树，再用 `git archive` 导出到独立目录。重新构建、执行前面的原文及换源回放命令。与 48b04cb 的组合实测 65,210 个字形，剩余 325 个。将 224 轮改为 56 轮、每轮 512 步，保持总预算并避开 LookupList 中的 Offset16 溢出。更新语言版本时应重测预算、字形数和 LookupList 的偏移。语言套件由独立分支维护。

- 端口 16 输入 `0 28 552 244 552 182 1`，Chromium 以 1024 补位读得首对宽度 2，1536 时恢复。统一水平步长后，超过八个节距的请求预留 2048。端口 6 在 220 个宽字符换行时也需增加补位，现按长度预留。
