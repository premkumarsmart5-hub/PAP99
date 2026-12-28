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

## OTC pattern agent (algorithm fingerprint)
In OTC mode, a fourth agent analyses the price patterns of all OTC assets together. IQ Option's real OTC generator code is not visible to anyone, so the agent looks for the **statistical fingerprints** a generator leaves behind:
* **Momentum or mean reversion:** does an asset continue or reverse after a candle? After a big candle? After a 2-10 candle drift?
* **Streaks:** after 3-6 candles of the same colour, does the price continue or flip?
* **Clock bias:** do some minutes of the hour lean up or down?
* **Cross-asset links:** does one OTC asset's candle predict another's next move (lead-lag)?
* **Repeating shapes:** the 25 most similar past 6-candle shapes, and what came after them.
* **50-candle context:**
  * Shape match of the whole last 50 candles (ten 5-candle blocks plus the last 5 candles).
  * Price at the top or bottom of its 50-candle range: does it break out or bounce back?
  * After a strong 50-candle trend: does it continue or reverse?

  Every live prediction needs at least 50 closed candles, plus the newly closed one.

**Fingerprint:** for each asset it shows the lag-1 autocorrelation (marked as trending, mean-reverting or random-like), the average run length compared with randomness (about 2.0), the strongest minute bias, and the asset it most follows.

**How a pattern is proven:** each candidate is chosen on the older 70% of the history and **must beat break-even on the newest 30%**, at 99.5% confidence.
* **Independent outcomes:** only signals whose expiry windows do not overlap are counted. Overlapping trades share the same price path, and counting them would make a pattern look stronger than it is.
* **Shape patterns:** these must also pass a check on the older data first.
* **Testing:** in tests it found planted rules (mean reversion, one asset leading another), while giving 0 false patterns in 18 runs on random data.

**How it predicts:** proven patterns vote, with one vote per pattern type, weighted by their proven edge. A direction needs at least 70% agreement.
* **Combining with the other analysis:** the result joins the normal analysis. On its own it gives a signal with quality "P". When it agrees with a validated signal, the quality is "A+". When it disagrees, the result is a conflict and no trade.
* **Learning:** pattern signals go through the same live learning, so they are shadow-tested and removed if they stop working.

**Refresh:** it re-runs every 30 minutes, and on an expiry change.

**If it finds no proven pattern**, OTC is behaving like a fair random process at that moment, and it gives no pattern signals.

## Background alerts 24/7 (push notifications)
When the server starts, it also starts a **background watcher**. The watcher runs the same app code, with all strategies, agents and learning, inside Termux with no screen. It analyses every candle close 24/7, even with Chrome closed and the phone locked, and sends:
* **🟢 CALL / 🔴 PUT notifications** for every approved signal. Each shows the pair, the expiry, the IQ Option action ("tap HIGHER, expiry 14:35"), the "enter before" time, the confidence, the win analytics and the entry price. It vibrates and plays a sound.
* **✅ WIN / ❌ LOSS notifications** at expiry. The result is checked from the real candle close, and the notification shows the entry and expiry prices and the updated live record.

* **📊 Hourly status** (silent), so you know it is working even when it is quiet. It shows:
  * candles checked, signals sent, and wins and losses in the last hour;
  * how many strategies, candle patterns and fingerprint patterns are proven right now, and on which pairs;
  * the live record and the connection state;
  * if there were no signals, why (market closed, nothing beats break-even, or proven sources exist but nothing passed every check).

It follows the settings you choose in the app: market, pairs, expiry, payout and filters. Tap a notification to open the app.

**Set the payout to what IQ Option really pays** on your pairs (75-95%). The break-even win rate depends on it: 54.1% at 85% payout, 52.1% at 92%.

### One-time setup
1. Install the **Termux:API** app from F-Droid. Open it once and allow notifications.
2. In Termux:
   ```
   pkg install -y nodejs termux-api
   ```
3. In Android settings, set **Battery → Unrestricted** for both **Termux** and **Termux:API**.

### Use
Start as usual:
```
cd ~/PAP99/live && PORT=8099 bash start.sh
```
You should see "Background watcher started" and a "Premamulu Live is watching" notification. The app's setup screen shows "background alerts ON".

Keep Termux running in the background: you can close Chrome and lock the phone. To stop, press **CTRL + c**, or run `pkill -f server.py`. The watcher stops with the server.

To run without background alerts, use `bash start.sh --no-watch`.

## History length (why 20,000 candles)
To prove a small but real edge, for example 57% wins against a 54% break-even, at 99.5% confidence, the app needs roughly 2,000 or more independent test trades. With only 5,000 candles of history, real edges stayed "unproven". In backtests on data with weak but real edges, the combined analysis won 55-59%, but none of it could be proven.

Premamulu Live therefore downloads **20,000 candles per pair** from IQ Option:
* about 70 days of 5-minute forex;
* about 14 days of 1-minute OTC.

