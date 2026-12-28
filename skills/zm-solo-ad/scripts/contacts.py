"""Read-only checks on evaluated scene meshes. Run inside Blender, not on unknown files."""
import math
from collections import defaultdict
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from studio import need

def number(x):
    return type(x) in (int,float) and math.isfinite(x)

def vec(x):
    need(type(x)==list and len(x)==3 and all(map(number,x)), '平面需要三个有限坐标')
    return Vector(x)

def window(rule,total):
    v=rule.get('range',[0,total])
    need(type(v)==list and len(v)==2 and all(type(x)==int for x in v) and 0<=v[0]<v[1]<=total,
         '碰撞区间按零起帧 [开始,结束) 填写')
    return v

class Shape:
    """Cache vertices in world coordinates for just this sample. BVHs built on demand."""
    def __init__(self,ob):
        self.name=ob.name
        need(ob.type=='MESH','请先将接触物或代理转为网格 '+self.name)
        need(not ob.is_instancer,'先实现实例再检查 '+self.name)
        for m in ob.modifiers:
            need(m.show_viewport==m.show_render,'视口与渲染修改器不同，先对齐 '+self.name)
            if m.type=='SUBSURF' and m.show_render:
                need(m.levels==m.render_levels,'细分级别不同，先对齐 '+self.name)
        self.mat=ob.matrix_world.copy()
        self.v=[self.mat@p.co for p in ob.data.vertices]
        need(self.v and len(ob.data.polygons) and all(math.isfinite(x) for p in self.v for x in p),
             '网格为空或坐标非法 '+self.name)
        self.lo=tuple(min(p[i] for p in self.v) for i in range(3))
        self.hi=tuple(max(p[i] for p in self.v) for i in range(3))
        self.mesh=ob.data
        self.tree=None
        self.parts=None
    def build(self):
        if self.tree is None:
            self.tris=[tuple(t.vertices) for t in self.mesh.loop_triangles]
            need(self.tris,'没有三角面 '+self.name)
            self.tree=BVHTree.FromPolygons(self.v,self.tris,all_triangles=True)
        return self.tree
    def components(self):
        if self.parts is not None:return self.parts
        self.build()
        faces=defaultdict(list)
        parent=list(range(len(self.v)))
        def find(x):
            while parent[x]!=x:
                parent[x]=parent[parent[x]];x=parent[x]
            return x
        for a,b,c in self.tris:
            for i,j in ((a,b),(b,c),(c,a)):
                faces[min(i,j),max(i,j)].append(i<j)
                parent[find(i)]=find(j)
        need(all(len(x)==2 and x[0]!=x[1] for x in faces.values()),
             'solid 需要闭合且绕序一致的实体，请封口或采用可靠的闭合代理 '+self.name)
        self.parts=[self.v[k] for k in {find(t[0]) for t in self.tris}]
        return self.parts

def interior(p,shape):
    """Closed meshes. Sum triangle solid angles in double precision at the query point.

    Avoid offsetting successive float32 BVH hits, which can round back onto the
    same face. Even-odd fill keeps nested shells hollow regardless of orientation.
    See Van Oosterom & Strackee (1983) and Jacobson, Kavan & Sorkine-Hornung (2013).
    """
    if any(p[j]<shape.lo[j] or p[j]>shape.hi[j] for j in range(3)):return False
    eps=max(max(shape.hi[j]-shape.lo[j] for j in range(3))*1e-7,1e-10)
    near=shape.build().find_nearest(p)[3]
    if near is None or near<=eps:return True
    px,py,pz=p
    unit=[]
    for x,y,z in shape.v:
        x-=px;y-=py;z-=pz
        length=math.hypot(x,y,z)
        if length<=eps:return True
        unit.append((x/length,y/length,z/length))
    def half_angle(i,j,k):
        x,y,z=unit[i]; a,b,c=unit[j]; u,v,w=unit[k]
        det=x*(b*w-c*v)+y*(c*u-a*w)+z*(a*v-b*u)
        den=1+x*(a+u)+y*(b+v)+z*(c+w)+a*u+b*v+c*w
        return math.atan2(det,den)
    winding=math.fsum(half_angle(*tri) for tri in shape.tris)/math.tau
    shells=round(winding)
    need(abs(winding-shells)<1e-5, '内外判定不稳定，请检查闭合面与尺度 '+shape.name)
    return bool(shells%2)

