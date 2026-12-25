# 在组件字体上执行 Lua 5.5.1 文件

**尚未通过官方套件。** 原版 `all.lua` 完成第 85 行的第一个断言和第 87–88 行的局部绑定，进入第 91 行的局部函数定义，在第 98 行的除法赋值处中断。内层 round、外层条件和第一分支的返回值已被记录。原入口尚未完成 F 的定义，也没有调用其中的代码。还未到第 158 行首次调用子文件。30 个子文件、C 测试库和字体内 testC 全都未执行。原生编译器和 Wasm 的验证范围见[单独记录](lua.md)。

## 复现

在 Linux 上安装 Python 3.13、GCC、make、curl 和 libreadline-dev。在仓库根执行以下命令。生成字体无需任何应用或套件文件。

```sh
python3 -m pip install -r requirements.txt
python3 font/direct.py
git diff --exit-code -- web/fonts
bash lua/build.sh --test
python3 tests/font_entry.py
```

[独立入口](../tests/font_entry.py) 不调用 Lua。它核对 `all.lua` 与 5.5.1 原始文件的 SHA-256，分别用 UI 的 TTF 和浏览器 WOFF2 解压后的字体排版，并比较完整字形序列。构建脚本校验[官方测试包](https://www.lua.org/tests/)及源代码包。只想排版一个文件时可用下面的命令。

```sh
python3 tests/font_suite.py dist/complete/suite/all.lua \
  --entropy 3212510771 4294967295 --clocks 0 1798214400 \
  --out test-results/suite/one.json
```

`bash lua/font-test.sh` 会先执行最小复现和原生差分检查，最后调用同一个独立入口。任一检查异常会中断。[CI](../.github/workflows/lua.yml) 的 GSUB differential cases 只运行独立的 `bash lua/font-regressions.sh` 并保存字形，不含完整官方入口。原生 suite、组件 shaping 和差分检查通过均不能证明字体通过官方套件。单文件退出 0 表示游标完成，1 表示字体产生断言失败，2 表示不支持或执行未完成。查看 `test-results/suite/` 中的 `all.json`、`all-woff2.json` 和 `inventory.json`。每项字形依次记录零起算的 UTF-8 字节簇、字形名和推进量。`unsupported` 标记首个未消耗的词法单元。遇到折叠后的调用、无效声明或分段输入时，簇可能指向整个结构的起点。

## 执行分工

- [装载器](../tests/font_suite.py) 用一次 `add_utf8` 提交原始字节。首行、换行、注释和引号在 [GSUB](../font/loadfile.py) 里处理。文件测试没有 Web 编辑器的单行或 512 字符限制。它依赖单个连续的 HarfBuzz 缓冲区。
- 夹具通过前 16 个输入位置的 `cv01`、`cv02` 特性传入两份 32 位熵和两份冻结的整秒时钟。未提供时，相关调用不会被当成成功。字体内执行随机状态初始化、移位异或、取种子、再初始化和有符号十进制除法。虚拟系统只提供默认 POSIX 搜索路径和 C 区域。没有宿主文件读取回调或动态库接口。
- [语句](../font/statements.py)和[环境](../font/environment.py)使用与组件相同的词法流、标记过滤和代换机制。执行游标按源顺序推进。`execOut*` 到 `execPrint` 是一行输出，`execAssert`、`execArmAssert` 是已成功的断言，`assertionFailed` 会阻断后续语句。预先归约的词法单元本身不表示执行过。
- [多变量声明](../font/parallel.py)先隔离所有右值，读取旧环境，再将新名字指向对应值。可存储函数身份，目前只实现部分调用。子集支持一组 2–8 项的等长列表、原子值和有限的名字。多返回值 `math.randomseed()` 另用两个寄存器。[对照测试](../tests/font_parallel.py)用两个独立的原生进程核对输出、行号及成功断言数，后者通过 [debug 返回钩子](../tests/count_assertions.lua) 直接计数。原生结果不进入排版输入。
- [过程](../font/procedures.py)支持保存一个单参数全局函数的词法单元。调用时在调用点展开，替换布尔、nil 或一位数参数。只支持有限的语句和至多 48 个函数体单元。跨新的局部声明或块边界时拒绝展开。入口的 Message 只完成定义，尚未调用，动态字符串切片和表追加尚未实现。
- [局部函数](../font/functions.py)支持一对嵌套的一元函数。内层函数可返回参数、捕获的外层参数或常量，外层可调用它或直接返回它。子函数名遮蔽外层形参时拒绝可能的递归引用。独立测试以同一函数分别捕获 1、5，改变内层形参和返回引用后与原生逐项对照。
- [定点运算](../font/fraction.py)在内层函数中支持给参数加一个非负偏移并用 `%.1f` 格式化。实参为一位非负整数，偏移为一位整数加 1–5 位小数。整数平移不影响非半值的舍入方向，字体在记录偏移时处理小数进位，在调用时相加。精确半值可能受 binary64 误差影响，当前拒绝执行。测试覆盖 0.04999、0.05001 和跨整数进位。这一实现没有通用浮点数运算。
- [一元条件返回](../font/branch.py)支持 1–4 位十进制非负整数和 `<`、`>`、`==`、`~=` 四种比较。按高位到低位折叠首个不同位，保留原始实参用于返回。两支可以返回形参、布尔值、nil 或一位整数。测试对照 11 个阈值及三种返回组合。尚未支持分支内的除法、重赋值或多层条件调用。
- 其余边界包括有限标识符、三轮局部别名、八层配对、四个空表身份、一次随机播种、一次双 %d 格式化。布尔运算支持 not、比较、and、or 的有界归约。尚无完整 Lua 语法检查、作用域、短路副作用、数值类型、堆、调用栈、协程或 GC。小片段通过只代表列出的测试路径。

## 对照命令

```sh
python3 tests/precedence.py
python3 tests/font_parallel.py
python3 tests/font_procedures.py
python3 tests/font_functions.py
python3 tests/font_fraction.py
python3 tests/font_branch.py
python3 tests/font_seed.py
npm run test:direct
```

优先级差分包含 5488 种组合。并行绑定反例交换内建函数后，第三行输出 false 并换行，第四行断言失败，成功断言数为零。原始字形和输入文件分别保存在 `test-results/suite/precedence/` 与 `test-results/suite/parallel/`。浏览器实拍、停用特性和无脚本复现见[交互说明](direct.md)。
