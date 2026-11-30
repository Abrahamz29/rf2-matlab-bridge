# Runtime terrain triangle metric (`aac390`)

Date: 2026-11-30. Source: retained local Mod Mode executable
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
Read with the local GNU `objdump` at VA `0x140aac390..0x140aac582`; no binary
was transmitted. This is an implementation source, not an external publication.

The caller passes a terrain object, one 24-byte primitive record, and a point
of three doubles. The primitive's first three uint32 values index 64-byte
vertex records at terrain `+0x98`. Only vertex X (`+0x18`) and Z (`+0x28`),
and point X/Z, enter this metric; Y does not. For ordered vertices A, B, C:

| Edge | Numerator | Squared length |
|---|---|---|
| AB | `(Ax-Bx)*(Pz-Az) + (Bz-Az)*(Px-Ax)` | `(Ax-Bx)^2 + (Bz-Az)^2` |
| AC | `(Cx-Ax)*(Pz-Az) + (Az-Cz)*(Px-Ax)` | `(Cx-Ax)^2 + (Az-Cz)^2` |
| BC | `(Bx-Cx)*(Pz-Bz) + (Cz-Bz)*(Px-Bx)` | `(Bx-Cx)^2 + (Cz-Bz)^2` |

For each edge, the squared length is rounded double-to-single, passed to
hardware `rsqrtss`, converted single-to-double, then multiplied by its
numerator. The function returns `max(max(AB, AC), BC)` in that order. The
result is a signed X/Z edge-distance metric, **not** Euclidean distance to a
triangle or the later 3D contact depth. For A=(0,0), B=(1,0), C=(0,1),
P=(0.25,0.25), it is -0.25; P=(-0.1,0.25) gives +0.1. Reversing vertex order
changes the signs/selection.

Implementation: `tyres/reconstruction/runtime_terrain_distance.py` accepts
populated vertex/primitive bytes and a supplied `rsqrtss` callback. Its
`distance_provider` adapts native primitive pointer identities to the existing
lazy `select_primitive` in `runtime_collision_candidate_producer.py`. An omitted
callback loads the hash-checked local `rsqrtss` helper; see
`r1-rsqrtss-local-terrain-oracle-20261130.md`. Tests
check the signed metric, Y independence, primitive order, callback operand
rounding, selector integration, and malformed/degenerate input rejection.

This is static reconstruction of finite prepared inputs. It has no same-call
native output comparison. It excludes degenerate/nonfinite edges and does not
claim native exceptional or signed-zero behavior. The default callback executes
the same host instruction, but same-call game parity and floating-point mode
still require measurement. Neither the upstream terrain sampler (`aac590`) nor the grid
diagonal/triangle selector is supplied by this helper.

The selector's local ASM at `0x140990ab3..0x140990b31` establishes that a
corner-pointer equality chooses the X+Z diagonal and otherwise X-Z; its
threshold comes from prepared grid vertex coordinates. `0x140990d82..
0x140990dc4` then gates two triangle iterations with opposite inequalities,
matching `grid_candidate`. The corner pointer preparation and mapping from
the runtime grid state to the two triangle indices still need a separate
end-to-end proof. No inferred selector helper was introduced.

The REA connector's attempt to open the retained proprietary PE was rejected
by automatic approval review because it could transmit binary content to an
unverified service. Local disassembly was used for this note; REA was not
retried.
