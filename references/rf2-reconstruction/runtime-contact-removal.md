# Nonpositive established-contact removal

2026-11-22, retained Mod Mode 140989870 ASM, evidence identity in
`modmode-evidence-index.json`. Instructions98cbb6..98cd64 establish:

- Entered nonpositive-load branch with previous bristle state nonzero clears
  that local state. Removal is considered only when the other local state is
  zero and signed contact+60 active index is nonnegative.
- Evaluate separation at geometry offsets Q0 and Q2 (stack2d0..2e0 and
  300..310), relative to ring center. For either Q:
  vx=(Qz*wy-Qy*wz)+runtimee38;
  vy=(Qx*wz-Qz*wx)+runtimee40;
  vz=(Qy*wx-Qx*wy)+runtimee48.
  Normal projection is (vy*Ny+vx*Nx)+vz*Nz. Both must be strictly positive.
- Decrement runtime d68 active count; replace active[index] from active[count]
  using pointer arrayd70; write swapped contact60=index; removed contact60=FFFF;
  decrement iterator. Outer increment98d1a9 then revisits the swapped slot.
  Packed bristle state is committed at98d1a6 after both bristle iterations.

The nonpositive branch bypasses the world force/torque accumulation block that
ends98cbb1. It does not bypass the shared microhistory/diagnostic/postthermal
tail beginning98cd7a. Loads98cd68/71 from stack RBP108/118 have no established
initialization in the retained ASM; do not assign them guessed zero values or
report them as actual tangential force outputs. No world-force accumulation is
the evidenced branch behavior, independently of those scratch loads.

This does not yet describe the whole-contact geometry admission branch or
prove every diagnostic value on nonpositive paths.
