# -*- coding: utf-8 -*-
"""Генерация лабиринта: перемешивание комнат, реконфигурация, граф проходов."""
from itertools import product

from ..constants import GEN_CENTER, SIZES, SPECIAL, STARTS
from .geometry import IN, side_slots, special_slots


def shuffled(r, slots, rng, start_slots=(), include_starts=True):
    result=[None]*SIZES[r]
    special=list(sorted(SPECIAL[r]));rng.shuffle(special)
    for i,n in zip(slots,special): result[i]=n
    if r==3 and include_starts:
        starts=list(sorted(STARTS));rng.shuffle(starts)
        for i,n in zip(start_slots,starts): result[i]=n
    ordinary=[i for i in range(1,SIZES[r]+1)
              if i not in SPECIAL[r] and not(include_starts and r==3 and i in STARTS)]
    rng.shuffle(ordinary)
    for i,n in zip((i for i,x in enumerate(result) if x is None),ordinary):result[i]=n
    return tuple(result)

def gap(r,layout,rng):
    if r==1:return None
    n=SIZES[r];return rng.choice([i for i in range(n) if layout[i] not in SPECIAL[r] and layout[(i+1)%n] not in SPECIAL[r]])

def reconstruct(old,h,rng,has_starts=True):
    lay={} if old is None else dict(old[0]); gaps={} if old is None else dict(old[1])
    before=dict(lay)
    lay[1]=shuffled(1,[1,3,5,7],rng)
    # Keep one boss on each axis; all four normal rooms occupy corners.
    if h%4==0:
        blocked=set() if h%8==0 else {IN[3][i] for i in special_slots(3,lay[3])}
        eligible=[i for i in range(16) if IN[2][i] is not None and lay[1][IN[2][i]] not in SPECIAL[1] and i not in blocked]
        # A bijection to the four S1 corners: all sides choose the same
        # clockwise or counterclockwise corner. Never share a bonus room.
        patterns = [[4*s+delta for s in range(4)] for delta in (1,3)]
        valid = [slots for slots in patterns if all(i in eligible for i in slots)]
        if not valid:
            raise RuntimeError('Не найдено взаимно однозначное соединение С2–С1.')
        slots = rng.choice(valid)
        lay[2]=shuffled(2,slots,rng);gaps[2]=gap(2,lay[2],rng)
    if h%8==0:
        eligible=[i for i in range(24) if IN[3][i] is not None and lay[2][IN[3][i]] not in SPECIAL[2]]
        # Select one miniboss per side, with four different inward destinations.
        choices = [[i for i in side_slots(3,s) if i in eligible] for s in range(4)]
        valid = [positions for positions in product(*choices)
                 if len({IN[3][i] for i in positions}) == 4]
        if not valid:
            raise RuntimeError('Не найдены четыре уникальных входа С3–С2.')
        slots = rng.choice(valid)
        start_slots=([rng.choice([i for i in side_slots(3,s) if i!=slots[s]]) for s in range(4)]
                     if has_starts else [])
        lay[3]=shuffled(3,slots,rng,start_slots,include_starts=has_starts);gaps[3]=gap(3,lay[3],rng)
    gaps[1]=rng.randrange(2)  # parity of the four disjoint bonus–boss pairs
    if old is not None:
        for r in (2,3):
            if h%(4 if r==2 else 8):assert lay[r]==before[r] and gaps[r]==old[1][r]
    return lay,gaps

def makegraph(state,mode,bypass,has_starts=True):
    lay,gaps=state
    g={GEN_CENTER:set(),**{(r,n):set() for r in SIZES for n in range(1,SIZES[r]+1)}}
    def add(a,b):g[a].add(b);g[b].add(a)
    for r in SIZES:
        n=SIZES[r]
        for i in range(n):
            if (i%2==gaps[r] if r==1 else i!=gaps[r]):
                add((r,lay[r][i]),(r,lay[r][(i+1)%n]))
    for n in SPECIAL[1]:add((1,n),GEN_CENTER)
    # Exactly four inward passages per border; ordinary rooms cannot bypass minibosses.
    for r in (2,3):
        targets = set()
        for i,j in IN[r].items():
            if j is None:continue
            a,b=(r,lay[r][i]),(r-1,lay[r-1][j])
            if a[1] in SPECIAL[r]:
                if b[1] in SPECIAL[r-1] or b in targets:
                    raise ValueError(f'Некорректный переход С{r}–С{r-1}: повторная цель или босс.')
                targets.add(b)
                add(a,b)
        if len(targets) != 4:
            raise ValueError(f'С{r}–С{r-1}: требуется четыре уникальных входа.')
    return g
