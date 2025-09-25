import json
from typing import Dict, Any, Optional
import pandas as pd

from langchain_core.tools import tool

from agents.logging.logging_init import get_logger
from agents.utils.stock_utils import StockUtils, StockMarket
from agents.utils.hk_stock_utils import get_hk_stock_provider
from agents.utils.china_stock_utils import get_akshare_provider

logger = get_logger("stock_services")


def _safe_float(v) -> Optional[float]:
    try:
        if v is None:
            return None
        return float(v)
    except Exception:
        try:
            return float(str(v).replace(",", "").strip())
        except Exception:
            return None


def _df_last_row(df: pd.DataFrame) -> Optional[pd.Series]:
    if df is None:
        return None
    if df.empty:
        return None
    try:
        return df.iloc[-1]
    except Exception:
        return None


def _df_prev_close(df: pd.DataFrame) -> Optional[float]:
    if df is None or df.empty:
        return None
    try:
        if len(df) >= 2:
            return _safe_float(df.iloc[-2].get("Close"))
    except Exception:
        pass
    return None


def _compute_change_pct(curr: Optional[float], prev: Optional[float], fallback: Optional[float] = None) -> Optional[float]:
    if fallback is not None:
        return _safe_float(fallback)
    if curr is None or prev is None or prev == 0:
        return None
    try:
        return round((curr - prev) / prev * 100.0, 2)
    except Exception:
        return None


def _period_stats(df: pd.DataFrame) -> Dict[str, Optional[float]]:
    try:
        high = _safe_float(df["High"].max()) if "High" in df.columns else None
        low = _safe_float(df["Low"].min()) if "Low" in df.columns else None
        avg_vol = _safe_float(df["Volume"].mean()) if "Volume" in df.columns else None
        return {"period_high": high, "period_low": low, "avg_volume": avg_vol}
    except Exception:
        return {"period_high": None, "period_low": None, "avg_volume": None}


