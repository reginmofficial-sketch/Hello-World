import yfinance as yf
import pandas as pd
import ta

def verify_data():
    ticker_symbol = "SPY"
    print(f"Fetching 1h data for {ticker_symbol}...")
    
    # Fetch 1h data (last 7 days is usually the limit for 1h on free tier, or 730 days max depending on provider)
    # yfinance allows period="2y" for interval="1h"
    ticker = yf.Ticker(ticker_symbol)
    df = ticker.history(period="5d", interval="1h")
    
    print("\n--- Columns Available in History ---")
    print(df.columns.tolist())
    
    print("\n--- Sample Data (Head) ---")
    print(df.head())
    
    print("\n--- Ticker Info Keys (Snapshot Data) ---")
    info = ticker.info
    # Check for specific keys user asked about
    keys_to_check = ['bid', 'ask', 'bidSize', 'askSize', 'previousClose', 'open', 'dayLow', 'dayHigh', 'volume']
    found_keys = {k: info.get(k) for k in keys_to_check}
    print(found_keys)
    
    print("\n--- Calculating Indicators ---")
    if not df.empty:
        # EMA
        df['EMA_9'] = ta.trend.ema_indicator(df['Close'], window=9)
        df['EMA_21'] = ta.trend.ema_indicator(df['Close'], window=21)
        
        # RSI
        df['RSI_14'] = ta.momentum.rsi(df['Close'], window=14)
        
        # VWAP
        # VWAP needs to be calculated manually or via library. ta library uses volume_weighted_average_price
        df['VWAP'] = ta.volume.volume_weighted_average_price(high=df['High'], low=df['Low'], close=df['Close'], volume=df['Volume'], window=14) 
        # Note: Standard VWAP is usually usually anchored to the start of the day. 
        # The ta library VWAP is rolling. We might need to implement a daily anchored VWAP for "real" VWAP.
        # Let's simple try a rolling calculation for "real-time" estimation or custom implementation.
        
        # Custom Anchored VWAP (per day)
        df['Cum_Vol'] = df.groupby(df.index.date)['Volume'].cumsum()
        df['Cum_Vol_Price'] = df.groupby(df.index.date).apply(lambda x: (x['Close'] * x['Volume']).cumsum()).reset_index(level=0, drop=True)
        # Note: Pandas groupby apply might mess up index. Let's stick to simple calculation associated with index.
        # Re-calc for simplicity:
        df['PV'] = df['Close'] * df['Volume']
        df['VWAP_Anchored'] = df.groupby(df.index.date)['PV'].cumsum() / df.groupby(df.index.date)['Volume'].cumsum()
        
        
        print(df[['Close', 'EMA_9', 'EMA_21', 'RSI_14', 'VWAP_Anchored']].tail().to_string())
        
if __name__ == "__main__":
    verify_data()
