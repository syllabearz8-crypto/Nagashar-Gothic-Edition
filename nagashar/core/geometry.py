# -*- coding: utf-8 -*-
"""Геометрия лабиринта: кольца, координаты комнат, связи колец."""
from ..constants import CENTER, FLOORS, SIZES, SPECIAL


def ring_coords(r):
    lo, hi = 3-r, 3+r
    points = [(x, lo) for x in range(lo, hi+1)]
    points += [(hi, y) for y in range(lo+1, hi+1)]
    points += [(x, hi) for x in range(hi-1, lo-1, -1)]
    points += [(lo, y) for y in range(hi-1, lo, -1)]
    return points

RCOORD = {1: ring_coords(1), 2: ring_coords(2), 3: ring_coords(3)}
INITIAL_POS = {CENTER: (3, 3)}
for layer, points in RCOORD.items():
    for number, pos in enumerate(points, 1):
        INITIAL_POS[f"С{layer}-{number:02d}"] = pos

def room_layer_room(room_id):
    if room_id == CENTER:
        return 0, 0
    return int(room_id[1]), int(room_id[3:])

def normalize_floor(floor):
    floor = str(floor).strip().upper()
    return floor if floor in FLOORS else FLOORS[0]


def coords(r):
    a,b=3-r,3+r
    return [(x,a) for x in range(a,b+1)]+[(b,y) for y in range(a+1,b+1)]+[(x,b) for x in range(b-1,a-1,-1)]+[(a,y) for y in range(b-1,a,-1)]
R={r:coords(r) for r in SIZES}
INDEX={r:{p:i for i,p in enumerate(R[r])} for r in R}
IN={}
for r in (2,3):
    IN[r]={i:next((INDEX[r-1][q] for q in [(x-1,y),(x+1,y),(x,y-1),(x,y+1)] if q in INDEX[r-1]),None) for i,(x,y) in enumerate(R[r])}

def special_slots(r, layout):return {i for i,n in enumerate(layout) if n in SPECIAL[r]}
def side_slots(r,s):return range(2*r*s+1,2*r*(s+1))
