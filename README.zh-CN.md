<div align="right">
  <a href="./README.md">English</a> | <b>简体中文</b>
</div>

# wiseref

[![CTAN](https://img.shields.io/ctan/v/wiseref)](https://ctan.org/pkg/wiseref)
[![CI](https://github.com/hithesis/wiseref/actions/workflows/ci.yml/badge.svg)](https://github.com/hithesis/wiseref/actions/workflows/ci.yml)
[![License: LPPL 1.3c+](https://img.shields.io/badge/license-LPPL%201.3c%2B-blue.svg)](https://www.latex-project.org/lppl/)

版本 v1.2026b（2026-12-09）

`wiseref` 为 LaTeX 交叉引用自动附加类型名称，并统一编排多标签列表。
您只需照常使用 `\label` 标记目标，并以 `\wref` 或 `\wrefopts` 引用，无需约定标签命名前缀。

支持 LaTeX 2023-06-01 及以上版本（LuaLaTeX、XeLaTeX、pdfLaTeX），内置十二种语言预设（`en`、`zh`、`fr`、`de`、`es`、`pt`、`it`、`nl`、`ru`、`el`、`ja`、`ar`）。
在线阅读完整手册（[wiseref-zh.pdf](https://hithesis.github.io/wiseref/wiseref-zh.pdf)、[wiseref-en.pdf](https://hithesis.github.io/wiseref/wiseref-en.pdf)），或参考最小示例（[wiseref-example-zh.tex](wiseref-example-zh.tex)、[wiseref-example-en.tex](wiseref-example-en.tex)）。

## 快速上手

```latex
\usepackage{wiseref}
\usepackage{hyperref} % 可选

见 \wref{structure}、\wref<s>{structure} 或 \wref<up>{structure}。
```

请至少编译两次，使 `.aux` 类型记录生效。

## 构建

```sh
xetex wiseref.ins   # 提取 wiseref.sty（也可用 luatex wiseref.ins）
make doc            # 编译中英文手册
make check          # 运行回归测试
```

测试套件用法见 [test/README.zh-CN.md](test/README.zh-CN.md)。

## 版本变更

### v1.2026b（2026-12-09）

- 新增 `\wref` 短标志（`<s/u/l/p>`）与键值命令 `\wrefopts`（适用于可展开条件宏的 PDF 书签）。
- 支持宏展开标签列表、自定义 `babel` 区域名 BCP-47 回退，以及 `fancyvrb`、`algorithm2e`、`endnotes` 内置支持。
- 排序与范围压缩引入计数器上下文，修复 `amsmath`、`mathtools`、无编号标题与书签后缀问题。
- 通过内置语言按需加载与缓存优化加载及单标签引用速度。
- *升级提示*：`v1.2026a` 的 `.aux` 文件可直接用于普通引用；重编源文档后恢复数值排序与范围压缩。

### v1.2026a（2026-10-10）

- CTAN 首发版本。

## 维护与许可证

- **维护者**：吴俊豪 / Junhao Wu（<andrew.junhao.wu@gmail.com>）
- **CTAN**：<https://ctan.org/pkg/wiseref>
- **仓库**：<https://github.com/hithesis/wiseref>
- **许可证**：[LPPL 1.3c 或更新版本](LICENSE)（`maintained`）
