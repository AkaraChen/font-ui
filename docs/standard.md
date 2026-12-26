# 用标准 OpenType 执行多行 Lua 组件

[实验应用](../standard/app.lua)可直接粘贴替换。先点上、下、上，应得 Stars 2 和 Votes 5。将末行两个调用交换，重新粘贴，再点下、上、下，应得 Votes 5 和 Stars 2。单次粘贴整份原文会清空事件，刷新恢复示例。无效排版保留上次提交的画面，在控制台报告错误。页面只用一块输出表面。

这是独立的、有界的 Lua 子集。[旧 Button 字体](direct.md)、[官方文件实验](font-suite.md)和 [Dashboard](wasm-shaper.md) 的构建与入口不变。

## 本地复现

Linux，Python 3.13，Node 24。发布目录只有一个静态页面、四个模块、一个 Lua 文件、一个 TTF 和 OFL。字体生成过程不接收应用或测试输入。单独执行 `python3 font/standard/build.py` 即可得到同一 TTF。

```sh
python3 -m pip install -r requirements.txt
bash standard/build.sh
python3 -m http.server 8191 --bind 127.0.0.1 --directory dist/standard
```

[独立对照](../tests/standard.py)强制 HarfBuzz 的 ot shaper。原文中保留换行。显式指定事件时才追加 U+0100 分隔符和原始按键，默认不补位。输出含字节簇、字形名和推进量。完成的 UI 必须同时有 complete 和 halt。试验全套时先下载并校验官方文件，或复用已有的 dist/complete/suite。

```sh
python3 tests/standard.py --input standard/app.lua --events ABA
curl -fsSL https://www.lua.org/tests/lua-5.5.1-tests.tar.gz -o dist/tests.tar.gz
echo 'da07b543872dc0bb2ff12aabd0c248578d78df3eb6b67efdc537a46d455c7f31  dist/tests.tar.gz' | sha256sum --check
mkdir -p dist/complete/suite
tar xf dist/tests.tar.gz --strip-components=1 -C dist/complete/suite
python3 tests/standard.py
npm ci
npx playwright install chromium
node tests/standard.mjs
```

[浏览器测试](../tests/standard.mjs)也可传入以斜杠结尾的静态预览 URL。它核对所有响应与本地文件，检查主线程和 Worker 的 WebAssembly 都为 undefined，加载后断网，再触摸、粘贴、旋转式改变宽度，记录测量和原生送字，比较独立字形。结果在 test-results/standard。CI 中 [Standard OpenType](../.github/workflows/standard.yml) 的通过条件包括复现官方入口的已知中断。

## 一次执行如何产生界面

以下描述独立计数器的原有路径。[单节点 Dashboard](standard-dashboard.md) 复用同一份字体，通过 Range 和 GPOS 显示，也可直接粘贴此计数器。

