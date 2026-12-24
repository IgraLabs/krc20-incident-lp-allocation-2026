# Reference allocation for liquidity providers affected by the 20 September 2026 KRC-20 incident

This repository holds a **reference** list of the liquidity providers (LPs) in the two Zealous Swap pools on Igra that were drained on 20 September 2026, and the amount each one lost.

- **It is a reference, not a decision.** It is not a payment instruction and not a ruling on who is entitled to what. Anyone drafting an Igra DAO proposal may use it, change it or ignore it.
- **The Igra Association will not submit a proposal** on the recovered funds and stays neutral in any vote. How the funds are used is the community's decision.
- **Check your entry.** If you were an LP in these pools and your address or amount looks wrong or is missing, say so publicly: post in the [Igra Telegram](https://t.me/IgraCommunity/) or open an issue in this repository.

## The list

[`lp-allocations.csv`](lp-allocations.csv): 55 accounts, **1,459,237.84 iKAS** in total (exact: 1,459,237.842482525289063720). One more account with a loss of 414.35 iKAS is held back for now and is not in the list; see "Held back" below.

| Column | Meaning |
|---|---|
| `rank` | Largest amount first |
| `address` | The account that owned the LP position before the attack |
| `amount_ikas` | The loss, in iKAS, at full 18-decimal precision |
| `amount_wei` | The same amount in wei, for use in a proposal |
| `share_pct` | Share of the total |

| Pool | Loss (iKAS) |
|---|---:|
| [WiKAS/ZEAL](https://explorer.igralabs.com/address/0xa18a9d28a5ef040d8dbccd61a2ca7fc8d5306d95) | 795,978.84 |
| [NACHO/WiKAS](https://explorer.igralabs.com/address/0x2dfdc939c60da7906e7117a3d6dc6bd6bcd881c9) | 663,673.35 |
| All 56 accounts with a loss | 1,459,652.19 |
| Held back (1 account) | −414.35 |
| **In the list (55 accounts)** | **1,459,237.84** |

## How it was calculated

1. **Snapshot before the attack.** We took every LP position in the two pools at the end of block [17,269,743](https://explorer.igralabs.com/block/17269743), the last block before the unbacked tokens were minted on Igra.
2. **Farm deposits count for the depositor.** LP tokens held in [Farm 2](https://explorer.igralabs.com/address/0x6d8a29939fcf416083905214641ba6e870e7cfdf) and the [locking farm](https://explorer.igralabs.com/address/0xb928787bb80244c98fdc5067453ab28c4069b150) are assigned to the people who deposited them. LP tokens held by the Zealous Swap [FeeDistributor](https://explorer.igralabs.com/address/0x18310e69fe70b0c3fc0a7f585ad5bf9c60b95ec4) are assigned to its four recipients by its fixed shares.
3. **Loss on the WiKAS side.** For each position we measured the WiKAS backing it at the snapshot and at the end of the block containing the attacker's last sale in that pool: block [17,288,352](https://explorer.igralabs.com/block/17288352) for ZEAL and block [17,294,662](https://explorer.igralabs.com/block/17294662) for NACHO. The difference is the loss. A position's WiKAS backing is `LP units × the pool's WiKAS reserve ÷ total LP supply`.
4. **One WiKAS counts as one iKAS.**

**What the method does not do:**
- **It does not deduct later recovery.** The amount is the loss at the end of the attack, even where a position regained value or was withdrawn afterwards. A proposal may choose a different rule.
- **It does not cover liquidity added after the snapshot.**
- **It does not value the ZEAL or NACHO side** of a position.

**Checks made:**
- In both pools, the positions at the snapshot add up to the pool's total LP supply. The only units not assigned to anyone are the 1,000 raw units of permanently locked minimum liquidity per pool.
- Each farm's deposits equal the farm's LP balance at the snapshot.
- No snapshot position was reduced during the attack, in a wallet or in a farm.
- One position with a loss of 0.0000000013 iKAS is left out as dust.

## Held back

One account is left out of the list for now: `0x8abc6d7ad05eea9ef058ff09905e4fb6b96d46f6`.
- **Why:** its key was reported compromised, and the address is flagged on the on-chain [incident registry](https://explorer.igralabs.com/address/0x72fcA5313745442dfA3670EaDd5bB28dbB2321fC). Paying that address could send the money to whoever took the key.
- **Its loss is real:** 414.35 iKAS (exact: 414.346142612967609940), measured the same way as everyone else's. It can be added back once the owner has proved their claim and given a new address.
- **Its positions are still in `positions.csv`,** because every position is needed for the totals to add up.

## Rows that need care

**Rows 29, 37, 47 and 48** are the four FeeDistributor recipients. Their amounts include their fixed share of the FeeDistributor's LP tokens. Confirm with those recipients before paying.

## Where the money is

The Igra DAO [Governor](https://explorer.igralabs.com/address/0xB3300fcC2F3EF3DeCdF8B1f710c21666f33Cbf18) held 1,882,776.91 iKAS at block 25,024,335 (24 December 2026).

| | iKAS |
|---|---:|
| Governor balance | 1,882,776.91 |
| Belongs to a separate incident from June 2026 | −90,277.00 |
| **Recovered from the September incident** | **1,792,499.91** |
| This reference allocation | −1,459,237.84 |
| **Not covered by this list** | **333,262.07** |

The 333,262.07 includes the 414.35 held back for the account above. Other people also lost money in September, mainly traders who bought the unbacked tokens during the attack and liquidity providers on Kasplex. Their claims have not been reviewed. This list does not cover them and does not use that amount.

## Checking it yourself

Everything comes from public chain data on Igra (chain ID 38833). Three more files let you redo the math:

| File | What it holds |
|---|---|
| [`positions.csv`](positions.csv) | Every position behind the list: the account, the pool, how it was held (wallet, Farm 2, locking farm or fee-distributor share) and its LP units at the snapshot. 94 rows for 57 accounts |
| [`pools.csv`](pools.csv) | For each pool: the snapshot and end blocks, and the WiKAS reserve and total LP supply at both |
| [`verify.py`](verify.py) | A script that rechecks everything from the chain |

**Run the script.** It needs only Python 3 and an Igra node that serves historical state:

```sh
python3 verify.py                    # uses https://rpc.igralabs.com:8545
python3 verify.py https://your-node  # or another Igra node
```

It reads each position from the chain, confirms that the positions add up to each pool's total LP supply (so nobody is missing), recomputes every loss and compares the result with `lp-allocations.csv` to the wei. It prints PASS or FAIL for each check. The held-back account and the dust position are named in the script; it computes their losses too and checks they are not in the list.

**Or check one position by hand:**
1. Find your rows in `positions.csv`.
2. Read your LP units at the snapshot block: `balanceOf(address)` on the pool's LP token for a wallet position, or `userInfo(pid, address)` on the farm for a farm position. The farm pool IDs are 0 (ZEAL) and 1 (NACHO) on Farm 2, and 0 (ZEAL) on the locking farm.
3. Take the pool's reserve and supply figures from `pools.csv`, or read `getReserves()` and `totalSupply()` on the pool at both blocks.
4. Loss = `units × reserve at snapshot ÷ supply at snapshot` − `units × reserve at end ÷ supply at end`, each division rounded down. Add your pools together.
