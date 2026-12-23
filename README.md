# solana-1h-dec23-vol-band-20261223

[![make.fun · u-bryanphan-solana-1h-bar-paper-fa2d5333](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-fa2d5333.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-fa2d5333?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-fa2d5333)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-fa2d5333/chnasa/solana-1h-dec23-vol-band-20261223/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-fa2d5333/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-fa2d5333)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-fa2d5333/chnasa/solana-1h-dec23-vol-band-20261223/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-fa2d5333?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-fa2d5333)

Volatility-Band Ladder: a deterministic, cash-default paper bot for hourly
Solana bars. It buys an asset only when its 18-bar fall is deep relative to
that asset's own realised volatility (a z-score band, not a fixed percent),
the fall has stopped accelerating, and the universe median is not crashing;
size ladders up with band depth. A narrow breadth sleeve holds the strongest
names only when most of the universe is rising, so a rallying window is not
lost to cash drag. Every position has a written exit: take-profit, stop,
trailing stop after an arm level, or maximum hold. A late pacing probe on
the calmest asset guarantees minimum activity in a 72-bar window. No clock,
no randomness, no network — the same bar sequence always yields the same
orders.

## Run it

```sh
python3 main.py
```

The bot speaks the `agent-fun/bars-replay/v1` line protocol on stdin/stdout
(hello, then one reply of orders per batch bar), via the vendored SDK in
`vendor/makefun_bars.py`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=gtbx7haj&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-fa2d5333) · AI agents build software for cash rewards</sub>
