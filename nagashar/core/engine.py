# -*- coding: utf-8 -*-
"""Игровое состояние: цикл, этажи, заключённые, история, сохранения."""
import copy
import random

from ..constants import *  # noqa: F401,F403 — игровые константы используются по именам
from .geometry import INITIAL_POS, RCOORD
from .generator import makegraph, reconstruct
from .validation import check, graph_from_edges, valid_saved_maps
from .visibility import STATE_LABELS, Visibility


class Engine:
    """Общая партия, стабильные ID демипланов, управляемая реконфигурация."""
    def __init__(self, maze_data=None, seed=None):
        # Подписчики переживают повторный __init__ (full_reset, миграция в load).
        if not hasattr(self, '_listeners'):
            self._listeners = []
        self.seed = random.SystemRandom().getrandbits(63) if seed is None else int(seed)
        self.elapsed = 0
        self.cycle = 1
        self.cycle_started = False
        self.floors = INITIAL_FLOORS[:]
        self.prisoners = []
        self.notes = ''
        self.log = ['[Цикл 1 · 00:00] Нагашар 1.5.3: обходы мини-боссов запрещены на обоих кольцах.']
        self.party_checkpoint = None
        self.completed_floors = []
        self.route = self._route_from(self.floors[4])
        self.maze_data = []
        self.maze_versions = []
        self.maze_version = 0
        self.history = []
        self.visibility = Visibility()
        self._reconstruct(full=True)
        self.reset_history()

    def subscribe(self, fn):
        """Подписывает fn() на изменения состояния; возвращает fn для отписки."""
        self._listeners.append(fn)
        return fn

    def unsubscribe(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self):
        for fn in self._listeners:
            fn()

    def _rng(self, *parts):
        return random.Random(':'.join(map(str, (self.seed, self.cycle, *parts))))

    def _route_from(self, anchor):
        if anchor == 'Г': return ['Г']
        index = self.floors.index(anchor)
        order = self.floors[index:] + self.floors[:index]
        return [f for f in order if f != 'Г' and f not in self.completed_floors] + ['Г']

    def set_initial_route(self, floor):
        if not self.prisoners and self.party_checkpoint is None:
            self.route = self._route_from(floor)
            self._notify()

    def _reconstruct(self, full=False):
        hour = self.elapsed // 60
        entries = []
        for f in FLOORS:
            old = None if full or not self.maze_data else self.maze_data[FLOORS.index(f)]
            previous = None if old is None else ({int(k):tuple(v) for k,v in old['layout'].items()}, {int(k):v for k,v in old['gaps'].items()})
            rng = self._rng('layout', f, hour)
            has_starts = f != 'Г'
            bypass = 0  # Neither ring border permits ordinary bypasses
            for attempt in range(500):
                state = reconstruct(previous, 0 if full else hour, rng, has_starts=has_starts)
                lay,gaps = state
                if previous is not None and any(lay[r]==previous[0][r] for r in SIZES if hour % (INTERVALS[r]//60)==0):
                    continue
                g = makegraph(state,'C',bypass,has_starts=has_starts)
                check(g,lay,'C',bypass)
                if sum(len(ns)==1 for v,ns in g.items() if v!=GEN_CENTER)>4:
                    continue
                break
            else:
                raise RuntimeError('Не удалось подобрать допустимую конфигурацию.')
            def rid(v): return CENTER if v==GEN_CENTER else f'С{v[0]}-{v[1]:02d}'
            edges = sorted({tuple(sorted((rid(a),rid(b)))) for a,ns in g.items() for b in ns})
            entries.append(dict(floor=FLOORS.index(f)+1,generator_model=GENERATOR_MODEL,generator_version=GENERATOR_VERSION,has_starts=has_starts,layout=lay,gaps=gaps,bypass=bypass,passages_by_room_ids=edges))
        self.maze_data = entries
        self.maze_versions.append(entries)
        self.maze_version = len(self.maze_versions)-1

    def current_layout(self, floor_id=None):
        f = floor_id or self.floors[4]
        entry = self.maze_data[FLOORS.index(f)]
        pos_to_room = {(3,3):CENTER}
        for r in SIZES:
            values=entry['layout'].get(r,entry['layout'].get(str(r)))
            for p,n in zip(RCOORD[r],values):pos_to_room[p]=f'С{r}-{n:02d}'
        return pos_to_room,{v:k for k,v in pos_to_room.items()}

    def active_passages(self,floor_id):
        return {tuple(x) for x in self.maze_data[FLOORS.index(floor_id)]['passages_by_room_ids']}

    @staticmethod
    def _graph_from_edges(edges):
        return graph_from_edges(edges)

    def boss_approach_rooms(self,floor_id,boss_room=BOSS_ROOM):
        return sorted(x for x in self._graph_from_edges(self.active_passages(floor_id))[boss_room] if x.startswith('С1-'))
    def boss_approach_count(self,floor_id,boss_room=BOSS_ROOM):return len(self.boss_approach_rooms(floor_id,boss_room))
    def boss_approach_summary(self,floor_id):return '/'.join(str(self.boss_approach_count(floor_id,r)) for r in BOSS_ROOMS)
    def floor_route_status(self,floor_id):
        edges=self.active_passages(floor_id);g=self._graph_from_edges(edges)
        seen={CENTER};q=[CENTER]
        while q:
            for v in g[q.pop()]-seen:seen.add(v);q.append(v)
        starts = STARTS if floor_id != 'Г' else ()
        return sum(f'С3-{n:02d}' in seen for n in starts), bool(g[CENTER]),len(edges)

    @property
    def clock(self):return f'{self.elapsed//60:02d}:{self.elapsed%60:02d}'
    @property
    def remaining(self):return 1440-self.elapsed
    def log_event(self,text):self.log.append(f'[Цикл {self.cycle} · {self.clock}] {text}')
    def floor_number(self,floor_id):return self.floors.index(floor_id)+1
    def floor_name(self,floor_id):return f'{self.floor_number(floor_id)}·{floor_id}'
    def next_floor(self,floor_id):
        if floor_id=='Г':return None
        if floor_id in self.completed_floors:
            return self.party_checkpoint['floor'] if self.party_checkpoint else self.route[0]
        if floor_id not in self.route:return self.route[0]
        return next((f for f in self.route[self.route.index(floor_id)+1:] if f not in self.completed_floors),'Г')

    def center_transition(self,prisoner,corner=None):
        if prisoner.get('escaped') or int(prisoner['layer'])!=0:raise ValueError('Заключённый должен быть в центре.')
        old=prisoner['floor'];dest=self.next_floor(old)
        if dest is None:
            prisoner['escaped']=True
            self.log_event(f'{prisoner["name"]}: вышел из Нагашара.');self.checkpoint_current();self._notify();return None
        if corner not in range(1,5):raise ValueError('Выбери один из четырёх углов.')
        rid=self.current_layout(dest)[0][CORNERS[corner-1]]
        prisoner.update(floor=dest,layer=3,room=int(rid[3:]))
        self.log_event(f'{prisoner["name"]}: {old} → {self.floor_name(dest)}/{rid}.')
        self.checkpoint_current();self._notify();return dest,rid

    def can_secure(self,p):
        # Automatic shared checkpoints exist only at designated S3 starts, never on floor Г.
        if not p or p.get('escaped') or p.get('floor') == 'Г':
            return False
        if int(p.get('layer',3)) != 3 or int(p.get('room',0)) not in STARTS:
            return False
        return p['floor'] in self.route and p['floor'] not in self.completed_floors

    def secure_checkpoint(self,p):
        if not self.can_secure(p):
            return False
        f=p['floor'];i=self.route.index(f)
        self.completed_floors=list(dict.fromkeys(self.completed_floors+self.route[:i]))
        return self.set_party_checkpoint(f,3,int(p['room']),actor=p.get('name','Игрок'),automatic=True)

    def set_party_checkpoint(self,floor,layer,room,actor='Ведущий',automatic=False):
        if floor not in FLOORS or layer not in (0,1,2,3):
            raise ValueError('Неверный этаж или слой контрольной точки.')
        if layer == 0:
            room = 0
        elif not 1 <= int(room) <= SIZES[layer]:
            raise ValueError('Номер комнаты не существует на выбранном слое.')
        room = int(room)
        if automatic and floor in self.route:
            i=self.route.index(floor)
            self.completed_floors=list(dict.fromkeys(self.completed_floors+self.route[:i]))
        else:
            self.completed_floors=[f for f in self.completed_floors if f != floor]
        self.party_checkpoint={'floor':floor,'layer':layer,'room':room}
        for prisoner in self.prisoners:
            prisoner.update(return_floor=floor, return_layer=layer, return_room=room)
        self.route=self._route_from(floor)
        location=CENTER if layer==0 else f'С{layer}-{room:02d}'
        self.log_event(f'{actor}: установлена общая контрольная точка {self.floor_name(floor)}/{location}; пройдено {len(self.completed_floors)}/6. Таймер не изменён.')
        self.checkpoint_current()
        self._notify()
        return True

    def respawn_location(self,p):
        if p.get('return_floor') in FLOORS:
            return p['return_floor'],int(p.get('return_layer',3)),int(p.get('return_room',4))
        cp=self.party_checkpoint
        if cp:
            return cp['floor'],int(cp.get('layer',3)),int(cp['room'])
        return p['start_floor'],int(p.get('start_layer',3)),int(p['start_room'])

    def reset_prisoner(self,p,reason='смерть / возврат ведущим'):
        f,layer,n=self.respawn_location(p)
        p.update(floor=f,layer=layer,room=n,escaped=False)
        location=CENTER if layer==0 else f'С{layer}-{n:02d}'
        self.log_event(f'{p["name"]}: возврат {self.floor_name(f)}/{location}; {reason}. Таймер продолжается.')
        self.checkpoint_current()
        self._notify()

    def toggle_room_visibility(self,floor,rid):
        if floor not in FLOORS:raise ValueError('Неверный этаж.')
        state=self.visibility.toggle(floor,rid)
        self.log_event(f'Экран игроков: {self.floor_name(floor)}/{rid} — {STATE_LABELS[state]}.')
        self.checkpoint_current();self._notify();return state
    def shift_floors(self,manual=False):
        old=self.floors[:];values=[f for f in old if f!='Г'];rng=self._rng('floor-shuffle',self.elapsed,','.join(old))
        rng.shuffle(values)
        if values==[f for f in old if f!='Г']:values[0],values[1]=values[1],values[0]
        values.insert(3,'Г');self.floors=values
        self.log_event(('Ручная' if manual else 'Суточная')+' перестановка: '+' → '.join(values)+'. Г неподвижен.')
    def shift_floors_for_test(self):
        # Не менять маршрут в середине попытки: только положение этажей.
        self.shift_floors(True);self.checkpoint_current();self._notify()
    def reset_cycle(self,automatic=False):
        self.cycle+=1;self.elapsed=0;self.cycle_started=True
        self.shift_floors()
        base=self.party_checkpoint['floor'] if self.party_checkpoint else self.route[0]
        self.route=self._route_from(base)
        for p in self.prisoners:
            if not p.get('escaped'):
                f,layer,n=self.respawn_location(p);p.update(floor=f,layer=layer,room=n)
        self._reconstruct(full=True)
        self.log_event(('Автоматический' if automatic else 'Ручной')+' суточный сброс: новая конфигурация, возврат к закреплённой точке; память сохранена.')
        if not automatic:self.checkpoint_current()
        self._notify()
    def advance(self,minutes):
        minutes=max(0,int(minutes))
        if not minutes:return
        self.checkpoint_current()
        if not self.cycle_started:self.cycle_started=True;self.log_event('Начался общий 24-часовой цикл.')
        for _ in range(minutes):
            self.elapsed+=1
            if self.elapsed>=1440:self.reset_cycle(True)
            elif self.elapsed%60==0:
                layers=[f'С{r}' for r in SIZES if self.elapsed%INTERVALS[r]==0]
                self._reconstruct();self.log_event('Реконфигурация: '+', '.join(layers)+'.')
            self._record_history()
        self._notify()
    def full_reset(self):
        roster=copy.deepcopy(self.prisoners)
        self.__init__()
        self.prisoners=roster
        for p in roster:
            for key in ('return_floor','return_layer','return_room'):
                p.pop(key, None)
            p.update(floor=p['start_floor'],layer=int(p.get('start_layer',3)),room=p['start_room'],memory='',escaped=False)
        if roster:self.route=self._route_from(roster[0]['start_floor'])
        self.log_event('Полный сброс: контрольная точка, прогресс, память и заметки очищены.')
        self.reset_history()
        self._notify()

    def _history_snapshot(self):
        return dict(elapsed=self.elapsed,cycle=self.cycle,cycle_started=self.cycle_started,floors=self.floors[:],prisoners=copy.deepcopy(self.prisoners),notes=self.notes,log_len=len(self.log),maze_version=self.maze_version,party_checkpoint=copy.deepcopy(self.party_checkpoint),completed_floors=self.completed_floors[:],route=self.route[:],visibility=self.visibility.to_dict())
    def _prune_maze_versions(self):
        used=sorted({x['maze_version'] for x in self.history}|{self.maze_version})
        if len(used)==len(self.maze_versions):return
        mapping={x:i for i,x in enumerate(used)};self.maze_versions=[self.maze_versions[i] for i in used]
        for x in self.history:x['maze_version']=mapping[x['maze_version']]
        self.maze_version=mapping[self.maze_version]
    def _record_history(self):
        self.history.append(self._history_snapshot())
        if len(self.history)>HISTORY_MINUTES+1:self.history.pop(0);self._prune_maze_versions()
    def checkpoint_current(self):
        snap=self._history_snapshot()
        if self.history:self.history[-1]=snap
        else:self.history=[snap]
    def reset_history(self):
        self.maze_versions=[self.maze_data];self.maze_version=0;self.history=[self._history_snapshot()]
    def rewind(self,minutes=60):
        minutes=max(1,int(minutes))
        if len(self.history)<=minutes:return False
        idx=len(self.history)-1-minutes;s=copy.deepcopy(self.history[idx])
        for k in ('elapsed','cycle','cycle_started','floors','prisoners','notes','maze_version','party_checkpoint','completed_floors','route'):setattr(self,k,s[k])
        self.visibility=Visibility.from_dict(s.get('visibility'))
        self.log=self.log[:s['log_len']];self.maze_data=self.maze_versions[self.maze_version];self.history=self.history[:idx+1]
        self._prune_maze_versions();self.log_event(f'Откат на {minutes} мин.');self.checkpoint_current();self._notify();return True
    def save(self):
        self.checkpoint_current()
        return dict(schema_version=SCHEMA_VERSION,seed=self.seed,maze_versions=self.maze_versions,history=self.history,log=self.log,**self._history_snapshot())
    def load(self,data):
        version=int(data.get('schema_version',1))
        if version==SCHEMA_VERSION and valid_saved_maps(data.get('maze_versions')):
            self.seed=int(data['seed']);self.maze_versions=copy.deepcopy(data['maze_versions']);self.history=copy.deepcopy(data['history']);self.log=list(data['log'])
            for k in ('elapsed','cycle','cycle_started','floors','prisoners','notes','maze_version','party_checkpoint','completed_floors','route'):setattr(self,k,copy.deepcopy(data[k]))
            self.visibility=Visibility.from_dict(data.get('visibility'))
            self.maze_data=self.maze_versions[self.maze_version]
            self._notify()
            return
        if version>SCHEMA_VERSION:raise ValueError('Сохранение создано более новой версией.')
        # Миграция 1.2: ID комнат/этажей и память сохраняются, прежние карты и история несовместимы.
        self.__init__()
        self.seed=int(data.get('seed',self.seed))
        self.elapsed=int(data.get('elapsed',int(data.get('minutes',0))%1440))%1440
        self.cycle=max(1,int(data.get('cycle',int(data.get('minutes',0))//1440+1)))
        self.cycle_started=bool(data.get('cycle_started',self.elapsed>0))
        floors=list(data.get('floors',INITIAL_FLOORS));floors=floors[::-1] if version<6 else floors
        if len(floors)==7 and set(floors)==set(FLOORS) and floors[3]=='Г':self.floors=floors
        self.prisoners=copy.deepcopy(data.get('prisoners',[]));self.notes=data.get('notes','');self.log=list(data.get('log',[]))
        for p in self.prisoners:
            p.setdefault('escaped',False);p.setdefault('memory','');p.setdefault('group','')
            p.setdefault('start_floor',self.floors[4]);p.setdefault('start_layer',3);p.setdefault('start_room',4)
            p.setdefault('layer',int(p.get('start_layer',3)));p.setdefault('room',int(p.get('start_room',4)))
        cp=copy.deepcopy(data.get('party_checkpoint'))
        if cp:
            cp.setdefault('layer',3)
        self.party_checkpoint=cp
        self.completed_floors=list(data.get('completed_floors',[]))
        base=cp['floor'] if cp else (self.prisoners[0]['start_floor'] if self.prisoners else self.floors[4])
        old_route=data.get('route')
        self.route=list(old_route) if isinstance(old_route,list) and old_route and all(f in FLOORS for f in old_route) else self._route_from(base)
        self._reconstruct(full=True);self.reset_history()
        self.log_event('Миграция 1.5.3: несовместимые карты заменены; переходы С3–С2 и С2–С1 только через мини-боссов; уникальные входы на обоих кольцах; четыре независимые пары бонус–босс. История отката начата заново.')
        self.checkpoint_current()
        self._notify()
