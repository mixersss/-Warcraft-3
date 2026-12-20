# Read-only scope and audited layouts

Server hash is the original pinned executable, client hash the latest uploaded
Game.exe. Image base comes from Toolhelp module metadata, then RVAs are applied.
No target functions are called and no code/data are written into either process.
The only process access is PROCESS_QUERY_INFORMATION|PROCESS_VM_READ (0x410).
No debug privilege adjustment, injection, thread suspension, handles to SQL,
process-memory search, protocol decoding or encrypted-buffer inspection occurs.

Server CItemRecordSet singleton: VA0x77a8c0, verified store at0x498f98.
Client singleton: VA0x705a74, verified store at0x415ff3. Both raw arrays use
header+0x68; range is header+4/+8; records are868bytes and addressed by ID.
Registration uses bExist+0 and nID+100, mirror lID+108; type+308, name+112,
icon+192 and use callback+520. Controls1847/860 and fruits4283..4287 only.
Original bin-loader server0x49787d takes +100, proving the earlier file bug;
native GetItemType2 at0x41cb80 queries that actual registry and reads +308.
Client initialization at0x40c340 independently verifies raw-array/header layout.
Client item capacity global0x64d880 is7000, read at0x4168f6; supplied5542records
and physical fruit ordinals5537..5541 fit, so that capacity hypothesis was ruled out.

Server application pointer VA0x71e078. World-object pointer is app+0xc83b0
(GetNextFreeItem at0x49c730), item pool world+0x1c. Pool used+4, capacity+8,
pointer array+0x14 (verified0x4fec70). Only current used slots are sampled,
maximum20000 per snapshot. Object grid starts+0x224 (short item ID/count),
record pointer+0x220, world ID+0x48, map link+0x80, state byte+0x2c6.
ItemSpawn0x4bc270 writes these fields; EntityGoIn0x4bddf0 assigns the map link.
SetState at0x4bc520 writes+0x2c6. The inspected spawn path sets state2 only
after successful EntityGoIn; that state is required for mapped confirmation.
Grids are rechecked to
reject obvious reuse, header changes are reported, and consecutive observations
are needed before declaring a stable mapped fruit in the in-use server pool.
This is not a client delivery/renderer acknowledgement. Concurrent process
reads cannot be a perfectly atomic engine snapshot; caps/races/errors are explicit.

The collector exports parsed item facts and bounded known-category log lines,
not raw memory. It writes JSON only in its own folder. The actual runtime
failure remains unproven until an owner's live report is available. Tests use
artificial memory images and do not claim a live Windows check was performed.
