"""?报告输出模块

生成每日监控报告。
"""

from __future__ import annotations

from datetime import datetime


def generate(
    snapshots: list[dict],
    market: dict,
) -> str:
    """生成完整的每日监控报告文本。

    Parameters
    ----------
    snapshots : list[dict]
        每只股票的 snapshot（包含评分和分类）。
    market : dict
        市场状态。

    Returns
    -------
    str
        格式化后的报告文本。
    """
    today = datetime.now().strftime("%Y-%m-%d")
    lines: list[str] = []

    # ====== 标题 ======
    lines.append("=" * 68)
    lines.append("   Alpha Rebound Radar — 每日监控报告")
    lines.append(f"   日期: {today}")
    lines.append("=" * 68)
    lines.append("")

    # ====== 市场状态 ======
    state_icons = {"allowed": "🟢 允许", "caution": "🟡 谨慎", "danger": "🔴 禁止"}
    state_label = state_icons.get(market["state"], market["state"])

    lines.append("━" * 68)
    lines.append(" 市场环境过滤")
    lines.append("━" * 68)
    lines.append(f"   状态        : {state_label}")
    lines.append(f"   NDX 20日回撤: {market['ndx_20d_dd']:.2%}")
    lines.append(f"   NDX > MA50  : {'是' if market['ndx_above_ma50'] else '否'}")
    lines.append(f"   NDX > MA200 : {'是' if market['ndx_above_ma200'] else '否'}")
    if market.get("reasons"):
        for r in market["reasons"]:
            lines.append(f"   ⚠  {r}")
    lines.append("")

    # ====== 排序 ======
    valid = [s for s in snapshots if s is not None]
    # 按综合分降序
    valid.sort(key=lambda s: s.get("score", 0), reverse=True)

    # ====== 买入候选 ======
    buy = [s for s in valid if s.get("signal") == "buy_candidate"]
    lines.append("━" * 68)
    lines.append(f" 买入候选 ({len(buy)} 只)")
    lines.append("━" * 68)
    if buy:
        _print_table(lines, buy)
    else:
        lines.append("   (无)")
    lines.append("")

    # ====== 观察名单 ======
    watch = [s for s in valid if s.get("signal") == "watch"]
    lines.append("━" * 68)
    lines.append(f" 观察名单 ({len(watch)} 只)")
    lines.append("━" * 68)
    if watch:
        _print_table(lines, watch)
    else:
        lines.append("   (无)")
    lines.append("")

    # ====== 全量排名 ======
    lines.append("━" * 68)
    lines.append(f" 全量相对回撤排名 ({len(valid)} 只)")
    lines.append("━" * 68)
    _print_table(lines, valid)
    lines.append("")

    # ====== 说明 ======
    lines.append("━" * 68)
    lines.append(" 参数速查")
    lines.append("━" * 68)
    lines.append("   DD = 从N日高点回撤幅度（负值 = 下跌）")
    lines.append("   Rel = 个股回撤 - NDX 同期回撤（负值 = 相对超跌）")
    lines.append("   Score = 综合评分（越高越值得关注）")
    lines.append("   VR = 成交量比率（<1 缩量, >1 放量）")
    lines.append("   Signal: ★ = 买入候选, ○ = 观察, — = 不关注")
    lines.append("=" * 68)

    return "\n".join(lines)


def _print_table(lines: list[str], snapshots: list[dict]) -> None:
    """将 snapshot 列表格式化为表格追加到 lines。"""
    # 表头
    header = (
        f"{'Ticker':>6}  "
        f"{'Close':>8}  "
        f"{'DD20':>7}  "
        f"{'DD60':>7}  "
        f"{'NDX20':>7}  "
        f"{'Rel20':>7}  "
        f"{'MA50':>5}  "
        f"{'MA200':>6}  "
        f"{'VR':>6}  "
        f"{'Score':>6}  "
        f"{'Signal':>6}"
    )
    lines.append(header)
    lines.append("-" * 68)

    sig_icon = {"buy_candidate": "★", "watch": "○", "none": "—"}

    for s in snapshots:
        ticker = s.get("ticker", "?")
        close = f"{s.get('close', 0):.2f}" if s.get("close") else "N/A"
        dd20 = f"{s['dd_20d']:.1%}" if s.get("dd_20d") is not None else "  N/A"
        dd60 = f"{s['dd_60d']:.1%}" if s.get("dd_60d") is not None else "  N/A"
        ndx20 = f"{s['ndx_dd_20d']:.1%}" if s.get("ndx_dd_20d") is not None else "  N/A"
        rel20 = f"{s['rel_dd_20d']:.1%}" if s.get("rel_dd_20d") is not None else "  N/A"
        ma50 = "Y" if s.get("above_ma50") else ("N" if s.get("above_ma50") is False else "?")
        ma200 = "Y" if s.get("above_ma200") else ("N" if s.get("above_ma200") is False else "?")
        vr = f"{s['vol_ratio']:.2f}" if s.get("vol_ratio") else "N/A"
        sc = f"{s.get('score', 0):.3f}" if s.get("score") is not None else "N/A"
        sig = sig_icon.get(s.get("signal", "none"), "?")

        line = (
            f"{ticker:>6}  "
            f"{close:>8}  "
            f"{dd20:>7}  "
            f"{dd60:>7}  "
            f"{ndx20:>7}  "
            f"{rel20:>7}  "
            f"{ma50:>5}  "
            f"{ma200:>6}  "
            f"{vr:>6}  "
            f"{sc:>6}  "
            f"{sig:>6}"
        )
        lines.append(line)
