/* Fixed-force Patch extension: the block arithmetic is shared with V3.
   Python V4 computes the exact native acos/width branch once at entry because
   fixed patch force, zero positional targets and plane offset keep it constant
   for every step and getter in this block. */
#include "rf2_qsa_fast_block_v3.c"
