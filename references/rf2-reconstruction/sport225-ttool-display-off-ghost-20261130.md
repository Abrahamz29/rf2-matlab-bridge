# Sport225 tTool: lower dotted ring is display-mode-specific

Observed 2026-11-30 in the live tTool viewport by the root agent. The loaded
`pTool/sp1.tgm` was verified against SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
It declares 49 profile nodes, two structural layers and 122 circumferential
sections. The earlier UI reading of 19 nodes was corrected from the source
file and is not used as a model dimension.

With **Display 3D OFF**, the viewport showed the upper colored wire torus and
the lower dotted grey ring, separated by the red ground-reference line. This
matched the layout of the user-supplied cropped photo. Switching **Display 3D
ON** changed the viewport to one dense magenta tyre torus over a blue ground
rectangle with downward red load lines, and the lower dotted ring disappeared.
The root agent then restored the OFF mode. This A/B display toggle establishes
that the lower dotted ring is a display-mode-specific graphic, not a second
physical structural layer of the tyre. It does **not** establish whether that
graphic is an undeformed reference, a projection, a shadow or another overlay.

Source reconstruction from the same hashed TGM using
`tyres.reconstruction.qsa_geometry.geometry_from_tgm` yields 49 paired inner
and outer profile nodes with point-to-point wall offsets of 0.005703366–0.0170
m, while the profile radii span roughly 0.208–0.315 m. The two QSA layers
share the wheel axis in `qsa_initialization.build_mesh`; the large screen-space
separation is not their physical wall thickness. This is source geometry,
separate from the viewport A/B observation.

The Studio 397 *TGM Tyre Tool QuickStart V3* describes Display 3D, the red
ground plane and load lines, but does not name this lower dotted graphic:
https://www.studio-397.com/wp-content/uploads/2016/12/rF2_TGM_TyreTool_QuickStart_V3.pdf
(retrieved 2026-11-30). The installed ModMode binary has the `Display 3D`
literal at file offset 16,355,840 (mapped VA `0x140f9a600`); renderer xrefs
and off-mode draw semantics remain unverified.
