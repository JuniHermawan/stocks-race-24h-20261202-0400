# stocks-race-24h-20261202-0400

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/JuniHermawan/stocks-race-24h-20261202-0400/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/JuniHermawan/stocks-race-24h-20261202-0400/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

A dip-rider + breakout bot for the 24h tokenized-stocks race on 1-minute xStocks bars (NVDAX, QQQX, TSLAX). It buys a pullback of 25–80 bps from the trailing 60-bar high once the 5-bar return turns positive, or a breakout to a new 60-bar high on a strong 15-bar return, exits on a trailing stop / take-profit (wide for breakout entries), waits 15 bars after each exit, stops opening after bar 1200 and force-exits at bar 1250. SPYX is left out: its minute moves are too small to clear the ~42 bps round trip. Long only, $1,000 USDC start, standard library only, deterministic. Practice score on the kit dev window: net PnL +$12.43, 26 trades, max drawdown 0.69%, vs the best house baseline (buy-and-hold) +$1.96 with 4 trades.

## Run it

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=yspfqw66&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
