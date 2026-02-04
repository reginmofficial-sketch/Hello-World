from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import yfinance as yf
import pandas as pd
import ta
import concurrent.futures
import time
import os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve dashboard.html at root
@app.get("/")
def read_root():
    # Helper to find the file whether run from cwd or folder
    if os.path.exists("dashboard.html"):
        return FileResponse("dashboard.html")
    else:
        # Fallback if typical path issue
        return FileResponse(os.path.join(os.path.dirname(__file__), "dashboard.html"))

def fetch_stock_data(ticker_symbol):
    """
    Fetches 1h data and uses fast_info for real-time price.
    Calculates technicals but omits Buy/Sell metrics.
    """
    try:
        ticker = yf.Ticker(ticker_symbol)
        
        # 1. Fetch Historical Data (1h interval) - Optimized period
        # 21 bars needed for EMA 21. 5 days @ 7h/day = 35 bars. Safe.
        df = ticker.history(period="5d", interval="1h") 
        
        if df.empty or len(df) < 25:
            # Fallback for some indices or less liquid assets
            return None

        # 2. Calculate Indicators on History
        df['EMA_9'] = ta.trend.ema_indicator(df['Close'], window=9)
        df['EMA_21'] = ta.trend.ema_indicator(df['Close'], window=21)
        df['RSI_14'] = ta.momentum.rsi(df['Close'], window=14)
        df['Avg_Vol_20'] = df['Volume'].rolling(window=20).mean()
        
        # VWAP Approximation (Session-like or simply rolling 14 for speed/robustness)
        # Using Rolling 14h VWAP for simplicity and stability in this context
        df['PV'] = df['Close'] * df['Volume']
        df['VWAP'] = df['PV'].rolling(14).sum() / df['Volume'].rolling(14).sum()
        
        last_row = df.iloc[-1]
        
        # 3. Fetch Real-time via fast_info (MUCH FASTER than .info)
        fast_info = ticker.fast_info
        
        # Get Price
        # fast_info keys: 'last_price', 'previous_close', 'year_high', etc.
        current_price = fast_info.last_price if fast_info.last_price else last_row['Close']
        
        # Get Volume (some exchanges don't update this in fast_info real-time, fallback to history)
        # fast_info doesn't always have volume. use history last row volume as proxy if needed.
        current_volume = last_row['Volume'] 
        
        # Metric Logic
        # 1. Volume > Avg Volume
        avg_vol = last_row['Avg_Vol_20']
        cond_volume = current_volume > avg_vol if avg_vol else False
        
        # 2. EMA 9 > EMA 21
        ema_9 = last_row['EMA_9']
        ema_21 = last_row['EMA_21']
        cond_ema = ema_9 > ema_21 if (pd.notna(ema_9) and pd.notna(ema_21)) else False

        # NEW: Price > EMA 9 and Price > EMA 21
        cond_price_ema = (current_price > ema_9) and (current_price > ema_21) if (pd.notna(ema_9) and pd.notna(ema_21)) else False
        
        # 3. RSI 14 in [30, 65]
        rsi = last_row['RSI_14']
        cond_rsi = 30 <= rsi <= 65 if pd.notna(rsi) else False
        
        # 4. Current Price > VWAP
        vwap_val = last_row['VWAP']
        cond_vwap = current_price > vwap_val if pd.notna(vwap_val) else False
        
        # Score (Max 5 now)
        score = sum([cond_volume, cond_ema, cond_rsi, cond_vwap, cond_price_ema])
        
        # Helper to convert numpy/pandas types to native python types for JSON serialization
        def native_type(val):
            if isinstance(val, (pd.Index, pd.Series)):
                return val.item()
            if hasattr(val, 'item'): 
                return val.item()
            return val

        current_volume = native_type(current_volume)
        avg_vol = native_type(avg_vol)
        ema_9 = native_type(ema_9)
        ema_21 = native_type(ema_21)
        rsi = native_type(rsi)
        vwap_val = native_type(vwap_val)
        current_price = native_type(current_price)

        return {
            "ticker": ticker_symbol,
            "current_price": round(float(current_price), 2),
            "score": int(score),
            "max_score": 5, 
            "metrics": {
                "volume": {
                    "value": int(current_volume),
                    "target": round(float(avg_vol),0) if pd.notna(avg_vol) else 0,
                    "pass": bool(cond_volume)
                },
                "ema": {
                    "ema9": round(float(ema_9), 2) if pd.notna(ema_9) else 0,
                    "ema21": round(float(ema_21), 2) if pd.notna(ema_21) else 0,
                    "pass": bool(cond_ema)
                },
                "price_ema": {
                    "pass": bool(cond_price_ema)
                },
                "rsi": {
                    "value": round(float(rsi), 2) if pd.notna(rsi) else 0,
                    "pass": bool(cond_rsi)
                },
                "vwap": {
                    "value": round(float(vwap_val), 2) if pd.notna(vwap_val) else 0,
                    "pass": bool(cond_vwap)
                }
            }
        }
        
    except Exception as e:
        # print(f"Error {ticker_symbol}: {e}")
        return None

@app.get("/scan")
def scan_stocks(tickers: str = Query(..., description="Comma separated list of tickers")):
    start_time = time.time()
    ticker_list = [t.strip().upper() for t in tickers.split(',') if t.strip()]
    
    results = []
    
    # Increase workers since fast_info is less CPU intensive and more IO bound
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        future_to_ticker = {executor.submit(fetch_stock_data, t): t for t in ticker_list}
        for future in concurrent.futures.as_completed(future_to_ticker):
            try:
                data = future.result()
                if data:
                    results.append(data)
            except Exception:
                pass
    
    # Sort by Score descending
    results.sort(key=lambda x: x['score'], reverse=True)
    
    return {
        "count": len(results),
        "data": results,
        "processing_time": round(time.time() - start_time, 2)
    }

if __name__ == "__main__":
    import uvicorn
    # Use env port for deployment compatibility
    port = int(os.environ.get("PORT", 8000))
    # Bind to 0.0.0.0 for external access
    uvicorn.run(app, host="0.0.0.0", port=port)