1. [词法](../font/standard/lex.py)分离字符串、行注释和事件。名字按拼写逐列比较，结束符也参与比较。按源码位置给函数编号，逐层配对结束标记。没有应用名、局部变量表或计数器专用语法。
2. [排版规则](../font/standard/machine.py)将栈改写编成 GSUB。GDEF 过滤集合让同一缓冲区的代码、参数、返回游标、堆、工作栈和输出在不同查找中可见。[表生成器](../font/standard/ot.py)用 ExtensionSubst、共享表头和不同的 lookup 索引执行有界重复。参考 [Moonotype 的查找调度与标记过滤](https://github.com/Cherry/moonotype/tree/ae9a96846806b99359cf15b8ff2062a5bfb31ee9/src)及本仓 [LuaUI](../font/direct.py) 的多轮名字比较。
3. [执行](../font/standard/runtime.py)在字体内依次读取表达式和语句，按优先级归约，调用时保留游标和调用者的环境。每次绑定生成带地址的三元组，存父环境、值和名字。闭包持有定义处的环境地址和函数编号。赋值替换同一地址的内容。不同调用的同名局部各占一个地址，同次调用的多个闭包共享捕获。Action 注册实际键与闭包，按顺序调用每个事件，最后调用根函数。每次从头求值，无跨帧的隐式状态。
4. [字体的输出](../font/standard/output.py)按子项原顺序遍历构造结果，完成拼接与十进制转换。每个 out 字形携带 7 位数据。容器给出两轴的并置、顺排或拉伸策略，文字给出字形区、行高、基线和字符，间隔给出固定大小或伸缩标志。其他标记携带内边距、间距、外观参数、着色字形组、键和标签。没有待执行的指令。
5. Canvas 默认不能枚举字形。每次在同一完整输入后附一个查询字形，GSUB 把连续七项映射到四个墨迹边界和一个推进量。[Worker](../standard/worker.mjs)以 64px 测量，按固定格式拆包。Chromium 默认会按空格切段，使用 geometricPrecision 保持单段。Canvas 会归一化换行，传输时五种控制空白一一映射到同一 cmap 字形的拉丁别名。这一步不检查相邻字符。浏览器还附加 8192 个在首个 lookup 删除的 U+01B0，增加整段排版的工作预算。它们不编码输入内容。
6. [字体](../font/standard/display.py)从项目已有 Geist 轮廓生成字形和 COLR/CPAL 表。对给定的外观参数、字形组和序号，另一次短排版返回一个字形地址和四条边的定位约束，零推进结束。字体决定圆角、颜色、字形和组合顺序。宿主不含调色板、样式表或角片选择。它按字体给的策略测量自然宽度、分配剩余空间、逐字换行、定位并命中矩形，把边约束相对实际尺寸解出，按设备密度调用 fillText。不生成路径、像素图或控件 DOM。固定宽度变化只需对已提交记录重新定位。原生栅格化完成后，主线程通过 bitmaprenderer 呈交整帧。

## 验证边界

- 一次排版最多 96 × 32 次栈改写，64 个堆地址，16 个用户标识符，每个至多 16 个字符，8 个函数定义，11 层保存的调用者，4 个实参，24 个普通字符串槽。命名参数和局部变量按地址查找，支持一元或二元局部声明、匿名函数、调用、赋值、返回、表构造和有限内建。数值域为 0–127 的整数，含加减乘、括号和拼接。单字符事件键限大小写字母和数字。输入限可打印 ASCII 及空白，不支持任意字符串转义、完整语法诊断、递归局部函数、循环、任意表索引、浮点数、GC 或标准库。未执行的分支不能证明语法正确。
- 组合越多，堆和排版预算消耗越多。原文再加一次 a() 的三行变体曾在第 65 个堆分配处停下。原文的 12 个事件不补位时，HarfBuzz 15.0.0 通过 uharfbuzz 报 MemoryError，同一字体加通用补位能完成 30 个事件。这个异常本身无法证明系统内存耗尽。过深、过长、错误输入和字体回退都可能没有完整帧。没有 Wasm 或外部解释器回退。
- 对原文和 ABA，移动局部栈替换到状态字形并分组调度后，同机单次纯 OT 排版中位数从 87.85 ms 降到 26.98 ms。两版各 7 次、同样的 8192 补位、输出标记一致。最终版独立排版 ABA 也能不补位。浏览器实际一帧需多次度量，耗时单独记录。这是特定机器上的抽样。
- `python3 tests/standard.py --input dist/complete/suite/all.lua` 原封不动送入 7047 字节，不加分隔符、事件、补位或特性，预期退出 2。最初停在第 5 行。增加全局声明的识别、空绑定和默认常量策略标记后，首个未消费词为第 11 行字节 155 的 if。最小示例 `if 1 then return 2 end`。还缺条件分支、版本环境、比较、模块、文件及 C 测试接口。默认策略标记不代表完整实现 5.5 的全局声明语义。当前为 0/30，未执行断言。旧字体使用另一套文件规则，复跑仍停第 112 行。原生和 Wasm 作业的完成数均不能计到这个实验中。
