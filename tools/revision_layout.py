"""Deterministic family layout. Input/output contain IDs and numbers only.

Editor coordinates describe horizontal presentation, not genealogy. Generation
levels come exclusively from the reviewed working edges. No registry is edited.
"""
from collections import defaultdict, deque
import heapq
import math


class Union:
    def __init__(self, ids): self.p = {i: i for i in ids}
    def find(self, i):
        if self.p[i] != i: self.p[i] = self.find(self.p[i])
        return self.p[i]
    def join(self, a, b): self.p[self.find(b)] = self.find(a)


def make_layout(working, id_map, presentation, previous):
    ids = sorted(i for i, c in working['cards'].items() if c['visible'])
    visible = set(ids)
    representatives = {m: i for i, c in working['cards'].items() for m in c['members']}
    edges = working['edges']
    # Earlier saved scopes are retained for anchors still in this view. The last
    # all-tree value wins for a repeated ID; group-only positions are fallbacks.
    manual, group_manual = {}, {}
    for key, view in presentation.get('layout_by_view', {}).items():
        scope = key.split('|', 1)[0]
        for editor_id, x in view.items():
            if editor_id.startswith('_') or not isinstance(x, (int, float)): continue
            canonical = representatives.get(id_map.get(editor_id, editor_id))
            if canonical not in visible or not math.isfinite(x): continue
            (manual if scope == 'all' else group_manual)[canonical] = float(x)
    for i, x in group_manual.items(): manual.setdefault(i, x)

    same, components = Union(ids), Union(ids)
    neighbors = defaultdict(set)
    for e in edges:
        a, b = e['person_a_id'], e['person_b_id']
        assert a in visible and b in visible
        components.join(a, b); neighbors[a].add(b); neighbors[b].add(a)
        if e['relationship_type'] in ('spouse', 'sibling'): same.join(a, b)
    units = defaultdict(list)
    for i in ids: units[same.find(i)].append(i)
    children, parents = defaultdict(set), defaultdict(set)
    for e in edges:
        if e['relationship_type'] != 'parent-child': continue
        a, b = same.find(e['person_a_id']), same.find(e['person_b_id'])
        assert a != b, 'Conflicting generation constraint'
        children[a].add(b); parents[b].add(a)
    degree = {u: len(parents[u]) for u in units}
    queue = deque(sorted(u for u in units if not degree[u]))
    ranks = {u: 0 for u in units}; visited = 0
    while queue:
        u = queue.popleft(); visited += 1
        for v in sorted(children[u]):
            ranks[v] = max(ranks[v], ranks[u] + 1)
            degree[v] -= 1
            if not degree[v]: queue.append(v)
    assert visited == len(units), 'Parentage cycle must be reviewed, never hidden'
    rank = {i: ranks[same.find(i)] for i in ids}
    W, H, STEP, GAP = 280, 180, 334, 32
    # Scale editor presentation units to the larger readable public cards.
    pinned = {i: x * 1.6 for i, x in manual.items()}
    prior = {}
    for i in ids:
        for m in [i] + working['cards'][i]['members']:
            if m in previous:
                prior[i] = previous[m]['x'] * (1.6 if manual else 1)
                break
    groups = defaultdict(list)
    for i in ids: groups[components.find(i)].append(i)
    nodes = {}; right_edge = max(pinned.values(), default=0) + W + 420
    component_list = sorted(groups.values(), key=lambda ms: (-sum(i in pinned for i in ms), -len(ms), ms[0]))
    for component_index, members in enumerate(component_list):
        fixed = {i: pinned[i] for i in members if i in pinned}
        # If no all-tree presentation exists, existing public coordinates remain
        # exact anchors, with new cards placed in free generation rows nearby.
        if not manual: fixed.update({i: prior[i] for i in members if i in prior})
        component_prior = prior if fixed else {}
        xs = dict(fixed)
        if not fixed:
            xs[members[0]] = right_edge
        frontier = deque(xs)
        seen = set(xs)
        while frontier:
            i = frontier.popleft()
            for j in sorted(neighbors[i]):
                if j in seen: continue
                xs[j] = component_prior.get(j, xs[i]); seen.add(j); frontier.append(j)
        for i in members: xs.setdefault(i, right_edge)
        rows = defaultdict(list)
        for i in members: rows[rank[i]].append(i)

        def free_x(wanted, occupied):
            candidates = [wanted]
            for x in occupied: candidates.extend((x - W - GAP, x + W + GAP))
            return min((x for x in candidates if all(abs(x - a) >= W + GAP - .01 for a in occupied)), key=lambda x: (abs(x - wanted), x))

        for sweep in range(12):
            for level in sorted(rows, reverse=bool(sweep % 2)):
                row = rows[level]
                occupied = [fixed[i] for i in row if i in fixed]
                assert all(abs(a-b) >= W+20 for k,a in enumerate(occupied) for b in occupied[k+1:]), 'Manual anchors overlap at this card size'
                order = sorted((i for i in row if i not in fixed), key=lambda i: (sum(xs[n] for n in neighbors[i])/max(1,len(neighbors[i])), i))
                for i in order:
                    ns = neighbors[i]
                    desired = sum(xs[n] for n in ns)/len(ns) if ns else xs[i]
                    if i in component_prior: desired = .85 * desired + .15 * component_prior[i]
                    xs[i] = free_x(desired, occupied); occupied.append(xs[i])
        min_rank = min(rank[i] for i in members)
        for i in members:
            nodes[i] = dict(x=round(xs[i], 3), y=100+(rank[i]-min_rank)*STEP, w=W, h=H, rank=rank[i]-min_rank, group=f'family-{component_index+1}')
        right_edge = max(right_edge, max(xs.values()) + W + 420)
    group_meta = []
    for n, members in enumerate(component_list):
        ns = [nodes[i] for i in members]
        x, y = min(v['x'] for v in ns)-35, min(v['y'] for v in ns)-80
        group_meta.append(dict(id=f'family-{n+1}', members=members, tree=True, title='Семейная схема · ревизия 399' if n == 0 else 'Отдельная группа источников', subtitle='Рабочие объединения сохраняют исходные записи и степень уверенности', x=x, y=y, w=max(v['x']+W for v in ns)+35-x, h=max(v['y']+H for v in ns)+35-y, nodes=[dict(id=i, **nodes[i]) for i in members]))
    for e in edges:
        if e['relationship_type'] == 'parent-child':
            assert nodes[e['person_b_id']]['y'] >= nodes[e['person_a_id']]['y'] + H + 80
    for k,a in enumerate(ids):
        for b in ids[k+1:]:
            x,y=nodes[a],nodes[b]
            assert x['x']+W <= y['x'] or y['x']+W <= x['x'] or x['y']+H <= y['y'] or y['y']+H <= x['y'], (a,b)
    routes = route_edges(nodes, edges)
    return dict(nodes=nodes, groups=group_meta, routes=routes, manual_x=manual, editor_unit_scale=1.6, manual_anchor_count=len(manual), generation_direction='down', card_size=[W,H])


