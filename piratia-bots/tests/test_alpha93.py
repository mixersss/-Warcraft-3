import json
import struct
import unittest
from pathlib import Path
from classic_wire import Reader
from inventory import kitbag
from equipment import ItemCatalog
from world_drops import NPC_TROPHY_PRICES,STACK_GEM_PRICES

ROOT=Path(__file__).resolve().parents[1]


class TrophyKnowledgeTests(unittest.TestCase):
    def test_all_owned_virtual_gems_and_trophies_decode_without_inventory_pause(self):
        types=ItemCatalog(ROOT/'assets/items.json').types
        ids=set(NPC_TROPHY_PRICES)|set(STACK_GEM_PRICES)
        for identity in ids:
            packet=struct.pack('>BHHH5HBBIIBH',0,48,0,identity,1,0,0,0,0,0,1,0,0,0,65535)
            sync,capacity,items=kitbag(Reader(packet),types)
            self.assertEqual(items[0].identity,identity)

    def test_each_level_has_distinct_trophy_and_expected_npc_price(self):
        data=json.loads((ROOT/'assets/life-items.json').read_text())
        for level in range(40,80):
            identity=6450+level-40;expected=level//10*1000
            self.assertEqual(NPC_TROPHY_PRICES[identity],expected)
            self.assertEqual(data['prices'][str(identity)],expected*2)
            self.assertIn(str(level),data['names'][str(identity)])


if __name__=='__main__':unittest.main()
