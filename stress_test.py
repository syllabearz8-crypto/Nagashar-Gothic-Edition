"""Массовая проверка движка Gothic Edition 1.6.0."""
from nagashar import Engine, FLOORS, CENTER, STARTS, BOSS_ROOMS, MINIBOSS_ROOMS, BONUS_ROOMS, PASSAGE_COUNT, fightdist, room_layer_room
import json
from collections import Counter


def run(seeds=10, cycles=6):
    checked = 0
    fights = Counter()
    for seed in range(seeds):
        e = Engine(seed=seed)
        for _ in range(cycles * 24):
            for floor in FLOORS:
                entry = e.maze_data[FLOORS.index(floor)]
                edges = e.active_passages(floor)
                graph = e._graph_from_edges(edges)
                _, room_to_pos = e.current_layout(floor)
                assert len(edges) == PASSAGE_COUNT and len(room_to_pos) == 49
                assert graph[CENTER] == set(BOSS_ROOMS)
                assert entry["has_starts"] == (floor != "Г")
                assert e.floor_route_status(floor) == (0 if floor == "Г" else 4, True, PASSAGE_COUNT)
                assert all(e.boss_approach_count(floor, room) == 1 for room in BOSS_ROOMS)
                assert sum(len(ns) == 1 for v, ns in graph.items() if v != CENTER) <= 4
                for a, b in edges:
                    pa, pb = room_to_pos[a], room_to_pos[b]
                    assert abs(pa[0]-pb[0]) + abs(pa[1]-pb[1]) == 1
                for b in BONUS_ROOMS:
                    assert len(graph[b])==2
                    assert len(graph[b]&set(BOSS_ROOMS))==1
                    assert len(graph[b]&{f"С2-{n:02d}" for n in MINIBOSS_ROOMS[2]})==1
                for n in range(1,17):
                    assert len(graph[f"С2-{n:02d}"]&set(BONUS_ROOMS))==int(n in MINIBOSS_ROOMS[2])
                for r, count in ((2,16),(3,24)):
                    for n in range(1,count+1):
                        assert sum(v.startswith(f"С{r-1}-") for v in graph[f"С{r}-{n:02d}"])==int(n in MINIBOSS_ROOMS[r])
                for r in (2,3):
                    destinations = [v for n in MINIBOSS_ROOMS[r] for v in graph[f'С{r}-{n:02d}'] if v.startswith(f'С{r-1}-')]
                    assert len(destinations)==len(set(destinations))==4
                gg={room_layer_room(v):{room_layer_room(u) for u in ns} for v,ns in graph.items()}
                d=fightdist(gg)
                assert len(d)==49
                if floor!='Г':
                    for n in STARTS:
                        assert d[3,n]==3
                        fights[d[3,n]]+=1
                checked += 1
            e.advance(60)
    return {"seeds": seeds, "cycles": cycles, "floor_configurations_checked": checked, "start_routes": sum(fights.values()), "minimum_key_fights": dict(fights)}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
