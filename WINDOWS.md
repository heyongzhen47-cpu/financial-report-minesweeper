# Windows 本地运行

原项目的 Python 负责采集结构化数据和下载公告。规则参考文件定义阈值和证据口径。Codex 在仓库根目录使用项目级技能 `.agents/skills/financial-report-minesweeper/SKILL.md` 调度采集、计算、附注复核与报告制作。ChatGPT 根据报告和证据负责解释与教学。安装流程只需要 Python 3.11 或更新版本和 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

运行实时采集前，在本机用 `.env.example` 生成项目根目录下的 `.env`，填入 `TUSHARE_TOKEN`。账户需具备调用相关 Tushare 接口的权限。读取和计算已有 JSON 无需凭据。对历史年度要检查采集年数是否覆盖该年和必要对照期。

```powershell
$python = '.\.venv\Scripts\python.exe'
$folder = 'output/600519/2024'
New-Item -ItemType Directory -Force $folder | Out-Null
& $python -X utf8 scripts/minesweeper_data.py --stock-code 600519 --years 10 |
    Set-Content -Encoding utf8 "$folder/raw.json"
if ($LASTEXITCODE -eq 0) {
    & $python scripts/evaluate_rules.py "$folder/raw.json" --year 2024 --output "$folder/rules.json"
}
```

使用 `scripts/download_report.py --help` 查看公告下载参数。优先用交易所或巨潮资讯披露的同年度完整年报。PDF 复核保留页码和公告原件链接。将 `rules.json`、需引用的公告和 [导师指令](CHATGPT-TUTOR.md) 交给 ChatGPT。将附注复核保存为规则编号索引的 JSON 后，用 `--reviews 文件.json` 重跑评分。例 `{"5.9":{"status":"WARN","source":"公告 URL 或文件名，第 X 页，注明监管主体、事件和日期"}}`。

## 迁移与规则口径

- 上游参考文件实际列出 32 条，README 写 30，Claude 指令和参考文件导语部分写 28。已同步文本，保留 5.8 和 5.9。细化阈值优先采用参考文件，与 README 有冲突的以本页列出的计算口径为准。
- 本地程序执行 22 条规则的全部或部分计算，输出固定 32 条记录。另外 10 条留待复核。5.8 的定量结果仍需核对资金占用披露。1.5 仅算企业历史三费率，同行三费数据待补充。3.5 需获取同口径的应收账款坏账准备，周转率不能代替坏账计提比例。
- 0.2 取目标年度披露日期，4 月 30 日包含在期限内。空值、冲突及无有效日期记 SKIP。正式对照应核验实际年报公告日期。
- 1.1 只用同年度的同行记录并披露样本。采集器按同业证券代码取最多 20 家，样本便于重现，代表性仍需核对。历史年度可能没有同年同行样本。1.5 用当年前三个年度作历史比较。
- 2.1 仅把投资净流出纳入计算，近五年至少四年超过经营净流入的 80%，且连续三年超 100% 才 FAIL。2.2 和 4.1 取近五年，连续三年触发 FAIL，至少两年触发 WARN。数据间断不会拼接成连续年度。
- 4.2 使用未做增值税调整的销售收现与营收比，明确采用 0.9 和 0.8 阈值。4.5 采用经营净现金流减购建长期资产现金支出，以连续年度检查。4.4 的归母净利润包含税项及归属差异，计算结果应结合利润表解释。
- 缺失值保留为缺失，零分母和需要为正的负分母会跳过。评分保留权重、组合加分和门槛否决。存在未评估项时，报告仅给已观察得分，门槛确认 FAIL 时照常直接排除。

## 准确性验证

自动测试验证边界、跨年连续性、重复记录及评分。实盘对照使用冻结的原始数据和年报，选取正常经营、经营异常、监管处罚和已公开造假案例，优先用披露当期已有材料。以人工核对的逐条判定、分数、证据页码和统计口径为标准，在同一资料集上比较 Claude 与本版本的误报、漏报和缺证处理。通过单元测试只能说明已覆盖的计算符合本页约定。

