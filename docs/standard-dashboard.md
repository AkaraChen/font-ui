# 用标准 OpenType 运行 Dashboard

## 打开与操作

在仓库根目录执行以下命令。验证环境为 Linux、Python 3.13、Node 24 和 Chromium。构建先运行[标准字体与计数器的原构建](../standard/build.sh)，再将同一份 TTF 复制给 Dashboard。

```sh
python3 -m pip install -r requirements.txt
bash standard/dashboard/build.sh
python3 -m http.server 8192 --bind 127.0.0.1 --directory dist/standard-dashboard
```

用 Chromium 打开 <http://127.0.0.1:8192/>。要主动禁用 WebAssembly，可用 `--js-flags=--jitless` 启动 Chromium。等待加载文字消失，随后可以断网操作。直接打开本地文件无法加载模块 Worker。

- 依次点击收入、新客户、收入，核对收入回到 $1,250.00，新客户仍为 1,543。右上日历把四卡统一切到上期，再点击恢复本期。
- 选择 7 天，核对 Dec 25 – Dec 31、桌面 2,025、手机 1,629。在 Documents 勾选前两行。表头半选，此时再点表头会全选，再点一次清空。
- 保持 2 项选中，从 Analytics 进入 Team，再点两次 Back。图表和表格应保留 7 天和 2 项。重复进入同一页不会多压一层历史。Reports 汇总所选项，未选择时汇总全部。Data Library 与首页共用选择。
- 左上按钮在桌面折叠，在手机展开。侧栏还可进入 Lifecycle、Projects、More、公司和个人页。Tab、Shift+Tab 移动焦点，Enter 或空格触发，Esc 清除焦点。R 重置，E 恢复默认程序。粘贴原文或整个打包文件会先尝试新排版，出错时控制台报告模块名并保留上次成功的页面。

## 修改应用

[模块清单](../standard/dashboard/lua/modules.txt)的每一行列出一个 Lua chunk 按顺序使用的源文件。路径相对清单，省略 `.lua`。构建只在相邻文件之间添加换行。发布的 `app.txt` 以 ASCII RS 分隔记录、US 分隔名称和多行原文。首个模块返回入口函数，其余模块导出显示片段或事件处理器。单独粘贴[计数器](../standard/app.lua)时无需记录头。

修改 [a_data.lua](../standard/dashboard/lua/cards/a_data.lua) 的金额、[samples16.lua](../standard/dashboard/lua/graph/samples16.lua) 的最后一个访问值，或把清单中前两张卡的整行交换。要改变回调，可以在 [range.lua](../standard/dashboard/lua/events/range.lua) 中把 w 的赋值改成 t。先完成一次正常构建，此后只改应用可运行 `SKIP_FONT=1 bash standard/dashboard/build.sh`，刷新或复制完整 `app.txt` 后粘贴。保持 RS、US 不变。更改字体规则需重新完整构建。

添加一页时可参考 [More](../standard/dashboard/lua/pages/more.lua)。用新的单字符页号注册一个 `port="pages"` 的流，以 `visible="pageX"` 订阅页号 X。按 [导航链接](../standard/dashboard/lua/nav/link.lua) 添加与之配对的标题和菜单，选用未占用的事件键，在 [Router](../standard/dashboard/lua/events/router.lua) 的调用模块中注册映射并更新 listen。把这些模块加入清单。单个模块若已接近容量上限，允许同一频道使用多个不重叠的键集。

## 执行和显示

1. [通用字体](standard.md)每次执行一个完整的多行 Lua chunk。一次使用一个独立的有界环境。[Metric](../standard/dashboard/lua/cards/metric.lua)、[Document](../standard/dashboard/lua/docs/row.lua)、分组、快捷入口等复用源码。组件使用函数、局部绑定和闭包。对照 [4189 源码](../shaper/browser/site/dashboard.lua)，这里把单文件重构为多个可独立求值的片段，保留四卡两期、92 天、十行记录及十个入口。大于 127 的原始读数和尺寸可以用十进制文本表示。
2. `port` 注册同名片段，`slot` 按原顺序挂载。频道的 `listen` 给出事件键。命中时 Worker 将键送入处理模块，由字体执行 Action 并返回频道和变更。第二次[标准排版](../font/standard/strip.py)用前一状态和变更完成单选、单项/整组切换、压栈去重或返回。状态仅存在内存中。宿主回填各频道、匹配可见性和空/半/全选状态。订阅 `bind` 的模块在激活时收到 Y，执行其 Lua 回调。相同输入的排版结果只在当前程序内缓存。粘贴替换会清空缓存。
3. Canvas 不公开字形列表。原计数器仍使用七项加载端口。Dashboard 用可选的 U+01B1 请求整条记录，GSUB 把完整的 out 序列变成等宽、不同墨迹高度的字形。Worker 在独立测量缓冲中用 fillText 和只读 getImageData 测量字高。130、129 是起止高度，中间的 1–128 对应 0–127。没有完整标记就拒绝该帧。Canvas 的换行别名与原版一致。16,384 个 U+01B0 由第一个 lookup 删除，只提供排版工作预算。
4. [通用布局](../standard/dashboard/flow.mjs)分配尺寸、网格、换行和命中矩形。[数据列排版](../standard/dashboard/series.mjs)按 Lua 给定的列号、标签、状态和窗口进行行绑定。序列总宽来自整数度量字形的推进量，峰值取最宽堆叠，均值和占比的整除使用字体内的[十进制标尺](../font/standard/ruler.py)。JS 负责格式化和坐标插值。字体的 Geist 字形、图标、颜色、圆角、斜边和渐变条都来自公共库。曲线使用等宽 2px 弦，状态徽标和紧凑页边距做了少量调整。屏幕只呈交原生文字。没有路径绘制、像素写入、叠加控件或旧引擎回退。
5. 主线程只接收输入、跟踪视口、匹配已呈交的命中区域和交换位图。Worker 在提交前复核目标的持续有效性。消失过的键即使随后再次出现，也不会接收旧点击。视口、程序或重置变更会淘汰过时位图。

## 复验与边界

```sh
python3 tests/standard-dashboard.py
npm ci
npx playwright install chromium
node tests/standard-dashboard.mjs
```

最后一条也接受一个以斜杠结尾的实页 URL。结果保存在 `test-results/standard-dashboard/`，包括原文、字形簇和推进量、删除 GSUB 对照、字体哈希、网络清单、触摸点、视口、截图与双帧延迟。原计数器仍按 [standard.md](standard.md) 复测。两组 CI 独立运行。

保留标准 Lua 子集的词法、数值和调用边界。原始单文件 Dashboard 仍需要旧实现。新应用有 93 个模块，独立堆之间通过显示记录和状态频道组合。首次排版需逐个执行，后续首次激活一批项目仍会有明显等待。每次批量测量至多 4,094 个符号，整除结果限四位，事件键限大小写字母和数字。超出预算、无效源文、字体加载失败或系统缺少相关 Canvas 接口时无法完成排版。断网可继续操作当前页面，离线刷新需要另外的静态文件服务。
