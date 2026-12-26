# font-ui

把 [profile.ui](web/profile.ui) 编译成一段带控制符的文本，交给 **Portable UI** 排版。浏览器中只有一个可见文本节点，macOS 中只有一个 `NSTextView`。输入框、按钮、勾选、焦点、选区和错误反馈由同一字体生成。

## 单文本节点 Dashboard · 零 Canvas、零 Wasm

[构建、操作与证据](docs/standard-dashboard.md) · [Lua 模块](standard/dashboard/lua/modules.txt)。在 Chromium 中用同一份 Standard.ttf 运行十个页面和双计数器。唯一的 Text 节点同时负责 Range 回读和 GPOS 彩色文字显示。下方保留原 Wasm 版本供对照。

## Dashboard 概览

[构建并打开 Dashboard](docs/wasm-shaper.md#浏览器内的-dashboard)。在四张指标卡下方切换 Total Visitors 的 90、30、7 天，核对日期和 Desktop、Mobile 合计。把窗口调到 1280 像素，点击一张卡，再用左上角的侧栏按钮在两列与四列之间切换。手机上默认单列。在趋势图下方的 [Documents](docs/wasm-shaper.md#documents) 勾选两行，查看选中数量，再点表头方框全选和清空。点侧栏的 Analytics，再点 Team，按两次 Back 返回并核对图表和勾选状态。[内存路由与可粘贴的 Lua 用例](docs/wasm-shaper.md#内存路由)介绍其余入口和添加页面的步骤。复制修改后的 [Lua 组件和数据](shaper/browser/site/dashboard.lua)，在页面粘贴即可运行。按 E 恢复示例。

此预览单独使用 `dist/browser/`。字体内的 Lua 5.5.1 负责嵌套布局和事件处理。Dashboard 和翻倍示例共用一种显示方式。Worker 内的 HarfBuzz 用 TTF 排版，交互 Worker 通过 FontFace 加载同一份字节，调用 fillText 显示私用区文字。Web 入口只提供一个输出面、视口和输入。框架可在没有 DOM 和 CSS 的 Worker 里独立运行。按 F 或 W 分别停用显示字体或 Wasm 表。原表单仍由 `npm start` 提供。

## Lua 函数组件

运行 `npm start`，打开 [直接排印 Lua](http://127.0.0.1:8123/lua.html)。依次点上、下、上，观察 Count 2 和 Count 5。切换「共享实例」再点下、上、中，三行得到 14、2、14。页面只把[单行源码](web/direct.lua) 和原始事件交给 LuaUI。解析、捕获、条件、加法、标签选择、按钮与纵向排版在同一份字体内完成。

- [无脚本示例](web/plain-lua.html) 可直接打开。参见[字体下载、支持的语法和独立 HarfBuzz 验证](docs/direct.md)。这一实现仅覆盖有界的 Lua 子集。
- [字体内 Lua 5.5.1 实验](docs/wasm-shaper.md) 在启用 Wasm shaper 的独立 HarfBuzz 中，用同一份字体运行翻倍回调及原版套件。普通版和原始 ltests 版均返回 30 个子文件，分别跳过 13 条和 1 条。补充的 C99 版无显式跳过。[浏览器本地实验](docs/wasm-shaper.md#浏览器内的翻倍组件)用同一普通版 TTF，在 Worker 里执行翻倍、三倍和自定义回调。原有 GSUB 页面仍可独立运行。
- [编译器对照](http://127.0.0.1:8123/compiled.html) 沿用原 Web Component 和固定加法指令。官方 Lua 5.5.1 全套测试针对这条路径的原生核心。详见[构建与测试边界](docs/lua.md)。

## 先试表单

仓库已包含字体成品。根目录运行 `npm start`，打开 [本地演示](http://127.0.0.1:8123/)。静态目录仅为 `web/`，需要 Python 3，页面没有运行时包依赖。

1. 留空邮箱并按 Save changes，查看输入框、错误行和右侧的 `error`。填好邮箱，按 Enter 提交。演示只做本地校验，不传输表单。
2. 点击 Team，按方向键、Tab、空格。观察 `focus` 和 `checked` 的变化。展开「查看字符流与命中范围」。
3. 切到「纯文本」会卸载整个组件，保留相同的字符串、字体、字号和变体设置。「禁用字体」显示原始字符。调节字号、格数、留白，比较同一段文字的排版。

## 接入

**Web** 引入 [font-ui.css](web/font-ui.css) 和 [font-ui.js](web/font-ui.js)，保留相邻的 `codec.js` 和 `fonts/` 目录。下面以复选为例，完整事件处理见 [demo.js](web/demo.js)。

```html
<link rel="stylesheet" href="./font-ui.css">
<font-ui></font-ui>
<script type="module">
  import './font-ui.js'
  import { parse } from './codec.js'
  const view = document.querySelector('font-ui')
  let state = '<form><check id="news" label="Product updates"/></form>'
  view.dsl = state
  view.addEventListener('ui-action', ({ detail: event }) => {
    const form = parse(state)
    if (event.action === 'change') {
      form.firstElementChild.setAttribute('checked', String(event.checked))
    }
    if (event.action === 'focus') form.setAttribute('focus', event.id)
    if (event.action === 'blur') form.removeAttribute('focus')
    state = new XMLSerializer().serializeToString(form)
    view.dsl = state
  })
</script>
```

**Swift** 在装有 Xcode Command Line Tools 的 macOS 上，从仓库根目录运行以下命令。

```sh
swiftc swift/*.swift -o /tmp/font-ui
/tmp/font-ui
```

[Codec.swift](swift/Codec.swift) 只用 Foundation 解析同一个 XML、编码文本、记录 UTF-16 范围。[main.swift](swift/main.swift) 给当前进程注册 [TTF](web/fonts/PortableUI.ttf)，设置整段字体和特性，通过 TextKit 的字形索引找到字段。点击复选、单选、提交或输入框会更新 XML 并重排。示例中的输入框只展示焦点，提交只演示邮箱校验。文本编辑、输入法和逐字段辅助功能由 Web 示例演示。

macOS 还可运行 `swiftc -D VERIFY swift/*.swift tests/Native.swift -o /tmp/verify && /tmp/verify`。它在真实文本视图中合成点击并将原始 PNG 写到当前目录。[TextKit 工作流](.github/workflows/textkit.yml) 在 macOS 上运行相同检查。

## 构建和复现

测试环境为 Python 3.13、Node.js 24、Swift 6.1.2。Linux Swift 需要与工具链兼容的 FoundationXML 和 libxml2。Python 依赖使用含 RAQM 的 Pillow wheel。

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
npm ci
npx playwright install --only-shell chromium
npm run build
git diff --exit-code -- web/fonts/PortableUI.ttf web/fonts/PortableUI.woff2
npm test
python3 tests/shape.py
# 安装 Swift 后增加独立解析与跨端一致性测试
npm run test:swift
```

- [纯文本测试](tests/plain.mjs) 直接排控制字符，测三组字号与留白的宽度，并在按钮内扫描填色连续性。
- [浏览器测试](tests/browser.mjs) 比对三种模式，检查点击、键盘、选区、IME 事件、校验、焦点、转义、触控滚动和缩放。生成 `test-results/` 下的原始截图和 JSON。
- [独立排版测试](tests/shape.py) 用 HarfBuzz 对比 TTF 和解压后的 WOFF2，检查字形、推进量与命中范围。用 RAQM 和 FreeType 直接排同一段文本，输出 `independent.png` 和逐字形 `shaping.json`。
- `npm run test:swift` 把 Swift 的输出送入上述独立测试，随后对照浏览器与 Swift 的文本、留白和全部字段区间。在 Linux 上运行此命令只验证 Foundation 路径。

## 字体与边界

[DSL、字符表和命中示例](docs/protocol.md) · [字形与构建源码](font/build.py) · [OpenType 特性](font/rules.fea) · [原生 TTF](web/fonts/PortableUI.ttf) · [同源 WOFF2](web/fonts/PortableUI.woff2)

Portable UI 的控件轮廓、度量、状态和替换规则在本仓库生成。基础字母来自 Google Fonts 的 [Geist](https://github.com/google/fonts/tree/main/ofl/geist) 和 [Geist Mono](https://github.com/google/fonts/tree/main/ofl/geistmono)，原始变量字体以简化文件名存于 `font/sources/`。两份源字体、Portable UI 字体源码和产物遵循 [SIL OFL 1.1](web/fonts/OFL.txt)。分发字体请保留版权和许可文本。此说明仅涵盖字体。

Day 1 目标为浅色背景、单行字段、从左至右的拉丁文案。输入值另支持基本汉字，借用系统全宽字形。需要支持 COLR v0、可变 TrueType 和上下文替换的文本引擎。未覆盖的字符在视觉层显示问号。完整原值保留在 DSL 中。
