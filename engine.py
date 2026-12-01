import json
import os
import sys
import urllib.request

ENV_URL = os.environ.get("MAKEFUN_ENV_URL")
FILES = "abcdefgh"

NODE_BUDGET = 15000     # fixed node budget per move (tuned by local grading)
KINGV = 200             # king value in centipawns
MATE = 100000

# --- square tables: index 0..31, rank = i>>2, file = ((i&3)<<1)|(rank&1) ---
STEP = [[-1] * 4 for _ in range(32)]
JUMP = [[-1] * 4 for _ in range(32)]
for _s in range(32):
    _r, _f = _s >> 2, ((_s & 3) << 1) | ((_s >> 2) & 1)
    for _d, (_dr, _df) in enumerate(((1, -1), (1, 1), (-1, -1), (-1, 1))):
        _r1, _f1 = _r + _dr, _f + _df
        if 0 <= _r1 < 8 and 0 <= _f1 < 8:
            STEP[_s][_d] = _r1 * 4 + (_f1 >> 1)
        _r2, _f2 = _r + 2 * _dr, _f + 2 * _df
        if 0 <= _r2 < 8 and 0 <= _f2 < 8:
            JUMP[_s][_d] = _r2 * 4 + (_f2 >> 1)

# piece-square tables (black perspective; white uses square 31-s)
_ADV = [0, 4, 8, 14, 20, 28, 40, 0]          # man advance bonus per rank
_FILEC = [0, 1, 2, 3, 3, 2, 1, 0]            # file centrality
PST_M = [0] * 32
PST_K = [0] * 32
for _s in range(32):
    _r, _f = _s >> 2, ((_s & 3) << 1) | ((_s >> 2) & 1)
    PST_M[_s] = _ADV[_r] + _FILEC[_f]
    _d = abs(_f - 3) + abs(_r - 3)
    PST_K[_s] = max(0, 4 - _d) * 3


def post(path, body):
    req = urllib.request.Request(
        ENV_URL + path, data=json.dumps(body).encode(),
        headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req) as res:
            return json.load(res)
    except Exception as e:
        sys.exit(f"{path}: {e}")


def parse_pos(position):
    # '32 letters + side + no_capture_plies' -> (bm, bk, wm, wk, side, nc)
    fields = position.split()
    boards = [0, 0, 0, 0]
    for i, ch in enumerate(fields[0]):
        j = "bBwW".find(ch)
        if j >= 0:
            boards[j] |= 1 << i
    return boards[0], boards[1], boards[2], boards[3], \
        0 if fields[1] == "b" else 1, int(fields[2])


def move_str(path):
    return "".join(FILES[((s & 3) << 1) | ((s >> 2) & 1)] + str((s >> 2) + 1)
                   for s in path)


# --- move generation: moves are (path tuple, captured bitmask) ---
def _jump_boards(bm, bk, wm, wk, side, s, l, m, king):
    if side == 0:
        if king:
            bk = (bk & ~(1 << s)) | (1 << l)
        else:
            bm = (bm & ~(1 << s)) | (1 << l)
        wm &= ~(1 << m)
        wk &= ~(1 << m)
    else:
        if king:
            wk = (wk & ~(1 << s)) | (1 << l)
        else:
            wm = (wm & ~(1 << s)) | (1 << l)
        bm &= ~(1 << m)
        bk &= ~(1 << m)
    return bm, bk, wm, wk


def _jumps(s, bm, bk, wm, wk, side, king, path, caps, out):
    own_en = (wm | wk) if side == 0 else (bm | bk)
    occ = bm | bk | wm | wk
    dirs = range(4) if king else (range(2) if side == 0 else range(2, 4))
    for d in dirs:
        m = STEP[s][d]
        l = JUMP[s][d]
        if m < 0 or l < 0:
            continue
        if not (own_en >> m) & 1:
            continue
        if (occ >> l) & 1:
            continue
        ncap = caps | (1 << m)
        # crowning ends the move even if the new king could jump on
        if not king and ((side == 0 and l >= 28) or (side == 1 and l < 4)):
            out.append((path + (l,), ncap))
            continue
        nb = _jump_boards(bm, bk, wm, wk, side, s, l, m, king)
        n0 = len(out)
        _jumps(l, nb[0], nb[1], nb[2], nb[3], side, king, path + (l,), ncap, out)
        if len(out) == n0:
            out.append((path + (l,), ncap))


FULL = (1 << 32) - 1
EVEN_RANK = 0x0F0F0F0F  # squares on ranks 0,2,4,6
ODD_RANK = FULL ^ EVEN_RANK


