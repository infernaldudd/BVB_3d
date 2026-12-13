# Ticket machine V3 — genuinely planar front

This replaces V2's stacked fascia and trim with a single exterior plane at Y = -0.245 m. Green steel, aluminium, two bezels, coin detail and circular graphics are mutually exclusive planar material regions rather than overlapping objects. LCD and ticket openings retain real recessed geometry; the ticket pocket is enclosed with dark back and four return surfaces. No protruding ticket lip, ribs, floating labels or front screw stacks. The plinth service seam is printed in its front texture. The roof fitting from the top-down reference is included; exact function and dimensions are unknown.

## Verified exports

43 named meshes, 1,986 triangles in each GLB. Re-imported all three local variants and projected actual GLB front triangles: maximum plane error < 0.1 micrometre; summed overlap approximately 8.66e-12 square metres (floating-point tolerance); coverage error approximately 4.39e-8 square metres. The expected front region excludes both apertures. The game GLB uses embedded maps up to 512 px; compact uses up to 384 px. Full-resolution GLB is available by running the source. See [QA_V3.json](../qa/QA_V3.json) for checks and SHA-256.

## Visual review

Neutral diffuse textured previews inspected from front and three-quarter angles; corrected clipped heading, repeated side decals and the incorrect textured blank screen panel. [Three-quarter](../previews/V3_three_quarter.png), [ticket detail](../previews/V3_slot_detail.png). Not a Cycles/PBR or Unreal render; target-engine reflections and depth behavior require final confirmation. Original dimensions are photographic estimates. Side map and payment graphic are illustrative rather than official artwork.

Earlier V1 OBJ/MTL, V1 preview images, V2 notes and older QA reports remain for history. Use current GLB or regenerate the OBJ from the V3 source; do not use the historical OBJ for the flat fix.
