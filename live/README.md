# Premamulu Live (separate app, IQ Option candles)

This is a separate app from Premamulu. It has its own server, page, name, icon (with a green "LIVE" badge), settings and trade log. Premamulu itself is unchanged and still uses Twelve Data.

Premamulu Live gets **5-minute forex candles straight from IQ Option** (your practice account), so the prices match what you trade. It has no daily credit limit. It gives CALL/PUT signals for **5, 10 or 15 minutes**.

Use the switch at the top to choose a market:
* **Forex & commodities** (5-minute candles, **5 / 10 / 15 min** expiries, closed at weekends): EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, EUR/JPY, GBP/JPY, EUR/GBP, NZD/USD, AUD/JPY, plus **Gold (XAU/USD), Silver (XAG/USD), Brent oil (UKO/USD), WTI oil (USO/USD) and Platinum (XPT/USD)**.
* **OTC** (1-minute candles, **2 / 3 / 5 min** expiries, runs 24/7 including weekends): EUR/USD-OTC, GBP/USD-OTC, USD/JPY-OTC, EUR/JPY-OTC. IQ Option generates OTC prices itself, so expect few validated signals. The trading-hours filter does not apply to OTC.

Each market remembers its own pairs and expiry. The agents keep a separate live record for each market.

## Analysis
It uses everything Premamulu has, plus more strategies (52 in total):
* **Trend:** Supertrend (10,3) flip, Ichimoku cross outside the cloud, Parabolic SAR flip with the trend, Heikin-Ashi strong trend, EMA ribbon (8-55) pullback.
* **Oscillators:** Williams %R, Stochastic RSI, Money Flow Index (with IQ Option tick volume), Bollinger/Keltner squeeze breakout.
* **Price levels:** daily pivot S1/R1 rejection, Fibonacci 38.2-61.8% pullback, previous-day high/low rejection and breakout.
* **Multi-timeframe:** a 5m trigger confirmed by the 15m and 1h trend.
* **16 popular binary-option rules:** for example Connors RSI(2), Bollinger re-entry, Alligator, fractals and Awesome Oscillator.
* **12 OTC setups:** streak exhaustion/momentum, wick rejection, RSI(7), round numbers, spikes, fast Stochastic, EMA 5/13, double top/bottom, doji and engulfing after a run.

Every strategy and candle pattern must **prove itself on the pair's own recent history**, at the chosen expiry, before it can give a signal. The proof is stricter than in Premamulu, because more strategies are being tested.

Even a proven setup is skipped unless **two conditions** hold:
* the rest of the analysis backs it (at least 58% confidence), and
* the **15m and 1h trend agree** with it. This "Multi-timeframe confirm" setting is on by default.

The big top card shows **validated signals only**.

**No strategy can win every trade.** The goal is a measured edge above break-even, and skipping trading when none exists.

## Setup in Termux (one time)
1. Install **Termux from F-Droid**.
2. In Termux, run one line at a time:
   ```
   pkg update -y && pkg install -y python git
   pip install websocket-client requests
   git clone https://github.com/premkumarsmart5-hub/PAP99.git
   ```
3. In Android settings, set **Termux → Battery → Unrestricted**.

## Every time
```
cd ~/PAP99/live && bash start.sh
```
Enter your **practice account** email and password. The password is hidden while you type and is not saved. Then open **http://localhost:8080** in Chrome. The first time, use **⋮ → Install app**. To stop, press **CTRL + c** in Termux.

To try it without logging in (fake candles): `bash start.sh --demo-data`
To update: `cd ~/PAP99 && git pull`

## Safety and risks
* **Read-only:** the server has no code that can place trades. Your password goes only to IQ Option, over verified HTTPS, and only this phone can open the app.
* **Automated access:** IQ Option does not officially allow automated access, so use the **practice account only**.
* **2-step verification:** turn it off for that login, or the server cannot log in.

## AI agents
Premamulu Live runs three cooperating agents on every candle. Their status and a full **Agent log** are shown under "AI agents".
1. **Scanner agent:** checks each pair's data for missing candles and stale prices, and classifies the market regime: trending, ranging, mixed, very quiet, or a volatility spike (ATR more than 2.2x normal). It blocks signals when data is bad, during spikes, or when the market is too quiet to move before expiry.
2. **Analyst agent (prediction and learning):** runs all the analysis. Every approved signal is recorded automatically, and its result is checked at expiry from the real candles, whether or not you traded it. Each source's live results update its backtest win rate, using a Bayesian estimate where the backtest counts as 20 trades. After at least 5 live signals, a source that falls below break-even is **suspended** for that pair and expiry. If a pair wins 1 or fewer of its last 6 signals, its model is **retrained** on the newest data.
3. **Orchestrator agent:** runs the cycle (scan → analyse → decide) and makes the final call. A signal must pass all of these:
   * the Scanner's checks
   * at least 58% confidence
   * multi-timeframe confirmation
   * no open signal already on that pair
   * no cooldown (the pair pauses for 3 candles after 2 losses in a row, or 6 candles on drift)
   * no suspended sources

   Every approval or rejection is explained in the Agent log.

## Automatic results and learning
* **My trades are marked automatically.** At expiry the app reads the real closing price and marks each signal WIN, LOSS or DRAW, with "· auto" shown next to it. This includes demo trades you log. The result is calculated from the candle close prices, so it can occasionally differ from IQ Option by a few points. Tap a result to correct it.
* **Every proven strategy is tested live.** On every candle, each proven strategy that fires is shadow-tested and graded at expiry, whether or not its signal was approved. This includes strategies that are suspended, so they can earn their way back.
* **Losing strategies are removed.** After at least 5 live tests, a strategy whose learned win rate falls below break-even is **REMOVED** for that pair and expiry. The learned win rate is the backtest blended with live results, with the backtest counted as 20 trades. The strategy is **RESTORED** automatically if its live results recover. Forex and OTC are learned separately for each pair and expiry.
* **Winning strategies count for more.** Win analytics and ranking use the learned win rates, not the backtest alone.
* **Where to see it:** "What the agents learned" lists each strategy's live record and its status (ACTIVE or REMOVED). The per-pair test list shows "REMOVED by learning".