**Backtest results with 20,000 candles:**
* The AI proved real edges that it could not prove with 5,000 candles: 59% wins at about 38 signals a day, and 60% at about 49 a day.
* Pure random data still produced **0 false signals** in 15 runs.

The first download takes about 20 requests per pair, so give it a minute or two. Training runs in the background, at roughly 15 seconds per pair on a phone.

## Which strategies are in the app (and why)
At 85% payout a strategy needs **more than 54.1% wins** to break even. These are the live results from the background watcher on this phone:

| Strategy | Live trades | Win % | Net (stake units) | Status |
|---|---|---|---|---|
| Bollinger + EMA 200 | 52 | 61.5% | +7.2 | kept |
| Trendline + Fib | 102 | 43.1% | −20.6 | kept (your choice) |
| ZigZag | 296 | 41.9% | −66.6 | **removed** |
| ALMA + Chop | 151 | 51.7% | −6.7 | removed earlier |

**Removed:** ZigZag and the All 3 mode. ZigZag lost the most, over enough trades that it was not bad luck. All 3 only ran ZigZag, Trendline and Bollinger side by side, so it went too.

**Kept:**
* **Bollinger + EMA 200:** the only strategy that has made money live. 52 trades is still a small sample, so keep checking its record.
* **Trendline + Fib:** kept because you asked for it. Its live record is **below break-even** (43.1%, −20.6). Watch its record in the app, and use **🏆 Best strategy right now** to see when it is doing well.
* **RSI + BB snap-back:** too new to have live results yet. Check its live record and backtest after about 30 trades.
* **🎯 End Game (AI RSI Reversal):** new, no live results yet. Backtest it on your pairs before trading it.
* **🐊 Alligator + RSI 50:** new, 30-second candles with a 1-minute expiry. No live results yet. Run its backtest first.
* **🔺 Fractal + RSI 50:** new, from your video. 1-minute trades on every candle of a cycle. No live results yet; run its backtest first.
* **📦 Darvas Box breakout:** new, from your OTC video. 1-minute trades. No live results yet; run its backtest first.
* **Forex & commodities, OTC:** the general analysis modes, unchanged.

If ZigZag or All 3 was selected on the phone, the app switches to Bollinger + EMA 200 and says so in the log.

**Also removed:** Currency Strength Heat, Strength Pullback, Strength Exhaustion Reversal and MTF Trend-Pullback Heat Map (your choice). If one of them was selected on the phone, the app switches to 🌐 All strategies.

## 🏆 Best strategy right now (button)

Tap **🏆 Best strategy right now** (under the strategy buttons) to see which strategy, pair and expiry has the best **win probability now**. The best one comes first. Nothing changes until you tap **Switch**.

**What it does:**
1. It backtests every strategy on every pair:
   * Trendline + Fib;
   * Bollinger + EMA 200;
   * RSI + BB snap-back;
   * End Game, at every expiry (1, 2, 3 and 5 min);

   Pairs are the OTC pairs, plus forex when the forex market is open. Each strategy uses its own unchanged rules and your settings.
2. For each strategy, pair and expiry it measures three win rates:
   * **Time of day:** its past signals within 1 hour of the current time of day (UAE), on earlier days.
   * **Setup like now:** its past signals when that pair's 1-minute candles looked like they look now. This means trending or ranging over the last 30 candles, and high or low volatility over the last 14, compared with that pair's usual.
   * **Last 24 h:** its signals in the last 24 hours (its current form).
3. **Win probability now** is the average of these three. Small samples are pulled toward 50%, so a lucky 3 of 3 cannot come first.

**The results:**
* The best one is shown on top in a big card with its win probability now, a bar with the break-even mark in gold, and **Switch to this**. Switch opens that strategy watching only that pair at that expiry.
* Below it is the full list, ranked best first, each with its % and its own **Switch** button.
* ✓ means the result is above break-even even in the worst case, on 30 or more trades.
* If nothing is above break-even, it says so: waiting is then the better choice.

The first check downloads history for every pair, so it takes a minute or two. Later checks are faster. Check again when the hour or the market changes.

Past win rates are what the history shows, not a promise.

Test: `node live/tests/best_now_test.js`

## 🌐 All strategies (every strategy at once, each at its own best expiry)

So you don't miss a good signal from a strategy that isn't selected, this mode scans **Bollinger + EMA 200, RSI + BB
snap-back and End Game** at the same time on every selected pair. Each one uses its own unchanged rules and the settings
from its own mode.

- **Best expiry**: every 3 hours, and when the payout or a strategy setting changes, each strategy is backtested on each
  pair (closed 1-minute candles, about 2 weeks) at every expiry it supports. The expiry with the best worst-case win rate
  is kept, using only expiries with at least 20 results.
- **Signals**: checked on every closed 1-minute candle. A strategy alerts on a pair only when its best expiry there is
  **above break-even** at your payout. If several agree, the best backtest is shown and the others are listed. If two point
  opposite ways on the same candle: no trade. Entry is at the start of the next 1-minute candle.
- **Panel**: active signals, a strategy × pair table (best expiry, win rate, results), strategy on/off switches, live
  record by strategy, expiry and asset, signal history and CSV.
