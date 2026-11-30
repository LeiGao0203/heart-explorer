"""Trace existing open mesh boundaries for conservative display checks."""
import bmesh

def boundary_loops(mesh):
    bm=bmesh.new();bm.from_mesh(mesh);bm.verts.ensure_lookup_table();graph={}
    for e in bm.edges:
        if e.is_boundary:
            a,b=[v.index for v in e.verts];graph.setdefault(a,set()).add(b);graph.setdefault(b,set()).add(a)
    groups=[];todo=set(graph)
    while todo:
        start=min(todo);loop=[start];prev=None;current=start
        while True:
            choices=sorted(graph[current]-({prev} if prev is not None else set()))
            nxt=next((v for v in choices if v not in loop or v==start),None)
            if nxt is None:raise ValueError('Branched vessel boundary')
            if nxt==start:break
            loop.append(nxt);prev,current=current,nxt
        todo.difference_update(loop);groups.append(loop)
    bm.free();return groups