def separated(a,b,intersections):
    # A separating supporting plane proves touching is harmless even on a tilted platform.
    tol=max(max(x.hi[k]-x.lo[k] for x in (a,b) for k in range(3))*2e-7,1e-12)
    for i,j in intersections[:6]:
        for ob,t in ((a,i),(b,j)):
            u,v,w=(ob.v[h] for h in ob.tris[t])
            n=(v-u).cross(w-u)
            if not n.length:continue
            n.normalize()
            left=[(p-u).dot(n) for p in a.v];right=[(p-u).dot(n) for p in b.v]
            if min(left)>=max(right)-tol or min(right)>=max(left)-tol:return True
    return False

def pair(a,b):
    # Positive separation or exact axis-aligned tangency is safe for solid volumes.
    aa=a.components();bb=b.components()
    if any(min(a.hi[j],b.hi[j])<=max(a.lo[j],b.lo[j]) for j in range(3)):return ''
    hits=a.tree.overlap(b.tree)
    if hits:return '' if separated(a,b,hits) else '表面相交或接触不明，检查接缝和代理'
    if any(interior(p,b) for p in aa) or any(interior(p,a) for p in bb):
        return '实体包含，检查内外边界'
    return ''

def plane(a,rule,ref):
    normal=vec(rule.get('normal',[0,0,1]));point=vec(rule['point'])
    if ref:
        point=ref.mat@point
        normal=ref.mat.to_3x3().inverted().transposed()@normal
    need(normal.length>0,'支撑面法线不能为零')
    normal.normalize()
    tol=rule['tolerance']
    gap=min((v-point).dot(normal) for v in a.v)
    if gap < -tol:return gap,'穿过平面'
    if ref:
        top=max((v-point).dot(normal) for v in ref.v)
        if top>tol:return gap,'承托物凸出给定平面，核对局部形变或分离台面与附件'
        if top < -tol:return gap,'指定平面脱离承托物'
    if rule['kind']=='rest':
        if gap>tol:return gap,'应贴合却悬空'
        if ref:
            def touches(x,y):
                tree=y.build()
                for v in x.v:
                    if abs((v-point).dot(normal))>tol:continue
                    d=tree.find_nearest(v)[3]
                    if d is not None and d<=tol:return True
                return False
            if not (touches(a,ref) or touches(ref,a) or a.build().overlap(ref.build())):
                return gap,'未在承托物上找到支点'
    return gap,''

def audit(scene,settings,cfg):
    """Every mesh is declared or accounted for. Groups are useful for fixed trim and proxies."""
    rules=settings.get('checks',[])
    named={rule[k] for rule in rules for k in ('a','b') if k in rule}
    notes=settings.get('outside',{})
    need(type(notes)==dict,'outside 要逐项说明对象或集合')
    covered=set()
    for key,reason in notes.items():
        need(type(reason)==str and len(reason.strip())>=8,'请说明未参与测量的 '+key+' 和核对方法')
        if key.startswith('@'):
            col=bpy.data.collections.get(key[1:])
            need(col is not None and col!=scene.collection,'检查集合名称 '+key)
            covered.update(o.name for o in col.all_objects if o.type=='MESH')
        else:
            need(scene.objects.get(key) is not None,'未找到 '+key)
            covered.add(key)
    missing=sorted({o.name for o in scene.objects if o.type=='MESH'}-named-covered)
    need(len(missing)<=(0 if rules else 1),
         '请补充接触物、代理或非接触说明 outside，漏列网格 '+str(missing[:12]))
    report=inspect(scene,settings,cfg)
    report.update(outside=notes,listed=sorted(named),individual=missing)
    return report

