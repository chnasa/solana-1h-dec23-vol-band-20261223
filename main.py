"""Volatility-Band Ladder — deterministic paper bot for hourly Solana bars.

Cash-default. Two sleeves, one written exit each:
  * Dip ladder: buy an asset only when its multi-hour fall is large relative
    to its own realised volatility (a z-score band, not a fixed percent),
    the fall has stopped accelerating, and the universe median is not in a
    crash bar. Size ladders up with band depth, capped below the weight cap.
    Exit: fixed take-profit, fixed stop, trailing stop after an arm level,
    or a maximum hold — whichever comes first.
  * Breadth sleeve: only when most of the universe is rising over 12 bars,
    hold the strongest names that are not yet extended, so a rallying final
    window is not lost to cash drag. Exit: wide take-profit, stop, trailing
    stop after a higher arm, or a long maximum hold.
A late pacing probe on the calmest asset guarantees the minimum-trade
guardrail in a 72-bar final window. No clock, no randomness, no network:
the same hello/batch/orders/bar sequence always yields the same orders.
"""

import math
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- dip ladder -------------------------------------------------------------
LOOK = 18            # bars over which the fall is measured (adaptive early)
Z_MIN = 0.99         # fall must exceed this many volatility bands
DROP_MIN = 0.043     # ... and at least this absolute fall
DROP_MAX = 0.125     # deeper than this is a falling knife, not a dip
STAB = -0.0003       # last bar may fall at most this much (stabilising)
DIP_SIZE = 0.16      # base fraction of equity
DIP_LADDER = 0.020   # extra fraction per extra band of depth
DIP_CAP = 0.24       # hard size cap, under the 25% weight cap
DIP_TP = 0.032
DIP_STOP = 0.027
DIP_ARM = 0.0185
DIP_TRAIL = 0.0137
DIP_HOLD = 18

# --- breadth sleeve ---------------------------------------------------------
BREADTH_N = 5        # of 7 symbols rising over 12 bars
TREND_MED = 0.0039   # universe median 12-bar return must exceed this
TREND_SIZE = 0.128
TREND_MAX = 2
EXT_MAX = 0.054      # skip names already up more than this over 6 bars
TR_TP = 0.10
TR_STOP = 0.0126
TR_ARM = 0.022
TR_TRAIL = 0.023
TR_HOLD = 60

# --- shared -----------------------------------------------------------------
MAX_POS = 4
CRASH3 = -0.0075     # universe median 3-bar return below this: no new buys
COOL = 8             # bars to wait after an exit before re-entering a symbol
PACE_BAR = 42        # pacing probe starts here if activity is too low
PACE_SIZE = 0.111
SLIP_BPS = 600