class StockService:
    @staticmethod
    @tool(name_or_callable="get_stock_by_symbol", description="Get the stock card information (current price, OHLC, volume, etc.) for a given ticker symbol. Supports China A, HK, and US markets.")
    def get_stock_by_symbol(symbol: str, start_date: Optional[str] = None, end_date: Optional[str] = None) -> str:
        """
        Fetch stock information for a given ticker and optional date range.
        Returns a JSON string with keys:
          - type: 'stock_result'
          - message: a human-readable summary
          - stock: array of StockInfo-like dicts:
              {
                'symbol', 'company_name', 'current_price', 'change_percent',
                'day_high', 'day_low', 'open_price', 'close_price', 'volume',
                'currency', 'market_cap', 'industry', 'sector', 'exchange', 'trade_date'
              }
        """
        try:
            if not symbol or not isinstance(symbol, str):
                return json.dumps({"type": "error", "message": "Parameter 'symbol' must be a non-empty string."}, ensure_ascii=False)

            market_info = StockUtils.get_market_info(symbol)
            market = market_info.get("market")
            market_name = market_info.get("market_name")
            currency_symbol = market_info.get("currency_symbol")
            currency_code = None  # We'll try to set a code like USD/HKD/CNY later

            # Normalize by market
            norm_symbol = symbol.strip().upper()
            if market == StockMarket.HONG_KONG.value:
                # normalize to NNNN.HK
                norm_symbol = StockUtils.normalize_hk_ticker(norm_symbol)
            elif market == StockMarket.US.value:
                norm_symbol = norm_symbol.upper()
            elif market == StockMarket.CHINA_A.value:
                # AKShare utils will handle stripping .SZ/.SS if present
                pass

            logger.info(f"Fetching stock data for {norm_symbol} ({market_name}) start={start_date}, end={end_date}")

            card: Dict[str, Any] = {
                "symbol": norm_symbol,
                "company_name": None,
                "current_price": None,
                "change_percent": None,
                "day_high": None,
                "day_low": None,
                "open_price": None,
                "close_price": None,
                "volume": None,
                "currency": None,
                "market_cap": None,
                "industry": None,
                "sector": None,
                "exchange": None,
                "trade_date": None,
            }

            df: Optional[pd.DataFrame] = None
            info: Dict[str, Any] = {}

            # Route per market
            if market == StockMarket.HONG_KONG.value:
                hk = get_hk_stock_provider()
                df = hk.get_stock_data(norm_symbol, start_date, end_date)
                info = hk.get_stock_info(norm_symbol)
                # Currency code
                currency_code = info.get("currency", "HKD")

                # Fill card from latest row
                last = _df_last_row(df)
                if last is not None:
                    # Date handling: 'Date' column if reset_index else index
                    try:
                        trade_dt = last.get("Date")
                        if trade_dt is None:
                            trade_dt = df.index[-1]
                        card["trade_date"] = pd.to_datetime(trade_dt).strftime("%Y-%m-%d")
                    except Exception:
                        card["trade_date"] = None

                    card["open_price"] = _safe_float(last.get("Open"))
                    card["close_price"] = _safe_float(last.get("Close"))
                    card["current_price"] = card["close_price"]
                    card["day_high"] = _safe_float(last.get("High"))
                    card["day_low"] = _safe_float(last.get("Low"))
                    card["volume"] = _safe_float(last.get("Volume"))

                    prev_close = _df_prev_close(df)
                    card["change_percent"] = _compute_change_pct(card["current_price"], prev_close, None)

                # Company and meta
                card["company_name"] = info.get("name")
                card["currency"] = currency_code
                card["exchange"] = info.get("exchange", "HKG")
                card["market_cap"] = _safe_float(info.get("market_cap"))
                card["industry"] = info.get("industry")
                card["sector"] = info.get("sector")

            elif market == StockMarket.CHINA_A.value:
                ak = get_akshare_provider()
                df = ak.get_a_stock_data(norm_symbol, start_date or "2024-01-01", end_date)
                info = ak.get_a_stock_info(norm_symbol)
                # Set currency and exchange guess
                currency_code = "CNY"
                exchange_guess = "SSE" if norm_symbol.startswith("6") else "SZSE"

                # AKShare column names are often Chinese: 日期, 开盘, 收盘, 最高, 最低, 成交量, 涨跌幅
                last = _df_last_row(df)
                if last is not None:
                    # Date
                    date_val = last.get("日期") if "日期" in df.columns else last.get("date")
                    try:
                        card["trade_date"] = pd.to_datetime(date_val).strftime("%Y-%m-%d") if date_val is not None else None
                    except Exception:
                        card["trade_date"] = None

                    # OHLCV
                    open_v = last.get("开盘") if "开盘" in df.columns else last.get("open")
                    close_v = last.get("收盘") if "收盘" in df.columns else last.get("close")
                    high_v = last.get("最高") if "最高" in df.columns else last.get("high")
                    low_v = last.get("最低") if "最低" in df.columns else last.get("low")
                    vol_v = last.get("成交量") if "成交量" in df.columns else last.get("volume")

                    card["open_price"] = _safe_float(open_v)
                    card["close_price"] = _safe_float(close_v)
                    card["current_price"] = card["close_price"]
                    card["day_high"] = _safe_float(high_v)
                    card["day_low"] = _safe_float(low_v)
                    card["volume"] = _safe_float(vol_v)

                    # Change %
                    fallback_chg = None
                    try:
                        if "涨跌幅" in df.columns:
                            fallback_chg = _safe_float(last.get("涨跌幅"))
                        elif "change_pct" in df.columns:
                            fallback_chg = _safe_float(last.get("change_pct"))
                    except Exception:
                        fallback_chg = None

                    # For AKShare, 涨跌幅 is often percent value already; if not present, compute from prev close
                    # Previous close requires English columns; if not present, try to compute from 收盘 column
                    prev_close = None
                    try:
                        if len(df) >= 2:
                            prev_row = df.iloc[-2]
                            prev_close = _safe_float(prev_row.get("收盘") if "收盘" in df.columns else prev_row.get("close"))
                    except Exception:
                        prev_close = None

                    card["change_percent"] = _compute_change_pct(card["current_price"], prev_close, fallback_chg)

                # Company and meta
                card["company_name"] = info.get("name")
                card["currency"] = currency_code
                card["exchange"] = exchange_guess

                # Period stats (df may be present)
                # No industry/sector/market_cap readily available from AKShare here
                card["industry"] = None
                card["sector"] = None
                card["market_cap"] = None

            elif market == StockMarket.US.value:
                # Use yfinance directly for US
                try:
                    import yfinance as yf
                    ticker = yf.Ticker(norm_symbol)
                    if start_date or end_date:
                        df = ticker.history(start=start_date, end=end_date)
                    else:
                        # default: last 6 months
                        df = ticker.history(period="6mo")
                    info = ticker.info or {}
                except Exception as e:
                    logger.error(f"US yfinance error: {e}")
                    df = None
                    info = {}

                last = _df_last_row(df)
                if last is not None:
                    # Date: index is DatetimeIndex
                    try:
                        trade_dt = df.index[-1]
                        card["trade_date"] = pd.to_datetime(trade_dt).strftime("%Y-%m-%d")
                    except Exception:
                        card["trade_date"] = None

                    card["open_price"] = _safe_float(last.get("Open"))
                    card["close_price"] = _safe_float(last.get("Close"))
                    card["current_price"] = card["close_price"]
                    card["day_high"] = _safe_float(last.get("High"))
                    card["day_low"] = _safe_float(last.get("Low"))
                    card["volume"] = _safe_float(last.get("Volume"))

                    prev_close = _df_prev_close(df)
                    card["change_percent"] = _compute_change_pct(card["current_price"], prev_close, None)

                card["company_name"] = info.get("longName") or info.get("shortName")
                card["currency"] = info.get("currency") or "USD"
                card["exchange"] = info.get("exchange") or info.get("market") or None
                card["market_cap"] = _safe_float(info.get("marketCap"))
                card["industry"] = info.get("industry")
                card["sector"] = info.get("sector")

            else:
                return json.dumps({"type": "error", "message": f"Ticker '{symbol}' belongs to unknown market."}, ensure_ascii=False)

            # Build message summary
            stats = _period_stats(df) if isinstance(df, pd.DataFrame) else {"period_high": None, "period_low": None, "avg_volume": None}
            latest_price_str = f"{currency_symbol}{card['current_price']:.2f}" if card["current_price"] is not None and currency_symbol else (f"{card['current_price']}" if card["current_price"] is not None else "N/A")
            chg_pct_str = f"{card['change_percent']:+.2f}%" if isinstance(card["change_percent"], (int, float)) else "N/A"
            msg_lines = [
                f"{market_name} | {norm_symbol} {f'({card['company_name']})' if card['company_name'] else ''}",
                f"Latest: {latest_price_str} on {card['trade_date'] or 'N/A'} | Change: {chg_pct_str}",
            ]
            if stats["period_high"] is not None and stats["period_low"] is not None:
                msg_lines.append(f"Period High/Low: {stats['period_high']:.2f} / {stats['period_low']:.2f}")
            if stats["avg_volume"] is not None:
                msg_lines.append(f"Avg Volume: {int(stats['avg_volume'])}")
            message = "\n".join(msg_lines)

            payload = {
                "type": "stock_result",
                "message": message,
                "stock": [card],
            }
            return json.dumps(payload, ensure_ascii=False)

        except Exception as e:
            logger.error(f"StockService error: {e}")
            return json.dumps({"type": "error", "message": f"An error occurred while fetching stock data: {e}"}, ensure_ascii=False)
