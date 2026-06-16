"""测试：信号引擎（不依赖网络，纯逻辑测试）"""

import pandas as pd
import numpy as np

from src.indicators import compute as ind
from src.signals import engine


def _make_ndx_df(trend: str = "flat") -> pd.DataFrame:
    """构造一个假的 NDX DataFrame。

    Parameters
    ----------
    trend : str
        "flat"  = 价格在均线上方震荡
        "down"  = 价格持续下跌
        "crash" = 价格大幅下跌
    """
    dates = pd.date_range("2026-01-01", periods=252, freq="B")
    np.random.seed(123)

    if trend == "flat":
        # 轻微上行趋势 + 小噪声，确保不会触发 danger
        close = 15000 + np.linspace(0, 500, 252) + np.cumsum(np.random.randn(252) * 15)
    elif trend == "down":
        close = 15000 - np.linspace(0, 1200, 252) + np.random.randn(252) * 20
    else:  # crash
        close = 15000 - np.linspace(0, 3000, 252) + np.random.randn(252) * 30

    high = close + np.abs(np.random.randn(252) * 50)
    low = close - np.abs(np.random.randn(252) * 50)
    open_ = low + np.random.rand(252) * (high - low)
    volume = np.random.randint(5_000_000, 50_000_000, size=252)

    return pd.DataFrame({
        "Open": open_, "High": high, "Low": low,
        "Close": close, "Volume": volume,
    }, index=dates)


def _make_stock_df(base: float = 200.0, dd_pct: float = -0.12) -> pd.DataFrame:
    """构造一只假股票，让它从高点明确回撤 dd_pct。"""
    dates = pd.date_range("2026-01-01", periods=252, freq="B")
    np.random.seed(456)

    # 前220天震荡上行，最后32天从高点下跌
    trend = np.zeros(252)
    trend[:220] = np.cumsum(np.random.randn(220) * 2)

    peak_idx = 220
    peak = base + trend[peak_idx - 1] if peak_idx > 0 else base
    drawdown_end = peak * (1 + dd_pct)  # dd_pct is negative

    # 从220天到252天下跌
    dd_steps = 252 - peak_idx
    trend[peak_idx:] = np.linspace(0, drawdown_end - peak, dd_steps)

    close = base + trend
    close = np.maximum(close, 1)
    high = close + np.abs(np.random.randn(252) * 3)
    low = close - np.abs(np.random.randn(252) * 3)
    open_ = low + np.random.rand(252) * (high - low)
    volume = np.random.randint(1_000_000, 20_000_000, size=252)

    return pd.DataFrame({
        "Open": open_, "High": high, "Low": low,
        "Close": close, "Volume": volume,
    }, index=dates)


def test_market_state_allowed():
    """NDX 震荡时应该返回 allowed 或 caution。"""
    df = _make_ndx_df("flat")
    state = engine.market_state(df)
    assert state["state"] in ("allowed", "caution")
    assert isinstance(state["ndx_20d_dd"], float)
    assert isinstance(state["ndx_above_ma50"], bool)


def test_market_state_crash():
    """NDX 大跌时应该返回 danger。"""
    df = _make_ndx_df("crash")
    state = engine.market_state(df)
    assert state["state"] == "danger"


def test_stock_snapshot():
    """确保 stock_snapshot 返回了必要字段。"""
    df_s = _make_stock_df(200.0, -0.12)
    df_n = _make_ndx_df("flat")
    snap = engine.stock_snapshot(df_s, df_n, "TEST")
    assert snap is not None
    assert snap["ticker"] == "TEST"
    assert snap["dd_20d"] is not None
    assert snap["dd_60d"] is not None
    assert snap["rel_dd_20d"] is not None


def test_classify_in_danger():
    """市场危险时，即使个股超跌也不应该发出买入信号。"""
    df_s = _make_stock_df(200.0, -0.25)  # 跌了25%
    df_n = _make_ndx_df("crash")
    snap = engine.stock_snapshot(df_s, df_n, "TEST")
    assert snap is not None
    market = engine.market_state(df_n)
    scored = engine.score_snapshot(snap, market)
    assert scored is not None
    signal = engine.classify(scored, market)
    assert signal == "none"


def test_score_range():
    """评分应该在 0 到 1 之间。"""
    df_s = _make_stock_df(200.0, -0.12)
    df_n = _make_ndx_df("flat")
    snap = engine.stock_snapshot(df_s, df_n, "TEST")
    assert snap is not None
    market = engine.market_state(df_n)
    scored = engine.score_snapshot(snap, market)
    assert scored is not None
    assert 0 <= scored["score"] <= 1.0
    assert "score_detail" in scored
