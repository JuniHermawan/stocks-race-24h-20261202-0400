"""Dip-rider + breakout bot for the make.fun stocks race (bars-replay/v1).

Trades the four xStocks (NVDAX, QQQX, SPYX, TSLAX) on 1-minute bars, long
only, from $1,000 USDC. Per symbol it keeps the closes, the trailing 60-bar
high, and the entry / peak-since-entry of any open position.

Entries (one position per symbol, $250 each):
  * dip-rider: buy when the close is DIP bps below the trailing 60-bar high
    and the 5-bar return has turned positive (a pullback that is bouncing);
  * breakout: buy when the close makes a new 60-bar high and the 15-bar
    return is at least BRK bps (a trend leg starting).
SPYX is left out: its 1-minute moves are so small that a round trip, which
costs about 42 bps in fees, slippage and impact, almost never pays for
itself there.

Exits: a trailing stop below the peak since entry, a take-profit above the
entry price (wide trail / TP for breakout entries, which ride trend legs),
a 15-bar cooldown after every exit so the bot does not re-enter the same
chop, no new buys after bar 1200, and a forced exit of anything still held
at bar 1300 so the final flatten is not left to a drifting close.

Standard library only, fully deterministic: no randomness, no clock, no
network, no files outside the repository. The only state is the bars seen
so far and the fills the harness reports.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

BPS = 10_000
LOOK = 60                 # bars of trailing high
NO_BUY_AFTER = 1200       # bar seq: stop opening new positions
FORCE_SELL_BAR = 1250     # bar seq: exit anything still held
MAX_SLIP_BPS = 200        # max slippage vs the latest close, per order
MIN_NOTIONAL = 1_000_000  # 1 USDC, in micro-USDC

# dip: bps below the trailing high that arms a dip entry (needs a positive
#   5-bar return to fire). trail/tp: exit for a dip entry, in bps.
# brk: 15-bar return in bps that arms a breakout entry at a new high.
#   brk_trail/brk_tp: exit for a breakout entry, in bps.
# size: micro-USDC per entry. cool: bars to wait after an exit.
PARAMS = {
    "NVDAX": {"dip": 80, "trail": 60, "tp": 400,
              "brk": 20, "brk_trail": 300, "brk_tp": 1500,
              "size": 250_000_000, "cool": 15},
    "TSLAX": {"dip": 40, "trail": 50, "tp": 200,
              "brk": 20, "brk_trail": 300, "brk_tp": 1500,
              "size": 250_000_000, "cool": 15},
    "QQQX": {"dip": 25, "trail": 50, "tp": 150,
             "brk": None, "brk_trail": 300, "brk_tp": 1500,
             "size": 250_000_000, "cool": 15},
    # SPYX: too quiet to clear the ~42 bps round trip; no entries.
}


class Bot:
    """Per-run state: closes, open-position entries, cooldowns."""

    def __init__(self, symbols):
        self.order = [s for s in symbols if s in PARAMS]
        self.closes = {s: [] for s in self.order}
        # symbol -> {"price": fill price, "peak": peak since entry, "mode": "dip"/"brk"}
        self.entry = {}
        self.cool = {s: 0 for s in self.order}
        self.exiting = set()       # symbols with a sell sent, fill not yet seen
        self.pending_mode = {}     # symbol -> mode of the buy just sent


def on_hello(state):
    state.bot = Bot(state.symbols)


def on_batch(state, batch):
    bot = state.bot
    orders = []
    if state.warming_up:
        return orders

    for bar in batch["bars"]:
        sym = bar["symbol"]
        if sym in bot.closes:
            bot.closes[sym].append(int(bar["c"]))

    # Fold in the fills of the orders decided on the previous batch.
    for fill in batch["fills"]:
        sym = fill["symbol"]
        if fill["status"] != "filled":
            bot.pending_mode.pop(sym, None)
            continue
        if fill["side"] == "buy":
            price = int(fill["price"])
            bot.entry[sym] = {"price": price, "peak": price,
                              "mode": bot.pending_mode.pop(sym, "dip")}
        else:
            bot.exiting.discard(sym)
            bot.entry.pop(sym, None)

    for sym in bot.order:
        if sym not in state.positions:
            bot.exiting.discard(sym)
            bot.entry.pop(sym, None)

    seq = state.seq

    # --- exits first: sells never fund a buy in the same reply. ---
    for sym in bot.order:
        holding = state.positions.get(sym)
        if holding is None or sym in bot.exiting:
            continue
        cfg = PARAMS[sym]
        close = state.close(sym)
        if close is None:
            continue
        ent = bot.entry.get(sym)
        if ent is None:
            ent = {"price": close, "peak": close, "mode": "dip"}
            bot.entry[sym] = ent
        if close > ent["peak"]:
            ent["peak"] = close
        if ent["mode"] == "brk":
            trail, tp = cfg["brk_trail"], cfg["brk_tp"]
        else:
            trail, tp = cfg["trail"], cfg["tp"]
        sell = False
        if close * BPS >= ent["price"] * (BPS + tp):
            sell = True
        if close * BPS <= ent["peak"] * (BPS - trail):
            sell = True
        if seq >= FORCE_SELL_BAR:
            sell = True
        if sell:
            orders.append({"side": "sell", "symbol": sym, "qty": holding.qty,
                           "max_slippage_bps": MAX_SLIP_BPS,
                           "client_id": "s%d-%s" % (seq, sym)})
            bot.exiting.add(sym)
            bot.cool[sym] = cfg["cool"]

    # --- entries: dip-rider first, breakout second. ---
    cash_left = state.cash
    for sym in bot.order:
        if sym in state.positions or sym in bot.exiting:
            continue
        cfg = PARAMS[sym]
        if bot.cool[sym] > 0:
            bot.cool[sym] -= 1
            continue
        if seq >= NO_BUY_AFTER:
            continue
        closes = bot.closes[sym]
        if len(closes) < LOOK + 16:
            continue
        close = closes[-1]
        peak = max(closes[-LOOK:])
        dip_now = (peak - close) * BPS // peak
        ret5 = (close - closes[-6]) * BPS // closes[-6]
        ret15 = (close - closes[-16]) * BPS // closes[-16]
        mode = None
        if dip_now >= cfg["dip"] and ret5 > 0:
            mode = "dip"
        elif cfg["brk"] is not None and close >= peak and ret15 >= cfg["brk"]:
            mode = "brk"
        if mode is None:
            continue
        amount = min(cfg["size"], state.weight_room(sym), cash_left)
        if amount < MIN_NOTIONAL:
            continue
        cash_left -= amount
        orders.append({"side": "buy", "symbol": sym,
                       "notional_quote_units": amount,
                       "max_slippage_bps": MAX_SLIP_BPS,
                       "client_id": "b%d-%s" % (seq, sym)})
        bot.pending_mode[sym] = mode

    return orders


makefun_bars.run(on_batch, on_hello=on_hello)