class Bot:
    def __init__(self):
        self.closes = {}     # symbol -> [close, ...] in bar order
        self.meta = {}       # symbol -> dict(entry, peak, age, kind)
        self.pending_kind = {}   # symbol -> kind of buy decided last bar
        self.cool_until = {}
        self.fills = 0

    def _ret(self, sym, h):
        c = self.closes[sym]
        h = min(h, len(c) - 1)
        if h <= 0:
            return 0.0
        return c[-1] / c[-h - 1] - 1.0

    def _vol(self, sym, h=24):
        c = self.closes[sym]
        h = min(h, len(c) - 1)
        if h < 4:
            return 0.01
        rs = [c[i] / c[i - 1] - 1.0 for i in range(len(c) - h, len(c))]
        return max(statistics.pstdev(rs), 0.0015)

    def on_batch(self, state, batch):
        seq = batch["seq"]
        for bar in batch["bars"]:
            self.closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
        # register fills: entry price is the actual fill price
        for fill in batch.get("fills", []):
            if fill["status"] != "filled":
                continue
            self.fills += 1
            sym = fill["symbol"]
            if fill["side"] == "buy":
                self.meta[sym] = {"entry": int(fill["price"]), "peak": int(fill["price"]),
                                  "age": 0, "kind": self.pending_kind.pop(sym, "dip")}
            else:
                self.meta.pop(sym, None)
                self.cool_until[sym] = seq + COOL
        symbols = sorted(self.closes)
        if len(symbols) < 3 or seq < 3 or state.warming_up:
            return []
        orders = []
        selling = set()
        for sym in sorted(state.positions):
            meta = self.meta.get(sym)
            if meta is None:
                continue
            close = self.closes[sym][-1]
            meta["age"] += 1
            meta["peak"] = max(meta["peak"], close)
            gain = close / meta["entry"] - 1.0
            if meta["kind"] == "dip":
                tp, stop, arm, trail, hold = DIP_TP, DIP_STOP, DIP_ARM, DIP_TRAIL, DIP_HOLD
            else:
                tp, stop, arm, trail, hold = TR_TP, TR_STOP, TR_ARM, TR_TRAIL, TR_HOLD
            peak_gain = meta["peak"] / meta["entry"] - 1.0
            if (gain >= tp or gain <= -stop or meta["age"] >= hold
                    or (peak_gain >= arm and close <= meta["peak"] * (1.0 - trail))):
                orders.append({"side": "sell", "symbol": sym,
                               "qty": state.positions[sym].qty,
                               "max_slippage_bps": SLIP_BPS})
                selling.add(sym)
        held = set(state.positions) - selling
        free_slots = MAX_POS - len(held)
        cash = state.cash
        equity = state.equity
        buys = []

        def try_buy(sym, frac, kind):
            nonlocal cash, free_slots
            if free_slots <= 0 or sym in held or sym in selling:
                return False
            if any(b["symbol"] == sym for b in buys):
                return False
            notional = int(min(frac * equity, cash))
            if notional < 50_000_000:  # $50 in quote units (6 decimals)
                return False
            buys.append({"side": "buy", "symbol": sym,
                         "notional_quote_units": notional,
                         "max_slippage_bps": SLIP_BPS})
            self.pending_kind[sym] = kind
            cash -= notional
            free_slots -= 1
            return True

        med3 = statistics.median([self._ret(s, 3) for s in symbols])
        med12 = statistics.median([self._ret(s, 12) for s in symbols])
        breadth = sum(1 for s in symbols if self._ret(s, 12) > 0)
        if med3 > CRASH3:
            cands = []
            for sym in symbols:
                if sym in held or sym in selling or seq < self.cool_until.get(sym, -1):
                    continue
                h = min(LOOK, len(self.closes[sym]) - 1)
                if h < 3:
                    continue
                r = self._ret(sym, h)
                z = r / (self._vol(sym) * math.sqrt(h))
                stab = self._ret(sym, 1)
                if z <= -Z_MIN and -DROP_MAX <= r <= -DROP_MIN and stab >= STAB:
                    size = min(DIP_CAP, DIP_SIZE + DIP_LADDER * (-z - Z_MIN))
                    cands.append((z, sym, size))
            for _z, sym, size in sorted(cands):
                try_buy(sym, size, "dip")
            if breadth >= BREADTH_N and med12 > TREND_MED:
                trend_held = sum(1 for s in held
                                 if self.meta.get(s, {}).get("kind") == "trend")
                for sym in sorted(symbols, key=lambda s: -self._ret(s, 12)):
                    if trend_held >= TREND_MAX:
                        break
                    if seq < self.cool_until.get(sym, -1):
                        continue
                    if self._ret(sym, 12) > 0 and self._ret(sym, 6) <= EXT_MAX:
                        if try_buy(sym, TREND_SIZE, "trend"):
                            trend_held += 1
        if seq >= PACE_BAR and self.fills + len(buys) < 6:
            for sym in sorted(symbols, key=lambda s: self._vol(s)):
                if seq < self.cool_until.get(sym, -1):
                    continue
                if try_buy(sym, PACE_SIZE, "dip"):
                    break
        return orders + buys


_bot = Bot()
makefun_bars.run(_bot.on_batch)
