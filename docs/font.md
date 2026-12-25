# Font UI Controls 0.100

本轮选用从零绘制的 Font UI Controls 表示表单控件，配合 Inter Variable 排印正文。将选中态放在 [`ss01` 替换表](https://learn.microsoft.com/en-us/typography/opentype/spec/features_pt#tag-ss01---ss20)，可以固定输入字符和占位宽度，单独切换特性检验结果。

## 字形与构建

- [glyphs.py](../font/glyphs.py) 以 1000 UPM 绘制二次曲线和多边形。基线以上 850、以下 150，标记中心为 (500, 350)。空框使用反向内轮廓，选中框用负形勾，圆圈由八段二次曲线构成。控件共享 1000 单位字宽。
- [features.fea](../font/features.fea) 写出 DFLT 和 latn 的 GSUB、GPOS 规则。[build.py](../font/build.py) 用 fontTools 编译 TrueType 轮廓、cmap 和特性，写入 [WOFF2](../src/fonts/controls.woff2)。字形顺序和时间戳固定。
- `wght` 的两个端点为 400 和 700。构建检查两个端点的轮廓和点类型是否对应，再把逐点差值写入 gvar。虚拟度量点保持不动。改变笔画粗细时前进宽度不变。
- `uv run font/build.py` 从源文件构建，无需下载任何底字。`uv run font/probe.py` 解压产物，用 HarfBuzz 实际塑形，并对比 400、550、700 三个坐标下的绘制指令。依赖版本见两个脚本头部。

| 输入码位 | 默认字形与 GID | 开启特性后的结果 |
| --- | --- | --- |
| U+E000 | box · 1 | `ss01` → box.on · 7 |
| U+E001 | radio · 2 | `ss01` → radio.on · 8 |
| U+E002 | arrow · 3 | `palt` 定位 |
| U+E003 | alert · 4 | `palt` 定位 |
| U+E004 | tick · 5 | `palt` 定位 |
| U+E005 | cursor · 6 | `palt` 定位 |

GID 0 留给 .notdef。两个选中字形没有 cmap 入口。HarfBuzz 15.0.0 实测前两行的 GID 切换如表，两态的 xAdvance 均为 1000。箭头的 (xOffset, xAdvance) 由 (0, 1000) 变为 (-60, 880)。

## 选型依据与许可

对候选 WOFF2 用 fontTools 4.64.0 读取实际 fvar、GSUB 和 GPOS。再解压为 sfnt，用 uharfbuzz 0.57.0 比较特性开关。下表按实测文件列出，不外推到其他发行版。

| 候选及来源 | 轴与表 | 实测与取舍 |
| --- | --- | --- |
| [Material Icons](https://github.com/google/material-design-icons#license) 1.017，Apache-2.0，`material-icons@1.13.14/iconfont/material-icons.woff2` | 无 fvar，GSUB rlig，GPOS 无特性 | `check_box` 关闭 rlig 后从 1 个字形变为 9 个。按图标名连字，缺少独立的状态替换与可变轴 |
| [Material Symbols Rounded](https://developers.google.com/fonts/docs/material_symbols) 2.989，Apache-2.0，`material-symbols@0.51.0/material-symbols-rounded.woff2` | FILL 0–1、GRAD -50–200、opsz 20–48、wght 100–700，GSUB rlig/rclt，无 GPOS | 同样的 `check_box` 实测由 rlig 连字，关掉 liga 仍为 1 个字形。FILL 控制填充，单独的勾和圆点需要明确的形状替换。两个 Material 候选只用于比较，未引入工程 |
| [Inter](https://github.com/rsms/inter#license) 4.001，OFL-1.1，`@fontsource-variable/inter@5.3.2/files/inter-latin-standard-normal.woff2` | wght 100–900、opsz 14–32，GSUB 含 calt、frac、tnum，GPOS 含 kern、mark、mkmk | UPM 2048。打开 kern 后 AV 前进宽度 2826 → 2686，打开 frac 后 1/2 从 2820 → 1735。保留为正文，支持可见的排版实验 |

专用字体的全部轮廓和特性均在本仓库编写，未导入第三方轮廓。版权归 font-ui 贡献者，沿用私有仓库权限，本轮未授予独立的公开分发许可。Inter 的 Latin 文件按包中原样附带，版权和 [SIL Open Font License 1.1 全文](../src/fonts/OFL-1.1.txt) 一并保留。

## 浏览器复核

在仓库根目录按 [README](../README.md) 运行 `npm test`，或单跑 `npx playwright test tests/font.spec.js`。下列验证使用 Linux 上 Playwright 1.66.1 和 Chromium 161.0.8219.4。

1. [字体测试](../tests/font.spec.js) 比较网络响应体和仓库 WOFF2 的字节，并通过 CDP 的 `CSS.getPlatformFontsForNode` 读取实际绘制字体。点击 Fractions 和 Bold 前后，分别为同一个 U+E000 和 U+E001，均只有一个 Font UI Controls 字形，`isCustomFont=true`。
2. 记录点选前后字形区域的 PNG。保持原生输入选中，只把相邻标记的 `font-feature-settings` 改回 `"ss01" 0`，两处 PNG 均与未选中时逐字节相同。恢复 1 后又与选中时相同。此覆盖只用于测试。实际演示只写入 DSL。
3. 单独改变 checkbox 的 `wght` 时轮廓像素有差异。箭头打开 `palt` 后浏览器测得的字宽减小。浏览器按像素取整，字体单位数值由 probe 验证。
4. [交互测试](../tests/form.spec.js) 记录 setter 收到的新字符串，检查 Live DSL、FormData、校验、焦点和键盘，并验证没有外挂 JS 回填时编辑不能留存。
