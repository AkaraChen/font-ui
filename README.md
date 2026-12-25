# font-ui

把一份表单 DSL 写入 `<font-ui>`。浏览器负责原生输入、焦点和提交，专用可变字体 **Font UI Controls** 负责控件字形。勾选时输入字符不变，OpenType `ss01` 把空框换成带勾的框、空圈换成带圆点的圈。

## 本地运行

在仓库根目录执行以下命令。Python 3 静态服务器即可运行演示，仓库已包含 WOFF2，无需系统安装字体、打包或联网加载资源。

```sh
python3 -m http.server 4173 --bind 127.0.0.1
```

打开 [http://127.0.0.1:4173/](http://127.0.0.1:4173/)。也可用 `npm start` 启动同一服务。直接打开 file URL 会受到 ES 模块加载限制。

1. 点 **Fractions**，看 `1/2` 的排版和 `frac` 复选框同时变化。右侧 Live DSL 会显示 `+frac` 和 `+ss01`。
2. 点 **Bold**，或用方向键切换 Weight。观察选中圆点和 `wght=700`。
3. 清空 Sample text 后提交，观察 `<error>`。填回 `AV 1/2` 并按 Enter，观察 `<status>` 和本地提交次数。Reset 可恢复初始状态。演示不向服务器发送数据。

## 从源文件构建和验证

需要 Python 3.10+ 和 [uv](https://docs.astral.sh/uv/)。首次执行由 uv 安装脚本头部锁定的构建或检测依赖。构建脚本只生成专用字体，正文 Inter 为随仓库提供的独立文件。

```sh
uv run font/build.py
git diff --exit-code -- src/fonts/controls.woff2
uv run font/probe.py
```

浏览器测试需 Node.js 20+ 和 npm。先停止上面的静态服务，测试会自行启动它。

```sh
npm ci
npx playwright install chromium --only-shell
npm test
```

测试范围是 Chromium。包括字体响应与仓库字节比对、实际渲染字体、同码位切换前后截图及关闭特性的反向对照、键盘与鼠标、DSL 回填、提交、校验和错误输入。尚未覆盖 Firefox、WebKit、真实移动设备、输入法组合过程及读屏器。

## 接入

```html
<font-ui></font-ui>
<script type="module">
  import './src/font-ui.js'
  const ui = document.querySelector('font-ui')
  let accepted = false
  function render() {
    ui.dsl = `<form>
      <checkbox name="ok" features="${accepted ? '+' : '-'}ss01">Accept</checkbox>
      <button>Continue <glyph name="arrow" features="+palt"/></button>
    </form>`
  }
  ui.addEventListener('ui-input', ({ detail }) => {
    accepted = detail.value
    render()
  })
  ui.addEventListener('ui-submit', ({ detail }) => console.log([...detail]))
  render()
</script>
```

- [DSL 规格与完整表单](docs/dsl.md) 说明标签、事件、转义和状态约定。
- [字体设计、来源、许可及实测](docs/font.md) 说明轮廓、编码、GSUB、GPOS 和可变轴。
- [演示逻辑](demo/demo.js) 只通过 `ui.dsl` 写入数据。复制整个 `src/` 即可接入其他静态站点。