def inspect(scene,settings,cfg):
    total=cfg['frames'];rules=settings.get('checks',[])
    reason=settings.get('isolated','')
    need(isinstance(rules,list) and isinstance(reason,str),'检查项格式错误')
    need(bool(rules)!=bool(reason.strip()),'有承托或相邻物必须列 checks，真正无接触才能单列 isolated 原因')
    need(not reason or len(reason.strip())>=10,'请说明为什么全段没有承托或接触风险')
    spans=[];rates=set()
    results=[]
    for i,c in enumerate(rules):
        kind=c['kind']
        need(kind in ('solid','rest','above'),'检查项只接受 solid、rest 或 above')
        names=[c['a']]
        if 'b' in c:names.append(c['b'])
        need(all(type(x)==str and scene.objects.get(x) is not None for x in names)
             and len(set(names))==len(names),'缺少或重复声明物体 '+str(names))
        if kind=='solid':need(len(names)==2,'实体检查要填写 a 与 b')
        else:
            need(number(c.get('tolerance')) and c['tolerance']>=0,'填写场景单位的非负接触公差')
            need('point' in c,'填写平面点，若指定 b 则按 b 的局部坐标')
        start,end=window(c,total)
        step=c.get('steps',4)
        need(type(step)==int and 1<=step<=64,'每帧细分数应为 1 到 64')
        rates.add(step);spans.append((start,end,i,names))
        results.append(dict(kind=kind,objects=names,samples=0,failures=0,examples=[]))
    # All declared relationships need continuous time coverage. For pickup/landing
    # combine rest with above. A shorter window can make a rule stricter, never erase it.
    def relation(c):
        if c['kind']=='solid':return ('solid',*sorted([c['a'],c['b']]))
        return ('plane',c['a'],c.get('b','world'),tuple(c['point']),tuple(c.get('normal',[0,0,1])))
    required={relation(c) for c in rules}
    def times():
        if not rules:return
        fractions=sorted({j/n for n in rates for j in range(n)})
        for k in range(total):
            active=[(i,ns) for start,end,i,ns in spans if start<=k<end]
            missing=required-{relation(rules[i]) for i,ns in active}
            need(not missing,f'第 {k} 帧起检查时段缺口 {list(missing)[:3]}。补足全片区间，离台用 above，贴合用 rest')
            for f in (fractions if k<total-1 else [0.0]):yield k+f,active
    current=scene.frame_current;fraction=scene.frame_subframe
    try:
        for t,items in times():
            pairs={frozenset(ns) for _,ns in items if len(ns)==2}
            k=int(t)
            scene.frame_set(scene.frame_start+k,subframe=t-k)
            dg=bpy.context.evaluated_depsgraph_get()
            pool={}
            for i,names in items:
                c=rules[i];result=results[i];result['samples']+=1
                for name in names:
                    if name not in pool:
                        ob=bpy.context.view_layer.objects.get(name)
                        need(ob is not None,'物体不在当前视图层 '+name)
                        pool[name]=Shape(ob.evaluated_get(dg))
                a=pool[names[0]]
                if c['kind']=='solid':why=pair(a,pool[names[1]])
                else:
                    d,why=plane(a,c,pool.get(c.get('b')))
                    for key,cmp in [('minimum',min),('maximum',max)]:
                        if key not in result or cmp(result[key][0],d)==d:result[key]=[d,t]
                if why:
                    result['failures']+=1
                    result['last_issue']=t
                    if len(result['examples'])<6:result['examples'].append([t,why])
            # If two tested props come near each other they need a mutual rule as well.
            for j,x in enumerate(pool.values()):
                for y in list(pool.values())[:j]:
                    if frozenset((x.name,y.name)) in pairs:continue
                    meet=all(min(x.hi[h],y.hi[h])>=max(x.lo[h],y.lo[h]) for h in range(3))
                    need(not meet,f'第 {t} 帧包围盒相遇，补查相邻物 {x.name} / {y.name}，重合尚不代表穿模')
    finally:
        scene.frame_set(current,subframe=fraction)
    return dict(pass_geometry=not any(x['failures'] for x in results),checks=results,isolated=reason)