- **Notifications**: the background watcher follows this mode too and names the strategy and expiry in every alert.
- Not scanned: Trendline + Fib (5-second candles) and the AI Forex / OTC modes. A backtest is history, not a promise.
  Signals only. Test: `node live/tests/all_strategies_test.js`.

## 🤖 OTC AI signals mode (1-minute OTC candles, 2 / 3 / 5 / 10-minute expiries)

**Signals only.** Neither the engine nor the app can place a trade, and `tests/otc_ai_test.py` checks this on every run. There is no stake management and no martingale. The AI probability is the model's estimate, **not a proven win rate**.

### How it works
The engine (`live/otc_ai/`) runs inside `server.py`. It uses the server's **existing** read-only IQ Option connection and opens no connection of its own. It reads only OTC assets: EUR/USD, EUR/JPY, GBP/USD and USD/JPY OTC. Normal forex data is refused.

Every minute, about 2 seconds after a 1-minute candle closes on IQ Option's clock, it does the following for each asset:

1. **Data check.** It needs at least 200 candles. The data must be fresh (the newest candle closed at most 150 s ago), with no missing candle in the last 120 and no invalid OHLC. Otherwise: NO TRADE.
2. **Market regime.** One of: TRENDING_BULLISH, TRENDING_BEARISH, SIDEWAYS, HIGH_VOLATILITY or UNCERTAIN.
3. **Strategies allowed in that regime.** Trending allows A and C. Sideways allows B. High volatility and uncertain allow none.
   - **A, EMA trend pullback.**
     - CALL needs all of: EMA20 > EMA50; EMA50 rising; ADX > 20; RSI 50–68; a pullback to EMA20 within the last 3 candles; a bullish candle that closes above the previous high; price above EMA50.
     - PUT is the mirror image.
     - No trade if: ADX < 18; EMA20/50 crossed in the last 10 candles; or the candle range is above 3 ATR.
   - **B, Bollinger mean reversion.**
     - CALL needs all of: a touch of the lower band (20, 2); RSI below 30; Stochastic (5, 3, 3) crossing up below 20; a bullish rejection candle (lower wick at least 30% of the range); a close back inside the band; ADX below 22.
     - PUT is the mirror image (upper band, RSI above 70, Stochastic above 80).
   - **C, S/R breakout retest.**
     - The level is the high or low of the 30 candles before the breakout.
     - The breakout candle must close at least 0.15 ATR beyond the level.
     - Price must retest the level within 5 candles without closing back through it.
     - Then a confirmation candle, EMA20/50 in the trade's direction, and ADX above 18.
     - Rejected: false breakouts and abnormal breakout candles (range above 3 ATR).
4. **AI model.** There is one model per expiry: **OTC_AI_2M, OTC_AI_3M, OTC_AI_5M and OTC_AI_10M**.
   - Each gives a separate CALL probability and PUT probability, from 48 features: trend, momentum, volatility, candle shape, structure, strategy and regime flags, asset and time of day.
   - Probabilities are calibrated with Platt scaling.
5. **Decision.** The engine gives CALL or PUT only when all of these hold:
   - an allowed strategy confirms, and no two strategies disagree;
   - the model's probability for that side is at least **break-even 1/(1+payout) + safety margin**. The margin defaults to +5%; +3%, +5% and +8% are all tested.
   - the opposite side's probability is below that line;
   - the asset and expiry are not below break-even in past signals.

   Otherwise the decision is **NO TRADE**, with the reason. A signal is never forced.

### Signals and results
Each signal has these fields:

| Field | |
|---|---|
| ID | |
| Asset | |
| Direction | |
| Expiry | |
| Signal candle | |
| Entry time | the start of the next candle |
| Entry reference price | |
| CALL and PUT probability | |
| Threshold | |
| Regime | |
| Strategy | |
| Payout | |
| Model version | |

A signal goes through these steps:

1. GENERATED
2. PENDING_ENTRY (you have 15 s to enter)
3. ACTIVE
4. EXPIRED
5. Then one of:
   - **WIN**, **LOSS** or **TIE**: graded with the actual open of the entry candle and the close at expiry;
   - **EXPIRED_UNFILLED**: the candles needed to grade it are missing. This is never counted as a win or a loss.

The same asset, direction, expiry and candle can never give a second signal.

Notifications come from the server, only while 🤖 OTC AI is the selected mode. The Node background watcher is not used in this mode.

### Training, validation and rollback
- **History.** At start-up the engine stores up to 10,000 candles per asset in `otc_ai.db` (SQLite, all times UTC). It adds every new candle after that.
- **Walk-forward testing.** Models are tested chronologically, with an expanding window and 4 folds. Training rows whose outcome overlaps the test period are **purged**, followed by a 5-candle **embargo**. Each model is then calibrated on the newest 20% of its training data.
- **Validation gate.** A model is used only if all of these hold:
  - its out-of-sample Brier score is no worse than a constant guess;
  - its average prediction is within 3% of the real rate;
  - it is not worse than the current model on the newest period.

  If no model passes, that expiry says NO TRADE. That is the honest result, not a fault.
