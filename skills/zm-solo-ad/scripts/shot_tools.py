"""Optional Blender utilities. Input distances use the current scene's Blender units.
No scene presets, output side effects, texture dependency or required aspect ratio.
"""
from math import radians
from mathutils import Vector, Quaternion
from bpy_extras.object_utils import world_to_camera_view
import bpy

def compose(scene,eye,target,width,focus=None,fstop=4.0,roll=0.0,sensor=25.,camera=None):
    """Frame a world-space width across the focal plane. Call before inserting camera keys."""
    o=camera or scene.camera
    if o is None or o.type!='CAMERA' or o.parent or o.constraints:raise ValueError('需要无父级与约束的活动透视相机')
    if width<=0 or fstop<=0 or sensor<=0:raise ValueError('检查焦平面视宽、光圈和传感器')
    a,b=Vector(eye),Vector(target)
    if (a-b).length<1e-6:raise ValueError('机位与目标重合')
    q=(b-a).to_track_quat('-Z','Y')@Quaternion((0,0,1),radians(roll))
    lens=sensor*(b-a).length/width
    distance=((Vector(focus) if focus is not None else b)-a).dot(q@Vector((0,0,-1)))
    d=o.data
    if not d.clip_start<distance<d.clip_end:raise ValueError('对焦点落在可见范围之外')
    o.location=a;o.rotation_mode='QUATERNION';o.rotation_quaternion=q
    d.type='PERSP';d.sensor_fit='HORIZONTAL';d.sensor_width=sensor;d.lens=lens
    d.dof.use_dof=True;d.dof.focus_object=None;d.dof.aperture_fstop=fstop;d.dof.focus_distance=distance
    return lens,distance

def camera_key(scene,t):
    o=scene.camera
    for target,attrs in [(o,['location','rotation_quaternion']),(o.data,['lens']),(o.data.dof,['focus_distance','aperture_fstop'])]:
        for name in attrs:target.keyframe_insert(data_path=name,frame=t)

def project(scene,objects,camera=None):
    """Conservative projected bounds of evaluated bounding boxes, origin top left, fractions of frame.
    Does not detect occlusion, compositor cropping, panorama, lens distortion or motion blur.
    """
    camera=camera or scene.camera
    bpy.context.view_layer.update()
    dep=bpy.context.evaluated_depsgraph_get()
    cam=camera.evaluated_get(dep)
    result=[]
    for raw in objects:
        ob=raw.evaluated_get(dep)
        if ob.type not in {'MESH','CURVE','SURFACE','FONT','META'}:continue
        p=[world_to_camera_view(scene,cam,ob.matrix_world@Vector(q)) for q in ob.bound_box]
        area=[min(q.x for q in p),1-max(q.y for q in p),max(q.x for q in p),1-min(q.y for q in p)]
        result.append({'name':raw.name,'bounds_ltrb':[round(q,5) for q in area],
                       'inside':min(area)>=0 and max(area)<=1 and all(cam.data.clip_start<q.z<cam.data.clip_end for q in p)})
    return result

def clearance(objects,normal=(0,0,1),point=(0,0,0)):
    """Smallest signed evaluated vertex distance to a plane. Excludes displacement and particles."""
    n=Vector(normal)
    if not n.length:raise ValueError('平面法线长度应大于零')
    n.normalize();p=Vector(point)
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    result={}
    for raw in objects:
        if raw.type!='MESH':continue
        o=raw.evaluated_get(dg);mat=o.matrix_world
        local=mat.to_3x3().transposed()@n
        offset=(mat.translation-p).dot(n)
        if len(o.data.vertices):result[raw.name]=min(v.co.dot(local)+offset for v in o.data.vertices)
    return result


def inspect_surface(scene,objects):
    """Review the visible mesh itself at the current frame, never a collision proxy.
    Counts are diagnostic. Intentional openings, seams and wire details may be valid.
    Does not guarantee a mesh is free from self-intersections or shader/normal defects.
    """
    import bmesh
    from math import isfinite
    bpy.context.view_layer.update()
    deps=bpy.context.evaluated_depsgraph_get()
    result=[]
    for obj in objects:
        if obj.type!='MESH':raise ValueError('要检查实际网格 '+obj.name)
        evaluated=obj.evaluated_get(deps)
        bm=bmesh.new()
        try:
            bm.from_mesh(evaluated.data)
            summary={'object':obj.name,'frame':scene.frame_current-scene.frame_start,
                'vertices':len(bm.verts),'faces':len(bm.faces),
                'invalid_coords':sum(not all(map(isfinite,v.co)) for v in bm.verts),
                'unused_vertices':sum(not v.link_faces for v in bm.verts),
                'open_edges':sum(e.is_boundary for e in bm.edges),
                'crowded_edges':sum(len(e.link_faces)>2 for e in bm.edges),
                'opposing_winding':sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
                'zero_faces':sum(not f.calc_area()>0 for f in bm.faces)}
            if summary['crowded_edges']:
                summary['edge_samples']=[i for i,e in enumerate(bm.edges) if len(e.link_faces)>2][:6]
            if summary['unused_vertices']:
                summary['vertex_samples']=[i for i,v in enumerate(bm.verts) if not v.link_faces][:6]
            result.append(summary)
        finally:
            bm.free()
    return result

def examine_frame():
    import argparse,sys,json
    if '--' not in sys.argv:raise ValueError('在 -- 后面给出零起帧号与可见物件名')
    p=argparse.ArgumentParser(description='只读复查实际画面网格，计数为疑点，不能取代实帧')
    p.add_argument('--inspect-surface',action='store_true',required=True)
    p.add_argument('frame',type=int)
    p.add_argument('names',nargs='+')
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    scene=bpy.context.scene
    if not 0<=a.frame<=scene.frame_end-scene.frame_start:raise ValueError('工程帧号越界')
    current=scene.frame_current;sub=scene.frame_subframe
    try:
        scene.frame_set(scene.frame_start+a.frame)
        for row in inspect_surface(scene,[scene.objects[name] for name in a.names]):
            print('SURFACE',json.dumps(row,ensure_ascii=False))
    finally:scene.frame_set(current,subframe=sub)

if __name__=='__main__':
    import sys
    if '--inspect-surface' in sys.argv:examine_frame()
