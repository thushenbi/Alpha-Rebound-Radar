"""Alpha Rebound Radar — 主入口

用法:
    python -m src.main              # 默认使用缓存，无缓存则从网络拉取
    python -m src.main --refresh    # 强制刷新数据
    python -m src.main --output report.txt  # 报告输出到文件
"""

from __future__ import annotations

import argparse

from src.data import fetcher
from src.signals import engine
from src.output import report


def main(refresh: bool = False) -> None:
    """运行一次完整的雷达扫描。"""
    print("=" * 68)
    print("   Alpha Rebound Radar")
    print("=" * 68)
    print()

    # 1. 获取数据
    print("[1/3] 获取数据 ...")
    all_data = fetcher.fetch_all(force_refresh=refresh)
    df_ndx = all_data.get("NDX")
    if df_ndx is None:
        df_ndx = all_data.get("QQQ")
    if df_ndx is None:
        print("[error] 无法获取 NDX 或 QQQ 数据，无法判断市场状态")
        return
    print(f"       已获取 {len(all_data)} 个标的  (NDX 最后交易日: {fetcher.last_trade_date(df_ndx).date()})")

    # 2. 市场过滤
    print("[2/3] 市场状态判断 ...")
    market = engine.market_state(df_ndx)
    print(f"       市场状态: {market['state']}")

    # 3. 逐只股票计算
    print("[3/3] 扫描个股 ...")
    snapshots: list[dict] = []
    for ticker in [t for t in all_data if t not in ("NDX", "QQQ", "SOXX", "SMH")]:
        snap = engine.stock_snapshot(all_data[ticker], df_ndx, ticker)
        if snap is None:
            continue
        scored = engine.score_snapshot(snap, market)
        if scored is None:
            continue
        scored["signal"] = engine.classify(scored, market)
        snapshots.append(scored)

    print(f"       已扫描 {len(snapshots)} 只个股")

    # 4. 生成报告
    text = report.generate(snapshots, market)
    print()
    print(text)

    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Alpha Rebound Radar")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存，重新从网络拉取数据")
    parser.add_argument("--output", type=str, default=None, help="报告输出文件路径")
    args = parser.parse_args()

    text = main(refresh=args.refresh)

    if args.output and text:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"\n[info] 报告已写入 {args.output}")
