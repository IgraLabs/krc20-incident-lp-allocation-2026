#!/usr/bin/env python3
"""Recheck lp-allocations.csv from public chain data.

Needs only Python 3 and an Igra RPC that serves historical state. Usage:

    python3 verify.py                    # uses https://rpc.igralabs.com:8545
    python3 verify.py https://your-node  # or another Igra node

What it does, for each of the two pools:
  1. reads the pool's WiKAS reserve and LP supply at the snapshot block and at the end block, and compares them with pools.csv;
  2. reads every position in positions.csv from the chain at the snapshot block, and checks the LP units match;
  3. checks nobody is missing: the positions add up to the pool's total LP supply (less the permanently locked units),
     each farm's deposits equal the farm's LP balance, and the fee distributor's balance is fully split;
  4. checks no position was reduced between the two blocks;
  5. recomputes each account's loss and compares it with lp-allocations.csv, to the wei
     (accounts in HELD_BACK below, and dust, are computed but must not appear in the list).
It prints PASS or FAIL for each check and exits non-zero on any failure.
"""
import csv, json, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).parent
RPC = sys.argv[1] if len(sys.argv) > 1 else "https://rpc.igralabs.com:8545"
WIKAS = "0x17ec7e1768c813e2a3a9b0f94a35605ca520c242"
FARMS = {"farm2": "0x6d8a29939fcf416083905214641ba6e870e7cfdf", "locking_farm": "0xb928787bb80244c98fdc5067453ab28c4069b150"}
FEE_DISTRIBUTOR = "0x18310e69fe70b0c3fc0a7f585ad5bf9c60b95ec4"
DEAD = "0x000000000000000000000000000000000000dead"
LOCKED_MINIMUM = 1000                # raw LP units every pool of this type locks forever at creation
DUST_WEI = 10**12                    # a total loss below 0.000001 iKAS is left out of the allocation
# Accounts with a real loss that are held back from the list for now. Their positions stay in positions.csv so the totals add up.
HELD_BACK = {"0x8abc6d7ad05eea9ef058ff09905e4fb6b96d46f6": "key reported compromised"}

# function selectors
BALANCE_OF, TOTAL_SUPPLY, GET_RESERVES, TOKEN0 = "0x70a08231", "0x18160ddd", "0x0902f1ac", "0x0dfe1681"
USER_INFO, POOL_INFO = "0x93f1a40b", "0x1526fe27"          # userInfo(uint256,address), poolInfo(uint256)
FD_RECIPIENTS = ["0x2391ed25", "0x9b485852", "0x964598bf", "0x34f70481"]   # treasury, NACHO team, insurance fund, protocol-owned liquidity
FD_SHARES = ["0xd139dbdb", "0x1deec160", "0xb962059b", "0xb05083c6"]
FD_TOTAL_SHARE = "0xbf41e16f"

failures = []


def check(ok, text):
    print(("PASS  " if ok else "FAIL  ") + text)
    if not ok:
        failures.append(text)


def rpc(calls, allow_revert=False):
    """calls: list of (to, data, block). Returns hex results in order. Stops on any RPC error
    (with allow_revert, a reverted call returns None instead)."""
    out = []
    for i in range(0, len(calls), 50):
        batch = [{"jsonrpc": "2.0", "id": j, "method": "eth_call", "params": [{"to": to, "data": data}, hex(block)]}
                 for j, (to, data, block) in enumerate(calls[i:i + 50])]
        req = urllib.request.Request(RPC, json.dumps(batch).encode(), {"Content-Type": "application/json"})
        res = sorted(json.load(urllib.request.urlopen(req, timeout=120)), key=lambda x: x["id"])
        if len(res) != len(batch) or (not allow_revert and any("result" not in x for x in res)):
            sys.exit("RPC error: " + str([x for x in res if "result" not in x][:1]))
        out += [x.get("result") for x in res]
    return out


pad = lambda a: a[2:].lower().rjust(64, "0")
num = lambda h: int(h, 16)
word = lambda h, i: int(h[2 + 64 * i: 66 + 64 * i], 16)

pools = list(csv.DictReader(open(HERE / "pools.csv")))
positions = list(csv.DictReader(open(HERE / "positions.csv")))
allocations = {r["address"]: int(r["amount_wei"]) for r in csv.DictReader(open(HERE / "lp-allocations.csv"))}
if len(pools) != 2 or not positions or not allocations:
    sys.exit("input files are missing or empty")

