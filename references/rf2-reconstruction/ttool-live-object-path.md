# Static path to tTool's QSA object

Source: authorized local ModMode hybrid analysis PE; retrieved 2026-11-22.
Evidence: `modmode-evidence-index.json`, checkpoint 124. All addresses below
are RVAs relative to the currently loaded module base, not the old capture base.
This note describes a statically derived path, not a completed memory capture.

1. Read the pointer at module RVA `0x169db70` to the UI manager.
2. Manager offsets `0x30`, `0x38` are begin/end of a vector of bar pointers
   (`140153e80`, `140151d70`). Match bar name `TireToolBar` using the
   `std::string` at bar+0: size+0x10, capacity+0x18; capacity<=15 means inline,
   otherwise the first word is the character pointer.
3. The bar embeds its root group at +0xc0 (`14016c180`). Group vtable RVA
   `0x1005338`; children vector begin/end at group+0x80/+0x88. Recursively
   traverse only identified groups, exactly as `14016bf00` does. Each item
   has its name string at +8 (size+0x18, capacity+0x20).
4. Match leaf `Load File`, expected leaf vtable RVA `0x1006568`, uint32 type
   +0x80=`0xfff6`, callback pointer +0xc0=base+0x7e7520. Its userdata pointer
   +0xa0 is the tTool controller (`140156a30` -> `140155750`, `1407e36e0`).
5. Controller allocation is 0x23b8 bytes; vtable RVA `0xf9ba58`.
   Embedded QSA object is controller+0x16a8 (`1407e6fd0`, `1407df380`).

Use this path only after revalidating process identity, loaded module and idle
UI state. Validate vector ordering/alignment and conservative length limits,
string lengths and exact names, leaf type/callback, and controller vtable.
Abort on mismatch. Do not substitute an unbounded process-memory scan.
Read only the named UI tree fields required to establish the target, then
explicit tyre-object fields justified by their native consumers. No target
functions need to be called and no target memory needs to be changed.

Idle flags: getter instructions at RVA `0x7e8d50` read controller+8
(`Run Physics`); RVA `0x7e7830` reads controller+0x23a4 (`Run Automated`).
Both are bytes returned to the UI. Check zero before and after capture.
Also require uint32 controller+0x16a0 (`Iterations Per Frame`) to be zero:
getter RVA0x7e7850 reads this field, and `1407dc350` runs this many QSA
steps per frame independently of the realtime Run Physics toggle.

Scoped extension fields after exact profile verification:

- Profile stride 0x2d0: eight link slots at +0xf8, stride0x38. Per slot,
  doubles +0/+8/+0x10 are rest/tension/compression, byte+0x18 equality flag,
  doubles+0x20/+0x28/+0x30 damping and two density accumulators. Padding is
  excluded. Source `1409917e0`, consumer `1400b82e0`.
- Bulk vector QSA+0x168/+0x170, stride0xbf8, count
  sections*(layers-1)*(nodes-1), index=(section*(layers-1)+layer)*(nodes-1)+node.
  Each cell starts with eight state pointers, validated against the state vector;
  +0x40 has 24 reference-position doubles, +0x100 thermal scale, +0x108 ten
  records of 35 doubles (stride0x118). Each record is rotation9, gradients12,
  lambda, mu, geometry-map12. Sources `140998710`, `140998380`, `140999fd0`.
  Capture only three prescribed cells, not the bulk vector wholesale.
- QSA settings retain raw offset keys. In particular +0x38 is the external
  pressure operand of `1400b82e0`, not an anchor/damping coefficient.
