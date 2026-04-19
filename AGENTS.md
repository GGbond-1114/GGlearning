# Vault Agent Rules

这个文件只记录本 vault 的个人偏好、决策边界和目录约定。凡是已经由 skill 定义的技术规范，不在这里重复展开，避免与 skill 更新后的规则冲突。

## 规则优先级

1. 用户在当前对话中的明确指令优先。
2. 本文件定义本 vault 的研究偏好、目录约定和确认边界。
3. 具体格式、语法、文件结构、校验规则优先参考对应 skill。
4. 如果本文件与某个 skill 的技术规范冲突，以对应 skill 为准；如果是研究偏好或目录取舍，以本文件为准。

## Skill 引用

- 论文阅读、L1/L2/L3 分层、知识内化、记忆抽取：参考 `scholar-skill`。
- Obsidian Markdown、frontmatter、wikilinks、embeds、callouts：参考 `obsidian-markdown`。
- Obsidian Bases 的 `.base` 文件、视图、过滤器、属性展示：参考 `obsidian-bases`。
- Obsidian Canvas / mind map / freeform 画布：参考 `obsidian-canvas-creator`。
- Mermaid 图表：参考 `mermaid-visualizer`。
- Excalidraw 图表：参考 `excalidraw-diagram`。
- 网页文章提取为干净 Markdown：参考 `defuddle`。
- 与正在运行的 Obsidian vault 交互：参考 `obsidian-cli`。

## MinerU PDF 解析

- PDF 需要高质量 Markdown 时，优先运行 `python scripts/mineru_parse.py <pdf路径>`。
- 批量解析 `literature/pdfs/` 中尚未解析的 PDF 时，运行 `python scripts/mineru_parse.py --all`。
- 脚本从 `.env` 或环境变量读取 `MinerU_Key`，不要把密钥写入笔记、映射表或日志。
- MinerU 解析结果统一写入 `literature/parsed/mineru/`，PDF 与解析结果的映射写入 `literature/parsed/mineru/mapping.json`。
- 如果脚本能匹配到 `literature/notes/` 中的文献笔记，应自动回写 `parsed_source`、`parsed_dir`、`parsed_markdown`、`parsed_mapping_id` 和 `parsed_updated`。
- 使用解析后的 Markdown 阅读文献时，优先读取 `parsed_markdown` 指向的文件，再按 `scholar-skill` 进行 L1/L2/L3 阅读。

## 我的研究画像

- 当前主要关注：AI 在会计、审计、组织工作场景中的采纳、抵抗、协作与治理。
- 常见对象：员工、审计师、会计专业人员、组织管理者、资本市场参与者。
- 常见主题：AI adoption、AI resistance、GenAI governance、human-AI collaboration、trust in AI、algorithm aversion、knowledge hiding。
- 输出语言：中文为主，保留必要英文术语。
- 目标不是囤积文献，而是把文献转化为可检索、可复用、可写作的研究材料。

## Vault 目录约定

- `literature/pdfs/`：PDF 原文。
- `literature/notes/`：单篇文献笔记。
- `literature/reading-queue/`：待判断、待阅读、待整理的材料。
- `literature/_attachments/`：文献相关截图、补充材料、表格等附件。
- `literature/parsed/`：PDF 解析后的 Markdown、JSON、图片和压缩包；原始 PDF 不放这里。
- `literature/文献库.base`：文献管理视图。
- `references/research-direction.md`：研究方向、关键词和纳入/排除标准。
- `_templates/`：Obsidian 笔记模板。
- `scripts/`：本 vault 的自动化脚本，例如 MinerU PDF 解析。
- `knowledge/`：跨文献复用的知识卡片。
- `projects/`：项目区；当前没有明确项目时保持为空。
- `inbox/`：临时收集箱，后续需要归档到正式目录。

## 文献处理偏好

- 阅读层级、知识内化和记忆抽取的具体流程参考 `scholar-skill`，不要在本文件重复定义。
- 默认先基于解析后的 Markdown 判断文献价值，不直接阅读 PDF 原文，除非需要核对版面、图表或页码。
- 不要把所有文献都默认精读；只有明显核心相关的文献才建议深读。
- 读完文献后，最重要的不是复述摘要，而是说明这篇文献如何服务于我的研究。
- 不确定的信息必须标注为“待核实”，不要补全或编造。

## 知识沉淀偏好

- 单篇文献中的普通信息留在文献笔记中。
- 跨文献反复出现、能复用到研究设计或写作中的内容，才进入 `knowledge/`。
- 概念、理论、方法、变量、数据集、研究问题分别归入对应子目录。
- 如果一个知识卡片只是复制某篇文献内容，暂时不要创建；先保留在文献笔记中。

## 可视化偏好

- 文献内部的理论机制或流程，优先用 Mermaid。
- 跨文献的知识网络或主题结构，优先用 Obsidian Canvas。
- 汇报型、展示型或需要手绘感的图，优先用 Excalidraw。
- 不为每篇文献默认生成图；只为 P0/P1 文献或跨文献综述生成。

## 自动执行与确认边界

可以自动执行：

- 创建当前 vault 约定中的常规目录。
- 把根目录散落的 PDF 归入 `literature/pdfs/`。
- 为单篇文献创建或更新笔记。
- 根据已有模板补全文献阅读字段。
- 创建明显必要的知识卡片。

需要先询问：

- 删除文件。
- 大规模重命名。
- 改变当前目录架构。
- 创建新的项目文件夹。
- 修改 `references/research-direction.md` 中的核心研究问题。
- 将某篇文献标记为 P0。

## 禁止事项

- 不要把 PDF 全文复制进笔记。
- 不要为了填满模板而编造字段。
- 不要在没有明确项目时创建占位项目。
- 不要把临时文件长期留在根目录。
- 不要在 `AGENTS.md` 中复刻 skill 已经定义的格式、语法或校验规则。
