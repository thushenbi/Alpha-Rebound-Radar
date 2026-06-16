"""?信号引擎

计算个股相对回撤排名、市场过滤、综合评分。
"""

from __future__ import annotations

import pandas as pd

import config
from src.indicators import compute as ind


# ---------------------------------------------------------------------------
# Market Filter
# ---------------------------------------------------------------------------

def market_state(df_ndx: pd.DataFrame) -> dict:
    """根据 NDX 当前的均线位置和回撤状态，判断市场环境。

    Returns
    -------
    dict
        {
            "state": "allowed" | "caution" | "danger",
            "ndx_20d_dd": float,
            "ndx_above_ma50": bool,
            "ndx_above_ma200": bool,
            "reasons": list[str],
        }
    """
    df = ind.compute_mas(df_ndx.copy())

    latest = df.iloc[-1]
    dd_20 = ind.drawdown_from_high(df, 20).iloc[-1]
    above_ma50 = bool(latest["Close"] > latest["MA50"]) if pd.notna(latest.get("MA50")) else True
    above_ma200 = bool(latest["Close"] > latest["MA200"]) if pd.notna(latest.get("MA200")) else True

    reasons: list[str] = []
    state = "allowed"

    if dd_20 < -config.MARKET_FILTER["ndx_20d_dd_danger"]:
        state = "danger"
        reasons.append(f"NDX 20日回撤 {dd_20:.1%} 超过危险线 {config.MARKET_FILTER['ndx_20d_dd_danger']:.0%}")
    elif dd_20 < -config.MARKET_FILTER["ndx_20d_dd_caution"]:
        state = "caution"
        reasons.append(f"NDX 20日回撤 {dd_20:.1%} 超过谨慎线 {config.MARKET_FILTER['ndx_20d_dd_caution']:.0%}")

    if not above_ma50:
        reasons.append("NDX 跌破 MA50")
        if state == "allowed":
            state = "caution"
    if not above_ma200:
        reasons.append("NDX 跌破 MA200")
        state = "danger"

    # 连续放量下跌检查
    cons_down = ind.consecutive_volume_direction(df, direction="down", window=5).iloc[-1]
    if cons_down >= 3:
        reasons.append(f"NDX 近5日有 {int(cons_down)} 日放量下跌")
        if state == "allowed":
            state = "caution"

    return {
        "state": state,
        "ndx_20d_dd": round(dd_20, 4),
        "ndx_above_ma50": above_ma50,
        "ndx_above_ma200": above_ma200,
        "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Individual Stock Relative Drawdown
# ---------------------------------------------------------------------------

def stock_snapshot(
    df_stock: pd.DataFrame,
    df_ndx: pd.DataFrame,
    ticker: str,
) -> dict | None:
    """提取单只股票当日的全部信号快照。

    Returns None if data is insufficient.
    """
    df_s = ind.compute_mas(df_stock.copy())
    df_n = ind.compute_mas(df_ndx.copy())

    if df_s.empty or df_n.empty:
        return None

    # 对齐日期：取两者共有且最后一条
    common_idx = df_s.index.intersection(df_n.index)
    if len(common_idx) == 0:
        return None
    latest = common_idx[-1]

    s = df_s.loc[latest]
    n = df_n.loc[latest]

    # ---- 个股回撤 ----
    dd_20 = ind.drawdown_from_high(df_s, 20).loc[latest] if latest in df_s.index else None
    dd_60 = ind.drawdown_from_high(df_s, 60).loc[latest] if latest in df_s.index else None

    # ---- NDX 同期回撤 ----
    ndx_dd_20 = ind.drawdown_from_high(df_n, 20).loc[latest] if latest in df_n.index else None
    ndx_dd_60 = ind.drawdown_from_high(df_n, 60).loc[latest] if latest in df_n.index else None

    # ---- 相对回撤 ----
    rel_dd_20 = (dd_20 - ndx_dd_20) if (dd_20 is not None and ndx_dd_20 is not None) else None
    rel_dd_60 = (dd_60 - ndx_dd_60) if (dd_60 is not None and ndx_dd_60 is not None) else None

    # ---- 趋势 ----
    above_ma50 = bool(s["Close"] > s["MA50"]) if pd.notna(s.get("MA50")) else None
    above_ma200 = bool(s["Close"] > s["MA200"]) if pd.notna(s.get("MA200")) else None

    # 缩量/企稳信号
    vol_ratio = ind.volume_ratio(df_s).loc[latest] if latest in df_s.index else None
    # 近5天股价波动是否收窄（企稳信号）
    recent = df_s.loc[df_s.index <= latest].tail(5)
    range_pct = ((recent["High"] - recent["Low"]) / recent["Close"]).mean() if len(recent) >= 3 else None

    return {
        "ticker": ticker,
        "date": str(latest.date()),
        "close": round(float(s["Close"]), 2),
        "dd_20d": round(float(dd_20), 4) if dd_20 is not None else None,
        "dd_60d": round(float(dd_60), 4) if dd_60 is not None else None,
        "ndx_dd_20d": round(float(ndx_dd_20), 4) if ndx_dd_20 is not None else None,
        "ndx_dd_60d": round(float(ndx_dd_60), 4) if ndx_dd_60 is not None else None,
        "rel_dd_20d": round(float(rel_dd_20), 4) if rel_dd_20 is not None else None,
        "rel_dd_60d": round(float(rel_dd_60), 4) if rel_dd_60 is not None else None,
        "above_ma50": above_ma50,
        "above_ma200": above_ma200,
        "vol_ratio": round(float(vol_ratio), 2) if vol_ratio is not None else None,
        "recent_range_pct": round(float(range_pct), 4) if range_pct is not None else None,
    }


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def score_snapshot(snap: dict, market: dict) -> dict | None:
    """基于 snapshot 和市场状态给一只股票打分。

    满分 1.0。如果关键数据缺失，返回 None。
    """
    if snap is None:
        return None

    score = 0.0
    detail: dict[str, float] = {}

    # --- 个股回撤分 (0.35) ---
    dd = snap.get("dd_20d")
    if dd is not None:
        sweet_low, sweet_high = config.SWEET_SPOT["20d_high"]
        sweet_low = -sweet_high  # -0.15
        sweet_high = -sweet_low  # -0.05
        if dd <= sweet_low:
            # 跌超甜点区间下沿 — 跌太多，分反而低
            detail["drawdown"] = 0.5
        elif dd <= sweet_high:
            # 在甜点区间内线性插值（越靠近 sweet_high 越高分）
            t = (dd - sweet_low) / (sweet_high - sweet_low)
            detail["drawdown"] = 0.5 + 0.5 * t
        else:
            # 回撤不够大
            detail["drawdown"] = 0.0
    else:
        detail["drawdown"] = 0.0
    score += detail["drawdown"] * config.SCORE_WEIGHTS["drawdown"]

    # --- 相对回撤分 (0.30) ---
    rel = snap.get("rel_dd_20d")
    if rel is not None:
        threshold = config.RELATIVE_DD_THRESHOLD
        if rel <= -threshold:
            # 相对 NDX 超跌明显，满分
            detail["relative_dd"] = 1.0
        elif rel < 0:
            # 有点超跌但不够多
            detail["relative_dd"] = abs(rel) / threshold
        else:
            # 跑赢 NDX，不做反弹
            detail["relative_dd"] = 0.0
    else:
        detail["relative_dd"] = 0.0
    score += detail["relative_dd"] * config.SCORE_WEIGHTS["relative_dd"]

    # --- 趋势保护分 (0.20) ---
    trend = 0.0
    if snap.get("above_ma200"):
        trend += 0.6
        if snap.get("above_ma50"):
            trend += 0.4
    elif snap.get("above_ma50"):
        trend += 0.3
    # 缩量（企稳信号）
    vr = snap.get("vol_ratio")
    if vr is not None and vr < 0.8:
        trend += 0.1
    detail["trend"] = min(trend, 1.0)
    score += detail["trend"] * config.SCORE_WEIGHTS["trend"]

    # --- 行业状态分 (0.10) ---
    # 简化为：市场状态越好，行业分越高
    state_map = {"danger": 0.0, "caution": 0.5, "allowed": 1.0}
    detail["sector"] = state_map.get(market.get("state", "caution"), 0.5)
    score += detail["sector"] * config.SCORE_WEIGHTS["sector"]

    # --- 事件风险分 (0.05，扣分项) ---
    # MVP 阶段没有接入财报日历，默认 0 扣分
    detail["event_risk"] = 1.0  # 1.0 = 无风险，0.0 = 高风险
    score += detail["event_risk"] * config.SCORE_WEIGHTS["event_risk"]

    snap["score"] = round(score, 4)
    snap["score_detail"] = detail
    return snap


# ---------------------------------------------------------------------------
# Signal Classification
# ---------------------------------------------------------------------------

def classify(snap: dict, market: dict) -> str:
    """根据快照和市场状态，给出信号分类。

    Returns
    -------
    str
        "buy_candidate" | "watch" | "none"
    """
    if snap is None or market["state"] == "danger":
        return "none"

    dd_20 = snap.get("dd_20d")
    rel_dd_20 = snap.get("rel_dd_20d")

    buy_conditions = 0

    # 条件1：20日回撤达到观察阈值
    if dd_20 is not None and dd_20 <= -config.DRAWDOWN_THRESHOLDS["20d_high"]:
        buy_conditions += 1

    # 条件2：相对 NDX 超跌
    if rel_dd_20 is not None and rel_dd_20 <= -config.RELATIVE_DD_THRESHOLD:
        buy_conditions += 1

    # 条件3：趋势保护
    if snap.get("above_ma200") or snap.get("above_ma50"):
        buy_conditions += 1

    # 条件4：市场环境允许
    if market["state"] in ("allowed", "caution"):
        buy_conditions += 1

    if buy_conditions >= 4:
        return "buy_candidate"
    elif buy_conditions >= 2:
        return "watch"
    return "none"
