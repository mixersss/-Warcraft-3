# Evidence and transaction

The actual submitted1724153-byte server TXT has5326 numeric rows,95columns
each, no overlong2048-byte rows and no inline comment truncation. First
out-of-range ID6400 is line5208. The78 out-of-range IDs precede fruits4283..4287
at lines5324..5328. Removing only those78 lines leaves5248 numeric rows,
5236 unique legal IDs; duplicate-ID order is preserved (the native reader
uses the last definition). No valid TXT row bytes are rewritten. The known owned Lua policy is separately
upgraded from version6 to7, preserving every byte outside its marker block.

Actual live report: three pinned GameServers,179samples each, controls1847/860
loaded, all five fruit bExist flags zero; client fruit count5/5; server pool
capacity30000 with highest239used, no saturation/read errors. Multiple new
SELECTED lines with no mapped fruits corroborate native lookup failure.

In the pinned server,0x497e32 checks ID range and0x497e5c..0x497e72 aborts
the whole TXT loop on failure. Capacity is6000 (initializer0x498520).
Caller0x4988fe does not terminate initialization on the returned load failure.
Binary regeneration at0x497618..0x497622 runs only after successful TXT load;
this explains why the prepatched BIN could look correct while the live
TXT-loaded catalogue remained partial. Writer0x497980 serializes all bExist
rows in ascending ID order,868bytes each, following a4-byte stride header.
The item-set AfterLoad vtable method0x4590c0 is empty.

Preparation pins the exact uploaded TXT SHA256 and original executable.
All existing shop fingerprints are checked before any active-file replacement.
Only TXT and its fingerprint are initially replaced; BIN is backed up but left
for the engine's own compiler. A prepared receipt supports safe resume.
During verification every matching pinned GameServer must have5/5 fruits,
the PID set must stabilize, and the new disk BIN must stabilize. Every native
record is then compared byte-for-byte with the static catalogue in process
memory, including identity checks and complete agreement with valid TXT IDs.
Only that verified engine-generated BIN receives a new fingerprint. No
fingerprint guard is bypassed or discarded. Memory access is query/read only.

Normal user steps: stop -> prepare -> start servers while window waits ->
verified. Native memory reader was already exercised successfully by the
owner's LiveCheck01 run; the full repair/verification workflow still needs
its first owner-side application. Artificial snapshots test finalization;
they are not reported as a live native compiler run. No private inputs,
logs, executable files or raw tables are distributed in this release.


Requested policy change in the same update: AP5 per ordinary level before60,
AP7 after60, totalAP15 on every10th level; TP remains2 plus previous bonuses.
No retroactive AP/TP changes or SQL updates. One native random fruit roll8%,
independent of the unchanged gem3% roll; no duplicated corpse-helper fruit roll.
Only policy version/log, AP formula/milestone and native fruit threshold changed.
8395 Lua5.0 assertions pass with simulated native APIs, including cumulative
AP671 from levels2..100 starting at4, all five fruit selectors, eight successful
outcomes per100, unchanged original functions/fairy/corals/shop/native trade.
These are not a live Windows drop or level-up demonstration.
