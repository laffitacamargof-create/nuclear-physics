# OPTIONAL compatibility helper for older connectors only.
# Existing connectors that call GET /runs/{run_id}/visualization need no patch.
# The backend commit below is the first commit in this branch containing
# qcol.visualization.build_visualization_payload().
BACKEND_COMMIT = "8a6de18a88104b35304d4815fdc804d749158114"


def _visualization(rec):
    """Read-only projection of the optimized JW VQE circuit; never the exact reference."""
    try:
        from qcol.visualization import build_visualization_payload
        return build_visualization_payload(rec)
    except Exception as exc:
        return {
            "schema_version": "qsv-physics/1.1",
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
