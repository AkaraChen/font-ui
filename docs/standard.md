# 用标准 OpenType 执行多行 Lua 组件

[实验应用](../standard/app.lua)用闭包保存两个计数器各自的状态。上方为 A，下方为 B。依次触摸 ABAB，Stars / Votes 应显示 1 / 0、1 / 5、0 / 5、0 / 0。仅将 Lua 的 `if n == step then` 改为 `if n == step * 2 then`，粘贴完整源文，重复操作，第三、四次应分别得到 2 / 5、2 / 10。粘贴后事件清空，刷新可恢复示例。无效排版保留上次提交的画面并在控制台报告错误。页面只用一块输出表面。

[#1337 的原应用](../tests/standard-1337.lua)按原字节保留。使用同一份字体，原应用依次触摸 ABA 得到 Stars 2 和 Votes 5。另有第三次渲染 A、独立第三个键 C、重复注册同一键的反例。把步长改为 1279 后连续触摸两次 A，独立排版和实页同时核对 Stars 2558、Votes 0 以及送给原生文字 API 的数字。

这是有界的 Lua 子集。和 [标准 Dashboard](standard-dashboard.md) 共享一个 TTF。[旧 Button 字体](direct.md)、[官方文件实验](font-suite.md)和 [Wasm Dashboard](wasm-shaper.md) 分开保留。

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
python3 tests/standard_chunks.py
python3 tests/standard_coverage.py
python3 tests/standard_inventory.py --workers 2
SKIP_FONT=1 bash standard/dashboard/build.sh
cmp dist/standard/Standard.ttf dist/standard-dashboard/Standard.ttf
python3 tests/standard-dashboard.py
npm ci
npx playwright install chromium
node tests/standard.mjs
node tests/standard-dashboard.mjs
python3 tests/standard-dashboard-native.py
```

[Dashboard 联调](../tests/standard-dashboard.mjs)在页面断网后，分别粘贴 #1337 原程序、当前条件版和只改条件的版本。每一步同时核对 Range 输入、事件序列、独立 ot 的输出、目标标签与可见文字。桌面点击和移动触摸都要求 isTrusted。ABA 后三份程序分别得到 2 / 5、0 / 5、2 / 5。后两份再按 B 分别得到 0 / 0、2 / 10。

[浏览器测试](../tests/standard.mjs)也可传入以斜杠结尾的静态预览 URL。它核对所有响应与本地文件，检查主线程和 Worker 的 WebAssembly 都为 undefined，加载后断网，再触摸、粘贴、旋转式改变宽度，记录测量和原生送字，比较独立字形。TTF 大于 Chromium 默认的单响应调试缓存时也要核对原件。[测试观测器](../tests/standard-font-response.mjs)在 Worker 的独立调试会话增大响应缓存，待会话启用后原样放行首次字体请求。测试从此会话读取浏览器实际收到的二进制响应，没有向 Worker 注入字体或另行下载。结果在 test-results/standard。单节点 Dashboard 在页面会话读取原响应。另在 test-results/standard-dashboard/replay.json 核对浏览器实际使用的字形簇和 GPOS 坐标，去掉 GPOS 后定位偏移应全部为零。CI 中 [Standard OpenType](../.github/workflows/standard.yml) 的通过条件包括复现官方入口的已知中断。

## 官方用例与对照

本分支还没有通过官方完整测试。CI 绿灯仅说明构建可复现、锁定的回归满足预期、已知阻碍和未支持项有记录。请核实 `test-results/standard` 的以下文件。

- [分项清单](../tests/standard_coverage.py)输出 `coverage.json`。每项是有上下文的独立原文区间，或官方装载测试的原始错误载荷。按 LF 取行，保留原始字节。记录来源、SHA-256、期望、字体、语法、断言、结束状态、首错及对应 `chunks/` 源文与字形。区间有交叠，语法与运行分开计数。已确认尚有缺口的区间列在 OPEN_RANGES，使用相同的预期和实际执行判定，随全部结果一起统计。CI 要求已支持区间不退步。未支持区间出现真实成功后必须核实并移入回归集。拒绝载荷不等于验证了 load 或报错文案。自制反例只进 [回归清单](../tests/standard_chunks.py) 的 `chunks.json`。没有上下文的行不参与分项计数。
- [全档清点](../tests/standard_inventory.py)校验并原样排版全部 34 个 Lua 文件。`inventory.json` 与 `inventory/` 分别给出文件及逐行记录。带断言、装载、错误等文字的行还会单独排版供定位。这些行可能只是片段、注释或生成器。缺少完整上下文与人工核实的期望时，不能算通过。整档的 whole_file_execution 另列到达源码末尾并通过预检的返回、提前返回、预检不完整的返回及各类中断。api.lua、code.lua 和 memerr.lua 缺少 T 时会自行打印跳过提示并返回，不能据此认定相关测试通过。文件名只在测试清点时使用。字体生成器不打开应用或测试档案。
- 预检由 [syntax.py](../font/standard/syntax.py) 生成的规则从头读到尾，再重置游标。即使某条分支永远不执行也要检查。`syntax.valid` 表示支持的语法产生式已检查，`syntax.error.*` 是拒绝，`syntax.unchecked` 表示遇到尚不支持的产生式，允许后续诊断执行已支持的前缀。正例要求预检成功、`chunk.done`、断言数吻合且无失败。停机或预算不足都不能当拒绝。HarfBuzz 的 MemoryError 可能来自操作预算，不能据此推断系统内存耗尽。
- 原始 `all.lua` 长 7047 字节，SHA-256 为 `f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309`。执行 `python3 tests/standard.py --input dist/complete/suite/all.lua` 不加分隔符、事件、补位或特性，尚未完成时退出 2。基线 32dacf1c 停在第 11 行字节 155。原件及版本不匹配副本都要求从头到尾预检并产生 `syntax.valid`。原件第 248 行的 `f:read'a'` 也按省略括号的方法调用检查。运行时，当前原文的 `compare.unequal.false` 和 `if0.false.skip` 之后，执行了 `_G.ARG = arg`，本环境没有外部参数，值为 nil。又经过两处条件并打印了 Starting Tests。第 61 行 `math.randomseed()` 已取得 math 表，缺少 randomseed 字段，调用停在 `call argc0 nil firstValue`。右括号已读，下一未读词元为第 62 行字节 1396 的 print，该语句尚未执行。独立副本仅将版本常量的最后一位改成 4，得到 `compare.unequal.true` 和 `if0.true.then`，在第 12 行 `io.stderr` 的点号、字节 187 停止。对照 `all.json`、`mismatch.json` 和两个同名源文件即可核对。行号从 1 起，字节偏移从 0 起。
- 入口 0 次断言，尚未调度第 158 行开始的 30 个子文件。旧 GSUB 的第 112 行记录、原生与 Wasm 的测试结果均独立保留，不计入这里的覆盖。

## 一次执行如何产生界面

以下描述独立计数器的原有路径。[单节点 Dashboard](standard-dashboard.md) 复用同一份字体，通过 Range 和 GPOS 显示，也可直接粘贴此计数器。

1. [词法](../font/standard/lex.py)分离字符串、行注释和事件。名字按拼写逐列比较，结束符也参与比较。按源码位置给函数编号，逐层配对结束标记。没有应用名、局部变量表或计数器专用语法。
2. [排版规则](../font/standard/machine.py)将栈改写编成 GSUB。GDEF 过滤集合让同一缓冲区的代码、参数、返回游标、堆、工作栈和输出在不同查找中可见。[表生成器](../font/standard/ot.py)用 ExtensionSubst、共享表头和不同的 lookup 索引执行有界重复。参考 [Moonotype 的查找调度与标记过滤](https://github.com/Cherry/moonotype/tree/ae9a96846806b99359cf15b8ff2062a5bfb31ee9/src)及本仓 [LuaUI](../font/direct.py) 的多轮名字比较。
3. [执行](../font/standard/runtime.py)在字体内依次读取表达式和语句，按优先级归约，调用时保留游标和调用者的环境。每次绑定生成带地址的三元组，存父环境、值和名字。闭包持有定义处的环境地址和函数编号。赋值替换同一地址的内容。不同调用的同名局部各占一个地址，同次调用的多个闭包共享捕获。Action 注册实际键与闭包，按顺序调用每个事件，最后调用根函数。每次从头求值，无跨帧的隐式状态。
4. [字体的输出](../font/standard/output.py)按子项原顺序遍历构造结果，完成拼接与十进制转换。每个 out 字形携带 7 位数据。容器给出两轴的并置、顺排或拉伸策略，文字给出字形区、行高、基线和字符，间隔给出固定大小或伸缩标志。其他标记携带内边距、间距、外观参数、着色字形组、键和标签。没有待执行的指令。
5. Canvas 默认不能枚举字形。每次在同一完整输入后附一个查询字形，GSUB 把连续七项映射到四个墨迹边界和一个推进量。[Worker](../standard/worker.mjs)以 64px 测量，按固定格式拆包。Chromium 默认会按空格切段，使用 geometricPrecision 保持单段。Canvas 会归一化换行，传输时五种控制空白一一映射到同一 cmap 字形的拉丁别名。这一步不检查相邻字符。浏览器还附加 8192 个在首个 lookup 删除的 U+01B0，增加整段排版的工作预算。它们不编码输入内容。
6. [字体](../font/standard/display.py)从项目已有 Geist 轮廓生成字形和 COLR/CPAL 表。对给定的外观参数、字形组和序号，另一次短排版返回一个字形地址和四条边的定位约束，零推进结束。字体决定圆角、颜色、字形和组合顺序。宿主不含调色板、样式表或角片选择。它按字体给的策略测量自然宽度、分配剩余空间、逐字换行、定位并命中矩形，把边约束相对实际尺寸解出，按设备密度调用 fillText。不生成路径、像素图或控件 DOM。固定宽度变化只需对已提交记录重新定位。原生栅格化完成后，主线程通过 bitmaprenderer 呈交整帧。

## 验证边界

- 当前调度为 256 × 256 次栈改写。960 个三元组地址，112 个普通标识符槽，每个至多 80 个字符，64 个函数位置，32 个 if 和 8 个 elseif 位置，32 个 for、12 个 repeat 和 8 个 while 位置，15 层保存的调用者，6 个实参，320 个普通字符串槽。标签耗尽后保留未编号的词元，避免从零开始复用已分配的目标。堆没有回收器。写入新表项、循环变量和闭包都会占用地址。递归、长循环或长输入可能先耗尽排版预算。普通 GSUB 的表头和子表偏移量是 16 位，生成器使用共享表头、ClassDef、分割的替换表以及 ExtensionSubst。
- 已覆盖条件、短路、嵌套块、局部绑定、函数、可变参数、部分多返回、循环、部分标签跳转、表、部分元表及协程行为。字符串按字节比较，包括单独构造的字符串、拼接树和 NUL。测试通道把非 ASCII 原文逐字节映射到 cmap，保留多字节 UTF-8 字符在 Lua 字符串中的长度与偏移，传输后缀单独按码点映射。纯 ASCII 入口使用原始 UTF-8 缓冲区。浏览器输入仍为可打印 ASCII 及空白，单字符事件键限大小写字母和数字。属性顺序、Row、Column、Text、Space、Action、7 位 out 序列和 text_output 输出阶段保持兼容。
- 直接数值主要覆盖 −1279 至 1279 的整数及部分三位小数。更大的十进制整数、十六进制和移位结果使用 11 个六位分组保存 64 位整数，最高分组保留四位。数值文本、分数、科学计数法、UTF-8、二进制字符串等仅覆盖部分操作。缺少完整 64 位算术、IEEE 浮点、类型转换、字符串模式、动态装载、元方法分派、协程栈与多个标准库。长括号识别 0 至 4 个等号。字段名与按内容拼出的键可以互访，内建名称、组件属性仍有保留拼写。词法、语法诊断及作用域检查均有边界。独立环境没有文件系统、进程、随机熵源、调试运行时或 Lua 测试专用 C 接口。每个涉及这些依赖的文件仍单独检查。
- 通过条件为同一字体产生真实断言或输出。没有外部解释器、应用专属字形或 WebAssembly 回退。单次排版无法完成超大生成程序，例如 `big.lua` 中含 26 万余项的动态装载测试。


## 循环、标识符和数值精度

- [循环](../font/standard/loops.py)的 repeat 体每轮取得新环境。正常的 until 条件能读取本轮局部变量。break 使用配对目标找到对应的 until，再用[语法检查器](../font/standard/syntax.py)读完条件表达式，恢复外层绑定。条件里的调用不会执行。检查 `break-repeat-checked`、`break-repeat-selected` 和 `break-repeat-wrong` 可分别看到语法拒绝、选中分支和错误期望。空返回及多项返回也能从循环退出。
- [并行赋值](../font/standard/results.py)遇到非末尾调用只取首值，末尾调用补满剩余位置。超过可保存位置的表达式仍执行。当前最多六个赋值目标，局部声明最多五个名称。先保存字段的表和计算下标，等右侧全部求值后从右向左写入。attrib.lua 第 364–369、443–448、502–542 行覆盖多返回、函数返回的表、下标冲突和闭包。表写入与构造器拒绝 nil 键，rawset 也拒绝 NaN，写入失败前仍求值右侧。表读取另行测试。
- [词法器](../font/standard/lex.py)将 63 种标识符字符各拆成两个八进制位，额外的结束符区分共同前缀。相同拼写才共用编号，动态表键恢复为原字节。超长或超量时剩下 `src.bad`，不得当作合法语法。测试用 attrib.lua 第 428、450–456 行、末字符不同的 80 字符名称以及 112 个独立绑定。
- [布局表编码器](../font/standard/ot.py)在链式替换格式 2 中同时编码回看、输入和前看，保留每组首字形内的原规则次序。先检查展开成本和字节长度，再写入 16 位偏移。HarfBuzz 15.0.0 检查 LookupList 时会重复计入共享子表。初次扩容时引用数达到 45,898，实测只得到源字符。构建阶段现检查引用数必须低于 16,384。
- [整数值浮点数](../font/standard/integral_float.py)使用 64 位分组确定有效位数，结果超过 53 位时按最接近值舍入，中点取偶。另用带符号的指数记录表示超过有符号整数上界的二次幂。math.lua 第 14、16、23–30、201–213 行用原文推导精度并选择比较分支，独立反例验证舍入方向。普通整数比较保留低位。
- [初等函数](../font/standard/elementary.py)用通用数值字形表响应运行时参数。sin、cos、sqrt 和自然对数的直接参数为小整数，exp 范围为 −7 至 7，指定对数底数支持 2 至 36 的小整数，正宽整数以二为底时用高位归一化。有限结果沿用千分位表示。三角函数的分数参数、一般小数运算、正确舍入和完整 IEEE 754 行为仍待补齐。math.lua 第 668、680、681 行保留原始精度要求，不能用放宽容差替代。

## 资源实验

[压力测试](../tests/standard_limits.py)单列每组原文摘要、补位、字形栈摘要、分配游标、首个未读标记和耗时。默认用页面的字体。第二条构建命令只改变静态调度次数，输出到另一目录，不替换页面 TTF。运行前按上文解包官方档案。

```sh
python3 tests/standard_limits.py --output limits-current.json
PYTHONPATH=font/standard python3 -c 'from build import build, Path; build(passes=384, out=Path("dist/long"))'
python3 tests/standard_limits.py --font dist/long/Standard.ttf --output limits-long.json
```

- 同一字符串按连续正整数键写入时，[表项压缩](../font/standard/runs.py)保留前缀的值和末端下标。不同写入会在原有前缀前增加覆盖记录。带分隔符的重复串先保存次数和单元。追加的尾串与分隔符逐字节相同才能折叠。等次数的正重复串只需比较原单元，不同次数回到完整字节比较。覆盖、别名、内容、尾串和不同周期都有对照。
- 增加查找次数不保证完成排版。HarfBuzz 的操作上限也随输入长度变化。原文区间优先无补位，遇到 MemoryError 才逐级增加中性传输补位，记录在 `budget_failures`。原版 all.lua 和整档检查一律没有传输后缀。浏览器回放和部分锁定的独立对照固定使用 8192 个补位。不同配置的结果不能相加。
- [协程](../font/standard/threads.py)在挂起时把支持的表达式和块状态逐项写入堆，保存执行位置与环境。恢复时重建栈并保留多值中的 nil。仅支持有界的延续状态。跨多重函数调用挂起、通用错误展开、资源关闭与调试接口均未得到完整验证。
- [二进制格式](../font/standard/binary.py)使用 8 位字节、小端、4 字节 C int、8 字节 long、Lua 整数和数字。packsize 能逐项读取部分类型、长度与对齐。pack 和 unpack 目前支持单个原生整数字段，覆盖符号扩展、溢出和下一字节位置。混合端序、多字段编解码、浮点打包等还不完整。

### 表遍历和语法检查

- [标签解析](../font/standard/labels.py)为跨越简单局部声明的向后跳转插入环境恢复操作。移走活动绑定后，旧闭包仍指向原单元。向前跳转由预检和执行共用同一条查找路径，跳过嵌套函数和同级分支，遇到块结尾时退出对应作用域。预检时恢复游标，继续检查跳过的语句。goto.lua 第 232–260 行要求在内外同名标签之间选对目标，第 45–49 行要求拒绝越过 repeat 局部变量声明的跳转。closure.lua 第 196–223 行和 goto.lua 第 124–137 行要求循环和跳回后闭包及局部状态仍然独立。回退目前最多跨四条单变量声明，复杂嵌套、属性和多变量声明仍有缺口。
- 循环临时值在同一条规则内传输并消耗，避免独占整套值字形。标签编号和结尾配对把行列两步替换放在同一字形上。函数和循环跳转共享同一个子表，用 GDEF 标记过滤集合选择唯一的目的地。显示查找通过 GDEF 过滤集合选定请求或按键，共享重复检测和定位规则，不改变 out 字形的次序。

- [词法规则](../font/standard/lex.py)为每个普通标识符保存一份可读拼写。存在计算键或可观察键名的操作时，遍历器能交回字符串。无此类操作时，字体自己丢弃拼写副本，保留原始计数器零补位执行。
- [表规则](../font/standard/tables.py)按写入顺序逆向查找，使用前驱地址区分多次写入的同名键。普通表的 next 和 pairs 跳过已经删除或被更新的旧项。table.move 先在工作栈保存源区间，再依次写入目标表，支持源和目标互相重叠。table.unpack 可取带负下标的区间，仍受返回值个数上限约束。迭代中修改表、压缩连续项的枚举和自定义迭代器仍待完整验证。
- 原文 sort.lua 第 139–168 行的双向 eqT 与 nextvar.lua 第 433–444 行的 checknext 同时检查键、值、遗漏和多项覆盖。另取 nextvar.lua 第 738、741 行传给 load 的两个原始载荷，要求语法预检拒绝向循环控制变量赋值。此处未调用动态装载器。
- [GSUB 组装](../font/standard/ot.py)按原始集合的成员关系，把重叠输入拆成互斥字形类，避免 LookupList 和扩展子表之间的距离超过 Offset16。只在扩展后的规则条数和字节数符合上限时使用格式 2。CI 使用两个不同的 Python 哈希种子逐字节比较构建结果。

### 模式、捕获与错误

- [查找](../font/standard/search.py)先走字节比较。启用模式且出现特殊字节时，释放临时字节流，重新把两个完整的字符串值交给[模式解析器](../font/standard/patterns.py)。模式可以在运行时拼接。布尔参数 plain 为真时仍按字面量查找。
- 字体把模式元素和被查找的字节写为链表，分支保存两个地址和字节偏移。贪婪重复和最短重复按相反顺序尝试分支。边界断言读取前后两个字节，独立的结束记录允许模式含有 NUL。失败时丢弃该路径上的捕获标记，成功后根据标记的嵌套顺序切片。位置捕获返回从 1 开始的字节位置。
- 原文 pm.lua 覆盖反向回溯、字符组、范围、补集、边界、配对、捕获和错误字符串。第 390–406 行以 pcall 捕获实际诊断并在字体中查找期望的子串。另用改错的子串确认断言失败。[反向引用](../font/standard/backrefs.py)在候选路径内比较捕获起止游标之间的字节。回溯会撤销该路径上的捕获。[替换和迭代](../font/standard/substitute.py)共用匹配器，支持位置和子串捕获、替换模板、表和回调。空匹配后避免在同一位置重复匹配，保留未替换的原始字节。迭代器的别名共享游标。结果数、替换字符串类型、原串复用、错误传播和复杂度限制仍有缺口。长字符串和大量回溯可能耗尽堆或排版预算。
- 读取下一词元时，字体临时标记当前源码位置。消费、跳转、保存调用和挂起协程都要恢复原字形。显示映射同时恢复停机位置的临时标记，独立 ot 的字节定位仍以原始源码字形为准。


### 库、作用域和多值

- 初始化表达式末尾的字面量与可继续调用的前缀表达式遵循不同的语法。字体预检为前者之后起始独立语句的左括号打标，执行器据此结束前一表达式。用表作为唯一参数的调用仍能接更多参数列表。

- 当原始环境暴露给程序时，字体在执行前建立可写的全局表。内置函数、`_G` 自引用和 `_VERSION` 支持直接取值、按字符串查键、替换和清除。带初始化的全局声明在右侧求值后检测非 nil 的已有值，错误消息包含实际键名。在多目标赋值中，若后续目标替换 `_ENV`，则提前保存较早的自由名字所指向的环境。
- 出现 `_ENV` 时，预检结束后字体为整个块建立可写的外层环境绑定。读写名字时先查完整局部作用域，未绑定的名字或显式全局声明再从当前位置查找最近的 `_ENV`。闭包和参数沿用同一条绑定链。环境表的读写会调用索引元方法，非表环境缺少相应元方法时产生含类型的错误。独立运行 locals.lua 第 155–168、170–181 行的 6 次断言，未计入第 169 行依赖 debug.getupvalue 的检查。attrib.lua 第 459–467 行另用 pcall 和 string.find 核对数值环境的报错。

- [多个返回值](../font/standard/results.py)在被调用函数结束时保留实际个数。空 return 和自然结束返回零项，显式 nil 占一项。作为最后一个返回表达式时，调用的各项结果可以接到之前的值后面。递归合并的列表最多保存 12 项。表构造器检查分隔符后是否还有下一字段，保留末尾调用的所有结果。非末尾、括号和逻辑运算只取一个值。直接调用的实参数、赋值目标数和单条 return 的显式表达式个数仍有限制。
- constructs.lua 第 133–146 行组合递归调用、分号和表构造，第 221–236 行检验多值在括号、and、or 中的调整。vararg.lua 第 82–101 行核对递归传参和缺参，另测第 152–159 行正负索引的 select。反例故意把被调整掉的第二项当作存在，或忽略结尾分号前的第二项，均须得到 assert.fail。

- [模块规则](../font/standard/modules.py)用字符串内容查询已提供的库。string、math、table、utf8、coroutine 和 debug 各有独立身份，按需用普通表项构造。别名共享修改。debug 目前仅有部分元表操作。`package.loaded` 和 `package.preload` 通过独立的注册表槽保持身份。即使全局 package 被覆盖，require 仍能按运行时字符串查找加载器，传入模块名与 `:preload:`。首次加载返回模块值和来源，再次命中只返回模块值。attrib.lua 第 316–332 行检验整个过程。在这个环境中 path 和 cpath 初始为空，没有文件搜索器与外部加载器，找不到模块时保留 `unsupported.module`。同一个全局名可以被局部名称遮蔽。常用未发生绑定的内建调用保留紧凑词元，尚未完整处理所有动态重绑定。
- `bwcoercion.lua` 原件共 1792 字节，负责安装六个字符串位运算元方法，自身没有断言。完整源文件的返回以及辅助对照分列记录。对照在原文前保存 assert 引用，后面执行运算并检查结果，其中故意改错的一项必须出现 `assert.fail`。所有对照都不计入原文覆盖。
- `global none`、可写和只读全局的作用域、声明前的局部绑定、函数递归、并行赋值和可变参数各有原文检查。全局绑定通过环境表读写。结果仍受实参、记录数和递归深度限制。入口以外的独立载荷按原文给入，拒绝无效的独立载荷不能证明 load 可用。
- 新增的连续区间保留原声明和依赖。它们和早先单独核实的片段有交叠。统计按区间或载荷计，断言数按执行次数计，均不表示互不重叠的测试总量。

### 元方法、错误和数字

- [类型元表](../font/standard/modules.py)用 Lua 类型选择状态内的共享槽。普通表继续按对象保存，调试接口可读取或改写受保护的元表。显式清空字符串元表后不再初始化默认值。events.lua 第 471–498 行和第 6 行的原始 debug 声明一起运行，检查立即数与堆内数字、布尔值及 nil 的索引、长度、加法和清除。字符串自定义算术、部分基础类型写入、错误传播和多个元方法的组合仍不完整。
- [文本转数值](../font/standard/coercion.py)将长十进制整数逐位送入宽整数累加器。指定进制时，逐个六位分组乘以运行时基数，再加低位的进位，最后保留 64 位。math.lua 第 360–361 行检查两端值往返，第 382 行检查十六进制溢出，第 431–433 行检查显式进制及负号。第 434–438 行循环测试仍受排版步数限制。
- 整数幂在结果可精确表示的范围内用整数中间值计算，再保留浮点结果类型。二的正整数次幂可通过移位计算。对应 math.lua 第 510 行、constructs.lua 第 4–61 行及独立反向比较和错误类型对照。超出范围的舍入、非整数指数、宽浮点运算尚未补齐。
- [元方法](../font/standard/meta.py)在操作时读取表的元表。普通索引和赋值先检查原键，仅在缺失时考虑函数或委托表。运算符按左右操作数顺序查找处理器，比较时把处理器的首个结果转换为布尔值。相同对象直接相等，rawequal 和表键匹配都绕过 __eq。rawget、rawset、rawlen 也走原始操作。events.lua 第 156–189 行逐项保留原始操作和 checkcap 函数，核对返回值、实参数量、顺序及 math.type。events.lua 第 502–504 行的读写循环必须在 pcall 内产生错误。委托链采用 Brent 判环，在遇到实际值或函数时结束。另有两张表互相委托、可读键、故意改错预期的独立对照。必需参数不足和部分复合访问仍需要支持。
- error 在支持的调用与块边界上恢复调用者环境和返回游标，直到遇到 pcall。closure.lua 第 117–147 行检查退出与错误后仍能读写捕获。处理器只对显式异常产生失败结果。不能完成的指令和排版预算错误单列。消息前缀、调试位置、任意栈和关闭动作仍未完整处理。
- [宽整数](../font/standard/widealu.py)复用位操作的 11 个小端分组，逐组传递进位，最高组只留四位。比较从低到高保留最后一个不等的分组。带符号比较只在最高组翻转符号位，math.ult 按无符号值比较。已核实两端回绕、正负数次序等原文。小整数加减和按位运算超出直接编码范围时，先保留高位，再打包为同一种宽整数。
- [乘法、整除和取余](../font/standard/longarith.py)按高位到低位依次送入一位，分组处理进位。乘法累加时按位决定是否加入乘数。整除采用不恢复余数除法，异号的非零输入先把被除数绝对值减一，再对商按位取反以向下取整。百分号的余数符号跟随除数，math.fmod 跟随被除数。math.lua 第 138–139、172–182、630–638、769–772 行覆盖有符号边界。小数整除会在固定精度范围内消去双方相同的千分位比例，仍受结果可表示范围限制。
- [十进制转换](../font/standard/decimal64.py)把输入的数字组逐位乘十累加。反向格式化从高位逐组除十，再逆序发出余数。比较、tostring 和 Text 共用整数值。十进制字面量超出正有符号上界后还需要浮点转换，不能把它当作回绕的整数。字符串到数值的通用转换仍有限制。
- [非有限数](../font/standard/nonfinite.py)区分正负无穷大和 NaN。非数不等于自己，关系比较无序。整数整除零会报错，部分浮点除零和取余会产生无穷大或 NaN。math.modf、math.huge、math.type 等有独立的原文和错误期望检查。未实现完整 IEEE 754 舍入和初等函数。

带补位的整档压力对照可以用下列命令复现。命令不会改动原档。仅补位时也会附加空事件的传输分隔符。命令退出 2 表示未完成，遇到 HarfBuzz MemoryError 时没有字形记录。正式的无补位整档记录仍以 inventory.json 为准。

```sh
python3 tests/standard.py --input dist/complete/suite/pm.lua --pad 65536
python3 tests/standard.py --input dist/complete/suite/closure.lua --pad 65536
python3 tests/standard.py --input dist/complete/suite/nextvar.lua --pad 65536
```
