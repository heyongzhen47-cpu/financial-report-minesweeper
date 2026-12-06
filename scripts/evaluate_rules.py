"""Evaluate reproducible parts of the A-share checklist for one fiscal year."""
import argparse
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median


RULES = tuple(f"{layer}.{n}" for layer, count in enumerate((2, 6, 3, 5, 5, 9, 2))
              for n in range(1, count + 1))
WEIGHTS = ((0, 0), (2, 5), (3, 6), (2, 5), (3, 7), (1, 3), (1, 3))
BONUSES = {("3.2",): 10, ("2.3", "4.1"): 8, ("1.2", "3.1"): 6}
REVIEW = {
    "1.3": "年报运输费及收入可比口径",
    "2.3": "同期基准、实际利息及有息债务明细",
    "3.5": "应收账款坏账准备及同口径同行数据",
    "5.2": "核实控股股东及持股比例变动原因",
    "5.3": "财务总监离任记录",
    "5.4": "独立董事辞职记录",
    "5.5": "客户及供应商集中度和关联关系",
    "5.6": "跨行业收购记录",
    "5.9": "年报和监管公告中的处罚与立案证据",
    "6.2": "本期资本化与费用化研发金额",
}


def evaluate(data, year):
    """Missing or contradictory fields raise KeyError inside a rule."""
    if not isinstance(data, dict) or "error" in data or not 1900 <= year <= 9998:
        raise ValueError("Expected collector data and a valid fiscal year")

    def field(table, field_name, offset=0):
        end = f"{year - offset}1231"
        rows = [row for row in data.get(table, []) if row.get("end_date") == end]
        values = {row.get(field_name) for row in rows}
        if len(values) != 1 or None in values or "" in values:
            raise KeyError(f"{table}.{field_name} ({year - offset}) 缺失或存在冲突")
        return values.pop()

    def number(table, name, i=0):
        value = field(table, name, i)
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise KeyError(f"{table}.{name} 不是数值")
        result = Decimal(str(value))
        if not result.is_finite():
            raise KeyError(f"{table}.{name} 非有限数值")
        return result

    def ratio(numerator, denominator):
        if denominator <= 0:
            raise KeyError("分母必须为正")
        return numerator / denominator

    def growth(table, name, i=0):
        return 100 * (ratio(number(table, name, i), number(table, name, i + 1)) - 1)

    def thresholds(value, warn, fail):
        return "FAIL" if value > fail else "WARN" if value > warn else "PASS"

    results = {}

    def add(rule, check):
        try:
            status, evidence = check()
        except KeyError as exc:
            status, evidence = "SKIP", {"reason": exc.args[0]}
        results[rule] = {"status": status, "evidence": evidence}

    def audit():
        opinion = field("audit", "audit_result")
        standard = {"标准无保留意见", "标准无保留", "标准的无保留意见", "无保留意见"}
        if not isinstance(opinion, str) or not opinion.strip() or opinion.strip() in {"未知", "不适用", "--"}:
            raise KeyError("无有效审计意见")
        return ("PASS" if opinion.strip() in standard else "FAIL"), {"audit_result": opinion}

    def disclosure():
        raw = field("audit", "ann_date")
        try:
            if not isinstance(raw, str) or len(raw) != 8 or not raw.isascii() or not raw.isdecimal():
                raise ValueError
            published = date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))
            if published <= date(year, 12, 31):
                raise ValueError
        except ValueError as exc:
            raise KeyError("无有效披露日期") from exc
        deadline = date(year + 1, 4, 30)
        return ("FAIL" if published > deadline else "PASS"), {
            "announcement": published.isoformat(), "deadline": deadline.isoformat()}

    def gm(i=0):
        return number("indicators", "grossprofit_margin", i)

    def margin():
        change = gm() - gm(1)
        peers = {}
        for row in data.get("peers", {}).get("peers", []):
            value = row.get("grossprofit_margin")
            code = row.get("ts_code")
            if code and row.get("end_date") == f"{year}1231" and isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                value = Decimal(str(value))
                if value.is_finite():
                    peers.setdefault(code, set()).add(value)
        sample = {code: next(iter(values)) for code, values in peers.items() if len(values) == 1}
        gap = gm() - median(sample.values()) if sample else None
        above = gap is not None and gap > 15
        status = "FAIL" if above and abs(change) > 10 else "WARN" if above or abs(change) > 5 else "PASS"
        return status, {"change_pp": change, "peer_gap_pp": gap, "same_year_sample": sample}

    def triangle():
        gross = gm() - gm(1)
        ar = growth("balance", "accounts_receiv")
        revenue = growth("income", "revenue")
        payable = number("balance", "acct_payable") - number("balance", "acct_payable", 1)
        matches = sum((gross > 0, ar > revenue, payable < 0))
        return thresholds(matches, 1, 2), {"gross_change_pp": gross, "ar_growth_pct": ar,
                                            "revenue_growth_pct": revenue, "payable_change": payable}

    def revenue_share():
        shares = [100 * ratio(number("income", "oth_biz_income", i),
                              number("income", "revenue", i)) for i in range(2)]
        change = shares[0] - shares[1]
        status = "FAIL" if shares[0] > 15 or change > 10 else "WARN" if shares[0] > 5 and change > 3 else "PASS"
        return status, {"share_pct": shares[0], "change_pp": change}

    def expense_ratio():
        rates = [100 * ratio(sum(number("income", name, i) for name in
                                 ("sell_exp", "admin_exp", "fin_exp")),
                             number("income", "revenue", i)) for i in range(4)]
        drop = sum(rates[1:]) / 3 - rates[0]
        return thresholds(drop, 3, 5), {"expense_rate_pct": rates[0], "drop_pp": drop,
                                       "peer_comparison": "需要可比同行三费数据"}

    def impairment():
        losses = [sum(abs(number("income", name, i)) for name in
                      ("assets_impair_loss", "credit_impa_loss")) for i in range(2)]
        share = 100 * ratio(losses[0], abs(number("income", "n_income_attr_p")))
        change = 100 * (losses[0] / losses[1] - 1) if losses[1] > 0 else None
        if change is None and share <= 5 and losses[0] > 0:
            raise KeyError("上年减值为零，无法计算同比")
        return ("FAIL" if share > 5 else thresholds(change or 0, 50, 100)), {
            "loss_amount": losses[0], "profit_share_pct": share, "growth_pct": change}

    def cash(i=0):
        return number("cashflow", "n_cashflow_act", i)

    def profit(i=0):
        return number("income", "n_income_attr_p", i)

    def longest(flags):
        best = run = 0
        for flag in flags:
            run = run + 1 if flag else 0
            best = max(best, run)
        return best

    def investment():
        values = []
        for i in range(5):
            operating = cash(i)
            investing = number("cashflow", "n_cashflow_inv_act", i)
            values.append(-investing / operating if operating > 0 else Decimal(0))
        count = sum(value > Decimal("0.8") for value in values)
        status = "FAIL" if count >= 4 and longest(value > 1 for value in values) >= 3 else "WARN" if count >= 2 else "PASS"
        return status, {"net_investment_outflow_to_operating_cash": values}

    def cash_history(values, limit):
        flags = [value < limit for value in values]
        streak = longest(flags)
        status = "FAIL" if streak >= 3 else "WARN" if sum(flags) >= 2 else "PASS"
        return status, {"values_latest_first": values, "threshold": limit, "longest_streak": streak}

    def receivables():
        exposure = ratio(number("balance", "accounts_receiv"), number("income", "revenue"))
        ar = growth("balance", "accounts_receiv")
        rev = growth("income", "revenue")
        status = ("PASS" if exposure < Decimal("0.05") else
                  thresholds(ar / rev, Decimal("1.5"), 2) if rev > 0 else
                  "WARN" if ar > 0 else "PASS")
        return status, {"ar_share": exposure, "ar_growth_pct": ar, "revenue_growth_pct": rev}

    def inventory():
        turn, gross = growth("indicators", "inv_turn"), gm() - gm(1)
        status = "FAIL" if turn < -20 and gross > 3 else "WARN" if turn < -10 and gross > 0 else "PASS"
        return status, {"turnover_growth_pct": turn, "gross_margin_change_pp": gross}

    def construction():
        pairs = [(growth("balance", "cip", i), growth("balance", "fix_assets", i))
                 for i in range(3)]
        flags = [cip > 30 and fixed < cip / 2 for cip, fixed in pairs]
        status = "FAIL" if all(flags) else "WARN" if flags[0] else "PASS"
        return status, {"cip_and_fixed_asset_growth_pct": pairs}

    def deferred():
        amount = number("balance", "lt_amort_deferred_exp")
        share = ratio(amount, number("balance", "total_assets"))
        if share < Decimal("0.01"):
            return "PASS", {"asset_share": share}
        change = growth("balance", "lt_amort_deferred_exp")
        return thresholds(change, 50, 100), {"asset_share": share, "growth_pct": change}

    def sales_cash():
        values = [ratio(number("cashflow", "c_recp_prov_sg_act", i),
                        number("income", "revenue", i)) for i in range(2)]
        status = ("FAIL" if max(values) < Decimal("0.8") else
                  "WARN" if values[0] < Decimal("0.9") else "PASS")
        return status, {"unadjusted_ratio_latest_first": values}

    def assets():
        pairs = [(growth("balance", "total_assets", i), growth("income", "revenue", i),
                  growth("income", "n_income_attr_p", i)) for i in range(2)]
        if any(revenue <= 0 for _, revenue, _ in pairs):
            raise KeyError("营收增速非正，倍数阈值不适用")
        a, r, p = pairs[0]
        status = ("FAIL" if all(a > r * 3 and p > 0 for a, r, p in pairs) else
                  "WARN" if a > r * 2 and p > 0 else "PASS" if a <= r * Decimal("1.5") or p <= 0 else "SKIP")
        return status, {"assets_revenue_and_profit_growth_pct": pairs}

    def core_profit():
        revenue = number("income", "revenue")
        core = revenue - sum(number("income", name) for name in
                             ("oper_cost", "sell_exp", "admin_exp", "fin_exp"))
        difference = 100 * ratio(abs(core - profit()), abs(profit()))
        return thresholds(difference, 20, 40), {"core_profit": core, "parent_net_profit": profit(),
                                               "divergence_pct": difference}

    def free_cash():
        values = [cash(i) - number("cashflow", "c_pay_acq_const_fiolta", i) for i in range(3)]
        profits = [profit(i) for i in range(4)]
        flags = [p > 0 and p > prior and fcf < 0 for p, prior, fcf in zip(profits, profits[1:], values)]
        return thresholds(longest(flags), 1, 2), {"operating_cash_less_capex": values, "profits": profits}

    def auditor_changes():
        names = [field("audit", "audit_agency", i).strip() for i in range(3)]
        if not all(names):
            raise KeyError("缺少事务所名称")
        changes = sum(a != b for a, b in zip(names, names[1:]))
        return thresholds(changes, 0, 1), {"audit_agencies": names}

    def goodwill():
        share = 100 * ratio(number("balance", "goodwill"),
                            number("balance", "total_hldr_eqy_exc_min_int"))
        return thresholds(share, 20, 40), {"goodwill_to_parent_equity_pct": share}

    def other_receivables():
        share = 100 * ratio(number("balance", "oth_receiv"), number("balance", "total_assets"))
        try:
            change = growth("balance", "oth_receiv")
        except KeyError:
            change = None
        status = "FAIL" if share > 5 or change is not None and change > 50 else "WARN" if share > 3 or change is not None and change > 30 else "SKIP"
        return status, {"asset_share_pct": share, "growth_pct": change,
                        "review": "需核对年报非经营性资金占用，可能提高判定"}

    def industry():
        name = data.get("stock_info", {}).get("industry")
        if not isinstance(name, str) or not name.strip():
            raise KeyError("行业分类缺失")
        keywords = ("农业", "林业", "渔业", "牧业", "畜牧", "养殖", "种植", "饲料", "水产")
        return ("WARN" if any(word in name for word in keywords) else "PASS"), {"industry": name}

    checks = {
        "0.1": audit, "0.2": disclosure, "1.1": margin, "1.2": triangle,
        "1.4": revenue_share, "1.5": expense_ratio, "1.6": impairment,
        "2.1": investment, "2.2": lambda: cash_history([cash(i) for i in range(5)], 0),
        "3.1": receivables, "3.2": inventory, "3.3": construction, "3.4": deferred,
        "4.1": lambda: cash_history([ratio(cash(i), profit(i)) for i in range(5)], 1),
        "4.2": sales_cash, "4.3": assets, "4.4": core_profit, "4.5": free_cash,
        "5.1": auditor_changes, "5.7": goodwill, "5.8": other_receivables, "6.1": industry,
    }
    for rule in RULES:
        if rule in checks:
            add(rule, checks[rule])
        else:
            results[rule] = {"status": "SKIP", "evidence": {"review": REVIEW[rule]}}

    return {"rule_version": "1.1-codex.1", "year": year, "stock_info": data.get("stock_info", {}),
            "rules": results, "scoring": score_results(results)}


