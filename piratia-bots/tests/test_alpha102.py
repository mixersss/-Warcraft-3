"""Keep the entered character connected while its full AI is initializing."""
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import hunter
import registry_cache
from headless import Client,Report
from network_pump import start_pump
from classic_wire import ProtocolError
from builds import BuildStore
from roles import RoleStore
import test_alpha100


class Bootstrap102Tests(unittest.TestCase):
    def client(self):
        a,b=socket.socketpair();r=Report();client=Client(a,r);client.wire.header_size=2
        self.addCleanup(a.close);self.addCleanup(b.close)
        return client,r,b

    def test_native_ping_answered_before_slow_ai_initialization_completes(self):
        client,r,server=self.client();errors=[];packets=[]
        def peer():
            try:
                server.sendall(struct.pack('>HH',4,537))
                server.settimeout(1)
                packets.append(server.recv(4))
            except BaseException as e:errors.append(e)
        worker=threading.Thread(target=peer);worker.start()
        def slow(*args):
            worker.join(1)
            self.assertFalse(worker.is_alive())
            self.assertFalse(errors)
            self.assertEqual(packets,[struct.pack('>HH',4,17)])
            self.assertEqual(r.result['gate_ping_answers'],1)
            self.assertTrue(client._network_pump.thread.is_alive())
            args[-1]('ready')
        with patch.object(hunter,'_hunt',side_effect=slow):
            hunter.hunt(client,0,threading.Event(),r,object())
        self.assertTrue(r.result['bootstrap']['early_network_service'])
        self.assertTrue(client._network_pump.stopping.is_set())
        self.assertEqual(r.result['bootstrap']['phase'],'ready')

    def test_early_pump_is_reused_and_world_packets_stay_queued_in_order(self):
        client,r,server=self.client();pump=start_pump(client)
        self.addCleanup(pump.close)
        self.assertIs(start_pump(client),pump)
        handler=Mock();client.world_handler=handler
        server.sendall(struct.pack('>HHB',5,504,1)+struct.pack('>HHB',5,509,2))
        self.assertEqual(pump.receive(time.monotonic()+1),(504,b'\1'))
        self.assertEqual(pump.receive(time.monotonic()+1),(509,b'\2'))
        handler.assert_not_called() # Reader never mutates the AI world.

    def test_failed_initialization_closes_reader_and_records_its_phase(self):
        client,r,server=self.client()
        def broken(*args):
            args[-1]('role_and_build_registry')
            raise ValueError('synthetic initialization error')
        with patch.object(hunter,'_hunt',side_effect=broken):
            with self.assertRaises(ValueError):hunter.hunt(client,0,threading.Event(),r,object())
        self.assertEqual(r.result['bootstrap']['phase'],'initialization_interrupted')
        self.assertIn('role_and_build_registry',r.result['bootstrap']['phase_seconds'])
        self.assertTrue(client._network_pump.transport.closed.is_set())


class RegistrySnapshots102Tests(unittest.TestCase):
    def test_repeated_reads_parse_once_and_return_independent_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'roles.json';p.write_text('{"pilot":{"body":1,"target_job":9}}')
            original=Path.read_text
            reads=[]
            def read(path,*args,**kwargs):
                if path==p:reads.append(1)
                return original(path,*args,**kwargs)
            with patch.object(Path,'read_text',read):
                for _ in range(600):
                    result=registry_cache.read_json(p);result['pilot']['body']=4
                self.assertEqual(len(reads),1)
                self.assertEqual(registry_cache.read_json(p)['pilot']['body'],1)

    def test_external_replacement_invalidates_even_with_preserved_mtime_and_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'registry.json';p.write_text('{"value":1}')
            self.assertEqual(registry_cache.read_json(p),{'value':1});stat=p.stat()
            q=Path(tmp)/'replace.json';q.write_text('{"value":2}')
            os.utime(q,ns=(stat.st_atime_ns,stat.st_mtime_ns));os.replace(q,p)
            self.assertEqual(registry_cache.read_json(p),{'value':2})

    def test_missing_or_corrupt_file_never_falls_back_to_old_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'registry.json';p.write_text('{"value":1}')
            registry_cache.read_json(p);p.write_text('broken JSON')
            with self.assertRaises(ValueError):registry_cache.read_json(p)
            p.unlink()
            with self.assertRaises(FileNotFoundError):registry_cache.read_json(p)

    def test_role_and_build_lookup_preserves_existing_bytes_and_mismatch_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            role=RoleStore(Path(tmp)/'roles.json');build=BuildStore(Path(tmp)/'builds.json')
            role.resolve('pilot',1,9);chosen=build.resolve('pilot',9)
            before=role.path.read_bytes(),build.path.read_bytes()
            for _ in range(20):
                self.assertEqual(role.resolve('pilot',1,9)['target_job'],9)
                self.assertEqual(build.resolve('pilot',9),chosen)
            self.assertEqual(before,(role.path.read_bytes(),build.path.read_bytes()))
            with self.assertRaises(ProtocolError):role.resolve('pilot',2,9)
            with self.assertRaises(ProtocolError):build.resolve('pilot',13)
            self.assertEqual(before,(role.path.read_bytes(),build.path.read_bytes()))


class SourceExtension102Tests(unittest.TestCase):
    def test_complete_native_prefix_survives_small_unknown_suffix_without_inventing_fields(self):
        w=test_alpha100.world()
        packet=bytes.fromhex(test_alpha100.FIXTURES['source_entity_level_up'])+b'\0\1\0\2'
        w.observe(508,packet)
        self.assertEqual(w.own.values[0],40)
        self.assertEqual(w.own.values[15],1324567)
        self.assertEqual(w.decode_info['combat_source_extension_bytes'],4)
        self.assertNotIn('combat_source_extension_payload',w.decode_info)

    def test_large_unknown_tail_still_refused_without_applying_attributes(self):
        w=test_alpha100.world();before=dict(w.own.values)
        packet=bytes.fromhex(test_alpha100.FIXTURES['source_entity_level_up'])+bytes(65)
        with self.assertRaises(ProtocolError):w.observe(508,packet)
        self.assertEqual(w.own.values,before)
        self.assertEqual(w.decode_info['combat_source_extension_bytes'],65)


if __name__=='__main__':unittest.main()
