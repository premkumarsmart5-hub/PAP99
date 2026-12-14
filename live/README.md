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

## All 3 strategies mode (ZigZag + Trendline + Fib + Bollinger + EMA 200)
The **⭐ All 3 strategies** button runs **ZigZag**, **Trendline + Fib** and **Bollinger + EMA 200** at the same time. They are **not combined**: each one runs separately, with its own candles, pairs and expiry, exactly as in its own mode. Whenever **any one** of them fires, you get its signal with its own expiry:
* ZigZag: 2 or 3 min;
* Trendline + Fib: 30 sec by default;
* Bollinger + EMA 200: 5 min.

**On the screen:**
* **Enter now:** every signal whose entry window is still open, **best first**. "Best" means a higher proven win rate on that pair: the backtest of that strategy, or else its live record once it has 5 or more results. Each new signal beeps.
* **Running:** signals waiting for expiry, with a countdown.
* **Strategies:** each one's candles, expiry, pairs, last check, today's wins and losses, live record and background-alert status.
* **Latest results:** the most recent results from all three.

**Settings:** each strategy keeps the pairs and expiry you set in its own mode. To change them, tap **Open …** on that strategy, change them there, then come back to All 3.

**Background notifications:** in All 3 mode the server runs **three background watchers**, one per strategy. Each sends its own notification titled with the strategy name, and its own WIN/LOSS result. They stop when you leave All 3 mode, and the normal single watcher takes over again.

**Records:** the All 3 records are kept separately from each strategy's own mode.

**Only what you select is on:**
* **All 3 selected:** you get signals from those three only.
* **One strategy selected** (for example ZigZag): you get that one only, and the other two are off at once. The background watcher restarts for the new choice. The "is watching · …" notification says what is now active.
* The **Signals sent as notifications** list shows only the selected strategy, or the three in All 3.

**Is it checking on time?** Each strategy shows **✓ up to date** when every pair's newest closed candle has been analysed:
* Trendline + Fib: every 5 seconds;
* ZigZag and Bollinger: every minute, a few seconds after the close.

If it shows **⚠ … behind**, the phone or the connection is slow.

The server fetches each pair and candle size from IQ Option **once per candle** and shares it with every strategy and watcher. The watcher line shows the number of requests per minute.

**Screen off:** Chrome pauses this page in the background, but the three background watchers keep checking and keep sending notifications.

## 🏆 Best strategy right now (button)

Tap **🏆 Best strategy right now** (under the strategy buttons) to find out which strategy and pair has done best at this moment. It changes nothing until you tap **Switch**.

**What it does:**
1. It backtests every strategy on every pair:
   * ZigZag (2 and 3 min);
   * Trendline + Fib;
   * Bollinger + EMA 200;
   * RSI + BB snap-back.

   Pairs are the OTC pairs, plus forex when the forex market is open. Each strategy uses its own unchanged rules and your settings.
2. For each strategy and pair, it measures two win rates:
   * **This time of day:** its past signals within 1 hour of the current time of day (UAE), on earlier days.
   * **Candle setup like now:** its past signals when that pair's 1-minute candles looked like they look now. This means trending or ranging over the last 30 candles, and high or low volatility over the last 14, compared with that pair's usual.
3. It ranks by the average of these two win rates. Small samples are pulled toward 50%, so a lucky 3 of 3 cannot come first.

**The results:**
* The best one is shown on top, with **Switch to this**. This opens that strategy watching only that pair at that expiry. For ZigZag, it also turns ZigZag Auto mode off, so that exactly this pair is watched. You can turn Auto back on in the ZigZag panel.
* ✓ means the result is above break-even even in the worst case, on 30 or more trades.
* If nothing is above break-even, it says so: waiting is then the better choice.

The first check downloads history for every pair, so it takes a minute or two. Later checks are faster. Check again when the hour or the market changes.

Past win rates are what the history shows, not a promise.

Test: `node live/tests/best_now_test.js`

## RSI + Bollinger snap-back strategy mode (5-minute expiry)

**RSI + Bollinger snap-back** is a separate button that runs **on its own**. It is not part of the All 3 mode. When it is selected, only this strategy sends signals and notifications.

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

## ZigZag strategy mode (third button)

### Auto mode (default): just tap the button
Tap **ZigZag strategy**. That is all:
1. **It picks the best pairs and settings itself** for OTC and for forex. For each market it searches the ZigZag % and cooldown, and which pairs and sessions to keep, on the older 70% of about 20,000 candles of history. It then checks that choice on the newest 30%, which it never saw. A market is used only if it beat break-even there on at least 40 trades.
2. **It gives signals only on those pairs**, in the app and as notifications.
3. **It learns from its own results.** Every signal is graded WIN/LOSS at expiry.
   * A pair that keeps losing live is **stopped for 24 hours**: at least 15 recent trades, and below break-even even in the best case.
   * If a market's live results fall below break-even, it **chooses again**.
   * It also re-checks every 6 hours, and whenever you change the expiry or payout.
4. **If nothing is profitable, it gives no signals** and says so. It waits rather than trading something that loses.

The 🤖 Auto mode card shows:
* what it is watching and why (the win % on unseen trades);
* the live record since its last choice;
* stopped pairs;
* **What it learned**.

**Check again now** re-checks immediately; **Turn off Auto** gives you the manual tools.

