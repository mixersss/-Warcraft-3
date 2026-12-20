# Scope and evidence

The submitted ItemInfo.bin contained 5314 records of868bytes. For IDs4283..4287,
the raw index (+4) and CItemRecord::lID (+108) were correct, but CRawDataInfo::nID
(+100) remained1847. The raw name (+8..79) also remained the Apple template.
Native BIN registration uses nID, unlike the old Python tests which indexed
only +4 and checked +108. Consequently the old tests missed the registration
failure. The new regression models registration by +100: it fails on the
submitted original and succeeds after repair, retaining Apple1847 as Apple.
Reference: public CRawDataInfo/TableData loader and CItemRecord layouts,
mothannakhzaleh/TalesOfPirateDX9 sources/Libraries/common/include/TableData.h,
common/src/TableData.cpp and common ItemRecord code; the public source is
supporting format evidence, not proof it is the user's exact executable source.

The uploaded NpcScript01.lua contained the exact published04 policy and no
trailing overrides; owner_fairy_policy.log recorded READY v4 for three starts.
owner56_gems.log contains generic unconfirmed-operation errors, without item
IDs. They cannot establish that every logged operation failed or identify
individual fruit attempts. No blanket fix for every historical error is claimed.

Install05 changes only fruit nID/name, 38 chest armour prices, the owned policy
stock additions/label/version, and bot asset offers/prices. Native loot code,
random rolls, GetExp wrapper, monster tables, GameServer.exe and bot runtime
sources are untouched. New chest catalogue on page7 has50 rows including
Chaos2, DW55 ten and chest38; existing page indices and callbacks are retained.
Shop traffic continues through the existing OwnerOpenTrade/OwnerNativeBuy and
native SafeBuy path; no inventory or money grants are added by the installer.

Installer requires the known04 policy digest and audited GameServer digest;
the existing shop proof is validated before any file replacement and updated
only for changed files. Every replaced file is backed up; completed writes are
rolled back on failure. Install05 has its own receipt, leaving04's receipt
untouched so restoring05 restores the exact state needed for the older rollback.
Unknown layouts, IDs, edited policies and unsafe receipt paths are rejected.
All tests use file copies; no SQL, live-server process, account credentials or
network protocol encryption is accessed. Full current DOt source was not
provided, so only asset schema compatibility is checked, not all runtime behavior.