loss_by_account = {}
for pool in pools:
    name, pair = pool["pool"], pool["pair"]
    snap, end = int(pool["snapshot_block"]), int(pool["end_block"])
    rows = [r for r in positions if r["pool"] == name]
    print(f"\n== {name}  {pair}  snapshot block {snap}, end block {end}")

    # 1. pool state at both blocks
    r = rpc([(pair, TOKEN0, snap), (pair, GET_RESERVES, snap), (pair, TOTAL_SUPPLY, snap), (pair, GET_RESERVES, end), (pair, TOTAL_SUPPLY, end)])
    side = 0 if r[0][-40:] == WIKAS[2:] else 1                      # which reserve is WiKAS
    R0, S0, R1, S1 = word(r[1], side), num(r[2]), word(r[3], side), num(r[4])
    check((R0, S0, R1, S1) == (int(pool["wikas_reserve_at_snapshot"]), int(pool["lp_supply_at_snapshot"]),
                               int(pool["wikas_reserve_at_end"]), int(pool["lp_supply_at_end"])),
          "pool reserves and LP supply at both blocks match pools.csv")

    # farm pool ids: the farm pool whose LP token is this pair
    pid = {}
    for fname, farm in FARMS.items():
        if any(x["held_through"] == fname for x in rows):
            info = rpc([(farm, POOL_INFO + hex(p)[2:].rjust(64, "0"), snap) for p in range(8)], allow_revert=True)   # pool ids the farm lacks revert
            hits = [p for p, x in enumerate(info) if x and pair[2:] in x.lower()]
            if len(hits) != 1:
                sys.exit(f"could not find the farm pool for {name} in {fname}")
            pid[fname] = hex(hits[0])[2:].rjust(64, "0")

    # 2. every position, read from the chain at the snapshot block and at the end block
    def read(row, block):
        if row["held_through"] == "wallet":
            return (pair, BALANCE_OF + pad(row["address"]), block)
        return (FARMS[row["held_through"]], USER_INFO + pid[row["held_through"]] + pad(row["address"]), block)
    direct = [x for x in rows if x["held_through"] != "fee_distributor"]
    at_snap = [word(h, 0) for h in rpc([read(x, snap) for x in direct])]
    at_end = [word(h, 0) for h in rpc([read(x, end) for x in direct])]
    wrong = [x["address"] for x, v in zip(direct, at_snap) if v != int(x["lp_units_at_snapshot"])]
    check(not wrong, f"{len(direct)} wallet and farm positions match the chain at the snapshot block" + (f" (differs: {wrong[:3]})" if wrong else ""))

    # fee distributor: three shares rounded down, the treasury receives the rest (as in the contract's distributeToken)
    f = rpc([(FEE_DISTRIBUTOR, s, snap) for s in FD_RECIPIENTS + FD_SHARES + [FD_TOTAL_SHARE]] + [(pair, BALANCE_OF + pad(FEE_DISTRIBUTOR), b) for b in (snap, end)])
    recipients, shares, total_share, fd_snap, fd_end = ["0x" + x[-40:] for x in f[:4]], [num(x) for x in f[4:8]], num(f[8]), num(f[9]), num(f[10])
    parts = [fd_snap * s // total_share for s in shares]
    parts[0] = fd_snap - sum(parts[1:])
    fd_rows = {x["address"]: int(x["lp_units_at_snapshot"]) for x in rows if x["held_through"] == "fee_distributor"}
    check(fd_rows == dict(zip(recipients, parts)), "fee distributor's LP balance is split among its four recipients by its on-chain shares")

    # 3. nobody is missing
    for fname, farm in FARMS.items():
        deposits = sum(int(x["lp_units_at_snapshot"]) for x in rows if x["held_through"] == fname)
        if deposits:
            check(deposits == num(rpc([(pair, BALANCE_OF + pad(farm), snap)])[0]), f"{fname}: listed deposits equal the farm's LP balance")
    other = rpc([(pair, BALANCE_OF + pad(DEAD), snap), (pair, BALANCE_OF + pad(pair), snap)])
    listed = sum(int(x["lp_units_at_snapshot"]) for x in rows)
    check(listed + LOCKED_MINIMUM + num(other[0]) + num(other[1]) == S0,
          f"all positions add up to the total LP supply (only the {LOCKED_MINIMUM} permanently locked units are unassigned)")

    # 4. no position was reduced between the two blocks
    # (a withdrawal that was re-deposited inside the window would not show here; the LP token's transfer history shows none)
    reduced = [x["address"] for x, a, b in zip(direct, at_snap, at_end) if b < a]
    check(not reduced and fd_end >= fd_snap, "no position is smaller at the end block than at the snapshot" + (f" (reduced: {reduced[:3]})" if reduced else ""))

    # 5. loss per account in this pool: WiKAS backing at the snapshot minus WiKAS backing at the end block
    units, units_end = {}, {}
    for x, a, b in zip(direct, at_snap, at_end):
        units[x["address"]] = units.get(x["address"], 0) + a
        units_end[x["address"]] = units_end.get(x["address"], 0) + min(a, b)
    for a, v in fd_rows.items():
        units[a] = units.get(a, 0) + v
        units_end[a] = units_end.get(a, 0) + v
    pool_loss = 0
    for a, u in units.items():
        loss = max(0, u * R0 // S0 - units_end[a] * R1 // S1)
        loss_by_account[a] = loss_by_account.get(a, 0) + loss
        pool_loss += loss
    print(f"      loss in this pool: {pool_loss / 1e18:,.6f} iKAS across {len(units)} accounts")

print("\n== allocation")
dust = {a: v for a, v in loss_by_account.items() if v < DUST_WEI}
held = {a: v for a, v in loss_by_account.items() if a in HELD_BACK}
computed = {a: v for a, v in loss_by_account.items() if v >= DUST_WEI and a not in HELD_BACK}
print(f"      left out as dust: {[(a, v) for a, v in dust.items()]} (wei)")
for a, v in held.items():
    print(f"      held back ({HELD_BACK[a]}): {a} {v // 10**18}.{v % 10**18:018d} iKAS")
check(set(held) == set(HELD_BACK), "every held-back account has a position and a computed loss")
check(set(computed) == set(allocations), f"the same {len(allocations)} accounts are in lp-allocations.csv")
diff = [(a, computed.get(a), allocations.get(a)) for a in set(computed) | set(allocations) if computed.get(a) != allocations.get(a)]
check(not diff, "every amount matches lp-allocations.csv to the wei" + (f" (differs: {diff[:3]})" if diff else ""))
total = sum(computed.values())
check(total == sum(allocations.values()), f"total {total // 10**18:,}.{total % 10**18:018d} iKAS")

print("\n" + ("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED"))
sys.exit(1 if failures else 0)
