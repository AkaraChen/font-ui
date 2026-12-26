# 在组件字体上执行 Lua 5.5.1 文件

**纯 GSUB 尚未通过官方套件。** 1c3a0e4 的组件字体完成第 85 行的第一个断言、八元绑定、F 定义和两个未初始化局部声明。第 109 行选择真分支，完成局部 max 初始化。执行游标在第 112 行字节 2419 的函数体中断。入口尚未调用 F，30 个子文件、C 测试库和字体内 testC 全都未执行。另见[字体 Wasm shaper 实验](wasm-shaper.md)及[原生编译器记录](lua.md)。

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
- [条件和缩放](../font/branch.py)支持 1–7 位非负整数、四种比较和一层嵌套条件。外层 else 可把形参除以 10、100 或 1000，再赋回该形参。保留小数位参与下一次比较。[定点运算](../font/fraction.py)在子函数收到实参后，按列加一位整数和 1–5 位小数组成的偏移，再按 %.1f 格式化。子调用可选第二次十进制除法，支持拼接至多 8 字符的后缀。精确半值因 binary64 舍入不确定而拒绝。独立调用第 91–104 行原函数及变更后的除数、阈值、偏移和标签，与生产 Lua 对照。
- [局部名字](../font/symbols.py)在文件路径另提供 4 个多字符名字槽，各至多 12 字符，比较时含终止符。支持无初值声明和非嵌套分支开头的一个字面量局部变量。[零参数函数](../font/nullary.py)可在条件分支中赋给一个空局部槽，返回常量或捕获的不可变标量。复杂函数体仍会停在首个无法处理的单元。
- 其余边界包括有限标识符、三轮局部别名、八层配对、四个空表身份、一次随机播种、一次双 %d 格式化。布尔运算支持 not、比较、and、or 的有界归约。尚无完整 Lua 语法检查、作用域、短路副作用、数值类型、堆、调用栈、协程或 GC。小片段通过只代表列出的测试路径。

## 对照命令

```sh
python3 tests/precedence.py
python3 tests/font_parallel.py
python3 tests/font_procedures.py
python3 tests/font_functions.py
python3 tests/font_fraction.py
python3 tests/font_branch.py
python3 tests/font_division.py
python3 tests/font_symbols.py
python3 tests/font_nullary.py
python3 tests/font_seed.py
npm run test:direct
```

优先级差分包含 5488 种组合。并行绑定反例交换内建函数后，第三行输出 false 并换行，第四行断言失败，成功断言数为零。原始字形和输入文件分别保存在 `test-results/suite/precedence/` 与 `test-results/suite/parallel/`。浏览器实拍、停用特性和无脚本复现见[交互说明](direct.md)。
