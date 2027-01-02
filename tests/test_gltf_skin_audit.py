import json,struct
import numpy as np
import pytest
from forge.gltf_skin_audit import inspect


def fixture(path,bad=False):
    arrays=[np.array([[0,1,2,3]],'u1'),np.array([[.2,.2,.2,.2]],'<f4'),
            np.array([[4,0,0,0]],'u1'),np.array([[.2,0,0,0]],'<f4')]
    buf=b'';views=[];acc=[]
    for a in arrays:
        pad=(-len(buf))%4;buf+=b'\0'*pad
        views.append({'buffer':0,'byteOffset':len(buf),'byteLength':a.nbytes})
        acc.append({'bufferView':len(views)-1,'componentType':5121 if a.dtype.itemsize==1 else 5126,
                    'type':'VEC4','count':1})
        buf+=a.tobytes()
    acc.append({'componentType':5126,'type':'VEC3','count':2 if bad else 1})
    doc={'buffers':[{'byteLength':len(buf)}],'bufferViews':views,'accessors':acc,
         'nodes':[{'mesh':0,'skin':0}]+[{} for _ in range(5)],'skins':[{'joints':[1,2,3,4,5]}],
         'meshes':[{'primitives':[{'attributes':{'POSITION':4,'JOINTS_0':0,'WEIGHTS_0':1,
                                                'JOINTS_1':2,'WEIGHTS_1':3}}]}]}
    js=json.dumps(doc).encode();js+=b' '*((-len(js))%4);buf+=b'\0'*((-len(buf))%4)
    raw=struct.pack('<4sII',b'glTF',2,12+8+len(js)+8+len(buf))
    raw+=struct.pack('<II',len(js),0x4e4f534a)+js+struct.pack('<II',len(buf),0x004e4942)+buf
    path.write_bytes(raw)


def test_extra_influences_are_not_silently_discarded(tmp_path):
    p=tmp_path/'a.glb';fixture(p);r=inspect(p)
    assert r['max_active']==5 and r['vertices_over_four']==1


def test_rejects_mismatched_vertex_counts(tmp_path):
    p=tmp_path/'bad.glb';fixture(p,True)
    with pytest.raises(ValueError):inspect(p)


def test_rejects_truncation(tmp_path):
    p=tmp_path/'bad.glb';fixture(p);p.write_bytes(p.read_bytes()[:-4])
    with pytest.raises(ValueError):inspect(p)
