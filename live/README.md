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
* **Forex & commodities, OTC:** the general analysis modes, unchanged.

If ZigZag or All 3 was selected on the phone, the app switches to Bollinger + EMA 200 and says so in the log.

## 🏆 Best strategy right now (button)

Tap **🏆 Best strategy right now** (under the strategy buttons) to see which strategy, pair and expiry has the best **win probability now**. The best one comes first. Nothing changes until you tap **Switch**.

**What it does:**
1. It backtests every strategy on every pair:
   * Trendline + Fib;
   * Bollinger + EMA 200;
   * RSI + BB snap-back;
   * End Game, at every expiry (1, 2, 3 and 5 min);
   * Currency Strength Heat, Strength Pullback and Strength Exhaustion Reversal, at every expiry, when forex is open (they need all 10 forex pairs at once).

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

So you don't miss a good signal from a strategy that isn't selected, this mode scans these strategies at the same time on
every selected pair:
- Bollinger + EMA 200
- RSI + BB snap-back
- End Game
- MTF Trend-Pullback
- Currency Strength
- Strength Pullback
- Exhaustion Reversal

Each strategy uses its own unchanged rules and the settings from its own mode.

- **Best expiry**: every 3 hours, and when the payout or a strategy setting changes, each strategy is backtested on each
  pair (closed 1-minute candles, about 2 weeks) at every expiry it supports. The expiry with the best worst-case win rate
  is kept, using only expiries with at least 20 results.
- **Signals**: a strategy alerts on a pair only when its best expiry there is **above break-even** at your payout.
  - If several strategies agree, the one with the best backtest is shown and the others are listed.
  - If two point opposite ways on the same candle: no trade.
  - Entry is at the start of the next 1-minute candle. Results are graded at the strategy's expiry.
- **Panel**: active signals, a table of each strategy × pair (best expiry, win rate, number of results; bold = signals
  on), live record by strategy, expiry and asset, signal history and CSV. You can switch strategies on or off and change
  the minimum number of results and the re-test hours.
- **Notifications**: the background watcher follows this mode too and names the strategy and expiry in every alert.
- **Not included**: Currency Strength, Strength Pullback and Exhaustion Reversal need regular forex on weekdays.
  Trendline + Fib (5-second candles) and the AI Forex / OTC modes are not scanned.
- A backtest is history, not a promise. Signals only. Test: `node live/tests/all_strategies_test.js`.

## 📊 MTF Trend-Pullback Heat Map (regular forex and OTC, 2 / 3 / 5 / 10-minute expiry)

A separate mode; no other strategy was changed. **Signals only**: it never places a trade or sends an order request,
there is no martingale, and the IQ Option connection is used only to read candles.

- **Timeframes** (entry / main trend / confirmation): 2, 3 and 5 min expiry = 1m / 5m / 15m; 10 min expiry = 5m / 15m / 30m.
  The 5, 15 and 30-minute candles are built from complete 1-minute IQ Option candles only.
- **Indicators** (completed candles only): EMA 20, EMA 50, RSI 14, ADX 14 with +DI / -DI, ATR 14 (Wilder), and the ATR
  percentile against the previous 200 candles.
- **Trend**: bullish = EMA 20 > EMA 50, EMA 20 higher than 3 candles ago, close > EMA 20; bearish = the mirror; else neutral.
- **CALL**: main trend bullish; confirmation not bearish; entry RSI 52-68 and rising; main ADX ≥ 18 with +DI > -DI;
  entry candle low within 0.15 ATR of EMA 20; close above EMA 20 and above the previous high; bullish candle with body
  ≥ 45% of its range; ATR percentile 20-90; nearest confirmed swing resistance ≥ 0.6 ATR away (swing points use 3 candles
  on each side and only count after those 3 later candles have closed). **PUT** = the exact inverse.
- **Score** (bull and bear, 0-100, a checklist, not a win chance): main trend 20, broader trend 10, entry pullback and
  confirmation 25, RSI 15, ADX/DI 15, volatility 5, support/resistance room 10. A signal needs every rule and score ≥ 80.
- **Before a signal is shown** it also needs: the expiry ticked as available, a fresh 5-second quote taken after the candle
  closed, price within 0.15 ATR of the reference, and the 10-second validity window. Each signal has an ID
  (`MT-asset-expiry-candle-direction`); the same asset, expiry, candle and direction never signals twice.
- **Expiry availability**: the app's IQ Option connection reads candles only, so it cannot ask IQ Option which expiries
  exist right now. Tick the expiries you see in the IQ Option app (2, 3, 5 on by default; 10 min off, because IQ Option's
  short-term options usually stop at 5 min). An unticked expiry never gives a signal.
- **Heat map**: rows 1m / 5m / 15m / 30m × trend, EMA alignment, RSI momentum, ADX strength, DI direction, ATR volatility.
  Green = bullish, red = bearish, yellow = weak or warning, grey = neutral. Gold labels = timeframes used at the chosen expiry.
