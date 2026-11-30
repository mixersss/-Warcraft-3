import json
import struct
import tempfile
import unittest
from pathlib import Path

import universal_weapons as u


def fixture():
    lines=[];compiled=[]
    for identity,kind,body,jobs,level in ((1,1,'1','9',55),(2,3,'1,3','2,12',35),(5001,9,'3,4','13',0),(3,22,'2','8',65)):
        f=['0']*95;f[0]=str(identity);f[1]='Fixture';f[3]='world';f[4:8]=['model1','0','model3','0'];f[10]=str(kind);f[22]='12345';f[23]=body;f[24]=str(level);f[25]=jobs
        lines.append('\t'.join(f).encode()+b'\r\n')
        r=bytearray(868);struct.pack_into('<I',r,4,identity);struct.pack_into('<I',r,108,identity)
        struct.pack_into('<h',r,308,kind);struct.pack_into('<i',r,320,12345);struct.pack_into('<h',r,328,level)
        r[u.BODY]=u.encoded_list(body.encode(),4);r[u.JOBS]=u.encoded_list(jobs.encode(),19)
        r[u.CACHE]=bytes([0]+[int(str(i) in body.split(',')) for i in range(1,5)])
        for i,value in enumerate(f[3:8]):r[209+19*i:228+19*i]=value.encode().ljust(19,b'\0')
        compiled.append(r)
    return b''.join(lines),struct.pack('<I',868)+b''.join(compiled)


class UniversalWeaponTests(unittest.TestCase):
    def test_class_body_models_and_cache_change_only_for_weapons(self):
        text,binary=fixture();new,items=u.patch_binary(binary);updated=u.patch_text(text,binary)
        self.assertEqual(set(items),{1,2,5001});self.assertEqual(u.patch_binary(new)[0],new)
        self.assertEqual(u.patch_text(updated,new),updated)
        for identity,(pos,old) in u.records(binary).items():
            result=new[pos:pos+868]
            if identity==3:self.assertEqual(old,result);continue
            allowed=set(range(324,328))|set(range(330,349))|set(range(860,865))|set(range(247,266))|set(range(285,304))
            self.assertTrue(all(a==b or i in allowed for i,(a,b) in enumerate(zip(old,result))))
            self.assertEqual(result[u.BODY],u.OPEN_BODY);self.assertEqual(result[u.JOBS],u.OPEN_JOBS)
            self.assertEqual(result[u.CACHE],u.OPEN_CACHE)
            self.assertEqual(u.models(result),[b'model1',b'model1',b'model3',b'model1'])
            self.assertEqual(result[328:330],old[328:330]);self.assertEqual(result[320:324],old[320:324])
        self.assertEqual(updated.count(b'\r\n'),text.count(b'\r\n'))
        self.assertEqual(updated.splitlines()[-1],text.splitlines()[-1])

    def test_native_permission_fields_allow_all_jobs_and_four_bodies_but_preserve_level(self):
        _,binary=fixture();new,items=u.patch_binary(binary)
        for identity,rule in items.items():
            rec=u.records(new)[identity][1];jobs=struct.unpack('<19b',rec[u.JOBS])
            for body in range(1,5):
                for job in range(19):
                    self.assertTrue(rec[860+body] and (jobs[0]==-1 or job in jobs))
            self.assertEqual(struct.unpack_from('<h',rec,328)[0],rule['level'])

    def test_bad_layout_cached_flags_models_and_source_disagreement_are_refused(self):
        text,binary=fixture()
        with self.assertRaises(ValueError):u.patch_binary(binary[:-1])
        b=bytearray(binary);b[4+860]=1
        with self.assertRaises(ValueError):u.patch_binary(b)
        b=bytearray(binary)
        for i in range(1,5):b[4+209+19*i:4+228+19*i]=b'0'.ljust(19,b'\0')
        with self.assertRaises(ValueError):u.patch_binary(b)
        with self.assertRaises(ValueError):u.patch_text(text.replace(b'\t55\t',b'\t56\t'),binary)

    def test_plan_and_shop_receipt_are_idempotent_with_client_text(self):
        text,binary=fixture()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);server=root/'resource';server.mkdir();client=root/'client/scripts/table';client.mkdir(parents=True)
            for base in (server,client):
                (base/'ItemInfo.txt').write_bytes(text);(base/'ItemInfo.bin').write_bytes(binary)
            receipt=server/u.forge.MARKER
            receipt.write_text(json.dumps({'installed_sha256':{'ItemInfo.txt':u.digest(text),'ItemInfo.bin':u.digest(binary),'unrelated':'keep'},'existing':'keep'}))
            changes,count=u.plan(server,client/'ItemInfo.bin');self.assertEqual(count,3)
            self.assertEqual((server/'ItemInfo.bin').read_bytes(),binary)
            for p,raw in changes.items():p.write_bytes(raw)
            self.assertEqual(u.plan(server,client/'ItemInfo.bin')[0],{})
            after=json.loads(receipt.read_text());self.assertEqual(after['installed_sha256']['unrelated'],'keep');self.assertEqual(after['existing'],'keep')
            self.assertEqual(after['installed_sha256']['ItemInfo.bin'],u.digest((server/'ItemInfo.bin').read_bytes()))

    def test_mismatched_client_level_or_shop_receipt_rejected_without_writes(self):
        text,binary=fixture()
        with tempfile.TemporaryDirectory() as directory:
            r=Path(directory);(r/'ItemInfo.txt').write_bytes(text);(r/'ItemInfo.bin').write_bytes(binary)
            c=r/'client';c.mkdir();data=bytearray(binary);struct.pack_into('<h',data,4+328,54);(c/'ItemInfo.bin').write_bytes(data)
            with self.assertRaises(ValueError):u.plan(r,c/'ItemInfo.bin')
            (c/'ItemInfo.bin').write_bytes(binary)
            (r/u.forge.MARKER).write_text(json.dumps({'installed_sha256':{'ItemInfo.txt':'wrong','ItemInfo.bin':u.digest(binary)}}))
            with self.assertRaises(ValueError):u.plan(r,c/'ItemInfo.bin')
            self.assertEqual((r/'ItemInfo.bin').read_bytes(),binary)
