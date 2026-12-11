# Add this helper beside _pack() in nuclear_connector.py.
# The backend commit below is the first commit in this branch containing
# qcol.visualization.build_visualization_payload().
BACKEND_COMMIT = "c84015f5d4a0bf37df48222fdac7806c4477d256"


def _visualization(rec):
    """Read-only projection of the optimized JW VQE circuit; never the exact reference."""
    try:
        from qcol.visualization import build_visualization_payload
        return build_visualization_payload(rec)
    except Exception as exc:
        return {
            "schema_version": "qsv-physics/1.0",
            "run_id": str(getattr(rec, "run_id", "")),
            "available": False,
            "reason": ("Visualization projection failed: " + str(exc))[:300],
            "nodes": [],
            "couplings": [],
        }


# Then add this one key to the dictionary constructed inside _pack():
#     "visualization": _visualization(rec),
#
# For example:
#     d = {"run_id": rec.run_id, "events": _compact(rec), "snapshot": snap,
#          "visualization": _visualization(rec),
#          "evidence_b64": _b64(rec.evidence_archive), ...}