- **Versions.** Every version is kept. The previous production model becomes the **fallback**, and **Roll back** (Models tab) restores it. A model that fails to load also gives NO TRADE, and the error is shown.
- **Schedule.** Retraining runs daily at 03:00 UTC, and at first start when no model exists. You can also press **Train / validate now**.
- **Monitoring.** A daily check warns you (notification and app) when the last 50 signals of an expiry won more than 5% below break-even.
- **Trainer.** It uses XGBoost if the `xgboost` library is installed. Otherwise it uses a built-in XGBoost-style boosted-tree trainer in pure Python (numpy is used if present). Termux cannot install xgboost, so the phone uses the built-in trainer. No new install is needed.

### The app screen (choose 🤖 OTC AI signals)
- **Live:** regime, strategies A/B/C, and CALL %, PUT % and the decision with its reason for every expiry of every asset. Also the payout, break-even, safety-margin selector and engine health.
- **Signals:** every signal with its lifecycle status, entry and exit.
- **Performance:**
  - overall, by expiry, asset, strategy, regime and model version;
  - daily and weekly;
  - win rate, units, max drawdown and profit factor;
  - **AI probability vs actual result** (calibration).
- **Models:** the production version, out-of-sample Brier and log loss, top features, version history, and the train and roll-back buttons.
- **Backtest:** the walk-forward out-of-sample report at margins +3/+5/+8%, compared with strategies only (no AI). It is broken down by strategy, asset and regime, with calibration.

### Command line (Termux)
```
cd ~/PAP99/live
python3 tools/otc_ai_cli.py status
python3 tools/otc_ai_cli.py backtest --payout 85            # walk-forward report, saves nothing
python3 tools/otc_ai_cli.py backtest --payout 85 --expiry 300
python3 tools/otc_ai_cli.py train --payout 85               # promotes only validated models
python3 tools/otc_ai_cli.py rollback --expiry 300
```

### Settings
`live/otc_ai_config.json` is created at first start. Every parameter is in it, including:
- strategy periods and thresholds;
- regime limits;
- model size;
- margin, entry window and stale-data limit;
- retrain hour;
- history length.

Restart the server after editing it.

The payout comes from the app's payout setting. Set it to the payout IQ Option shows you; the engine does **not** read IQ Option's live payout.

### Files
| File | What it is |
|---|---|
| `otc_ai.db` | The database. Its tables: `market_candles`, `feature_snapshots`, `strategy_results`, `trading_signals`, `signal_outcomes`, `model_performance`, `model_versions` |
| `otc_ai_models/` | The models |
| `otc_ai.log` | The log, one JSON line per event |

All of them are git-ignored. With `--demo-data` the engine uses separate `_demo` files, so fake candles never mix with real data. Use `--no-ai` to start the server without the engine.

### Paper mode and limitations
- **Every signal is paper-tracked automatically** and graded from real quotes. Use the Performance tab for at least a few hundred signals before trusting anything.
- Fewer than about 300 graded signals is too few to judge.
- The built-in trainer is slower than XGBoost: the first training on a phone can take several minutes.
- OTC prices are generated by the broker, so a pattern found in the past can stop working at any time. The daily check and the validation gate catch this only after it shows in the results.

### Tests
`python3 tests/otc_ai_test.py` runs 101 checks, covering:
- strategies A, B and C with exact fixtures, and all five regimes;
- features with no look-ahead, labels and settlement;
- thresholds and every NO TRADE rule, and margins of 3, 5 and 8%;
- the metrics;
- booster save/load and calibration;
- the validation gate: noise is rejected, a real pattern is accepted;
- fallback and rollback, and model load failure;
- signal dedupe, refusal of non-OTC data, and database failure;
- stale data, missing data, invalid OHLC and connection drops;
- the full signal lifecycle;
- **no order execution**:
  - the engine touches only `candles()` and `server_now()`;
  - no buy, sell, place or order calls and no network imports in `otc_ai`;
  - the server sends only `get-candles`;
  - `IQClient` has no buy, sell or place methods.

## 🅰 🅱 🅲 OTC A / B / C modes (one strategy alone, 1-minute OTC candles, 2 / 3 / 5 / 10-minute expiry)

Each strategy of the OTC AI engine is also a separate mode, so you can choose one:

| Mode | Strategy | Rules |
|---|---|---|
| 🅰 OTC A | EMA trend pullback | As in the OTC AI section |
| 🅱 OTC B | Bollinger mean reversion | Strict, so signals are rare |
| 🅲 OTC C | S/R breakout retest | One signal per breakout |

