# font-ui DSL v0 草稿

DSL 表示一次完整渲染。外挂 JS 持有业务状态，生成字符串赋给 `document.querySelector('font-ui').dsl`。读取同一个属性可取得上次成功渲染的原始字符串。

## 完整表单

下面是演示的初始状态，浏览器测试直接从本文提取并渲染这段示例。

```xml
<form>
  <sample axes="wght=400 opsz=32" features="+kern -frac">AV 1/2</sample>
  <label for="text">Sample text</label>
  <input name="text" value="AV 1/2"/>

  <group name="weight" label="Weight">
    <radio value="400" features="+ss01">Regular</radio>
    <radio value="700" features="-ss01">Bold</radio>
  </group>
  <checkbox name="kern" features="+ss01">Kerning</checkbox>
  <checkbox name="frac" features="-ss01">Fractions</checkbox>

  <button>Submit sample <glyph name="arrow" features="+palt"/></button>
</form>
```

### 语法与文本

- 使用大小写敏感的 XML 子集。根节点是一个 `<form>`，属性值加引号，空元素可自闭合。结构之间允许空白。没有声明、注释、DTD、脚本或表达式。
- 文本按 XML 解码，写入文本节点。样张保留换行和空格，普通标签按 HTML 默认规则折叠空白。插入变量前转义 `&`、`<`、`>` 和属性定界引号。示例见 [demo.js](../demo/demo.js) 的 `xml()`。输入框为单行，XML 属性中的字面制表符会归一化为空格，可用 `&#9;` 保留制表符。
- `name` 在 `input`、`group`、`checkbox` 之间唯一，以英文字母开头，后接英文字母、数字、下划线或连字符。每组 `radio` 共用组名，值非空且互异。最多一个开启 `ss01`。
- 解析器只接受下表列出的标签、属性和层级。未知项、非法嵌套、未闭合标签、无效的 `for`、重复特性或轴、轴越界均抛出 `SyntaxError`，上次的 DOM 和 DSL 保持不变。组件不会把 DSL 传给 `innerHTML`。

### 标签和排版

除 `radio` 和 `glyph` 外，各内容元素均为 `form` 的直接子元素。表中的“正文设置”和“控件设置”均指可选的 `features` 与 `axes`。无字形的结构和属性只参与 DOM 语义及 CSS 布局。

| 标签 | 属性及内容 | 排版或语义 |
| --- | --- | --- |
| `form` | 无属性，按顺序排列子项 | Shadow DOM 中的原生 form，接收 submit |
| `sample` | 正文设置，纯文本 | Inter 大字样张，可直接观察正文的特性及轴 |
| `label` | 必填 `for`，正文设置，纯文本 | 关联同名文本输入，点击聚焦 |
| `input` | 必填 `name`，可选 `value`、`placeholder`、正文设置，空元素 | 原生文本编辑，左侧是专用字体的 `cursor`，插入光标由浏览器管理 |
| `group` | 必填 `name`、`label`，包含至少一个 `radio` | fieldset 和 legend，提供单选组名称 |
| `radio` | 必填 `value`，控件设置，纯文本标签 | 原生 radio，专用字体 U+E001，`ss01` 选择圆点 |
| `checkbox` | 必填 `name`，控件设置，纯文本标签 | 原生 checkbox，专用字体 U+E000，`ss01` 选择勾 |
| `button` | 正文设置，可混排文本和 `glyph` | 原生提交按钮，文字与图标分开塑形 |
| `glyph` | 必填 `name`，控件设置，空元素 | 专用字体，可选 `box radio arrow alert tick cursor`，图标为装饰，按钮应带可读文本 |
| `error` | 必填 `for`，纯文本，每个文本输入最多一条 | `alert` 字形、role=alert，给对应输入添加 aria-invalid、aria-describedby |
| `status` | 无属性，纯文本 | `tick` 字形与 role=status，显示 JS 给出的结果 |

### 直接控制 OpenType

以空白分隔设置。每个 `+tag` 或 `-tag` 映射为 `font-feature-settings` 的 1 或 0。每个 `tag=数值` 映射为 `font-variation-settings` 的同名坐标，数值接受十进制整数和小数。设置作用于当前元素对应的字形串。选择控件的设置只作用于标记，标签仍使用正文。

| 字体与目标 | 接受的设置 | 实际效果 |
| --- | --- | --- |
| Font UI Controls 的 `box` 和 `radio` | `features="+ss01"` 或 `"-ss01"` | GSUB SingleSubst，替换为 `box.on` 或 `radio.on`。缺省为关。对 checkbox 和 radio 同时写入原生 checked，避免再传一份布尔值。独立 glyph 只显示图形 |
| Font UI Controls 其余四个 glyph | `features="+palt"` | GPOS SinglePos，左移 60，前进宽度减 120，单位为 1/1000 em。关闭时保留完整字宽 |
| Font UI Controls | `axes="wght=550"` | `fvar` 和 `gvar` 在 400 至 700 间插值，默认 400，字宽固定 |
| Inter 正文 | `features="+kern +frac -tnum +calt"` | `kern` 进行 GPOS 字偶定位，`frac`、`tnum` 和 `calt` 分别进行分数、等宽数字和上下文替换 |
| Inter 正文 | `axes="wght=650 opsz=24"` | 字重 100 至 900、光学尺寸 14 至 32。未指定时由样式与浏览器选择 |

专用字体只负责上述标记。文字、点击区域、输入框和按钮外框、焦点环及间距分别由正文字体、原生 HTML 和 CSS 处理。Inter 文件为 Latin 子集，中文等缺字会使用系统正文回退。没有任意特性注入、跨字体 GPOS 或任意字形 ID 寻址。

## 交互回路

1. 原生 input 触发组件的 `ui-input`。其 `detail` 是 `{name, value}`，其中 checkbox 为布尔值，文本和 radio 为字符串。选择 Bold 时得到 `{name: "weight", value: "700"}`。
2. 外挂 JS 同步更新状态并写回完整字符串。此时 Regular 改为 `-ss01`，Bold 改为 `+ss01`，样张改为 `wght=700`。这些字段的联动由 [demo.js](../demo/demo.js) 定义，组件不会推断业务规则。
3. setter 校验后就地更新同位置的 DOM 节点，普通键入保留焦点和选区。没有回填时，临时原生编辑恢复到原 DSL。异步请求应先回填编辑结果，响应到达后再生成一份新的 DSL。
4. 点击按钮或按 Enter 触发原生 submit。组件阻止页面导航，发出 `ui-submit`，其 `detail` 为原生 FormData。选中的 checkbox 值为 `on`，未选中的项缺席。两个自定义事件均从组件冒泡。
5. 演示在空值时加入 `<error for="text">Enter sample text.</error>`，成功时改为 `<status>Submitted locally · 1</status>`。只在内存中计数。Live DSL 读取组件已经接受的字符串，计数器记录写入次数。
