# Lua 函数组件 · 编译器对照

默认示例见[直接排印 Lua](direct.md)。本页记录保留的固定加法编译器和官方 Lua 核心验证。

[示例源码](../web/lua/components.lua) 的两次 `Counter` 调用各自创建一个局部 `count`，返回的函数捕获它和 `step`。根函数可调用子函数并嵌套 `Column`。同一个实例放两次会共享状态。每次排版从初始值重放事件，刷新页面或重新编译清空历史。

## 运行和修改

仓库带有成品。根目录运行 `npm start`，打开 [组件页](http://127.0.0.1:8123/compiled.html)。将 `"Count "` 改为 `"Votes "`，将两次调用改为 `Counter(3), Counter(7)`，按「运行代码」再依次点击 A、B、A。会看到 Votes 6 和 Votes 7。编译错误保留上次的预览。

直接修改仓库内的 Lua 文件后，可以在 Linux 上用 `npm run build:lua` 生成默认程序再刷新页面。首次运行需要 Bash、curl、sha256sum、tar、GCC 和 GNU Make。与表单一样，发布时只需静态目录 `web/`。

接入自己的页面只需原 [组件](../web/font-ui.js)、[样式](../web/font-ui.css)、[通用适配器](../web/lua/transport.js) 和生成的 JSON。

```js
import './font-ui.js'
import { mount } from './lua/transport.js'

const program = await (await fetch('./lua/program.json')).json()
const unmount = mount(document.querySelector('font-ui'), program)
// 换程序之前调用 unmount() 移除监听。
```

## 谁在执行什么

1. **Lua 编译期**。默认程序由本项目构建的 Lua 5.5.1 CLI 执行 [compile.lua](../lua/compile.lua) 生成。它加载 [compiler.lua](../web/lua/compiler.lua) 并调用真实的程序、工厂、根函数和子函数。首次渲染取得回调。[handler.c](../lua/handler.c) 检查 Lua 闭包原型中实际的读、加、写指令，取得目标和操作数的 upvalue 序号。以 `debug.upvalueid` 区分或共享捕获的变量。第二次渲染把写入目标替换成符号，用 `__concat` 记录数字插入位置。[逐指令检查](../lua/render.c) 跟踪这些符号到局部变量和其他闭包，先于比较、条件跳转和算术拒绝对状态的依赖。符号只能用于字符串拼接和写入 label，作为参数传给自定义函数也会被保守拒绝。每个输出编成文案、初值和按 A 到 D 排列的四个加数。编译器不执行点击，也不枚举结果。
2. **浏览器**。初次加载使用 [program.json](../web/lua/program.json)。只有在编辑器按「运行代码」才启动单次 Worker，调用同源 Lua 的 [Wasm 入口](../lua/web.c) 及同一份编译器。运行阶段保留原始按钮 ID 列表，向每条指令附上完全相同的历史。宿主复用原 `font-ui` 的命中区、焦点和原生按钮代理。鼠标、触摸或键盘触发的 submit 才追加事件。宿主不对事件做分类计数，不读取排版结果。
3. **字体**。[生成规则](../font/events.py) 在 `ss01` 中重复 64 次 Tick。每次按首个事件选择一个加数，替换个位并消耗事件，然后向十位、百位进位。零加数同样消耗事件。表中只有一位数加法和进位，和标签、实例初值、事件组合无关。`calt` 清理指令、去前导零、输出数字字形并应用按钮样式。只关闭 `ss01` 时同一输入显示初值。排版引擎没有跨帧内存。

例如 A、B、A 的两条指令如下。表中数字以十六进制 Unicode 码位表示，省略按钮端帽和固定文字。

| 输出 | 百、十、个初值 | A、B、C、D 加数 | 三次原始事件 | 开启 / 关闭 ss01 |
|---|---|---|---|---|
| A | 2540 2550 2560 | 2571 2570 2570 2570 | 2580 2581 2580 | 2 / 0 |
| B | 2540 2550 2560 | 2570 2575 2570 2570 | 2580 2581 2580 | 5 / 0 |

## 范围

- 编译时用官方 Lua 5.5.1。纯渲染函数返回 1–4 个按钮，树形和绑定固定。标签用可打印 ASCII 拼接一个可写的捕获整数，前后缀共不超过 61 个字符。回调为无参的 `x = x + k`，初值 0–99，常量或不变的捕获步长 0–9。最多 64 个事件，最大结果 675。到达上限后需清空。A 到 D 按返回顺序分配。当前回调解码依赖 5.5.1 内部结构，升级时需复核指令布局。
- 字体只实现上述事件和输出指令。任意 Lua 控制流、闭包分配和调用在编译时执行。依赖可变状态的分支、渲染副作用、运行时改变组件树和其他回调不在协议内。编译器会检查回调形状与两次绑定，无法证明一般函数的纯度。辅助按钮名称包含序号和静态文案，读屏器无法从 GSUB 获得最新数字。Swift 沿用原表单路径。
- 原生构建只对可信源码运行。编辑器限制 16384 个 UTF-16 单元，单次 Worker 5 秒，Wasm 线性内存 16 MiB，栈 1 MiB。组件作用域仅开放 Button、Column、assert、error、ipairs、pairs、select、type、tonumber、tostring、math、string、table、utf8 和 _VERSION。调试接口只供编译器使用。生产 CLI 和编辑器共享语言核心与前端，平台库能力不同。

## 测试与复现

先按 [README](../README.md) 安装项目 Python、npm 与 Chromium 依赖。官方套件在 Linux x86-64 运行，另需 glibc locales、localedef、libreadline、diffutils 和常用 Unix 工具。

```sh
npm run test:lua
npm run test:components
npm run test:swift
# 可选，使用 Emscripten 7.0.5 重建编辑器
npm run build:editor
npm run build
git diff --exit-code -- web/lua/program.json web/lua/core.js web/lua/core.wasm web/fonts
```

- [构建脚本](../lua/build.sh) 固定 [官方源码](https://www.lua.org/ftp/) 和 [同版套件](https://www.lua.org/tests/) 的 SHA-256。生产与测试使用同一个 `dist/complete/src/lua`，由原版 `make linux` 构建。运行 [测试脚本](../lua/test.sh) 时，三份二进制各自编译组件、与发布 JSON 做字节比较、执行 [真实回调对照](../tests/components.lua)、[条件回归](../tests/dependencies.lua) 和原始 `all.lua`。各自的五个 C 库用套件 makefile 和对应源码头文件构建。使用 pt_BR UTF-8 与 pt_BR.iso88591 两种 locale、不可定位的 stdin 及当前构建优先的 PATH。未设 `_U`、`_soft`、`_port`、`_nomsg`，未修改测试或断言。
- `complete` 没有 testC。其 13 处提示由 `internal` 覆盖。后者将官方 ltests.c/h 放入同版源码，添加 `MYOBJS=ltests.o` 和 `-DLUA_USER_H='"ltests.h"'`。该头文件主动取消 `lua_number2strx`，因而内部构建会跳过一处十六进制浮点格式修饰符测试。生产构建覆盖它。补充的 `internal-c99` 通过 [包装头](../lua/ltests-c99.h) 在加载原 ltests.h 前后保存和恢复这一宏，再跑一次全部测试。
- [日志核查](../tests/audit.py) 检查 28 个 FILE 标记和经原 dofile 调用的 strings、literals，逐项核对跳过提示及部分无提示条件。tracegc 和 bwcoercion 由套件加载。heavy.lua 不属于 all.lua，另起进程将虚拟内存限制在 256 MiB，运行文件默认启用的耗尽内存测试。文件中已注释的其他压力函数保持原状。参见 `test-results/{complete,internal,internal-c99}*.log` 和 [CI](../.github/workflows/lua.yml)。官方全套结论适用于原生 Lua，Wasm 跑组件集成回归。
- [浏览器](../tests/lua.mjs) 在另一页用字面标签渲染参考像素。每次编辑后比较 Wasm 和生产 CLI 的指令。[独立 HarfBuzz](../tests/lua_shape.py) 从浏览器捕获的相同指令与原始事件重建文本，核对输入、字形、推进量及关闭 ss01 的结果。输出在 `test-results/lua.json`、`lua-glyphs.json`、`hb-on.png` 和 `hb-off.png`。

## 来源

参考 [Moonotype 手册](https://moonotype.jross.dev/) 和 [ae9a968 的机器](https://github.com/Cherry/moonotype/blob/ae9a96846806b99359cf15b8ff2062a5bfb31ee9/src/machine.ts) 如何用不可见字形存放值并串联上下文替换。其 [Lua 函数调用](https://github.com/Cherry/moonotype/blob/ae9a96846806b99359cf15b8ff2062a5bfb31ee9/src/lua.ts#L1843-L2012) 按名字与参数帧工作，未实现函数值和词法闭包。本项目独立编写规则，没有复制其代码或字体。Lua 核心、Emscripten 及 musl 的声明见 [LICENSE.txt](../web/lua/LICENSE.txt)，字体沿用 [OFL](../web/fonts/OFL.txt)。
