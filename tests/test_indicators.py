"""测试：指标计算模块"""

import pandas as pd
import numpy as np

from src.indicators import compute as ind


def _make_test_df() -> pd.DataFrame:
    dates = pd.date_range("2026-01-01", periods=60, freq="B")
    np.random.seed(42)
    close = 100 + np.cumsum(np.random.randn(60) * 2)
    high = close + np.abs(np.random.randn(60) * 1.5)
    low = close - np.abs(np.random.randn(60) * 1.5)
    open_ = low + np.random.rand(60) * (high - low)
    volume = np.random.randint(1_000_000, 10_000_000, size=60)
    return pd.DataFrame({
        "Open": open_, "High": high, "Low": low,
        "Close": close, "Volume": volume,
    }, index=dates)


def test_compute_mas():
    df = _make_test_df()
    result = ind.compute_mas(df)
    assert "MA5" in result.columns
    assert "MA20" in result.columns
    assert "MA200" in result.columns
    # 前 N-1 个值应为 NaN
    assert pd.isna(result["MA5"].iloc[3])
    assert not pd.isna(result["MA5"].iloc[4])


def test_drawdown_from_high():
    df = _make_test_df()
    dd = ind.drawdown_from_high(df, 20)
    # 回撤应该 <= 0（除非一直创新高）
    latest = dd.dropna().iloc[-1]
    assert latest <= 0.01  # 随机游走回撤不应太大


def test_volume_ratio():
    df = _make_test_df()
    vr = ind.volume_ratio(df, 20)
    assert vr.dropna().iloc[-1] > 0


def test_above_ma():
    df = _make_test_df()
    df = ind.compute_mas(df)
    above = ind.above_ma(df, "MA20")
    assert isinstance(above.iloc[-1], (bool, np.bool_))


def test_slope():
    df = _make_test_df()
    df = ind.compute_mas(df)
    s = ind.slope(df["MA20"], period=5)
    assert len(s) == len(df)
    assert pd.isna(s.iloc[:5]).all()  # diff period
