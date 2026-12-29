# cli-anything-pandoc（中文文档）

**面向 AI Agent 的 Pandoc 原生命令行底座 —— 低 Token 消耗的文档 AST 结构化摘要、编译前图片与 BibTeX 引用体检，以及支持撤销/重做的多章节 DOCX / EPUB / LaTeX / PPTX / HTML 工程构建器。**

[English README](./README.md) | [架构规范 PANDOC.md](./PANDOC.md)

完全遵循 `CLI-Anything` 独立仓库规范：Python 标准库零第三方依赖、直接驱动真实 `pandoc` 引擎、全命令支持 `--json` 结构化输出、内置 30 步 `undo`/`redo` 有状态工程管理与交互式 `repl`。

## 核心能力

- **`inspect --json`（高信噪比文档体检）**：无需将几十 KB 的 `.docx`/`.epub` 或冗长原始 AST 塞进大模型上下文，一行命令返回 YAML 元数据、标题大纲树、字数与估算 Token 数、本地图片存在性、超链接及 `@citekey` 文献引用清单。
- **`doctor --json`（编译前确定性排雷）**：在调起渲染前自动核查本地缺图（`MISSING_IMAGE`）、`.bib` 文献库漏引（`MISSING_CITATION`）、标题跳级（`HEADING_LEVEL_SKIP`）和空链接（`EMPTY_LINK`）。
- **`convert --json` & `project`（真实后端转换与多章节编排）**：真实生成 `.docx`、`.epub`、`.html`、`.pptx`、`.tex`、`.md`，输出字节大小、耗时与 SHA-256 校验值，并提供多章节增删排序与 `undo`/`redo` 状态回滚。

## 快速上手

```bash
pip install .

cli-anything-pandoc --json backends
cli-anything-pandoc inspect report.docx --json
cli-anything-pandoc doctor paper.md --bib refs.bib --json
cli-anything-pandoc convert paper.md -o paper.docx --toc --bib refs.bib --json
```

## 开源协议

MIT License