- **When a signal comes.** A signal comes as soon as that strategy's own rules are met on a closed candle and the data check passes (fresh, no missing or invalid candles). The market must also not be in high volatility.
- **AI not required.** The AI model is **not** needed in these modes. Its probability is shown for information when a validated model exists. The 🤖 OTC AI mode is unchanged and still needs strategy + regime + AI.
- **Expiry.** Choose 2, 3, 5 or 10 min with the expiry buttons. Notifications come only for that expiry.
  - Every setup is still recorded (paper) at all four expiries, so you can compare them.
  - A setup is also recorded in the other A / B / C modes' records while you use another mode, silently.
- **Screens.**
  - **Live:** setup per pair and the reason when there is none.
  - **Signals:** all expiries; ★ marks your expiry.
  - **Performance:** your live record by expiry, asset, CALL/PUT, regime, day and week.
  - **Backtest:** the strategy alone on the stored OTC history at every expiry, with signals per day. It refreshes every 6 hours and when the payout changes.
- **Choosing.** Pick the expiry and strategy that do best in the backtest **and** in your live record. Fewer than 300 graded signals is too few to judge. History is not a promise.
- **Signals only.** Nothing is traded for you, and there is no martingale.

## 📦 Darvas Box breakout strategy mode (1-minute candles, 1-minute trades)

A separate mode, built from the IQ Option OTC video you sent ("Darvas box indicator… breakout"). Tap **📦 Darvas Box breakout**. Other strategies are not changed.

**Indicator:** Darvas Box. The green line is the box top and the red line is the box bottom.

**Signals:**

| | BUY ▲ | SELL ▼ |
|---|---|---|
| Signal | a 1-minute candle closes **above the box top** (first close outside) | a candle closes **below the box bottom** |
| Trade | at the start of the next candle, expiry 1 minute | same |

**Honest notes:**
* The video never shows the Darvas Box settings. The app uses the common period-5 Darvas Box (the usual TradingView formula), so its lines can differ slightly from IQ Option's.
* A box only counts once it is set, so nothing looks ahead.
* The trader enters during the breakout candle, by eye. The app waits for the candle to close.
* The speaker barely explains the rules. They claim "99% accuracy" from a handful of trades, which is not proof. Run the backtest on your own pairs first.

**Card:** BUY / SELL / WAIT with a countdown. It shows:
* the box top and bottom;
* whether the candle closed outside the box;
* a mini chart with the box lines;
* the real live win rate, shown from 100 trades.

**Panel:**
* A chart with the box and breakout arrows.
* The live record, also by asset, with CSV download.
* A backtest report: 1-min expiry, CALL vs PUT, both halves of the data, and the same signals with 2-min and 3-min expiry for comparison. It warns below 300 trades.

Test: `node live/tests/darvas_box_test.js`. Signals only: no auto-trading, constant stake, no martingale.

## 🔺 Fractal + RSI 50 strategy mode (1-minute candles, 1-minute trades)

A separate mode, built from the strategy video you sent (Pocket Option, AUD/NZD OTC). Tap **🔺 Fractal + RSI 50**. Other strategies are not changed.

**Indicators:**
* **Fractal**, period 2: a candle whose high (or low) beats the 2 candles on each side. A red fractal marks a swing high; a green fractal marks a swing low.
* **RSI**, period 5. Only the 50 line is used.

**Signals:**

| | BUY ▲ | SELL ▼ |
|---|---|---|
| Start | a green fractal, then RSI crosses above 50 | a red fractal, then RSI crosses below 50 |
| Each trade | at the start of the next 1-minute candle, 1-minute expiry | same |
| Repeat | a new trade at the start of every candle in the same direction (one card and one notification each) | same |

**When the cycle stops** (panel setting):
* **At the opposite fractal** (default): the video's final method. Losses do not stop the cycle.
* **At the first loss**: the video's first examples. The cycle still stops at the opposite fractal if that comes first.

**Honest notes:**
* A period-2 fractal is only known after the 2 candles that follow it have closed. The video marks fractals with hindsight. The app counts a fractal only once it is confirmed, so its signals can come later than the video's (no look-ahead).
* The video's "pattern recognition" re-entries are the speaker's own judgement and are not automated.
* The video's results came from a hand-counted session. Run the backtest on your own pairs before trading.

**Card:** BUY / SELL / WAIT with a countdown. It shows:
* whether this is a new cycle or which trade of the cycle it is;
* ticks for the fractal and the RSI;
* the RSI value;
* a mini chart with the confirmed fractals;
* the Setup bar (how many rules are met, not a win chance);
* the real live win rate, shown from 100 trades.

**Panel:**
* A chart with the fractals, RSI 5, the 50 line, and the candles a cycle trades (shaded).
* The live record: all trades, first trades of a cycle, and later trades, also by asset, with CSV download.
* A backtest report. It covers first versus later trades, both halves of the data, and the other stop method for comparison, and warns below 300 trades.

Test: `node live/tests/fractal_rsi_test.js`. Signals only: no auto-trading, constant stake, no martingale.

## 🐊 Alligator + RSI 50 strategy mode (30-second candles, 1-minute expiry)

A separate mode: tap **🐊 Alligator + RSI 50**. Other strategies are not changed.