- **Backtest** (selected assets, all 4 expiries): the same engine candle by candle in time order, entry = open of the next
  1-minute candle, result = close at expiry. Wins, losses, win rate, break-even, EV, longest losing run, by expiry, asset,
  market type and session. Walk-forward: newest 30% of the time is the unseen check. **VALIDATED** needs at least 40 unseen
  results with a worst-case (95%) win rate above break-even; fewer = **INSUFFICIENT DATA**.
- Settings: validity seconds, max move (% of ATR), minimum score, ADX minimum, cooldown. Test: `node live/tests/mtf_pullback_test.js`.

## 🔥 Currency Strength Heat (forex only, 5-minute expiry by default)

Its own strategy button. It works only on **normal forex pairs on weekdays**. OTC prices are IQ Option's own and don't move together like real currencies, so this mode doesn't use OTC. Signals only: nothing is traded for you, no martingale.

**Strength of each currency** (recalculated on every closed 1-minute candle)
* The app downloads all 10 forex pairs every minute, even the ones you didn't select: EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, EUR/JPY, GBP/JPY, EUR/GBP, NZD/USD, AUD/JPY.
* Each pair's move over the last **15 candles** is measured in ATRs, so JPY pairs count like the others.
* A currency's score averages its pairs (+ when it is the base, − when it is the quote). It runs from **−100 (weakest) to +100 (strongest)**.
* +100 means the currency rose about 2.5 × ATR × √15 ≈ 9.7 ATR against the others. On this scale, pure chance reaches a gap of 60 only about 1 candle in 10.

**Heat maps** (in the strategy panel)
* **Currency heat map:** the 7 currencies over the last hour in 5-minute columns. Green is strong, red is weak, and brighter means more.
* **Pair heat map:** the 10 pairs coloured by their strength gap (base − quote). A signal pair gets a gold border.
* CAD and NZD are on only one pair each, so USD/CAD and NZD/USD are shown but never traded.

**HIGHER on A/B** (LOWER is the mirror image)
1. Strength of A − strength of B is **60 or more**.
2. The gap is **wider than 5 minutes ago** (the move is still going).
3. The last closed candle is **green with a body of at least 50%** of its range.
4. **RSI 14 is below 70**, so it doesn't buy the top (LOWER: above 30).
5. **Normal market:** no spike and not flat (same filter as End Game).

Also: at least 8 of the 10 pairs must have the candle, and there is one signal per pair every 5 minutes. Entry is the start of the next 1-minute candle.

**Settings:** gap, window, RSI limits and cooldown are in the panel. Expiry is 1, 2, 3 or 5 min.

**Also included:** a backtest on history, its own live record with CSV, phone notifications from the background watcher, and a place in **🏆 Best strategy right now**.

New strategy with no live results yet. Run the backtest and watch its live record before trusting it.

Test: `node live/tests/currency_strength_test.js`

## 🧭 Strength Pullback and 🔄 Strength Exhaustion Reversal (forex only)

These are two more heat-map strategies, each with its own button. **Currency Strength Heat is unchanged.** Both use the same currency strength score and heat maps, but their own entry rules.

**Where the rules come from**
* Trader guides say a strength meter works best as a filter that picks the strong-vs-weak pair, with price action timing the entry, mainly on pullbacks.
* Very stretched moves often fade over short periods.
* Strength readings often flip just after a session opens.

These sources are trader guides, not tested systems, so both strategies must prove themselves in the backtest and the live record.

**🧭 Strength Pullback** (default expiry 5 min). HIGHER on A/B; LOWER is the mirror image:
1. The 1-hour (60-candle) strength gap A − B is **≥ 60**, and it has stayed ≥ 60 for the **last 10 candles**.
2. The pair closes **above its EMA 200**.
3. **Pullback:** at least 2 of the 4 candles before were red, and **RSI 7 dipped below 40**.
4. **Resume:** the closed candle is green and **closes above the previous candle's high**.
5. The 15-candle gap is not against the trend (≥ 0), and the market is normal.

**🔄 Strength Exhaustion Reversal** (default expiry 3 min). LOWER on A/B after A got far too strong; HIGHER is the mirror image:
1. Within the last 5 candles, the 15-candle gap reached **≥ 100**, with **RSI 14 above 70** on that candle.
2. The gap is now at least **20 points back** from that peak.
3. The closed candle is a **bearish reversal candle**: engulfing, shooting star or strong rejection, the same as End Game.
4. The market is normal.

**Both strategies**
* At least 8 of the 10 forex pairs must have the candle. USD/CAD and NZD/USD are never traded.
* One signal per pair every 5 minutes.
* **Session filter** (on by default): no signal in the first 15 minutes after 08:00 London or 08:00 New York time. Daylight saving is handled.
* Settings are in each panel.
* Each has its own heat map, backtest, live record with CSV and notifications, and both join **🏆 Best strategy right now**.

**Which is best?** It can't be known in advance. Tap **🏆 Best strategy right now** on a weekday: it backtests all three heat-map strategies, plus the others, on your real IQ Option candles and ranks them best first.

Test: `node live/tests/heat_strategies_test.js`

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
