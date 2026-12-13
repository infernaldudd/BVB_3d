# BVB Basel — legacy ticket machine and transit assets

## Ticket machine — V3 flat-front rebuild

**[Download current game GLB](assets/BVB_legacy_ticket_machine_PBR.glb)** (3.09 MB, embedded PBR maps up to 512 px) or **[compact GLB](assets/BVB_legacy_ticket_machine_compact_PBR.glb)** (1.69 MB, maps up to 384 px). Both are V3 with 43 meshes and 1,986 triangles. The full-resolution model and individual regenerated maps can be rebuilt from source.

The front cabinet, curved aluminium fascia, trim and controls now share one planar, non-overlapping surface. The screen and ticket outlet are true recessed cavities. No stacked bezels, floating circular labels or ribs.

- [V3 repair and technical handoff](docs/PLANAR_FRONT_V3.md)
- [V3 quantitative re-import QA](qa/QA_V3.json)
- [V3 three-quarter preview](previews/V3_three_quarter.png) and [ticket slot detail](previews/V3_slot_detail.png)
- [Original photographic references](references/)
- [V1 technical handoff](docs/HANDOFF.md) and [V2 repair notes](docs/FLAT_FRONT_FIX.md) (historical only)
- [Historical V1 OBJ and textures](assets/obj/) — **not V3**; regenerate the current OBJ from source if needed.

### Rebuild full-resolution GLB, OBJ and textures

From the repository root on Linux or WSL (DejaVu font paths are Linux-style):

```bash
python -m pip install -r source/requirements.txt
python source/build_bvb_ticket_machine.py
```

Source uses Shapely 2.1+ constrained triangulation. Outputs go to source/. Units are metres, +Z up and -Y front in the source coordinate system; import the GLB with the importer's normal axis conversion. Estimate: ~0.795 × 0.49 × 1.552 m including roof fitting. No manufacturer dimensions or official map were available. Static prop, not an interactive ticket machine. Neutral diffuse review only; final engine shading has not been validated.

## Additional assets

[VNW Rheinliner R7](assets/VNW_Rheinliner_R7/) — see its own README, exports and QA.