**Chart setup:** IQ Option's own 30-second candles (the original strategy), expiry 2 candles = **1 minute**.
* Alligator **lips** = smoothed MA 3 of the close, shift 1. Alligator **jaws** = smoothed MA 10 of the close, shift 5.
* Teeth are not used. The close is used, not the median price.
* **RSI 10** (Wilder); only the 50 level counts.
* Shift means the line is drawn that many candles forward. So at the close of candle i, the lips are compared with the jaws from 4 candles earlier.

**Signals** (decided at the candle close):

| | CALL ▲ | PUT ▼ |
|---|---|---|
| Lines | lips cross from below to above the jaws on this candle | lips cross below the jaws |
| RSI side | RSI above 50 | RSI below 50 |
| RSI cross | RSI crossed 50 within the last 5 candles | same |

* **One signal per cross.** Enter at the **start of the next candle**.
* The card shows **LATE - SKIP** once the signal is older than 10 seconds (20 seconds with 1-minute candles).

**Card:**
* CALL / PUT / WAIT, with a countdown.
* Three ticks: lines crossed, RSI side, RSI crossed recently.
* The RSI value, and a small chart of price, lips and jaws.
* An animated **Setup** bar: how many of the 3 rules are met now. It is not a win chance.
* The **real win rate**: this phone's live results on that pair and expiry, for example "53% of 128". Below 100 results it says "not enough data".

**CONFIRMED and EARLY** (panel setting):
* **CONFIRMED** (default) uses closed candles only, and a signal never changes afterwards.
* **CONFIRMED + EARLY** also checks the candle still forming, 8 seconds before it closes (15 seconds with 1-minute candles). It shows an orange **EARLY - may disappear** badge.
* EARLY results are recorded **separately** from CONFIRMED.

**PAUSED:** if the last 100 results of CONFIRMED (or of EARLY) are below break-even, the card shows **PAUSED - below break-even** and no alert is sent.
* Signals are still recorded, so you can see when the record recovers.
* Break-even = 1 / (1 + payout): 54.1% at 85%, 52.1% at 92%. Set the payout in the settings.

**Candle size:** 30 seconds (original) or 1 minute. With 1-minute candles the expiry becomes **2 minutes**, which keeps the same 2-candle ratio. The panel says this is the adapted version.

**Prices:** IQ Option's own candles from your practice account, the same OTC and forex prices the broker shows. Candles are never invented. If the newest candle is old, the card says **No fresh data**.

**Learning and record:** every signal is kept with its pair, time, direction, mode (CONFIRMED / EARLY), expiry, entry, exit and result (win / loss / tie). The records are separate from the other strategies, and you can download them as CSV.

**Backtest:** the button in the panel runs the backtest on this phone's IQ Option history.
* Entry = open of the candle after the signal; result = close 2 candles later; equal price = tie.
* It shows signals, wins, losses, ties, win rate, break-even and profit per 1 unit, for the first and second half of the data.
* It warns below 300 signals.

**Backtest on a CSV file** (`time,open,high,low,close`, plain Python, no numpy or pandas needed):

```
python3 ~/PAP99/live/tools/alligator_backtest.py yourfile.csv --strategy alligator --hold 2 --payout 0.85
```

Test: `node live/tests/alligator_rsi_test.js`. It checks the app against the reference Python code, no look-ahead, one signal per cross, about 50% on random prices, and the backtest grading.

Signals only: nothing is traded for you, no martingale. A backtest is history, not a promise.

## 🎯 End Game strategy mode (AI RSI Reversal, 1-minute expiry by default)

**End Game** is its own button and runs **on its own**. When it is selected, only this strategy sends signals and notifications. It gives **signals only**: nothing is traded for you, there is no martingale and no stake management.

**Settings** (change them in the panel; **Defaults** puts them back):
* RSI period 14 on the close, oversold 30, overbought 70;
* minimum AI confidence 70%;
* 1-minute candles;
* expiry 1 minute by default (2, 3 or 5 min with the expiry buttons).

**HIGHER ▲** (everything on CLOSED candles, nothing from the candle still forming):
1. RSI was below 30 and crosses back above 30 on the closed candle.
2. That candle is a bullish reversal candle: a bullish engulfing, a hammer or a strong bullish rejection (long lower wick, close near the high).
3. It closes in the upper half of its range. Otherwise the candle contradicts the reversal.
4. The market is neither flat nor unstable. ATR 14 must be between 0.5× and 2.5× its usual level, and the candle's range must be under 4× ATR.
5. The AI confidence reaches the minimum.

**LOWER ▼** is the mirror image: RSI was above 70 and crosses back below 70, with a bearish engulfing, shooting star or strong bearish rejection candle.

A signal never comes just because RSI is below 30 or above 70.

**What the "AI" is:** a fixed, transparent scoring engine on the real IQ Option candles. No language model is used and no value is invented. The **AI confidence** is a checklist score out of 100:

