# LuaUI · 直接排印单行 Lua

打开 [交互页](../web/lua.html) 或直接双击 [无脚本页](../web/plain-lua.html)。两者都只用一份 [LuaUI.woff2](../web/fonts/LuaUI.woff2)。在交互页点上、下、上，两个实例从 0 变成 2 和 5。换到「共享实例」，从下、上、中各点一次，三行显示 14、2、14。关闭事件重放会显示同一份输入的初值，重新勾选会恢复。

## 直接输入

下面是完整的一段排版文本。必须在一个连续的排版区间里，保留空格，避免断行或字体回退。换行显示可以用编辑器的软换行。

```lua
local function F(k) local n=0 return function() return Button{label="N "..n,onClick=function() n=n+k end} end end local a,b=F(1),F(5) return function() return Column{a(),b()} end--ABA
```

字体识别的事件后缀是 Lua 行注释。A、B、C 按 **返回顺序** 指向按钮。省略后缀时显示初值。每次排版都从源码重新构造状态。字体没有跨帧存储。独立运行只需 Python 依赖和 TTF。

```sh
# 在仓库根执行。用 printf 保证输入中没有换行。
mkdir -p test-results
{ cat web/direct/share.lua; printf -- '--CAB'; } | python3 tests/standalone.py >test-results/standalone.json
```

[独立脚本](../tests/standalone.py) 把标准输入原样交给 HarfBuzz。JSON 含输入、字体 SHA-256、簇位置、字形、推进量与偏移。RAQM 和 FreeType 另存 `standalone-default.png` 与 `standalone-off.png`。默认特性下得到 14、2、14。关闭 `liga` 后相同文本显示 0、0、0。关闭 `calt` 可检查源码字形。无需 Node、浏览器、Lua、Wasm、程序指令或应用编译。

## 支持的语法

- [单个表达式](../web/plain-lua.html) 可以用 `return Button{label="Score "..(2+3)}`，括号内支持两个一位十进制整数相加或相乘。这个静态入口不接收事件。
- [函数组件](../web/direct.lua) 支持一个单参数局部工厂。它创建一个局部整数，返回一个无参函数。该函数返回含 label 与 onClick 字段的 Button。根函数返回一层 Column，顺序调用 1–3 个闭包。实例用一个局部并行声明创建，允许 1–3 个绑定。重复引用同一实例共享状态。
- 初值与相等判断的目标为 0–99。工厂实参和替代步长为 0–9。回调为 `n = n + k`。还可以在返回按钮前用 [局部变量](../web/direct/step.lua) 选择步长，如 `local by = n == 7 and 5 or k`，回调改为 `n = n + by`。前缀支持[条件文案](../web/direct/label.lua)，如 `(n == 7 and "Seven " or "N ") .. n`。可合用这两种条件。
- 单行可打印 ASCII，只用双引号字符串，内部不支持转义。组件标签前缀最长 12 个字符。标识符支持单个英文字母、下划线和 [NAMES 词表](../font/components.py) 中的完整单词。任意长名称、遮蔽状态或参数、更多局部别名、任意函数体、循环、递归、动态增删节点和多层 Column 超出这条路径。解析或绑定失败显示 ERROR。Web 编辑器拒绝空白、非 ASCII、换行和超过 512 字符的输入，其他错误通过排版结果检测。拒绝后保留上次的程序和历史。
- 最多 48 个事件，最大结果为 531。网页到达上限后停止追加。直接排印超过上限或引用缺失行的事件会得到 ERROR。多行、混排、超长文本引起分段或排版引擎中止时，无法保证整段错误提示。经验证的环境是 Chromium 和 HarfBuzz。宿主提供按序号命名的可访问按钮，读屏器无法从字形取回实时数字。

## 实际执行路径

1. [通用制字](../font/machine.py) 读取 Portable UI，加入工作字形、GDEF、GSUB、GPOS 和 COLR。构建过程没有读取应用。参考 [Moonotype](https://moonotype.jross.dev/) 的[标记过滤和复制输出](https://github.com/Cherry/moonotype/blob/ae9a96846806b99359cf15b8ff2062a5bfb31ee9/src/lua.ts#L4551-L4660) 与[布局](https://github.com/Cherry/moonotype/blob/ae9a96846806b99359cf15b8ff2062a5bfb31ee9/src/build.ts#L108-L178)。上游按名字和调用帧处理函数，本实现独立编写规则，没有复制其代码或字体。字形沿用 Geist 和 [OFL](../web/fonts/OFL.txt)。
2. [词法规则](../font/direct.py) 在字体中标记首尾，先将字符串内容分离，再识别词边界、符号与事件。[语法和绑定](../font/components.py) 从左到右在前一个已识别的字形上保存语法状态。不同的过滤集合让每个变量声明和引用能跨过其他标记进行同名比较。仅完整路径、合法绑定和事件才能产生输出槽。
3. 在此语法内，返回闭包的身份由工厂调用所在的绑定槽表示。每个调用展开一组十进制寄存器，捕获初值、步长、条件和备选加数。子调用引用将事件地址从行号映射到槽号。每个槽按原顺序消费属于自己的事件，每次比较当前值后选择步长，执行一位加法和进位。不同槽互不读取，因此可分别重放。没有为事件历史或界面状态制表。这里未实现通用 Lua 调用栈。
4. 比较最终值选择文案，字体将字符串从末尾逐字符复制到所有请求该文案的输出槽，移除前导零。[列布局](../font/column.py) 补齐居中间距并生成带底色的等宽字形和端帽。`kern` 中的 GPOS 把各行移到同一列。每行保留一个固定宽度的水平推进量。
5. [宿主](../web/direct/input.js) 发送 `源码 + "--" + 原始事件`。它测量 U+E000、U+E001、U+E002 的推进量取得按钮宽、高和行距，再从整段推进量推算透明输入区数量。宿主仍依赖等宽、等行距、矩形命中、前三个行号和特性编号的约定。焦点用 ss02–ss04，按下用 ss05–ss07，颜色和外观由字体提供。仅排版时不需要这些代理。

## 复现及结论范围

按 [README](../README.md) 安装项目依赖。测试使用 Linux 上的 Bash、curl、GNU Make、GCC 与 Lua 5.5.1 构建依赖。已有 Portable UI 成品时可省略第一条。

```sh
npm run build
npm run build:direct
git diff --exit-code -- web/fonts
npm run test:direct
npm run test:components
npm run test:lua
npm run test:swift
```

[浏览器测试](../tests/direct.mjs) 从截图蓝色区域取偏心点，同时检查行间空白、重排、按下和焦点。像素参考页使用真实 Lua [逐事件重渲染](../tests/oracle.lua) 的文字，测试专用字体删除全部 GSUB，仅把字符映射到最终字形。[独立检查](../tests/direct.py) 用 TTF 和解压 WOFF2 重排每份浏览器输入，比较输出、推进量和纵向偏移，关闭关键规则作对照。

**兼容性分开验证。** [编译器对照页](../web/compiled.html) 使用 Lua 5.5.1 编译默认指令，编辑时调用同源 Wasm。官方 all.lua 验证这条路径里的原生生产核心和内部测试构建。Wasm 仅做组件集成回归。同一 LuaUI 字体还可以直接排印[官方测试入口](font-suite.md)，当前仍在入口中断，尚未加载子文件或 C 测试库。其他平台保留原表单与 Swift 验证。各测试构建、跳过项与分工见[编译器文档](lua.md)。
