import json
import struct
import tempfile
import unittest
from pathlib import Path

import gem_upgrade
import fix_gem_descriptions
import level_trophies
import trophy_drops
import world_expansion
import test_native


class AliasAndTrophyTests(unittest.TestCase):
    def legacy(self,raw,identity):
        row=next(raw[pos:pos+868] for pos in range(4,len(raw),868) if struct.unpack_from('<I',raw,pos+4)[0]==864)
        row=bytearray(row)
        for offset in (4,108):struct.pack_into('<I',row,offset,identity)
        row[112:192]='Глаз черного дракона (Lv1)'.encode('cp1251').ljust(80,b'\0')
        struct.pack_into('<h',row,308,31);struct.pack_into('<i',row,352,99)
        row[600:856]='Ходят слухи об алтаре'.encode('cp1251').ljust(256,b'\0')
        return bytes(row)

    def test_bank_lv1_ids_receive_actual_short_bonus_and_keep_quantity_kind_price(self):
        with tempfile.TemporaryDirectory() as folder:
            server,client=test_native.fixture(Path(folder));raw=(server/'ItemInfo.bin').read_bytes()
            raw+=self.legacy(raw,5613)+self.legacy(raw,6404)
            changed=gem_upgrade.patch_binary(raw)
            for identity in (5613,6404):
                pos=next(p for p in range(4,len(raw),868) if struct.unpack_from('<I',raw,p+4)[0]==identity)
                self.assertEqual(changed[pos:pos+600],raw[pos:pos+600])
                self.assertEqual(changed[pos+856:pos+868],raw[pos+856:pos+868])
                self.assertEqual(changed[pos+600:pos+856].split(b'\0')[0].decode('cp1251'),'Атака +100')
            self.assertEqual(gem_upgrade.patch_binary(changed),changed)

    def test_numeric_alias_collision_with_other_item_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            server,_=test_native.fixture(Path(folder));raw=(server/'ItemInfo.bin').read_bytes()
            row=bytearray(self.legacy(raw,5613));row[112:192]=b'Unrelated item'.ljust(80,b'\0')
            raw+=row;changed=gem_upgrade.patch_binary(raw)
            self.assertEqual(changed[-868:],row)

    def test_client_only_repair_handles_existing_text_table_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            server,client=test_native.fixture(Path(folder));table=client/'scripts/table/iteminfo.bin'
            original_server=(server/'ItemInfo.bin').read_bytes()
            table.write_bytes(table.read_bytes()+self.legacy(table.read_bytes(),5613))
            text=table.with_suffix('.txt');text.write_bytes((server/'ItemInfo.txt').read_bytes())
            before=table.read_bytes();report=fix_gem_descriptions.repair(client,True)
            self.assertTrue(report['applied']);self.assertIn(5613,report['legacy_gem_ids'])
            self.assertEqual((server/'ItemInfo.bin').read_bytes(),original_server)
            self.assertTrue(Path(report['backup']).is_dir())
            self.assertEqual(table.stat().st_size,len(before))
            self.assertFalse(fix_gem_descriptions.repair(client,True)['applied'])

    def test_forty_unique_client_trophies_have_correct_resale_and_keep_old_items(self):
        with tempfile.TemporaryDirectory() as folder:
            server,_=test_native.fixture(Path(folder));raw=(server/'ItemInfo.bin').read_bytes()
            updated=level_trophies.client_records(raw)
            self.assertTrue(updated.startswith(raw));self.assertEqual(len(updated)-len(raw),40*868)
            rows=world_expansion.table_bin(updated)
            for identity,level in level_trophies.LEVELS.items():
                self.assertIn(str(level).encode(),rows[identity][112:192])
                self.assertEqual(struct.unpack_from('<i',rows[identity],320)[0]//2,(level//10)*1000)
                self.assertEqual(struct.unpack_from('<h',rows[identity],308)[0],41)
            self.assertEqual(level_trophies.client_records(updated),updated)

    def test_native_managed_trophy_removed_only_from_40_to_79_drop_slots(self):
        for level in (40,49,50,59,60,69,70,79):
            old=5618+level//10-1;legacy=6410+level//10-1;new=6450+level-40
            fields=[b'0']*62;fields[0]=b'500';fields[4]=b'5';fields[60]=str(level).encode()
            fields[46]=f'15,{old},{legacy},{new},684'.encode();fields[47]=b'123,100,100,100,456'
            raw=b'\t'.join(fields)+b'\r\n';row=bytearray(968);struct.pack_into('<I',row,4,500)
            for i,values in enumerate(((15,123),(old,100),(legacy,100),(new,100),(684,456))):struct.pack_into('<ii',row,428+i*8,*values)
            binary=struct.pack('<I',968)+row
            changed,compiled,count,fallback=trophy_drops.patch(raw,binary,{},world_expansion.TROPHIES)
            self.assertEqual(changed.split(b'\t')[46:48],[b'15,684',b'123,456'])
            self.assertEqual(compiled[:432],binary[:432]);self.assertEqual(compiled[512:],binary[512:])
            self.assertEqual(trophy_drops.patch(changed,compiled,{},world_expansion.TROPHIES)[:2],(changed,compiled))


if __name__=='__main__':unittest.main()