| Part | Points | What it checks |
|---|---|---|
| RSI reversal | 25 | how deep RSI went, how fast it crossed back, how long it stayed in the zone |
| Candle confirmation | 25 | engulfing 25, hammer / shooting star 20, strong rejection 18 |
| Price action | 20 | closed beyond the previous candle's high (low); no new low (high) on the cross candle; selling (buying) pressure shrinking over the last 3 candles |
| Support / resistance | 15 | the move reached the lowest low (highest high) of the 60 candles before it |
| Market condition | 15 | volatility normal (0.7× to 1.6× usual) |

The confidence is **not** a chance of winning. The backtest has a **By AI confidence** table that shows whether higher scores really win more.

**Every closed candle gets one of four answers:**
* **HIGHER** or **LOWER:** all conditions are met.
* **WAIT:** no reversal setup yet (for example, RSI is still below 30).
* **NO TRADE:** RSI crossed back, but the setup was rejected. The reason is shown: no reversal candle, contradicting close, flat or unstable market, or confidence too low.

**Signal quality rules:**
* one signal per reversal (the cross candle);
* closed candles only, so nothing repaints;
* no signal with missing or late candles, or until 120 unbroken 1-minute candles exist;
* each signal shows a countdown while it is valid, then EXPIRED with WIN / LOSS.

**Entering a signal:** enter at the **start of the next 1-minute candle**, which is the entry reference. The result is the close at expiry.

**What the panel shows:**
* a chart with RSI; ▲▼ mark signals with their AI %, and × marks rejected setups;
* today's count and the live record, by expiry, asset and session;
* the signal history with the full explanation of each signal;
* a CSV download.

**The backtest** uses exactly the same rules and settings. Each signal is graded from the next candle's open. It shows:
* HIGHER and LOWER accuracy;
* results by expiry (1, 2, 3 and 5 min), by AI confidence, by asset and by session;
* why setups were rejected;
* an unseen check on the newest 30% of the history.

No win rate is promised. Check the backtest and the live record before trading it.

Test: `node live/tests/end_game_test.js`

## RSI + Bollinger snap-back strategy mode (5-minute expiry)

**RSI + Bollinger snap-back** is a separate button that runs **on its own**. When it is selected, only this strategy sends signals and notifications.

**Signals:** CALL / PUT on **closed** 1-minute candles, with a **5-minute expiry**. The strategy uses only RSI 14 on close (levels 30 / 70) and Bollinger Bands 20 / 2.5 on close.

**CALL ▲ (all must be true):**
1. A candle with RSI below 30 closes below the lower band. This is the extreme candle.
2. Within the next 5 candles, the first candle to close back above the lower band:
   * closes inside the bands, and
   * is bullish.

**PUT ▼** is the mirror image:
1. A candle with RSI above 70 closes above the upper band.
2. The first candle to close back below the upper band, within the next 5 candles:
   * closes inside the bands, and
   * is bearish.

**Entry and expiry:** the entry reference is the open of the next 1-minute candle, so enter right at its start. Expiry is 5 minutes.

**When there is no signal:**
* missing data;
* the same extreme already gave a signal;
* during the cooldown (5 candles by default, changeable in the panel);
* the confirmation never comes.

**How the rules are read** (the prompt does not fix these exactly):
* The confirmation is the **first** candle back inside after the extreme. If that candle has the wrong colour, or closes outside the other band, the setup is cancelled.
* If extreme candles follow each other, the event counts from the latest one.

**The panel shows:**
* a chart with the bands, RSI and the extreme candles boxed;
* every signal with:
  * the RSI value;
  * the upper / middle / lower band;
  * the extreme candle and the confirmation candle;
  * ACTIVE / EXPIRED with WIN / LOSS;
* the live record: CALL / PUT / overall win rate, per asset, per trading session, longest losing run and payout-adjusted net expectancy;
* a **backtest** with the same statistics, including a check on the newest 30% of history, plus CSV downloads.

Signals only. Nothing is traded for you, and there is no martingale. No win rate is promised: only the backtest and the live record show how it does.

Test: `node live/tests/rsi_bb_snapback_test.js`

## Bollinger + EMA 200 strategy mode (5-minute expiry)
The **Bollinger + EMA 200** button switches the app and the background watcher to this strategy. It uses **closed 1-minute candles** with a **5-minute expiry**, on each pair separately. It gives **signals only**: no auto-trading, no martingale and no stake management.

**Settings:** Bollinger Bands 20 / 2.0 on close, and EMA 200 on close. Nothing else is used.

**CALL ▲** needs all of these:
* the confirmation candle closes above EMA 200;
* the candle before it closed below the lower band;
* the confirmation candle closes back inside the bands (above the lower band);
* the confirmation candle is bullish.

**PUT ▼** is the mirror image: below EMA 200, the previous close above the upper band, back inside, and a bearish candle.

**Entry and expiry:**
* The entry reference is the **open of the next 1-minute candle**, so enter right at its start. The notification says by when.
* The expiry is 5 minutes after that.
* Results are graded from the real candles: entry at the next candle's open, exit at the close 5 minutes later.

