# 从字体的 Wasm 表执行 Lua 5.5.1

**每个模式用同一份含 Wasm 表的通用字体执行翻倍组件和官方原版 `all.lua`。** 使用独立 HarfBuzz，未启用裁剪选项。普通版与原始 ltests 版分别有 13 条 testC 跳过与 1 条格式化跳过，另有使用生产格式化器的 ltests 构建。复核时看三份逐项清单，历史失败和修正见文末。[浏览器实验](#浏览器内的-dashboard)加载普通版的同一份 TTF，完整套件由独立进程运行。原有[纯 GSUB 路径](direct.md)仍单独保留。

## 浏览器内的 Dashboard

完成下文[分段执行](#复现当前的分段执行)至 `bash shaper/build.sh --wide` 的步骤后，保留原始 TTF 与独立排版器。使用同一 Emscripten 7.0.5、Node.js 24 和 npm。

```sh
bash shaper/browser/build.sh
npm ci
npx playwright install chromium
node tests/shaper-browser.mjs
node tests/shaper-meter.mjs
node tests/dashboard.mjs
node tests/shaper-commands.mjs
node tests/visitors.mjs
node tests/documents.mjs
node tests/router.mjs
node tests/shaper-text.mjs
node tests/shaper-surface.mjs
python3 -m http.server 8195 --bind 127.0.0.1 --directory dist/browser
```

打开 [本机概览](http://127.0.0.1:8195/)。在 1280 像素宽的窗口点击第一张卡，再按 Tab 和空格切换第二张。用标题左边的按钮折叠侧栏，卡片从两列变成四列。右边的日历按钮统一切换卡片月份。窄屏默认隐藏侧栏，可展开图标栏。在图标栏点柱状图进入 Analytics，点双人图标进入 Team。用右上角 Back 逐页返回。

### 内存路由

在 [Dashboard](../shaper/browser/site/dashboard.lua) 选择 7 天，勾选前两份文档，再进入 Analytics 和 Team。展开 Mia Chen 后按两次 Back，Dashboard 仍显示 7 天与 2 份已选文档。Tab 和 Shift+Tab 移动焦点，Enter 或空格激活。窄屏先点标题左侧按钮。所有数据只在当前程序实例内使用。

| 入口 | 操作 |
| --- | --- |
| Dashboard | 切卡片月份、图表区间，勾选文档 |
| Lifecycle、Team | 按状态或审核人展开和收起文档 |
| Analytics | 切换同一图表区间，查看日均、最高访问日和移动端占比 |
| Projects | 隐藏已完成项或显示全部提案文档 |
| Data Library | 单选、全选、清空，与 Dashboard 共用选择 |
| Reports | 汇总选中项的完成数、目标和上限，未选时统计全部。点 Edit selection 修改范围，返回查看更新 |
| More | 打开快捷菜单，选一项进入相应页面，或 Back 关闭 |
| Acme Inc.、用户头像 | 查看月度指标和团队入口，或查看并编辑个人选择 |

[字体内的 Router](../shaper/layout.lua) 接受初始页名和函数表。先声明 `Action` 与页面，再返回渲染函数。可直接在预览里粘贴以下[完整用例](../tests/router.lua)。

```lua
local function button(key, label)
  return Row { onClick = key, label = label, fill = "tint",
    padding = 12, radius = 8, Text(label, "medium") }
end

local open, back
local nav = Router("Home", {
  Home = function()
    return Column { padding = 16, gap = 12, Text("Home", "title"),
      button(open, "Open guide"), button(back, "Back") }
  end,
  Guide = function()
    return Column { padding = 16, gap = 12, Text("Guide", "title"),
      Text("Use Tab to move and Enter to choose."), button(back, "Back") }
  end,
})
open = Action("X", function() nav.push("Guide") end)
back = Action("Y", nav.back)
return nav.render
```

- `nav.render(view)` 只调用当前的 `page(view, nav)`。`nav.current()` 取得页名，`nav.canBack()` 判断能否返回。切到新页时 `push` 返回 true，重选当前页返回 false。栈底 `back` 返回 false，其他情况下弹一页并返回 true。未声明的目标会触发排版错误。
- 每个 Router 有自己的栈。每次排版从当前应用的程序和已提交事件重建闭包和栈。只在回调内切页，重排不会追加历史。换程序、R 或 E 清空事件，刷新后回到示例。没有浏览器历史、地址或持久化依赖。
- 给现有示例加一页只改 `dashboard.lua`。在 Router 的表里加 `Guide = function() return Text("Keyboard shortcuts", "brand") end,`，在 `navigate` 定义之后绑定 `shortcuts.Guide = navigate("v", "Guide")`，在 More 的列中插入 `Shortcut("Guide", "file", "Open guide"),`。标题和 Back 由公共页眉提供。选一个程序中尚未使用的动作键。
- [离线实页回归](../tests/router.mjs)覆盖上述两个 Lua 用例、宽窄屏、忙时切页与重排，按独立字形读取标题、高亮和正文。记录与截图在 `test-results/shaper/router/`。

### 排版与显示

[浏览器入口](../shaper/browser/site/app.mjs)从 [index.html](../shaper/browser/site/index.html) 或 [counter.html](../shaper/browser/site/counter.html) 取得唯一的 canvas，把 Lua 源码、逻辑视口尺寸、设备像素比和输入传入 Worker。可用高度扣除浏览器为行内基线保留的空隙。系统滚动条出现后，可用宽度会自动缩窄，并保留这条间隙到下次改变窗口大小，避免反复跨越布局断点。宿主仅为输出面指定显示宽高和缩窄时的原点与裁切方式。页面没有样式表、文字节点或控件树。独立运行时可在 Worker 内直接提供 OffscreenCanvas，无需加载这三个文件。

- Web 输出面与排版、点击、滚动都使用逻辑像素。Worker 将整帧宽高乘设备像素比并取最近整数，再用设备变换直接栅格化字形。例如 390 × 2497 在三倍屏输出 1170 × 7491 像素。比例单独改变时复用已排好的字形和命中框。部分环境改变比例时不通知窗口或媒体查询，入口每个动画帧只比较像素比，比例未变时不发消息。
- Worker 把已完成的整帧、逻辑尺寸和滚动目标放在同一条消息里。宿主在同一任务内用 `bitmaprenderer.transferFromImageBitmap` 接收原尺寸像素，更新输出面尺寸并滚到页首或键盘焦点。宿主不重绘。排版期间的连续动作依次重放，队列结束后再换帧。独立调用者传入表面时，像素直接留在该表面。
- [交互 Worker](../shaper/browser/site/worker.mjs)接收 start、resize、click、key 和 blur。它保存上次提交的源码和事件串、可命中的字形组、焦点和待处理的地址。[排版 Worker](../shaper/browser/site/shaper.mjs)下载一次 TTF，将字节复制给 HarfBuzz，再把原始 ArrayBuffer 交给交互 Worker 创建 FontFace。分开执行使输入在同步的 Wasm 调用期间仍能按当时的画面命中。新结果会移除队列中已不可见的动作。切页时若视口再次变化，在新布局提交前，旧坐标只能命中两页共有的动作。
- [排版入口](../shaper/browser/display.cc)从同一 face 的 cmap 反查字符，并返回每个 GID 的字形范围和每 em 单位数。[文字输出](../shaper/browser/site/text.mjs)按原顺序用 fillText 显示私用区字符，横坐标为累计推进量加 X 偏移，纵坐标为 Y 偏移的相反数。关闭重复的 kern 定位。颜色来自 TTF 的 COLR 层。除文字外仅清帧和设置设备缩放。没有 SVG、几何绘制、图片或轮廓回退。独立表面也可在启动和调整大小时传入 scale。
- 同一事件簇的字形范围并成一个左闭右开、上闭下开的矩形。圆角与外接矩形之间的透明小角也可点，控件之间的间隔无命中框。翻倍页沿用按基线分组的协议。按输出顺序循环 Tab 或 Shift+Tab，用空格或回车激活。键盘焦点使用[独立的 Lua 组件](../shaper/browser/site/focus.lua)，同一 TTF 排出光标，再按目标底边居中定位。失焦、Esc 或点击空白清除焦点。标记中的辅助名称保留在 Worker 消息里。单一表面没有逐控件的屏幕阅读器语义或可选中文本。
- F 键仅停用显示字体。为绕开 Chromium 的字族缓存，移除 Worker 字体集中的 FontFace 并请求未注册字族，原字形对应的字符和坐标不变，系统可能显示缺字符号。再按 F 恢复，期间暂停命中。W 键单独关闭字体 Wasm 表，字体仍注册，排版失败时清帧。重新按 W 恢复。
- 将完整的 ASCII Lua 程序复制后在页面粘贴即可替换程序。R 清空事件，E 恢复示例，Z 重排最近一次成功的程序与事件。出错时会清空表面和待处理输入，原因见控制台。无需编辑器或调试面板。
- [忙时命令回归](../tests/shaper-commands.mjs)在断网实页暂扣一次真实排版响应。粘贴、R、E、Z、F、W 按到达顺序处理，收到命令后立即停止旧目标的命中并清除焦点。此前已收到的点击按原顺序执行。回调出错时丢弃尚未执行的点击，保留命令，Z 使用最后成功提交的程序和历史。每条命令执行时沿用空闲时的开关限制。记录在 `test-results/shaper/commands/`。
- [验证](../tests/shaper-text.mjs)在不加载 Web 入口的独立 Worker 中先运行[同排双按钮](../tests/pair.lua)，再运行整页和翻倍。实页测试观察原生文字 API、FontFace 字节和 Worker 边界，独立核对 FontTools cmap、HarfBuzz 字形、原点位置、缩放、键盘光标、失焦及两种单独禁用结果。输出在 `test-results/shaper/text/`。
- [实页显示回归](../tests/shaper-surface.mjs)在手机模拟下切换设备像素比、旋转、离线触摸和键盘操作。用 Chromium 的 PNG 合成帧检查滚动后切页、快速切页和返回，逐帧对比完整画面与滚动位置。输出在 `test-results/shaper/surface/`。

### Total Visitors

四卡下方默认显示最近 90 天。点 Last 30 days，再按 Tab 和回车切到 7 天。日期取自示例末行，包含当天。深色区域为 Desktop，浅色区域为 Mobile，上沿表示两者之和。图例给出当前窗口的各项合计。图表范围、卡片月份和侧栏分别保存。

修改 [dashboard.lua](../shaper/browser/site/dashboard.lua) 的 `visits` 即可换数据。每行依次为日期短文案、桌面数、移动数，按日期连续升序排列，至少两行。将 12 月 27 日的移动数从 110 改为 445，运行源码后再选 7 天。该日浅色区域升高，深色区域和其他日期的原始数值保持不变。

- `Visitors(rows, keys)` 为每个实例绑定三个独立事件，示例用 n、t、w。放在 `Responsive` 中，父容器分配宽度后再创建子树。横轴用 Row 子项的 `anchor` 指定中心相对位置，两端向内收。刻度按整日抽取。
- `StackedArea(height, series)` 接收等长的非负数列，按从底到顶的顺序传入。每列带填色 `fill`（graphite 或 silver）和线色 `stroke`（ink 或 muted）。高度为 8 至 192 像素的 4 的倍数。相邻数据点至少留 2 像素可单独显示每个点。当前示例最窄布局为 320 像素。
- [字体布局库](../shaper/layout.lua)按区间峰值缩放，用单调三次 Hermite 插值逐列求和。通用斜边与圆头线段宽 2、4、8 像素，矩形补齐底部，半透明色块按宽度无重叠拼接。折点横向吸附到最近的偶数像素，高度误差至多半像素。每个轮廓都来自 TTF。浏览器继续只显示字形和转交事件。
- [趋势图回归](../tests/visitors.mjs)将实页输入送入独立 HarfBuzz，按线段和填充字形还原每日高度，核对日期、合计、连续性和切换顺序。改数据后比较同一字体两张实页截图。原始请求、字形、截图与汇总在 `test-results/shaper/visitors/`。

### Documents

在 Total Visitors 下方点两行左侧的方框，右上角显示 `2 of 10 selected`。此时表头方框为短横，点它全选，再点一次清空。选中行使用浅灰底和黑底白色 X，沿用字体已有的反白字形。Tab 或 Shift+Tab 会把焦点移到下一个或上一个选择框。下划线指示键盘焦点，空格和回车切换选中状态。切换图表范围、调整侧栏和窗口时选择保留。

- [DocumentTable(rows, allKey)](../shaper/browser/site/dashboard.lua) 在字体执行源码时绑定选择闭包，按行的 `id` 记录选择。每行的 `id` 和全选键都要用页面内唯一的单个字母或数字。示例用小写字母区分文档与卡片，表头用 `u`。修改 `documents` 可增删、重排、改名，重名项独立。换程序会按原协议清空事件。
- 行数据的 `title`、`kind`、`status`、`target`、`limit`、`reviewer` 分别给出标题、类型、状态、目标、上限和审核人。表宽低于 800 像素时每条记录自动分行，表尾也显示选中数。空表隐藏选择框。行选择框的字形簇包含 44 × 44 像素的同色衬底，文字与行间分隔线不触发选择。窄屏表头的操作文字也可点击。
- [实页回归](../tests/documents.mjs)从截图识别方框，检查鼠标、触摸、键盘、连点、重排、空表和同名数据。逐次与独立 HarfBuzz 对照，从可见字形读取数量和选择框状态。截图与记录见 `test-results/shaper/documents/`。[独立 Worker 回归](../tests/shaper-text.mjs)还在私有输出面上验证同一套交互与原生文字调用。

### 复测勾选延迟

分别构建 e08c43b 和当前版本，在同一台机器的两个端口托管。分别在对应的工作树运行[测量脚本](../tests/selection-latency.mjs)，使独立排版器和预览使用同一份字体。

```sh
PREVIEW=http://127.0.0.1:8194/ OUT=test-results/before node tests/selection-latency.mjs
PREVIEW=http://127.0.0.1:8195/ OUT=test-results/after node tests/selection-latency.mjs
```

两份 `perf.json` 单列首屏。加载后断网，保留 90 天图表和十行表格。1440 宽用鼠标，320 宽用触摸，各两轮单选、增选、全选、清空。另测三组全选后鼠标连点第一、第二、第一行，窄屏保留原生滚动条并展开侧栏。脚本核对每次命中、排版顺序与最终选择，在计时结束后逐次对照独立 HarfBuzz。对同字体、同界面的版本（如 4bcaef8 与 e08c43b），另可指定 `BASE` 指向第一份结果目录，逐张比较视口截图的 SHA-256。路由版本更新了共享布局库和侧栏，跨版本请对照选择结果与中位数。

从首个 click 或 touchstart 的事件时间戳起算。`commit` 截止到收到最终画面已提交的消息，`twoFrames` 再等两次 requestAnimationFrame，作为画面可见时间的估计。`hitToCommit` 从首次命中消息计到最终提交。`shape` 取自排版 Worker 的原始计时，包含字体加载到 HarfBuzz、执行和结果序列化。`roundTrip` 还计入两端消息传递。连点按整组三次的耗时统计，准备动作单列。

### 换页面和数据

修改 [dashboard.lua](../shaper/browser/site/dashboard.lua) 的 metrics 数组即可改数量、排序和文案。粘贴改好的程序，或替换 dist/browser/dashboard.lua 后刷新。运行新程序会清空事件。在同一程序内调整窗口大小和切换侧栏会保留事件。也可以替换为以下完整程序。

```lua
local count = 0
local increment = Action("X", function() count = count + 1 end)
return function(view)
  return Column { padding = 16, gap = 12,
    Text("Window " .. view.width, "title"),
    Row { onClick = increment, label = "Increment", border = "border",
      padding = 16, radius = 12, Text("Count " .. count, "large") },
  }
end
```

- [打包器](../shaper/ui.py)只读取基础字体、Geist 和[共享布局库](../shaper/layout.lua)，生成 COLR 色层、图标、不同字号与字重、矩形和圆角字形。字体的 `LUI ` 表保存度量索引和库源码，`Wasm` 表包含 Lua 5.5.1 与[排版入口](../shaper/shape.c)。应用源码单独加载。
- 最后一行 `--@1280x820:ABs` 表示宽、高与三个原始事件。字体执行程序，Action 将单个英文字母或数字绑定到闭包。字体按序重放，再渲染一次。不同组件必须有唯一键，命中目标不能嵌套。示例给卡片和文档分组依次分配 26 个大写字母，数字用于侧栏。
- Row 水平排布，grow 分配剩余宽度，stretch 撑满行高。Column 纵排，Space() 吸收剩余空间。Grid 按最小列宽、列间距和列数上限排版，balance 在保持行数的条件下减少末行空位。每行取最高子项高度。Text 读取字体推进量，按单词或单字换行。
- 头字形 U+E300 没有轮廓，其偏移给出整帧宽度和负高度。每像素 16 个坐标单位，后续字形均为零推进、绝对偏移。簇零为被动内容，其余簇是事件键的字符码。同一目标的字形成组输出，组前用同一空字形的 X 偏移逐字节携带辅助名称。此标记不生成显示文字。有路由的帧在头字形之后另发一个簇零、Y 为零的空标记，X 为本次重放累计的页面切换次数。宿主据此在切页时显示页首。
- 当前输入为 ASCII，含末行最多 131071 字节。布局尺寸使用非负整数，视口上限 32768 像素，圆角上限 16 像素，输出上限 32768 个字形。UI 每次排版完成一帧，分段选项用于独立套件。替换字体时须同时更新其内的库与字形映射。
- [概览回归](../tests/dashboard.mjs)从实页截图的边框定位同排点击，检查两方向的间隙、键盘与触摸、暂扣真实响应、回调失败和换程序。断网运行改为五张卡的页面，并从字形名独立读取可见数值。每个 Worker 请求均按原文用独立 HarfBuzz 重排，逐一核对 GID、簇、推进量与偏移。输出在 `test-results/shaper/dashboard/`。

```sh
{ cat shaper/browser/site/dashboard.lua; printf -- '--@1280x820:ABs'; } |
  dist/shaper/shape-deep-16384 dist/browser/experiment.ttf wasm
```

## 浏览器内的翻倍组件

打开 [翻倍示例](http://127.0.0.1:8195/counter.html)。上、下、上得到 Value 4 和 Value 6。将 `* 2` 改为 `* 3`，把 `Value ` 改为 `Triple `，在页面粘贴完整程序后重复操作得到 Triple 9 和 Triple 9。关闭 Wasm 表后同一输入应明确失败，重新打开恢复历史。只发布 `dist/browser/` 的静态文件。运行时无需上传编辑内容，也没有远程求值接口。

- [构建](../shaper/browser/build.sh)直接复制 wide/complete/experiment.ttf。两种浏览器回归都核对下载的字体与套件普通版逐字节相同。引擎单独编译为 engine.wasm，包含 HarfBuzz 和 WAMR。只有 TTF 内含 Lua。此页面需要专用的浏览器内排版器，普通 CSS 字体加载不会调用它。
- [交互 Worker](../shaper/browser/site/worker.mjs)把原文与行地址注释送入[排版 Worker](../shaper/browser/site/shaper.mjs)。[排版入口](../shaper/browser/display.cc)以原 TTF 新建 face，将完整 UTF-8 输入交给 `hb_shape_full`，只允许 wasm。HarfBuzz 从表内加载并调用 shape。禁表对照仅将该 face 的 Wasm 表读取替换成空表，仍调用同一个 API。每次排版后释放 face，避免程序之间共用虚拟机状态。
- 页面按行发出 A、B、C。宽度改变时重送相同输入。在等待排版时，点击与键盘输入只按顺序记录行地址。每次成功返回后，将下一条地址追加到刚确认的历史。失败时丢弃该次失败操作和后续排队输入，恢复到上一次成功的状态。切换程序前移除旧按钮。ASCII 与长度限制见下文。
- [构建副本](../shaper/browser/port.py)使用 WAMR 32 位 C 解释器和 Emscripten 的 WASI 类型声明。WebAssembly 对间接调用做签名校验，通用寄存器桥在浏览器触发签名不匹配。[调用桥](../shaper/browser/dispatch.h)按 HarfBuzz 导入区分空返回值和 i32 返回值。另关闭 Linux 的大页对齐，避免 Emscripten 拒绝分段 munmap 导致连续两次排版后内存耗尽。保留软件边界检查和指令计量。排版引擎自身的线性内存初始 192 MiB，上限 384 MiB。单次请求含加载限时 15 秒，超时终止 Worker。此页不挂载官方测试文件或导入系统命令。
- [浏览器回归](../tests/shaper-browser.mjs)按响应字节比对套件 TTF，加载后断网。从截图蓝色区域取偏心点，覆盖改源码、改宽度、点间隙、Tab、空格、回车、禁表和错误恢复。截取实际 Worker 输入、输出，再启动独立 Linux HarfBuzz 逐项核对 GID、簇、推进量与偏移。另由测试端暂扣一次真实 Worker 响应，检查快速连点、重排期间的键盘输入、回调失败恢复和换程序。每批的 `*-trace.json` 记录响应放行前的命中、放行后完整请求序列及返回字形，编号 `.glyphs` 文件为独立排版结果。输出在 `test-results/shaper/browser/`，可指定 `PREVIEW` 为带末尾斜杠的静态预览地址。

### 浏览器如何执行字体模块

[浏览器构建](../shaper/browser/build.sh)仅在引擎链接时接入[指令计量](../shaper/browser/meter.cc)和[执行桥](../shaper/browser/native.cc)。同一 Worker 串行排版。HarfBuzz 仍从当前 face 读取 Wasm 表，调用 WAMR 验证模块、建立实例、分配句柄、限制内存和宿主工作量。执行桥只处理新实例首次调用且无附加特性的 `shape`，浏览器无法编译或实例化时走原计量解释器。已开始执行的失败请求不会切换引擎再跑一遍。

- 在 WAMR 就地改写前保存表字节。利用其验证器给出的指令边界，在函数入口、控制转移及分支目标处按直线段预扣原始指令数。额度直接取自 HarfBuzz 设置的 WAMR 计数器。余额小于零立即触发 Wasm 陷阱。原模块和计量后模块都通过浏览器验证，新增计数全局变量的索引在原模块的范围之外。按段预扣与解释器内部改写后的逐条扣减有差异，临界输入的中止位置可能不同。
- 仅复用表字节和内存页数相同的已编译通用模块。每次新建独立的浏览器 Wasm 实例与固定线性内存，大小等于 WAMR 为该字体分配的范围。当前普通版额外保留 2001 页地址空间，约 125 MiB，包含 HarfBuzz 交换区。两个内存之间只按 ABI 复制经范围检查的记录。导入仍调用 HarfBuzz，Lua 源码、闭包、事件、布局和画面都在每次排版时重新求值。
- [执行对照](../tests/shaper-meter.mjs)检查实际指令限额、独立内存、无限循环中止、恢复、禁表和强制解释器回退。原版 Lua 套件仍使用独立 Linux HarfBuzz 和 WAMR 解释器。

## 复现当前的分段执行

在 Linux x86-64 安装下方工具及 glibc 的 locales 包。每轮都校验压缩包和入口 SHA-256。三个模式并行执行。打印 Shaper controls passed 仅表示差分探针通过。最后的状态和命令退出码才包含原版入口。

```sh
python3 -m pip install -r requirements.txt
bash lua/build.sh --test
bash shaper/runtime.sh
bash shaper/stack.sh 8192
bash shaper/cache.sh 16384 8192
bash shaper/build.sh --wide
bash shaper/build.sh --internal-c99
python3 shaper/check.py --all-profiles --cache 16384 --slice 32768 --suite
bash shaper/heavy.sh
```

如果需要单独运行，用 `--wide` 替换 `--all-profiles` 可只跑前两项，原始 ltests 的格式化跳过使该命令退出 3。用 `--internal-c99` 替换则只跑补充版。查看 `test-results/shaper/wide/deep/cache-16384/slice-32768/{complete,internal,internal-c99}/` 的 entry.lua、entry.log、entry.glyphs、inventory.json 和 results.json。单独检查控件、断言和删表反证时，改用 `--wide` 或 `--internal-c99`，省略 `--slice 32768 --suite`。若已生成 raster 程序，可附加 `--raster`。下面分别直接排版、从已保存的日志重新审计、验证八条删改观察记录的反例。最后一项只改内存中的日志副本。

```sh
s=dist/shaper
"$s/shape-deep-16384" --slice 32768 "$s/wide/complete/experiment.ttf" wasm "$s/wide/files.bin" <dist/complete/suite/all.lua
d=test-results/shaper/wide/deep/cache-16384/slice-32768
python3 shaper/inventory.py "$d/complete"
python3 shaper/test_inventory.py "$d/complete"
```

此配置把 HarfBuzz 的 Wasm 操作数栈设为 8192 KiB，允许的模块初始内存上限为 256 MiB。普通版固定 120 MiB，两个内部版固定 248 MiB，不启用动态增长。主 C 栈 512 KiB。指令计量保持开启。只在独立测试进程运行可信输入。宿主异常终止保留进程返回码和已取得的检查点。缺少最终状态、字形或完成证据不能作为成功。

原入口按模式并行，每个进程最多运行 1500 秒。big-load 探针限时 90 秒，其余探针限时 45 秒。整个 CI 作业限时 40 分钟，包括构建和上传。进程超时退出 124，保留已有日志，不能用最后一次采样代替最终计数。每项的 timeout_seconds 与 process_us 分别记录进程限时和实际耗时。

[b568a21 的 Ubuntu 记录](https://github.com/AkaraChen/font-ui/actions/runs/51831803674/job/160242126946)中，三份 wide 字体与本地逐字节相同。complete 用 675.838 秒返回 30 项。两个内部进程在旧的 900 秒上限中止，已进入 verybig.lua，返回 28 项，尚未进入 files.lua。停止前的日志分别与本地完整执行的前 5743、5755 行相同。最长的 big-load 用时 38.940 秒。此次调整只扩大宿主等待时间，保留每次排版的指令预算、32768 步间隔和 4096 次续跑上限。

## 复现早期栈配置

在 Linux x86-64 上安装 Git、g++、CMake、make、curl、libreadline-dev、Python 3.13、Emscripten 7.0.5（含同版本工具链的 wasm-dis 和 wasm-as）。实测 g++ 和 CMake 使用系统版本。下列命令在仓库根执行。

```sh
python3 -m pip install -r requirements.txt
bash lua/build.sh --test
bash shaper/runtime.sh
bash shaper/build.sh
python3 shaper/check.py
bash shaper/stack.sh
python3 shaper/check.py --large
python3 shaper/check.py --suite
python3 shaper/check.py --large --suite
```

最后两条各自退出 2。单独运行差分检查会保留输入、原始 GID、推进和偏移、排版日志和时间，不判定官方套件通过。加 `--suite` 才会在装载文件夹具后跑两个完整入口并记录实际结果。默认栈查看 `test-results/shaper/{complete,internal}/`，扩大栈查看 `test-results/shaper/large/{complete,internal}/` 的 `entry.log`、`entry.glyphs`、`inventory.json` 和 `results.json`。日志只抹掉了模块实例地址。若还需要 PNG，安装 pkg-config、libfreetype-dev 和 libcairo2-dev，再执行下列命令。

```sh
g++ -std=c++17 -O2 shaper/raster.cc $(pkg-config --cflags --libs freetype2 cairo) -o dist/shaper/raster
python3 shaper/check.py --large --suite --raster
```

手动改源码和事件时只需再次执行排版客户端。以下命令使用相同的字体文件，不调用原生 Lua。可把 `complete` 改成 `internal`。

```sh
s=dist/shaper
f=$s/complete/experiment.ttf
{ cat shaper/double.lua; printf -- '--ABA'; } | "$s/shape" "$f" wasm
{ cat shaper/double.lua; printf -- '--ABA'; } | "$s/shape" "$f" ot
{ cat shaper/double.lua; printf -- '--ABA'; } | "$s/shape" "$s/complete/without.ttf" wasm
"$s/shape" "$f" wasm <dist/complete/suite/all.lua
"$s/shape" "$f" wasm "$s/files.bin" <dist/complete/suite/all.lua
"$s/shape-large" "$f" wasm "$s/files.bin" <dist/complete/suite/all.lua
sha256sum "$f" "$s/complete/linked.wasm" dist/complete/suite/all.lua
```

客户端退出 0 仅代表排版成功。Lua 失败时字体仍会把错误内容排成字形。诊断里的 `lua status` 和完整测试命令的退出码反映 Lua 执行结果。没有匹配 shaper 时客户端退出 2，不输出字形。

## 代码和数据在哪里

1. [构建脚本](../shaper/runtime.sh) 固定上游 [HarfBuzz e8f33a5](https://github.com/harfbuzz/harfbuzz/blob/e8f33a5e13a1e06f540a8a1087ae3a8ea7ce7968/src/hb-wasm-shape.cc) 和 [WAMR e2666d7](https://github.com/bytecodealliance/wasm-micro-runtime/tree/e2666d712d07d3a156f040659eb1751d7f3f0ba6)。启用指令计量、旧版 Wasm 异常指令和排版日志。使用解释器，关闭 AOT、WASI 和运行时内建 libc。保留上游内存和指令限额。[第二份引擎](../shaper/stack.sh) 在构建目录生成只改变 Wasm 操作数栈常量的副本，客户端和字体保持相同。两者模块线性内存初始值 16 MiB，C 栈 512 KiB，命令行客户端分别是 shape 和 shape-large。
2. [字体构建](../shaper/build.sh) 取和原生组件编译器相同的校验后源码树，把 Lua 5.5.1 核心、标准库和 [shape 入口](../shaper/shape.c) 静态链接在一个模块中。[子命令入口](../shaper/cli.c) 直接编入同一发行版的 lua.c，每次调用创建独立的 Lua 状态。internal 另用同版 ltests.c、ltests.h、调试分配器和 luai_openlibs 注册 T。编译过程不读取应用。Emscripten 的默认 _initialize 导出会导致 HarfBuzz 拒绝模块。[链接适配](../shaper/adapt.py) 去掉自动入口导出，在模块内提供冻结的时钟，未适配的文件描述符接口返回 ENOSYS。保留的 11 个导入均为 HarfBuzz 的缓冲区、字体、表和调试接口，见每个构建的 imports.log。
3. [打包](../shaper/pack.py) 复用 LuaUI 的 COLR 和字形，在私用区增加行内字形映射，把模块原样装入大小写敏感的 `Wasm` 表。对照字体只删除该表并更新校验。检查脚本逐表核对其余内容。Lua 许可证见[上游 lua.h](https://www.lua.org/source/5.5/lua.h.html)，发布字体应附带源码包中 lua.h 末尾的版权许可及字体的 OFL。
4. [宿主](../shaper/host.cc) 读取标准输入，只传入字体、原始 UTF-8 缓冲区以及可选文件表。只指定一个 shaper，直接调用 `hb_shape_full`。没有链接 Lua，没有取出字节码另行运行。HarfBuzz 自行寻找字体表、加载模块、调用 shape 并收回字形。可用 `nm -C dist/shaper/shape` 检查客户端依赖。
5. 字体模块使用 `luaL_loadfilex` 和内存文件加载原始输入。Lua 自己处理首行 # 和 BOM 规则，当前输入通道只接受 ASCII。根程序返回渲染函数时，模块解析最后的 `--ABC` 式注释作为行地址，每次调用对应的 onClick 后重新调用根函数。状态、回调、标签和行顺序均由字体里的 Lua 执行。模块选择端帽、填充、文案，按字体度量在缓冲区内纵排。旧协议支持单个 Column 的 1–3 行，每行 1–15 个可打印 ASCII 字符，排除双引号和反斜线。输入上限 131071 字节，早期构建的 print 日志保留前 8191 字节，分段构建持续输出。浏览器实验按同一协议发送原文和事件。
6. [只读夹具](../shaper/files.py) 从校验后的官方测试包逐字节打包除 all.lua 外的 33 个 Lua 文件。宿主可挂载虚拟 FSys 表，不修改字体。模块内的 fopen 读取这些字节。[内存文件](../shaper/virtual.c) 支持临时文件、二进制读写、定位、删除和重定向。所有文件限于本次排版。宿主不提供 shell、网络、文件写入或本机动态库。
7. [命令通道](../shaper/command.c) 支持串行管道、单双引号、env、echo、lua、输入输出重定向和错误流合并。参数上限 128，环境从空表开始，禁用嵌套命令。支持的命令由字体执行，未知命令退出 127。子状态共用同一模块和 C 静态存储，internal 的内存账本按命令保存恢复。没有完整进程隔离，ltests 的静态警告配置可能跨调用保留。没有宿主子进程。
8. [模块表](../shaper/modules.c) 提供基于 stdio 的行输入和 5 个静态链接的官方 C 模块。`.so` 路径读取的是注册键，dlopen/dlsym 在字体内解析白名单，lib22.c 与 lib2.c 的同名入口分开链接。直接验证真实 C 函数调用，不能证明原生共享库装载或卸载行为。
9. [计数](../shaper/observe.py) 校验官方 lbaselib.c 与 lvm.c 的 SHA-256 后，只在构建副本插入 C 计数和块进出日志。luaB_assert 的进入与真值分支分别计数，故意触发且被捕获的失败也记录。主程序与子命令分开。主块以原型的起始行 0 识别，在进入首条指令与正常返回时记录，尾调用替换和剥离文件名的块不推断完成。没有 Lua 调试钩子，没有更改 gethook 或测试输入。旧版计数钩子在 db.lua 第 16 行会产生外部钩子误报。

## 可证伪的结果

- 50e1c26 完整版 TTF 的 SHA-256 为 `76a6416dd9674a8f739b931394bdbddd59461112478078111cb86df7f8d34f6e`。内部版为 `a61a2c42407bf07d289c27142082591128924de01de4b834e9fce5b08c998c16`。每个版本都用同一文件执行组件和入口。
- [翻倍组件](../shaper/double.lua) 初值 1、3。追加 A、AB、ABA，依次得到 2/3、2/6、4/6。输出包含 34 个控件字形。二行相对偏移为 −11400、−3400。改成乘 3 和新标签后得到 Triple 9、Triple 9。共享示例 CAB 得到 14/2/14。指定 ot 返回 ERROR。删表再指定 wasm，两个输入均排版失败。反例排除了回退到 GSUB。
- 原版入口为 7047 字节，SHA-256 为 `f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309`。最初直接 loadbuffer 在第一行 # 失败。改用 Lua 文件入口后，无夹具时在第 152 行缺少 main.lua。挂载文件后实际执行 loadfile、string.dump、load 和第一个子文件。在 6b83ea7 两版均停在 main.lua 第 14 行，4 调用、3 返回。接入命令通道后，扩大栈实测先停在 207 行查找 readline，再接入模块表后停在 562 行的 io.popen。complete 主状态断言 290 调用、290 返回，internal 为 296、296，子命令均为 8、8。正式入口实际加载 lib2-v2。主状态进入 1/30，完成 0/30，另外 29 个和 heavy.lua 未执行。默认栈两版均溢出，没有最终计数或错误字形。
- [行钩子](../shaper/hooks.lua) 和[子命令](../shaper/commands.lua) 使用扩大栈。原生和两份字体均触发 4 次行事件，清除后停止。追加故意失败的断言会在第 14 行得到 5 次调用、4 次返回。子命令测试外层 20/20，子状态 2/1。单独的 [C 模块探针](../shaper/libraries.lua) 在两个栈配置中都调用 5 个库。
- internal 单独通过了 [T.testC 探针](../shaper/testC.lua)，普通版按预期报告 T 不存在。探针不能替代内部套件。[原生套件](lua.md)、[纯 GSUB 文件实验](font-suite.md)和这里的 Wasm shaper 分别报告。

[CI 的 Wasm shaper controls](../.github/workflows/lua.yml) 在 Ubuntu 24.04 重新构建引擎和两份字体，在两种栈配置下验证组件、钩子与命令对照、testC 探针、去表、指定 ot 和不挂载文件的反证。新作业还重建 30 和 120 MiB 两组，并验证实际剥离、强制中断及大源码解析。下载 wasm-shaper-glyphs 可见实验字体、去表对照、输入、字形和 PNG。该作业还使用 `--all-profiles --cache 16384 --slice 32768 --suite --raster` 实际执行三个模式的原版入口，并检查逐文件清单、配置跳过和审计反例。浏览器测试复用同一普通版字体。

## 后台命令和单次排版的指令限额

在前述构建之外执行以下命令。这个配置下的组件、阴性对照、命令和原版入口也共用每个模式的一份字体。普通 `--large` 构建作为前一轮对照保留。

```sh
bash shaper/build.sh --jobs
python3 shaper/check.py --jobs --raster
python3 shaper/check.py --jobs --suite
bash shaper/cache.sh 4096
bash shaper/cache.sh 16384
python3 shaper/check.py --jobs --cache 4096 --suite
python3 shaper/check.py --jobs --cache 16384 --suite
```

- [调度器](../shaper/jobs.c) 支持一个 `io.popen` 只读后台 Lua 命令。虚拟 PID 在字体内分配。`&` 后的前台命令向管道写入 PID，关闭管道得到前台状态。虚拟 `sleep` 每秒让出 16 个时间片。没有原生并行进程和墙钟等待。
- [构建](../shaper/build.sh) 选用官方 switch 分派，在虚拟机取指和字符串模式单字符匹配处安排调度点。每 4096 个调度点用 Binaryen Asyncify 保存后台 CLI 的调用栈。读管道、让出时间和发信号可恢复执行。[链接步骤](../shaper/fiber.py) 在最终模块内部连接暂停、恢复和独立 C 栈，宿主仍只有 11 个 HarfBuzz 导入。帧存储和子命令 C 栈各 256 KiB。
- `kill -INT` 只查找字体内的活动任务。第一次调用由官方 lua.c 注册的 SIGINT 处理器，处理器恢复默认信号动作并安装 Lua 的中断钩子。这个钩子来自 CLI 自己的信号逻辑，与断言统计无关。若长时间留在 C 代码中，第二次信号执行默认终止动作。强制终止跳出子 CLI，未关闭的子状态内存留到模块回收。仅在独立测试客户端运行可信样本。
- [差分](../shaper/jobs.lua) 对有限循环核对 200010000，另测无限循环收到中断、捕获错误后继续打印 55，长匹配在第二次中断退出 130。两版都通过。官方入口实际从 main.lua 返回并进入 gc.lua，辅助文件 tracegc.lua 单列。每 65536 条主程序 Lua 指令和具名块进出时输出检查点。此处“主程序”包括同步调用的子文件。瞬间的调用和返回次数是下界。引擎陷阱后没有最终 Lua 状态和结果字形，计数保留为 null。
- [缓存对照](../shaper/cache.sh) 只改变 WAMR 的 BLOCK_ADDR_CACHE_SIZE。操作数栈均为 512 KiB。单次输入 7047 字节时指令预算为 2147483647。保留相同计量器。结果目录为 `test-results/shaper/jobs/` 及下属的 `cache-4096`、`cache-16384`。计时包含首次模块载入和排版。

| WAMR 缓存 | complete | internal |
| --- | ---: | ---: |
| 64 | 58.056 s | 63.553 s |
| 4096 | 8.464 s | 10.424 s |
| 16384 | 8.002 s | 8.211 s |

三次均为原入口失败，已启动 2/30、完成 1/30。TTF 的 SHA-256 分别为 `65c6cc28abe52b36d7a95d1db644742a9e190afa9d500f44b8d3c0fbd922ac85` 和 `2309efe6fe8fe5b42f276433df16d038f80a33761e660376eb7026ff0ccc4cc9`。最后一次可观察的主状态检查点分别是 gc.lua 第 114 行的 5445/5445 和第 179 行的 5314/5314，子状态均为 8/8。行号是最后一次采样位置，没有断言失败证据。可在 `inventory.json` 核对另外 28 项未观察到的子文件。

## 跨排版调用保存进度

上面的单次排版数据对应 1ec124d。后续 `--jobs` 构建把初始线性内存从 16 MiB 调至 30 MiB，并支持分段排版。使用上面的引擎、Lua 代码树和字体构建工具，在根目录执行以下命令。

```sh
bash shaper/stack.sh 8192
bash shaper/cache.sh 16384 8192
bash shaper/build.sh --jobs
python3 shaper/check.py --jobs --deep --cache 16384 --raster
python3 shaper/check.py --jobs --deep --cache 16384 --slice 262144 --suite
```

[客户端](../shaper/host.cc) 只复用同一个 face、重送相同的原始缓冲区和两个 HarfBuzz feature（调用序号 slic、调度间隔 tick）。仅在收到单个 U+E002 对应的度量字形时才继续，最初最多 256 次，30c799c 起上限 4096 次。字体拒绝中途换源码、乱序或换掉实例后的续跑。根执行的 C 栈和 Asyncify 栈各 512 KiB，全部 Lua 对象和文件留在模块中。每次排版仍受相同的引擎预算和资源限制。普通排版不会开启续跑。最初切分点仅在主状态执行 Lua 指令时生效，长 C 调用仍可能触及引擎限额。每次附加切分都会计算调度步数，不保证每步成本相同。

- 用间隔 17 运行翻倍组件 --ABA，34 个字形、推进与偏移和单次排版一致。
- 用间隔 262144 运行 7047 字节的 all.lua。最初 complete 在 calls.lua 遇到 512 KiB 操作数栈上限，internal 在 gc.lua 构造 20 万项链表时 16 MiB 内存不足。单独取 calls.lua 第 162–169 行，用默认增大版仍栈溢出，`--deep` 的 8192 KiB 栈允许 Lua 自己捕获预期错误。这个测试故意多次让 assert 抛错，断言调用数与正常返回数的差不能当作套件失败数。
- 两项调整后两版都正常返回 main.lua、gc.lua、db.lua 和 calls.lua。首次到达 strings.lua 时，Emscripten 的 setlocale 接受 ptb，但 strcoll 仍按字节比较，在第 442 行失败。旧错误在 c570107 的构建中可复验。每轮查看 `test-results/shaper/jobs/deep/cache-16384/slice-262144/{complete,internal}/`。

## 语言数据

`--jobs` 另需安装 glibc 的 locales 包和 localedef。构建夹具时，[提取器](../shaper/locale-data.c) 只遍历 pt_BR.iso88591 的 256 个字节，保存字符分类、大小写映射、排序权重与小数点。8961 字节的数据随 FSys 提供，不含源码或预期结果。[字体内适配](../shaper/radix.c) 逐层比较排序键，处理 Lua 使用的数字转换和单个数值格式化。只支持 C 和单字节 pt_BR.iso88591（pt_BR 映射到同一份表），不实现完整 libc、跨字节排序规则、货币或日期翻译。无数据时请求这个区域设置会失败。[差分](../shaper/locale.lua) 测试重音、大小写、逗号与句点、十六进制和复原 C 区域，完整入口仍按原文件自行选择区域。

## 资源与分文件验证

- 751da2e 通过 strings.lua，但在 attrib.lua:142 搜索包含 ./ 的路径失败。993dc26 把重复分隔符和相对段规范化限制在文件系统内，保留 Lua 可见的搜索拼写。[路径测试](../shaper/paths.lua) 在 512 和 8192 KiB 两种操作数栈通过 15/15。内部版 32 KiB 下嵌套 dofile 会栈溢出，未在该配置要求通过这个探针。
- 30 MiB 的 complete 在 locals.lua:662 失败，internal 在 constructs.lua 内存不足。动态扩容实验两次进程退出 134。7b51bbb 采用固定 120 MiB。[递归测试](../shaper/depth.lua) 的深度分别达到 999987、67987，捕获 Lua 自身的 stack overflow，关闭变量后的结果为 87。未改 Lua 自己的栈深度限制。首次 complete 运行 154.814 秒，进入 big.lua 后单次预算耗尽。旧 internal 在 180 秒停止，未完成 constructs.lua。
- 缩小到 big.lua 前 14、19、22 行。前两次返回，第三次在 load 内触及预算。30c799c 在词法分析和 table.concat 中也加入调度点。每次排版最多处理 65536 次这类 C 工作点，独立于 Lua 指令切分间隔。两版对原始前 22 行均已返回。整套仍可能因其他 C 调用超限。
- 30c799c 在 `--slice 65536` 时，complete 189.348 秒，25 项进入，24 项返回，13 条跳过。code.lua 有 file、dump、reload、enter、return，0 次断言，明确跳过 opcode 测试。goto.lua 正常返回 100/100。big.lua 正常返回 12/12。进入 errors.lua 后指令预算耗尽，余下 math、sort、bitwise、verybig、files 没有执行证据。internal 99.413 秒，11 项进入，10 项返回，在 constructs.lua 期间第 151 段报 unreachable，已打印一条 %a 跳过消息。两种模式都退出 2。另一次间隔 262144 的 internal 在 104 段后中断，旧运行器没有保存该次进程状态，不能推断原因。

### 剥离信息、调试钩子与审计

[对象关联](../shaper/provenance.c) 在文件成功加载后以 Proto 对象为键，跟踪 string.dump 的实际长字符串对象和 load 对该对象产生的新原型。GC 释放前删除相应键。没有强引用、调试钩子或对 Proto.source 的写入。最多 256 组同时存活的映射，超过容量会明确报缺口。仅追踪以同一字符串对象直接重新加载的路径，不从文件名、内容相等、打开顺序或自报的 @name 推断。首条指令与正常返回分别由 VM 记录。即使 all.lua 在 code、goto、sort、verybig 四处剥离源信息，仍能分辨执行与返回。

[反证](../shaper/stripped.lua) 用内容相同的两个文件，逆序加载后正序执行。Lua 仍读到 =?。只打开、只加载、伪造 @名均未计入执行。[中断测试](../shaper/interrupted.lua) 先输出 9200 字节，再调用真实 code.lua，最后用无限循环触发排版限额。在中断前即可读到 opcode 跳过信息。分段构建对已写入捕获流的内容按行记录，每 500 字节切分，制表符和可打印 ASCII 保留，其余非换行字节用问号表示。不会把调试输出写回 Lua 的文件。

[审计清单](../shaper/inventory.py) 单列各文件的实际进入、返回、外层断言增量、跳过消息和装载链。辅助文件、子命令的断言和单独的 heavy.lua 不增加主清单数量。主状态计数包含其同步子文件。子状态由字体内的 CLI 创建，另列调用与成功返回次数。最终要求按顺序进入并返回 30 项，剥离路径可核验，跳过清单符合模式，入口返回并打印 final OK，Lua 与排版均成功。普通模式的 13 条无 T 消息逐项比对，内部模式有任何跳过都保留缺口。任何缺口都不能凭退出 0 通过。中途停止时未观察到的跳过不能算已验证。

### errors.lua 的大批量返回值

最后一次行号采样在 errors.lua:605。只取第 13–16 行的检查函数和第 605–613 行递归可以正常返回。换成第 615–618 行的 table.unpack 单跑超限。两段一起共 501 字节，间隔 262144 和 65536 均失败。在批量解包中每 8 个元素记一个 C 调度点，排序每次比较记一个。没有改变检查函数、数据规模和 Lua 的返回值限制。用以下命令复验，complete 的 5 个断言都正常返回，148 次排版共 42.184 秒。

```sh
s=dist/shaper
sed -n '13,16p;605,618p' dist/complete/suite/errors.lua |
  "$s/shape-deep-16384" --slice 262144 "$s/wide/complete/experiment.ttf" wasm
```

d2a2cac 的原版入口在 complete 运行 242.256 秒，30 项进入、29 项返回。主状态 614939/595037，子命令 8/8。在 files.lua:10 验证虚拟环境的 PATH 时断言失败。sort.lua 正常返回 258536/258536，verybig.lua 正常返回 14/14。旧审计曾把 lua_close 期间的 closing state 横幅算为第 14 条。重新解析原日志，lua status 之后的终结器输出原样保留，套件期间逐项匹配 13 条跳过。内部构建运行 140.402 秒，在 constructs.lua 期间进程收到了 SIGABRT，外层脚本返回 134。已进入 11 项、返回 10 项。最后采样主状态 155089/139183、子命令 8/8，未获最终计数。该次完整模式和内部模式的字体 SHA-256 分别为 `bc9c0a1f0d8b32bff16a8b1e9fc7f12dc1f1c1ec31c856c753878a08bf0fdcca` 和 `2a69732a7acf925631df57588534006d323fa7f7cf649f8802273c3808070fd3`。

### 固定堆、系统接口与覆盖

- WAMR 在模块末尾附加了自己的分配区。Emscripten 通过 memory.size 看到额外页面后，两个分配器的范围重叠。d2a2cac 在释放 HarfBuzz 缓冲区时异常退出。688e991 把 [libc 堆](../shaper/heap.c) 限在链接时声明的范围，构建后检查没有动态扩容指令。此时 120 MiB 的内部版在 constructs.lua 返回了真实的 Lua 内存错误，耗时 236.924 秒。增至 248 MiB 后越过此处。
- 1a2cdf4 的[虚拟命令](../shaper/command.c)提供根环境的 PATH、临时目录、空间不足设备、cat、ls、exit、信号状态和有限的 sh -c 语法。命令不会转交操作系统。未知命令返回 127。前台管道通过临时文件中转，写模式在关闭时启动消费者。ls 只列出临时区顶层名字。这些测试没有验证真实系统的进程隔离、信号或动态链接。
- 9d26af3 仅对内部版的 ltests.c 启用 LUA_USE_POSIX。fileno 和 fcntl 接到[模块内管道](../shaper/jobs.c)，实际执行官方 T.nonblock。旧构建单跑 files.lua 的 999 次断言没有覆盖此分支。新内部版为 1006 次，先写 104 字节，再短写 65432 字节填满 65536 字节的管道。子命令中的两个断言均返回。原始内部配置用 ltests.h 取消了 lua_number2strx，因此 strings.lua:342 报告 %a 修饰符不可用。补充版用[相同的 C99 配置](../lua/ltests-c99.h)恢复生产格式化器，保留其余内部配置。
- 独立的 [heavy.sh](../shaper/heavy.sh) 另读原版 heavy.lua 的 4491 字节。在 9d26af3 的三份字体上，默认开启的 toomanyidx 各自扩到 4194304、8388608、8388608 项后捕获预期的内存错误，打印 OK 并返回六个字形。没有启用该文件中注释掉的其他调用。它不在 all.lua 的 30 项内。

### 9d26af3 的原入口

原文 SHA-256 为 `f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309`。表内主状态和子命令分别使用日志结尾的 assert calls 和 assert returns。入口函数返回时的快照另存 root_return_snapshot。断言调用后抛错可以是测试本身期望的行为。

| 构建和间隔 | 进入 / 返回 | 主状态 | 子命令 | 观察结果 |
| --- | ---: | ---: | ---: | --- |
| complete 32768 | 30 / 30 | 626611 / 606710 | 8 / 8 | 254.429 s，LUA OK，13 条跳过 |
| internal 262144 | 19 / 18 | 无最终计数 | 无最终计数 | memerr.lua 触及单次排版限额 |
| internal 32768 | 30 / 30 | 626595 / 610501 | 10 / 10 | 399.654 s，LUA OK，1 条跳过 |
| internal-c99 262144 | 18 / 17 | 无最终计数 | 无最终计数 | 332.227 s，api.lua 期间 unreachable |
| internal-c99 32768 | 18 / 17 | 无最终计数 | 无最终计数 | 321.855 s，api.lua 期间 unreachable |

普通版的 13 条跳过见 [NO_TEST_C](../shaper/inventory.py)，其中 code、api、memerr 返回时没有实际断言。内部版这三项分别有 862、13005、51 次调用。普通版末尾的 warn 复述与原消息逐条匹配，只计原消息。内部版的跳过仍使单独审计退出 3。测试库、更改和失败位置均以实际返回及日志为依据。

### 固定缓冲区的观察误差

在 45ff73f4 对应的模块中，仅给 C 断言与 Wasm 的陷阱加日志，保持原数据段。用原入口排版时在第 808 段定位到 `ldebug.c:92`，函数 luaG_getfuncline 要求一段相对行号内没有绝对行号标志。固定二进制装载使用 `lundump.c:287` 的 getaddr，即使 sizelineinfo 是 0，也可能取到当前指针。采样器每 65536 步都去查行号，导致越过空行号表。现在[观察器](../shaper/observe.py)只在有效索引范围内查询，缺少调试信息记录为 -1。没有改动被测断言、Lua 可见的调试信息、暂停间隔和 POSIX 测试接口。

复现时取同一套件 api.lua:20–23 的 checkerr 和 554–597 的固定缓冲区原段。分别用单次排版以及间隔 17、32768、262144 排版。未加前缀时 39ac68c7 和 45ff73f4 的原段均返回 4/4，连同 tracegc 和完整 api.lua 的重新装载也都返回 13007/13007。加一次空循环使采样点落在已剥离行号的函数中，两个旧构建分别记录虚构的 1482 和 1322，和暂停频率无关。修正后 c322180e 四次均返回 4/4，记录 -1。用下列命令检查第一个采样点，删去空循环可复验原段。此处前缀只用于单独探针。

```sh
s=dist/shaper
{ echo 'for i=1,60000 do end'; sed -n '20,23p;554,597p' dist/complete/suite/api.lua; } |
  "$s/shape-deep-16384" --slice 32768 "$s/wide/internal-c99/experiment.ttf" wasm "$s/wide/files.bin"
```

[CI](../.github/workflows/lua.yml) 的 Wasm shaper controls 对三份字体实际运行同一个原版入口。合并审计先保留各自的单独退出码，再要求普通版仅有按文件核对的 13 条跳过、原始 ltests 版仅有上述格式化跳过、补充 ltests/C99 版无跳过，且三者都满足其余全部条件。任何一次真实 Lua 错误、异常或缺失文件都使联合检查失败。原始内部模式的独立状态 3 仍在结果里，其他构建的断言不会补写到该清单。文件退出、跳过与执行范围的结论只适用于这些配置以及上面列出的虚拟系统接口。

另做一次内存布局对照，在 9d26af3 的 C99 实验构建中只把链接选项 STACK_SIZE 从 524288 调到 524240，保留 POSIX 版 ltests.c。初始栈指针由 2364880 调回旧构建的 2364832。独立探针的错误行号从 1322 变回 1482，原入口在间隔 32768 仍于第 808 段中断。地址变化会改变采样读到的内容。正式修正保留 524288，检查行号表边界。
