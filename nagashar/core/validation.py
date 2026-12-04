# -*- coding: utf-8 -*-
"""Проверка лабиринта: метрики графа, инварианты, валидация сохранений."""
import collections

from ..constants import (
    BONUS_ROOMS, BOSS_ROOMS, CENTER, FLOORS, GENERATOR_MODEL, GENERATOR_VERSION,
    GEN_CENTER, MINIBOSS_ROOMS, PASSAGE_COUNT, SIZES, SPECIAL
)
from .geometry import INITIAL_POS, side_slots
from .generator import makegraph


def graph_from_edges(edges):
    graph = {r:set() for r in INITIAL_POS}
    for a,b in edges:graph[a].add(b);graph[b].add(a)
    return graph

def boss(v):return v[0] and v[1] in SPECIAL[v[0]]
def distances(g):
    d={GEN_CENTER:0};q=collections.deque([GEN_CENTER])
    while q:
        v=q.popleft()
        for u in g[v]:
            if u not in d:d[u]=d[v]+1;q.append(u)
    return d

def fightdist(g):
    # cost of entering boss room, start outside center; reverse shortest paths
    d={GEN_CENTER:0};q=collections.deque([GEN_CENTER])
    while q:
        v=q.popleft();w=int(bool(boss(v)))
        for u in g[v]:
            x=d[v]+w
            if x<d.get(u,999):
                d[u]=x
                if w:q.append(u)
                else:q.appendleft(u)
    return d

def check(g,lay,mode,bypass):
    for r in SIZES:
        assert len(set(lay[r]))==SIZES[r]
        for s in range(4):assert sum(lay[r][i] in SPECIAL[r] for i in side_slots(r,s))==1
        for n in SPECIAL[r]:
            ns=g[r,n];assert sum(a==r for a,b in ns)==(1 if r==1 else 2)
            assert sum(a==r-1 for a,b in ns)==1
            assert all(not boss(v) for v in ns if v[0]!=r)
            assert sum(a>r for a,b in ns)==0
    assert len(g[GEN_CENTER])==4
    assert all(v[0]==1 and boss(v) for v in g[GEN_CENTER])
    assert len(distances(g))==49
    assert all(len(g[v])>0 for v in g)
    for r in (2,3):
        for n in range(1,SIZES[r]+1):
            assert sum(a==r-1 for a,b in g[r,n])==int(n in SPECIAL[r])
        destinations = [v for n in SPECIAL[r] for v in g[r,n] if v[0]==r-1]
        assert len(destinations)==len(set(destinations))==4
    for n in (1,3,5,7):
        ns=g[1,n]
        assert len(ns)==2
        assert sum(a==1 and b in SPECIAL[1] for a,b in ns)==1
        assert sum(a==2 and b in SPECIAL[2] for a,b in ns)==1
    assert sum(map(len,g.values()))//2==PASSAGE_COUNT


def valid_saved_maps(versions):
    """Reject incompatible or damaged graphs, including rewind history."""
    try:
        if not versions: return False
        for entries in versions:
            if len(entries) != 7: return False
            for f, entry in zip(FLOORS, entries):
                if entry.get('generator_model') != GENERATOR_MODEL or entry.get('generator_version') != GENERATOR_VERSION:
                    return False
                if entry.get('has_starts') != (f != 'Г'): return False
                lay = {int(k):tuple(v) for k,v in entry['layout'].items()}
                gaps = {int(k):v for k,v in entry['gaps'].items()}
                expected = makegraph((lay,gaps),'C',0,has_starts=f!='Г')
                def rid(v): return CENTER if v==GEN_CENTER else f'С{v[0]}-{v[1]:02d}'
                edges = {tuple(sorted((rid(a),rid(b)))) for a,ns in expected.items() for b in ns}
                actual = {tuple(sorted(x)) for x in entry['passages_by_room_ids']}
                if actual != edges or len(actual) != PASSAGE_COUNT: return False
                check(expected,lay,'C',0)
                # Explicit checks survive Python's -O mode.
                graph = graph_from_edges(actual)
                minis = {f'С2-{n:02d}' for n in MINIBOSS_ROOMS[2]}
                if any(len(graph[b]) != 2 or len(graph[b] & set(BONUS_ROOMS)) != 1 or CENTER not in graph[b] for b in BOSS_ROOMS): return False
                if any(len(graph[b]) != 2 or len(graph[b] & set(BOSS_ROOMS)) != 1 or len(graph[b] & minis) != 1 for b in BONUS_ROOMS): return False
                for r in (2,3):
                    destinations = [v for n in MINIBOSS_ROOMS[r] for v in graph[f'С{r}-{n:02d}'] if v.startswith(f'С{r-1}-')]
                    if len(destinations)!=4 or len(set(destinations))!=4: return False
        return True
    except (KeyError, TypeError, ValueError, IndexError, AssertionError, RuntimeError):
        return False