**Filters:**
* closed candles only;
* no signal until EMA 200 has 200 candles;
* no signal with missing candles;
* never CALL and PUT at once;
* one signal per setup;
* a **cooldown** after each signal (default 5 candles, changeable in the panel).

**How the rules are read** (the prompt does not say exactly):
* "a subsequent candle" = the very next candle;
* "current price" = the confirmation candle's close;
* the standard deviation and EMA are calculated the way TradingView does.

**Signal details:** each signal shows the asset, CALL/PUT, time, entry reference, expiry, EMA 200, the three band values, the confirmation candle, and ACTIVE / EXPIRED (WIN / LOSS).

**Live record:** every live signal, wins and losses, is kept on the phone. It is shown by asset and by trading session, and can be downloaded as CSV.

**Backtest:** the same rules on history. It shows:
* totals, CALL, PUT, wins, losses and win %;
* results by asset and by session (Asia, London, London + New York, New York, late);
* the newest 30% as an unseen check;
* every signal, with a CSV download.

No win rate is promised: only the backtest on your own candles and practice-account results show how it does.

## Trendline + Fib strategy mode (price action)
The **Trendline + Fib** button switches the app and the background watcher to a price-action strategy. It works on **closed seconds-candles**: 5 s by default, with 10, 15, 30 or 60 s selectable. The **expiry** is separate: **30 sec** by default, with 1, 2, 3 or 5 min selectable, and it must be a whole number of candles. It runs on OTC pairs (and forex). It gives **signals only**: nothing is traded for you.

**Rules:**
* **Swing points** are confirmed after N candles on each side (non-repainting).
* **Structure:**
  * uptrend = higher highs and higher lows;
  * downtrend = lower highs and lower lows;
  * anything else = sideways, and no signal.
* **Trendline:** drawn through the last two swing lows (up) or highs (down). If a candle closes clearly through it, it is broken and there are no signals.
* **Fibonacci:** 0 / 23.6 / 38.2 / 50 / 61.8 / 100% of the latest completed swing.
* **Support/resistance zones:** swing prices grouped together, needing at least 2 reactions.
* **Candle confirmation** on the closed candle, in the trade direction:
  * engulfing;
  * rejection;
  * long-wick rejection;
  * strong close.

**HIGHER ▲** needs all of these (**LOWER ▼** is the mirror image):
* an uptrend;
* price touching the trendline or a Fibonacci level and closing back above it;
* a bullish confirmation candle;
* no decisive break in the last few candles;
* a score of at least 75.

**Score:** trendline 25 + Fibonacci 25 + support/resistance 25 + candle 25. Every signal lists its reasons. The score counts confluences; it is **not** a probability of winning.

**Duplicates:** one signal per setup, and one trade at a time per pair.

**Assumptions:** the reference video could not be watched, so values the written brief does not fix are configurable assumptions, under **Settings**:
* swing strength;
* touch tolerance;
* which Fibonacci levels count;
* zone width and number of reactions;
* wick and body sizes;
* how many candles the break check covers;
* the minimum trendline reactions.

**Money management** (fixed amount only, no martingale or recovery):
* fixed amount and maximum investment;
* maximum daily loss;
* maximum losses in a row;
* daily trade limit;
* **Stop / Resume trading**.

When a limit is reached, signals stop.

**Chart** in the panel:
* candles;
* the trendline (blue up, pink down) and Fibonacci levels (yellow, dashed);
* support (green) and resistance (red) zones;
* ▲▼ signal markers and ✓ ✗ results;
* the entry price with the seconds left.

Each overlay can be switched off.

**Backtest:** the same rules as live, optionally on every candle timeframe. The report also has a **By expiry** table: the same candles tested at 30 sec, 1 min, 2 min, 3 min and 5 min expiry, so you can compare them directly. Results are shown:
* overall, and for the older 70% versus the newest 30% of the history;
* by asset, timeframe, market condition, direction, score and payout.

Each result includes wins, losses, win %, P/L, the longest losing run and the maximum drawdown. The test includes an entry delay (default 2 s: the next candle's open price).

**Limitations:**
* The payout is the value you set (this connection only reads candles).
* Live grading uses the signal candle's close as entry.
* A 30-second trade leaves only a few seconds to enter after the notification.
* Results on history never guarantee future wins: forward-test on the practice account.

## Notifications
### Notifications checklist
* **"Signals sent as notifications"** shows whether the background watcher is running, what it is watching, its last check, and **today's signal count**.
* **"Send a test notification"** checks that Android shows notifications. If nothing appears, go to Android settings → Apps → Termux:API → Notifications and allow them.

### Notifications ON / OFF
The **🔔 Notifications ON / 🔕 OFF** button under the expiry buttons controls the background alerts. When it is **OFF**:
* the watcher keeps analysing and learning, but sends no notifications;
* signals still appear in the app, including "Signals sent as notifications".

Tap it again to turn the alerts back on. The watcher follows the switch within 30 seconds.

### Result panels
"Find best expiry" and "Backtest" each have **Minimize** and **✕ Close** buttons. A minimized panel stays minimized while the screen refreshes.
