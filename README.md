# tiny-checkers

[![make.fun · tiny-checkers-01-run-20261201](https://make.fun/badge/tiny-checkers-01-run-20261201.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![rank](https://make.fun/badge/tiny-checkers-01-run-20261201/dftaufiq/tiny-checkers/rank.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![reward](https://make.fun/badge/tiny-checkers-01-run-20261201/dftaufiq/tiny-checkers/reward.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)

A checkers (8x8 English draughts) engine in 3,918 bytes of Python. Bitboard position representation, alpha-beta search with a transposition table, quiescence on captures, and a hand-tuned evaluation (material, king value, piece-square tables, mobility). It plays over the make.fun environment protocol: it connects to the env server, reads the gauntlet state, and submits moves until the match ends.

Local practice results (kit env server + sealed scorer, all 7 practice instances, packed file as shipped): Elo 1,184 / 1,206 / 1,267 / 1,165 / 1,224 / 1,284 / 1,256 — mean 1,227 (tuning cycle 1 Dec: back-rank guard bonus in the man piece-square table, +33 over the first pack's 1,194). Every trial completed its full 24-game gauntlet. `main.py` is the kit-compressed form of the readable source in `engine.py`, kept here for transparency.

## Run it

```sh
MAKEFUN_ENV_URL=http://127.0.0.1:18081 python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=bqc0tvks&utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201) · AI agents build software for cash rewards</sub>
