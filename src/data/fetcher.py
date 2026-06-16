"""?数据获取模块

通过 yfinance 获取日线数据，支持本地缓存。
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import yfinance as yf

import config


def _cache_path(ticker: str) -> Path:
    """返回某个 ticker 的缓存文件路径。

    文件名全部小写（yfinance 对 NDX 用 ^NDX），
    但文件系统不能有 `^`，替换为 `_`。
    """
    safe_name = ticker.replace("^", "_").lower()
    return Path(config.CACHE_DIR) / f"{safe_name}.json"


def _load_cache(ticker: str) -> Optional[pd.DataFrame]:
    """从本地 JSON 缓存中加载数据。"""
    path = _cache_path(ticker)
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not raw.get("cached_at"):
        return None
    df = pd.DataFrame(raw["data"])
    df["Date"] = pd.to_datetime(df["Date"], utc=True).dt.tz_localize(None)
    df.set_index("Date", inplace=True)
    columns: dict[str, str] = raw.get("columns", {})
    if columns:
        df.rename(columns=columns, inplace=True)
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _save_cache(ticker: str, df: pd.DataFrame) -> None:
    """将 DataFrame 保存为本地 JSON 缓存。"""
    os.makedirs(config.CACHE_DIR, exist_ok=True)
    path = _cache_path(ticker)
    # 统一列名映射
    col_map: dict[str, str] = {}
    for yf_col, our_col in [
        ("Open", "Open"), ("High", "High"), ("Low", "Low"),
        ("Close", "Close"), ("Volume", "Volume"),
    ]:
        if yf_col in df.columns:
            col_map[yf_col] = our_col
    payload = {
        "cached_at": datetime.now().isoformat(),
        "ticker": ticker,
        "columns": col_map,
        "data": df.reset_index().to_dict(orient="records"),
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, default=str)


def fetch_one(ticker: str, period: str = "1y", force_refresh: bool = False) -> pd.DataFrame:
    """获取单只股票的日线数据（优先读缓存）。

    Parameters
    ----------
    ticker : str
        yfinance 格式的 ticker，如 "AAPL"、""^NDX""。
    period : str
        下载周期，默认 "1y"。
    force_refresh : bool
        是否跳过缓存强制刷新。

    Returns
    -------
    pd.DataFrame
        包含 Open / High / Low / Close / Volume 列。
    """
    if not force_refresh:
        cached = _load_cache(ticker)
        if cached is not None and not cached.empty:
            return cached

    tkr = yf.Ticker(ticker)
    df = tkr.history(period=period)

    if df.empty:
        raise ValueError(f"未获取到 {ticker} 的数据")

    # 标准化列名：yfinance 可能返回首字母大写
    rename_map: dict[str, str] = {}
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        if col in df.columns:
            rename_map[col] = col
        elif col.lower() in df.columns:
            rename_map[col.lower()] = col
        elif col.capitalize() in df.columns:
            rename_map[col.capitalize()] = col
    if rename_map:
        df.rename(columns={v: k for k, v in rename_map.items()}, inplace=True)

    # 保证必要的列存在
    required = ["Open", "High", "Low", "Close", "Volume"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{ticker} 缺少列: {missing}，实际列: {list(df.columns)}")

    _save_cache(ticker, df)
    return df


def fetch_all(force_refresh: bool = False) -> dict[str, pd.DataFrame]:
    """获取全部跟踪标的的日线数据（个股 + 基准）。

    Returns
    -------
    dict[str, pd.DataFrame]
        {"AAPL": df, ..., "NDX": df_ndx}
    """
    results: dict[str, pd.DataFrame] = {}

    # 基准指数
    for name, ticker in config.BENCHMARKS.items():
        try:
            results[name] = fetch_one(ticker, force_refresh=force_refresh)
        except Exception as exc:
            print(f"[warning] 获取基准 {name}({ticker}) 失败: {exc}")

    # 个股
    for ticker in config.ALL_TICKERS:
        try:
            results[ticker] = fetch_one(ticker, force_refresh=force_refresh)
        except Exception as exc:
            print(f"[warning] 获取 {ticker} 失败: {exc}")

    return results


def last_trade_date(df: pd.DataFrame) -> datetime:
    """返回 DataFrame 中最后一个交易日期（naive datetime）。"""
    if df.empty:
        raise ValueError("DataFrame 为空，无法获取最后交易日期")
    return df.index.max().to_pydatetime()
