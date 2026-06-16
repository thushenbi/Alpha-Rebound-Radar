"""?指标计算模块

基于日线 DataFrame 计算均线、回撤、成交量变化等。
"""

from __future__ import annotations

import pandas as pd

import config


def compute_mas(df: pd.DataFrame) -> pd.DataFrame:
    """为 DataFrame 添加所有 MA 列。

    Parameters
    ----------
    df : pd.DataFrame
        需要包含 "Close" 列。

    Returns
    -------
    pd.DataFrame
        新增 MA5 / MA10 / MA20 / MA50 / MA200 列。
    """
    out = df.copy()
    for period in config.MA_PERIODS:
        col = f"MA{period}"
        out[col] = out["Close"].rolling(window=period).mean()
    return out


def compute_rolling_high(df: pd.DataFrame, period: int) -> pd.Series:
    """计算滚动 N 日最高价。

    Parameters
    ----------
    df : pd.DataFrame
        需要包含 "High" 列。
    period : int
        窗口天数。

    Returns
    -------
    pd.Series
    """
    return df["High"].rolling(window=period).max()


def drawdown_from_high(df: pd.DataFrame, period: int) -> pd.Series:
    """计算从滚动 N 日高点回撤的幅度。

    Formula: (Close - N日最高) / N日最高  × 100%

    Parameters
    ----------
    df : pd.DataFrame
        需要包含 "Close" 和 "High" 列。
    period : int
        窗口天数。

    Returns
    -------
    pd.Series
        正值表示高于高点（创新高），负值表示回撤。
        例如 -0.10 表示从 N 日高点下跌了 10%。
    """
    high_n = df["High"].rolling(window=period).max()
    return (df["Close"] - high_n) / high_n


def volume_ratio(df: pd.DataFrame, period: int = 20) -> pd.Series:
    """计算成交量相对于 N 日均量的比率。

    Returns
    -------
    pd.Series
        > 1 表示放量，< 1 表示缩量。
    """
    avg_vol = df["Volume"].rolling(window=period).mean()
    return df["Volume"] / avg_vol


def consecutive_volume_direction(df: pd.DataFrame, direction: str = "up", window: int = 5) -> pd.Series:
    """检查连续放量上涨或放量下跌的天数。

    方向 "up"：连续几天量比 > 1 且收盘 > 开盘
    方向 "down"：连续几天量比 > 1 且收盘 < 开盘
    """
    vol_ratio_s = volume_ratio(df)
    bar_dir = df["Close"] >= df["Open"] if direction == "up" else df["Close"] < df["Open"]
    condition = (vol_ratio_s > 1) & bar_dir
    return condition.rolling(window=window).sum()


def slope(series: pd.Series, period: int = 5) -> pd.Series:
    """简单线性回归斜率，用于判断均线方向。

    Returns
    -------
    pd.Series
        正值 = 均线向上，负值 = 均线向下。
    """
    return series.diff(periods=period) / period


def above_ma(df: pd.DataFrame, ma_col: str) -> pd.Series:
    """返回股价是否在均线上方。"""
    if ma_col not in df.columns:
        raise KeyError(f"未找到 {ma_col}，请先调用 compute_mas")
    return df["Close"] > df[ma_col]


def recent_ma_cross(df: pd.DataFrame, ma_col: str, lookback: int = 5) -> pd.Series:
    """检查最近 N 天内是否站上某条均线。

    Returns
    -------
    pd.Series
        True 表示最近 lookback 天内曾从下方穿越该均线上方。
    """
    if ma_col not in df.columns:
        raise KeyError(f"未找到 {ma_col}，请先调用 compute_mas")
    above = df["Close"] > df[ma_col]
    crossed = above & (~above.shift(1))
    return crossed.rolling(window=lookback).max().fillna(0).astype(bool)
