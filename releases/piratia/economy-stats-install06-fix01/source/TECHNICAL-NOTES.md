# Native fruit drop path

Latest submitted files confirm Install05 policy digest and repaired native
item IDs at +4/+100/+108. Its log records three READY v5 starts. The generic
old ground-helper errors persist, but contain no item ID/result details;
their exact cause and association with individual fruit attempts remain unknown.
Install06 removes fruit dependence on that helper rather than asserting
that the generic log proves every historical ground operation failed.

Audited original executable SHA256:
f60aa51c8a8d08ee097bc4a6003b5a07dd97f6dc5d6ea8ae4c8425fa3660f6c5.
Read-only inspection: ordinary ItemCount at0x508756 looks up Check_Baoliao,
pushes rates from CharacterInfo record +432+8*i (up to10; terminator-1),
and calls Lua. At0x50893b it reads native selected count. At0x508a17/+0x508a48
it resolves a 1-based selected slot to the item ID (+428+8*(slot-1)).
At0x508a5c ItemInstance receives the one-item grid; at0x508ac5 the normal
ItemSpawn path is called. No additional luck/rate check occurs after selection
in that inspected ordinary-drop loop. No executable patch is made.

CharacterInfo.txt columns46/47 and BIN +428..507 are changed for type5 rows
only. Slots1..5 are4283..4287/rate1, remaining five slots0/0. Rate1 is a
signature, never interpreted as an actual probability by the new hook.
The hook accepts native5..10 rate arguments with five leading ones and optional
zero padding. It bypasses old generic item filters ONLY for this exact signature
on registered real monsters. Other callbacks, including quests/PVP, delegate.
Owner56OriginalSetFall is the saved original native callback, so old chained
mask wrappers cannot strip the new fruit selection. Every recognized call
resets selection, including non-player kills and failed rolls. Exactly one
independent3% roll and one uniform1..5 selector occur; no loot-rate multiplication.

Server transaction writes only owned Lua policy, CharacterInfo TXT/BIN and
the existing shop proof. It requires known Install05 policy, repaired fruit
IDs and completely cleared previous ordinary tables. Unknown/modified
tables are refused. Old05 receipt stays untouched; new06 receipt + backups
permit an exact06 ->05 rollback. No SQL, native binary, ItemInfo, client,
bot source/assets/data or account credentials are changed. Current owner
CharacterInfo files were not uploaded; installation validates them locally
before writes. File-copy tests use the known baseline upgraded through04/05.

Tests cover all100 forced outcomes across five selected slots, zero stale
selection after failure, native5-argument and10-argument signatures, unrelated
callback delegation, NPC/ship owner handling, no duplicate corpse fruit call,
unchanged other drops and all prior fairy/stat/shop scenarios. Tests simulate
native API and do not claim a live Windows spawn was observed. New diagnostics
log entry and successful selection, explicitly not ItemSpawn completion.


## Fix01 empty-slot serialization

Actual supplied CharacterInfo.txt: all608 monster rows have ordinary IDs/rates0.
Actual supplied CharacterInfo.bin: each corresponding array is [(0,0)] followed
by nine[(-1,-1)] pairs. The old updater required ten(0,0) pairs and rejected
these semantically empty records before any write. Fix01 accepts exactly
both recognized layouts; it does not accept positive loot, mixed malformed
pairs or arbitrary values. Actual-pair regression verifies all608 conversions
and every unrelated byte, plus refusal of nonempty/malformed inputs. Complete
upgrade/preview/idempotence/restore/failure tests also pass on the prior zero
layout. Payload Lua remains byte-identical to Install06. Owner's latest
ItemInfo.bin also matches the prior Install05 transformation byte-for-byte;
no additional item-table migration is performed here.
