# 迁移审查

审查基线为上游 main 的 483d3fc。目录中的八章笔记用于学习财报和理解规则来源。实际判定以规则参考为准，历史变更日志保留原记录。

| 入口或模块 | 职责与运行边界 |
| --- | --- |
| `scripts/minesweeper_data.py` | 直接采集 A 股三表、审计、股东和同行数据并输出 JSON。数据空缺与权限失败可导致单项缺证。同行样本按证券代码排序，并非按规模或业务相似度匹配。 |
| `scripts/tushare_collector.py` 与 `scripts/tushare_modules/` | 通用采集、市场数据、可选 Yahoo Finance、衍生指标及 Markdown 汇编。估值计算和港美股路径未纳入本次 A 股回归测试。 |
| `scripts/config.py` 与 `format_utils.py` | 处理本地配置、代码格式、PDF 文件和展示单位。原始 API 字段与报告展示单位要分别核对。 |
| `scripts/download_report.py` 与 `skill/download-report.md` | 用已有公告 URL 下载 PDF。原 Claude 指令负责搜索和文本提取。报告年份、原件版本、PDF 内容和公告日期仍需人工复核。 |
| `skill/SKILL.md` 与规则参考 | 原 Claude 入口和财报检查方法。文档计数与规则编号不一致，实际列有 32 条。参见 Windows 说明中的阈值选择。 |
| `scripts/evaluate_rules.py` 与项目级 Codex 技能 | 对年度数据执行 22 条规则的全部或部分计算，保留全部 32 条记录和证据，支持合并有出处的人工复核。 |

数据采集请求年末合并报表。程序按目标财年对齐。本地快照可能包含事后更正，做历史时点验证时必须检查公告版本和披露时间。在建工程、收现比和费用率等规则需要结合业务及披露口径解释。上游 PDF 下载和 Tushare 的真实请求需分别验证，单元测试使用隔离数据，未建立与 Claude 的实盘准确性对照。

