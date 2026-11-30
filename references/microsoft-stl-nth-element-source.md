# Microsoft STL `nth_element` source

- Source: Microsoft STL, `stl/inc/algorithm`,
  https://github.com/microsoft/STL/blob/main/stl/inc/algorithm
- Retrieved: 2026-11-30.
- Used for: identifying the three-way median-guess partition, Tukey ninther,
  median-of-three swaps and small-range insertion sort called by ModMode's
  `aa7fd0` dispatcher. The retained ModMode instructions, not the current
  online STL revision, determine the compiled threshold and control flow.
- Limitation: repository `main` is not evidence of the exact header revision
  used to build the installed rFactor 2 executable. Its algorithmic route
  was checked against the retained disassembly and one native packet.
