"""Pick a semantic mesh face and pin its editable vertices in the journal."""
from .mesh_spatial import Index


def pick_wire(journal,revision,node,index,origin,direction,*,max_distance=float("inf")):
    """Ray is in mesh-local metres. A hit returns a revision-bound wire hash.

    This does not mutate the scene. Edits must still use apply_paged_mesh and
    its compare-and-swap head check. Historical picks cannot edit a newer head.
    """
    graph=journal.checkout(revision)
    tree=Index.for_node(index,graph,node,journal.blobs)
    hit=tree.ray(origin,direction,max_distance=max_distance)
    if hit is None:return {"hit":None,"wire":None,"revision":revision}
    face=tree.mesh.face(hit["face_index"])
    wire=journal.pin_paged_mesh(revision,node,face["vertices"])
    return {"hit":hit,"wire":wire,"revision":revision,"source_hash":graph.source_hash,
            "node":node,"space":"mesh-local-metres"}