def score_results(results):
    scoring = score({rule: row["status"] for rule, row in results.items()})
    pending = [rule for rule in ("1.5", "5.8") if results[rule]["status"] != "SKIP"
               and "source" not in results[rule]["evidence"]]
    scoring["pending_supplemental_review"] = pending
    if pending and scoring["risk_level"] != "直接排除":
        scoring["risk_level"] = None
    return scoring


def score(statuses):
    if set(statuses) != set(RULES) or any(s not in {"PASS", "WARN", "FAIL", "SKIP"}
                                         for s in statuses.values()):
        raise ValueError("Expected exactly one valid status for each of the 32 rules")
    base = sum(WEIGHTS[int(rule[0])][status == "FAIL"] for rule, status in statuses.items()
               if status in {"WARN", "FAIL"})
    bonuses = {" + ".join(combo): value for combo, value in BONUSES.items()
               if all(statuses[rule] == "FAIL" for rule in combo)}
    points = base + sum(bonuses.values())
    band = ("直接排除" if "FAIL" in (statuses["0.1"], statuses["0.2"]) else
            "极高风险" if points >= 46 else "高风险" if points >= 26 else
            "中风险" if points >= 11 else "低风险")
    skipped = [rule for rule in RULES if statuses[rule] == "SKIP"]
    return {"base_points": base, "bonuses": bonuses, "observed_points": points,
            "risk_level": band if band == "直接排除" or not skipped else None,
            "observed_score_band": band if points or not skipped else None,
            "evaluated": len(RULES) - len(skipped), "skipped": skipped}


