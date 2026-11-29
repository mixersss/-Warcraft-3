"""Inventory identities for the optional world expansion installed on GameServer."""

WORLD_GEM_PRICES = dict(zip((860, 861, 862, 863, 864, 865, 866, 1012), (
    100_000, 100_000, 110_000, 120_000, 150_000, 150_000, 140_000, 130_000,
)))
STACK_GEM_PRICES = dict(zip(range(5609, 5617), WORLD_GEM_PRICES.values()))
STACK_GEM_PRICES.update({old: STACK_GEM_PRICES[5609+offset] for offset,old in enumerate(range(6400,6408))})
NPC_TROPHY_PRICES = {first+offset: (offset+1)*1000
                     for first in (5618, 6410) for offset in range(30)}
NPC_TROPHY_PRICES[684] = 100_000
NPC_TROPHY_PRICES[1092] = 500_000
NPC_TROPHY_PRICES.update({6450+level-40:(level//10)*1000 for level in range(40,80)})