def route_edges(nodes, edges):
    """Orthogonal grid routing around every card, with a bend/use penalty."""
    ports = {}
    xs, ys = set(), set()
    for n in nodes.values():
        xs.update((n['x']-20, n['x']+n['w']+20))
        ys.update((n['y']-25, n['y']+n['h']+25))
    for e in edges:
        a,b=nodes[e['person_a_id']],nodes[e['person_b_id']]
        if e['relationship_type']=='parent-child':
            others=sorted(x['person_a_id'] for x in edges if x['relationship_type']=='parent-child' and x['person_b_id']==e['person_b_id'])
            offset=(others.index(e['person_a_id'])-(len(others)-1)/2)*44
            start=(a['x']+a['w']/2,a['y']+a['h']);end=(b['x']+b['w']/2+offset,b['y'])
            p=(start[0],start[1]+25);q=(end[0],end[1]-25)
        else:
            if a['x']>b['x']: a,b=b,a
            start=(a['x']+a['w'],a['y']+a['h']*.54);end=(b['x'],b['y']+b['h']*.54)
            p=(start[0]+20,start[1]);q=(end[0]-20,end[1])
        ports[e['relationship_id']]=(start,p,q,end)
        xs.update((p[0],q[0]));ys.update((p[1],q[1]))
    xs.update((min(xs)-80,max(xs)+80));ys.update((min(ys)-50,max(ys)+50))
    X,Y=sorted(xs),sorted(ys);xi={x:i for i,x in enumerate(X)};yi={y:i for i,y in enumerate(Y)}
    rects=[(n['x']-8,n['y']-8,n['x']+n['w']+8,n['y']+n['h']+8) for n in nodes.values()]
    blocked_cache={};used=defaultdict(int)
    def available(a,b):
        key=tuple(sorted((a,b)))
        if key in blocked_cache:return blocked_cache[key]
        x1,y1=X[a[0]],Y[a[1]];x2,y2=X[b[0]],Y[b[1]]
        result=not any((l< x1 < r and max(min(y1,y2),t)<min(max(y1,y2),bot)) if x1==x2 else (t< y1 < bot and max(min(x1,x2),l)<min(max(x1,x2),r)) for l,t,r,bot in rects)
        blocked_cache[key]=result;return result
    routes={}
    for e in sorted(edges,key=lambda e:(e['relationship_type']!='spouse',e['relationship_id'])):
        start,p,q,end=ports[e['relationship_id']];s=(xi[p[0]],yi[p[1]]);goal=(xi[q[0]],yi[q[1]])
        heap=[(0,0,s[0],s[1],-1)];cost={(s[0],s[1],-1):0};back={};last=None
        while heap:
            _,g,x,y,d=heapq.heappop(heap);key=(x,y,d)
            if g!=cost.get(key):continue
            if (x,y)==goal:last=key;break
            for xx,yy,dd in ((x-1,y,0),(x+1,y,0),(x,y-1,1),(x,y+1,1)):
                if not(0<=xx<len(X) and 0<=yy<len(Y)) or not available((x,y),(xx,yy)):continue
                length=abs(X[x]-X[xx])+abs(Y[y]-Y[yy]);segment=tuple(sorted(((x,y),(xx,yy))))
                ng=g+length+(45 if d>=0 and d!=dd else 0)+used[segment]*min(length*.12,24)
                k=(xx,yy,dd)
                if ng>=cost.get(k,float('inf')):continue
                cost[k]=ng;back[k]=key;heuristic=abs(X[xx]-q[0])+abs(Y[yy]-q[1]);heapq.heappush(heap,(ng+heuristic,ng,xx,yy,dd))
        assert last is not None, ('Unroutable edge',e['relationship_id'])
        path=[]
        while last is not None:
            path.append((X[last[0]],Y[last[1]]));last=back.get(last)
        path.reverse()
        for aa,bb in zip(path,path[1:]):used[tuple(sorted(((xi[aa[0]],yi[aa[1]]),(xi[bb[0]],yi[bb[1]]))))]+=1
        points=[start,*path,end];simple=[]
        for point in points:
            if simple and point==simple[-1]:continue
            while len(simple)>1 and ((simple[-2][0]==simple[-1][0]==point[0]) or (simple[-2][1]==simple[-1][1]==point[1])):simple.pop()
            simple.append(point)
        # The only permitted card intersections are the two endpoint stubs.
        for aa,bb in zip(simple,simple[1:]):
            for pid,n in nodes.items():
                if pid in (e['person_a_id'],e['person_b_id']):continue
                l,t,r,bot=n['x'],n['y'],n['x']+n['w'],n['y']+n['h']
                crossing=(l<aa[0]<r and max(min(aa[1],bb[1]),t)<min(max(aa[1],bb[1]),bot)) if aa[0]==bb[0] else (t<aa[1]<bot and max(min(aa[0],bb[0]),l)<min(max(aa[0],bb[0]),r))
                assert not crossing,(e['relationship_id'],pid)
        a,b=max(zip(simple,simple[1:]),key=lambda ab:abs(ab[0][0]-ab[1][0])+abs(ab[0][1]-ab[1][1]))
        routes[e['relationship_id']]=dict(points=[[round(x,3),round(y,3)] for x,y in simple], label=[round((a[0]+b[0])/2,3),round((a[1]+b[1])/2-12,3)])
    return routes
