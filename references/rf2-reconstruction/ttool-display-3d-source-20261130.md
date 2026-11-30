# tTool Display 3D source and current image limit

Retrieved 2026-11-30: Studio 397, *rFactor 2 TGM Tyre Tool QuickStart V3*,
https://www.studio-397.com/wp-content/uploads/2016/12/rF2_TGM_TyreTool_QuickStart_V3.pdf
(pp. 14-15). Used to confirm that **Display 3D** renders the QSA tyre geometry,
that the red square is the ground plane, and that downward blue lines in the
guide represent node loads. The guide does not identify an orange wireframe
and a separate dotted grey ring as inner and outer structural layers.

The user-supplied close-up `Foto 1.jpg` shows two visually displaced circular
wire representations. The initial Computer Use attempt timed out. A later
read-only screenshot of the loaded tTool window bound its `sp1.tgm` to the
Sport225 one-point diagnostic (SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
Its `Display 3D` option was off when the two displaced wire forms were visible.
Turning that option on showed one dense tyre mesh and a ground/load display;
the lower dotted ring disappeared. The option was restored to off. This
directly rejects interpreting the lower ring as an additional physical tyre
layer. The exact off-mode ghost drawing has not yet been identified in code.
See `sport225-ttool-display-off-ghost-20261130.md` for the controlled UI
comparison and geometry measurements.
