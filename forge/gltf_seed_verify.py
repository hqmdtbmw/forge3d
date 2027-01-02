"""Independent world-space geometry check for the static glTF seed adapter.

Appearance, animation, rigging and physical fidelity are not certified.
"""
import numpy as np


def verify_geometry(graph,doc,buffers,mappings):
    from .gltf_seed import _accessor
    from .character_glb_verify import _matrix
    max_error=0.;count=0
    for row in mappings:
        world=np.eye(4)
        for ni in row["source_path"]:
            n=doc["nodes"][ni]
            if "matrix" in n:local=np.asarray(n["matrix"],float).reshape(4,4,order="F")
            else:
                local=_matrix(n.get("translation",[0,0,0]),n.get("rotation",[0,0,0,1]))
                local[:3,:3]=local[:3,:3]@np.diag(n.get("scale",[1,1,1]))
            world=world@local
        recorded=np.asarray(row["world_matrix_column_major"]).reshape(4,4,order="F")
        if not np.allclose(world,recorded,rtol=0,atol=1e-9):
            raise ValueError("source transform provenance mismatch")
        prim=doc["meshes"][row["source_mesh"]]["primitives"][row["source_primitive"]]
        pos=_accessor(doc,buffers,prim["attributes"]["POSITION"],"position").astype(float)
        indices=(_accessor(doc,buffers,prim["indices"],"index") if "indices" in prim else np.arange(len(pos)))
        expected_faces=indices.reshape(-1,3)
        if np.linalg.det(world[:3,:3])<0:expected_faces=expected_faces[:,[0,2,1]]
        geom=graph.nodes[row["geometry"]].spec()
        inst=graph.nodes[row["instance"]].spec()
        mat=doc.get("materials",[])[prim["material"]] if "material" in prim else {}
        base=mat.get("pbrMetallicRoughness",{}).get("baseColorFactor",[1,1,1,1])[:3]
        if (geom["kind"]!="surface" or inst["inputs"]!=[row["geometry"],row["material"]] or
            not np.array_equal(expected_faces,np.asarray(geom["params"]["triangles"])) or
            graph.nodes[row["material"]].spec()["params"]["albedo"]!=base):
            raise ValueError("source topology or instance binding mismatch")
        source_world=(np.column_stack((pos,np.ones(len(pos))))@world.T)[:,:3]
        target_world=np.asarray(geom["params"]["vertices"],float)+inst["params"]["translation"]
        if source_world.shape!=target_world.shape:raise ValueError("source vertex count mismatch")
        error=float(np.linalg.norm(source_world-target_world,axis=1).max())
        max_error=max(max_error,error);count+=len(pos)
        if not np.allclose(source_world,target_world,rtol=1e-12,atol=1e-9):
            raise ValueError("source world-space position mismatch")
    return {"passed":True,"instances":len(mappings),"vertices_checked":count,
            "max_world_error_m":max_error,
            "scope":"positions, triangle winding, instance bindings and base-colour factors only"}