With the server running, the **background watcher** does the choosing and learning 24/7 and the app shows its choice (`auto.json`), so the app and the notifications always agree. All manual tools (settings, backtest, optimizer, pattern search, live results) are under **Advanced**.

The **ZigZag strategy** button switches the app, and the background watcher, to a single rule-based strategy on **closed 1-minute candles**:

| | HIGHER | LOWER |
|---|---|---|
| ZigZag (deviation %, confirmed swing) | upward | downward |
| Supertrend (ATR 10, multiplier 3) | bullish (green) | bearish (red) |
| Close vs SMA 14 | above | below |
| RSI 14 | above 50 | below 50 |
| Latest candle | bullish | bearish |

**How signals work:**
* A signal needs **all 5** conditions. Otherwise the card shows **WAIT** with the score (for example "3/5").
* Each card shows the pair, the direction, the candle time, the entry price, RSI, SMA, the Supertrend and ZigZag directions, the suggested expiry (2 min by default, 3 min available) and a confidence score (conditions met out of 5).

**Settings and risk rules:**
* ZigZag deviation, cooldown between signals on a pair, and a maximum number of signals per day.
* No duplicate signal on the same candle, and no signal while indicator data is incomplete.
* No martingale. Signals are never guaranteed.
* **Daily report:** today's signals, wins, losses, win rate, loss rate and P/L (results are checked automatically at expiry).

**No look-ahead or repainting:** every value uses only candles up to the signal candle. The ZigZag direction changes only when a swing is confirmed by the deviation, and is never revised afterwards. This was tested: values at a past candle are identical whether computed with the full history or only with candles up to that candle.

**5% deviation:** on 1-minute forex a 5% ZigZag almost never confirms a swing. In tests on realistic 1-minute EUR/USD it confirmed 0 swings in 14 days, so it gives no signals. The app explains this on the card. **Use the backtest to compare deviations** (5% down to 0.05%).

**Backtest** (button in the ZigZag panel), on about 20,000 closed 1-minute candles per pair:
* totals: trades, wins, losses, win %, longest losing run and P/L, in units with the real payout;
* **in-sample (older 70%) vs out-of-sample (newest 30%)**, with a PROVEN / NOT proven verdict (99.5% worst-case bound above break-even);
* results by pair and by session (UTC);
* a deviation comparison.

It uses the same cooldown and daily limit as live trading. The by-pair and by-session breakdowns count every signal before the daily limit.

**TradingView version:** `tradingview/IQ_ZigZag_Supertrend_1m.pine` draws HIGHER/LOWER arrows, has alerts and configurable inputs, uses the same non-repainting ZigZag, and shows an on-chart table of past results (win rate, break-even, longest losing run, P/L).

### Finding the best ZigZag settings
"Find best settings" tests **49 combinations** (ZigZag deviation × cooldown; SMA stays 14 as in the strategy) on your ticked pairs.
* **How it ranks them:** by profit on the **older 70%** of the history.
* **The honest check:** each setting's result on the **newest 30%**, which the ranking never saw. Only settings that beat break-even there at 99.5% confidence are marked **PROVEN**. On random data, the in-sample "best" setting often wins 60%+ and then fails on unseen data, so trust the out-of-sample column, not the in-sample one.
* **Applying a setting:** "Use" applies that row's settings to the app and to the background watcher.

### Notifications checklist
* **"Signals sent as notifications"** shows whether the background watcher is running, what it is watching, its last check, and **today's signal count against the daily limit**. When the ZigZag daily limit is reached, it sends one **⏸ Daily limit reached** notification and then stops alerting until the next UAE day. Raise **Max/day** in the ZigZag panel if you want more.
* **"Send a test notification"** checks that Android shows notifications. If nothing appears, go to Android settings → Apps → Termux:API → Notifications and allow them.

### Notifications ON / OFF
The **🔔 Notifications ON / 🔕 OFF** button under the expiry buttons controls the background alerts. When it is **OFF**:
* the watcher keeps analysing and learning, but sends no notifications;
* signals still appear in the app, including "Signals sent as notifications".

Tap it again to turn the alerts back on. The watcher follows the switch within 30 seconds.

### Result panels
"Find best expiry", "Best settings search" and "Backtest" each have **Minimize** and **✕ Close** buttons. A minimized panel stays minimized while the screen refreshes.

### Analyse live results and freeze the best pattern
* **Analyze my live ZigZag results:** every graded ZigZag signal is grouped by market (OTC/forex), pair, session, time of day (UAE), direction, the ZigZag setting used, and expiry. The graded signals come from the background watcher, stored on the phone in `results.json` so they survive restarts, plus this app's own. Each group gets a verdict:
  * **WORKING:** beats break-even even in the worst case (95%).
  * **AVOID:** below break-even even in the best case.
  * **unclear**, or **not enough data** (under 20 trades).
* **Find best pattern for OTC and forex:** for each market separately, it chooses the ZigZag deviation and cooldown, then **which pairs and which sessions** to keep, all on the older 70% of history. The whole pattern is then verified on the newest 30%, giving PROVEN or not proven, with signals per day and the longest losing run.
* **Freeze:**
  * The app and the background watcher use exactly that pattern for that market: its ZigZag and cooldown, and only its pairs and sessions. Other pairs and sessions of that market are skipped, with the reason shown.
  * OTC and forex can each have their own frozen pattern. **Unfreeze** anytime.
  * SMA stays 14.