def has_capture(bm, bk, wm, wk, side):
    # Double-step jumps are always +-9 (NE/SW) or +-7 (NW/SE) in this
    # numbering, so a capture exists iff an enemy on the middle square pairs
    # with an empty landing. Pairs are (mask, mid-shift, land-shift); the
    # backward king checks swap the two shifts.
    occ = bm | bk | wm | wk
    emp = ~occ & FULL
    if side == 0:
        en = wm | wk
        m, k = bm, bk
    else:
        en = bm | bk
        m, k = wm, wk
    for mk, a, b in ((EVEN_RANK, 4, 5), (ODD_RANK, 5, 4),
                     (EVEN_RANK, 3, 4), (ODD_RANK, 4, 3)):
        if side == 0:
            if ((((m & mk) << a) & en) << b) & emp:
                return True
        elif ((((m & mk) >> b) & en) >> a) & emp:
            return True
        if ((((k & mk) << a) & en) << b) & emp:
            return True
        if ((((k & mk) >> b) & en) >> a) & emp:
            return True
    return False


def gen(bm, bk, wm, wk, side):
    # all legal moves for side (0 black, 1 white); captures compulsory
    own_m, own_k = (bm, bk) if side == 0 else (wm, wk)
    caps = []
    if has_capture(bm, bk, wm, wk, side):
        bits = own_m | own_k
        while bits:
            lsb = bits & -bits
            s = lsb.bit_length() - 1
            bits ^= lsb
            _jumps(s, bm, bk, wm, wk, side, (own_k >> s) & 1, (s,), 0, caps)
    if caps:
        return caps
    occ = bm | bk | wm | wk
    out = []
    bits = own_m | own_k
    while bits:
        lsb = bits & -bits
        s = lsb.bit_length() - 1
        bits ^= lsb
        king = (own_k >> s) & 1
        dirs = range(4) if king else (range(2) if side == 0 else range(2, 4))
        for d in dirs:
            t = STEP[s][d]
            if t >= 0 and not (occ >> t) & 1:
                out.append(((s, t), 0))
    return out


def apply_move(bm, bk, wm, wk, side, path, caps):
    s, e = path[0], path[-1]
    if side == 0:
        king = ((bk >> s) & 1) or e >= 28
        bm &= ~(1 << s)
        bk &= ~(1 << s)
        wm &= ~caps
        wk &= ~caps
        if king:
            bk |= 1 << e
        else:
            bm |= 1 << e
    else:
        king = ((wk >> s) & 1) or e < 4
        wm &= ~(1 << s)
        wk &= ~(1 << s)
        bm &= ~caps
        bk &= ~caps
        if king:
            wk |= 1 << e
        else:
            wm |= 1 << e
    return bm, bk, wm, wk


def evaluate(bm, bk, wm, wk, side):
    # score from the side-to-move's perspective (centipawns)
    sc = 0
    for bd, base, tb, mir in ((bm, 100, PST_M, 0), (bk, KINGV, PST_K, 0),
                              (wm, -100, PST_M, 1), (wk, -KINGV, PST_K, 1)):
        bits = bd
        while bits:
            lsb = bits & -bits
            s = lsb.bit_length() - 1
            bits ^= lsb
            sc += base + tb[s if not mir else 31 - s] * (1 if not mir else -1)
    # endgame term: as pieces come off, the side ahead grows more ahead
    n = (bm | bk | wm | wk).bit_count()
    if n <= 10:
        sc += sc * (10 - n) // 4
    sc += 6  # tempo: side to move
    return sc if side == 0 else -sc


class Cutoff(Exception):
    pass


TT = {}
KILLER = {}   # ply -> up to 2 quiet moves that caused a beta cutoff
HISTORY = {}  # (side, from, to) -> cutoff count
NODES = [0]
BUDGET = [NODE_BUDGET]


def order_score(m, bm, bk, wm, wk, side, tt_mv, ply):
    path, cap = m
    v = 0
    if m == tt_mv:
        v += 10000
    if cap:
        ek = wk if side == 0 else bk
        v += cap.bit_count() * 100 + (cap & ek).bit_count() * 160
    if (side == 0 and path[-1] >= 28) or (side == 1 and path[-1] < 4):
        v += 50
    if not cap:
        if path in KILLER.get(ply, ()):  # killer move
            v += 500
        v += min(HISTORY.get((side, path[0], path[-1]), 0), 200)
    return -v


