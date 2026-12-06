---
name: financial-report-minesweeper
description: Run or explain the repository's 32-rule A-share annual-report review for a stock code and fiscal year, combining reproducible local calculations with cited annual-report findings.
---

# 财报排雷

从仓库根目录运行，先读 [本地运行说明](../../../WINDOWS.md) 和 [32 条规则](../../../skill/references/checklist-rules.md)。确认证券代码、财报年度和分析截止日。历史回测仅使用截止日前公开的信息，先核对公告原件和更正记录。采集接口是当前快照，不能直接当作历史时点数据。

1. 优先使用已有原始 JSON。需要实时采集时使用仓库虚拟环境，数据保存在 `output/<股票代码>/<年度>/`。凭据从本地配置读取。报告中仅记录数据来源、采集时间、报告期和披露期。
2. 运行 `scripts/evaluate_rules.py` 生成 32 条记录及已观察得分。原始 JSON、执行结果和附注复核记录分别留档。核对缺失字段、单位、合并报表口径、同期同行样本及同年度冲突。
3. 从交易所或巨潮资讯定位同年度完整公告，记录 URL、版本和页码。按规则逐条补证。对于口径不适用或证据不足，使用 SKIP。对于 5.8，核对非经营性占用章节真实选项和上下文。仅匹配关键词不能确认事件。
4. 将人工判定与页码记录保存为复核 JSON。重新运行评分命令合并结果。校验门槛、组合加分、得分与覆盖率。
5. 按 [ChatGPT 导师工作流](../../../CHATGPT-TUTOR.md) 准备交接，向用户展示可核对的证据、指标解释和待查清单。