def apply_reviews(result, reviews):
    if not isinstance(reviews, dict):
        raise ValueError("Expected reviews indexed by rule ID")
    for rule, review in reviews.items():
        if rule not in RULES or not isinstance(review, dict):
            raise ValueError(f"Invalid review for {rule}")
        status, source = review.get("status"), review.get("source")
        if status not in ("PASS", "WARN", "FAIL", "SKIP") or not isinstance(source, str) or not source.strip():
            raise ValueError(f"Review for {rule} requires a valid status and a citation")
        local = result["rules"][rule]
        if local["status"] != "SKIP":
            levels = {"PASS": 0, "WARN": 1, "FAIL": 2}
            if rule not in {"1.5", "5.8"} or status not in levels or levels[status] < levels[local["status"]]:
                raise ValueError(f"Review cannot replace automated finding for {rule}")
        result["rules"][rule] = {"status": status, "evidence": {"source": source, "computed": local}}
    result["scoring"] = score_results(result["rules"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="UTF-8 JSON from minesweeper_data.py")
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reviews", type=Path, help="JSON with cited supplemental findings")
    args = parser.parse_args()
    try:
        data = json.loads(args.data.read_text(encoding="utf-8-sig"), parse_float=Decimal)
        result = evaluate(data, args.year)
        if args.reviews:
            reviews = json.loads(args.reviews.read_text(encoding="utf-8-sig"))
            apply_reviews(result, reviews)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n",
                           encoding="utf-8")


if __name__ == "__main__":
    main()