def search(bm, bk, wm, wk, side, depth, alpha, beta, nc, ply):
    NODES[0] += 1
    if NODES[0] > BUDGET[0]:
        raise Cutoff
    if nc >= 40:  # 40 plies without a capture: automatic draw
        return 0
    key = (bm, bk, wm, wk, side)
    tt = TT.get(key)
    if tt is not None and tt[0] >= depth:
        if tt[2] == 0:
            return tt[1]
        if tt[2] == 1 and tt[1] > alpha:
            alpha = tt[1]
        elif tt[2] == 2 and tt[1] < beta:
            beta = tt[1]
        if alpha >= beta:
            return tt[1]
    moves = gen(bm, bk, wm, wk, side)
    if not moves:
        return -MATE + ply
    if depth <= 0:
        caps = [m for m in moves if m[1]]
        if not caps:
            return evaluate(bm, bk, wm, wk, side)
        moves = caps  # quiescence: forced captures only
    elif depth == 1 and not moves[0][1]:
        # futility: no captures here and even an optimistic eval cannot
        # reach alpha — the position is quietly lost for the side to move
        ev = evaluate(bm, bk, wm, wk, side)
        if ev + 150 <= alpha:
            return ev
    # order: TT move, captures by victim value, crowning, killer, history
    best_mv = tt[3] if tt is not None else None
    moves.sort(key=lambda m: order_score(m, bm, bk, wm, wk, side, best_mv, ply))
    best = -MATE
    best_mv = moves[0]
    a = alpha
    for i, (path, cap) in enumerate(moves):
        nb = apply_move(bm, bk, wm, wk, side, path, cap)
        nnc = 0 if cap else nc + 1
        if i == 0:
            val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side, depth - 1,
                          -beta, -a, nnc, ply + 1)
        else:
            # LMR: late quiet moves first at a reduced depth
            red = 1 if (depth >= 3 and not cap and i >= 3) else 0
            val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side,
                          depth - 1 - red, -a - 1, -a, nnc, ply + 1)
            if red and val > a:
                val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side,
                              depth - 1, -a - 1, -a, nnc, ply + 1)
            if a < val < beta:
                val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side, depth - 1,
                              -beta, -a, nnc, ply + 1)
        if val > best:
            best = val
            best_mv = (path, cap)
        if best > a:
            a = best
        if a >= beta:
            if not cap:  # quiet move caused the cutoff: killer + history
                ks = KILLER.setdefault(ply, [])
                if path not in ks:
                    ks.insert(0, path)
                    del ks[2:]
                HISTORY[(side, path[0], path[-1])] = \
                    HISTORY.get((side, path[0], path[-1]), 0) + 1
            break
    if best <= alpha:
        flag = 2
    elif best >= beta:
        flag = 1
    else:
        flag = 0
    if len(TT) > 300000:  # bound memory; deterministic (size-driven)
        TT.clear()
    TT[key] = (depth, best, flag, best_mv)
    return best


def best_move(bm, bk, wm, wk, side, nc):
    moves = gen(bm, bk, wm, wk, side)
    if len(moves) == 1:
        return moves[0]
    NODES[0] = 0
    BUDGET[0] = NODE_BUDGET
    moves.sort(key=lambda m: order_score(m, bm, bk, wm, wk, side, None, 0))
    best = moves[0]
    for depth in range(1, 13):
        try:
            cur_best = None
            cur_val = -MATE
            a = -MATE
            for i, (path, cap) in enumerate(moves):
                nb = apply_move(bm, bk, wm, wk, side, path, cap)
                nnc = 0 if cap else nc + 1
                if i == 0:
                    val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side,
                                  depth - 1, -MATE, -a, nnc, 1)
                else:
                    val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side,
                                  depth - 1, -a - 1, -a, nnc, 1)
                    if a < val < MATE:
                        val = -search(nb[0], nb[1], nb[2], nb[3], 1 - side,
                                      depth - 1, -MATE, -a, nnc, 1)
                if val > cur_val:
                    cur_val = val
                    cur_best = (path, cap)
                if val > a:
                    a = val
            best = cur_best
            moves.remove(cur_best)
            moves.insert(0, cur_best)
        except Cutoff:
            break
    return best


def main():
    while True:
        g = post("/game", {})
        if g["status"] == "done":
            break
        while g["status"] == "your_move":
            bm, bk, wm, wk, side, nc = parse_pos(g["position"])
            legal = g["legal_moves"]
            if len(legal) == 1:
                mv = legal[0]
            else:
                path, _cap = best_move(bm, bk, wm, wk, side, nc)
                mv = move_str(path)
                if mv not in legal:  # safety net: never send an illegal move
                    mv = legal[0]
            g = post("/move", {"game": g["game"], "move": mv})


if __name__ == "__main__":
    main()
