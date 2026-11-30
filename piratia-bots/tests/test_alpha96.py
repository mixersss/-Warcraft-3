"""Exact classic packet substitutions and earned near-level resupply income."""
import random
import unittest
from types import SimpleNamespace
from classic_crypto import packet_b,PacketCipher,Noise
from economy import Economy


def reference(packet,key,decrypt=False):
    result=bytearray()
    for i,b in enumerate(packet):
        k=key[i%len(key)]
        rotation=(((k if k<128 else k-256)&0xffffffff)%len(key)+1)&7
        if decrypt:b=(((b>>rotation)|(b<<(8-rotation)))&255)^k
        else:b=(((b^k)<<rotation)|((b^k)>>(8-rotation)))&255
        result.append(b)
    return bytes(result)


class Network96Tests(unittest.TestCase):
    def test_fleet_gil_handoff_tuning_restores_original_even_on_failure(self):
        import sys
        from runtime_tuning import configure,restore
        original=sys.getswitchinterval()
        settings=configure(400)
        try:self.assertLessEqual(sys.getswitchinterval(),.001)
        finally:restore(settings)
        self.assertEqual(sys.getswitchinterval(),original)
        settings=configure(3)
        try:self.assertEqual(sys.getswitchinterval(),original)
        finally:restore(settings)

    def test_all_byte_values_signed_keys_and_packet_boundaries_match_original(self):
        rng=random.Random(96)
        for width in (1,2,3,4,6,7,8,9,16,32):
            for key in (bytes([0])*width,bytes([255])*width,bytes([128])*width,
                        bytes(rng.randrange(256) for _ in range(width))):
                for size in (0,1,3,7,8,31,32,33,255,256,257,1024):
                    packet=bytes(i%256 for i in range(size))
                    with self.subTest(width=width,size=size,key_kind=key[0]):
                        for decrypt in (False,True):
                            self.assertEqual(packet_b(packet,key,decrypt),reference(packet,key,decrypt))
                        self.assertEqual(packet_b(packet_b(packet,key),key,True),packet)
        with self.assertRaises(ValueError):packet_b(b'data',b'')

    def test_stateful_noise_and_mixed_bidirectional_stream_remain_exact(self):
        rng=random.Random(961);key=bytes.fromhex('83f12a007f92');seed=b'\1\2\3\4'
        sender=PacketCipher(seed,key);receiver=PacketCipher(seed,key);noise=Noise(seed)
        for _ in range(1000):
            packet=bytes(rng.randrange(256) for _ in range(rng.randrange(0,1025)))
            encoded=sender.encrypt(packet)
            self.assertEqual(encoded,reference(noise.transform(packet),key))
            self.assertEqual(receiver.decrypt(encoded),packet)
            self.assertEqual(sender.noise.key,receiver.noise.key)

    def world(self):
        own=SimpleNamespace(values={0:55,1:2000,33:700,34:800,35:150})
        return SimpleNamespace(own=own,position=lambda now:(1000,1000))

    def test_food_and_repair_funding_keeps_safe_near_level_xp(self):
        region={'farms':{'71':{'level':1,'hp':50,'points':[(1000,1000)],'attack_max':5},
                         '500':{'level':50,'hp':2000,'points':[(2000,1000)],'attack_max':180}}}
        learning=SimpleNamespace(blocked=lambda *a:False,dangerous=lambda *a:False)
        self.assertEqual(Economy.weak_funding_models(None,self.world(),region,learning,0),{500})

    def test_dangerous_higher_mob_retains_safe_emergency_fallback(self):
        region={'farms':{'71':{'level':1,'hp':50,'points':[(1000,1000)],'attack_max':5},
                         '500':{'level':50,'hp':20000,'points':[(2000,1000)],'attack_max':1800}}}
        learning=SimpleNamespace(blocked=lambda *a:False,dangerous=lambda *a:False)
        self.assertEqual(Economy.weak_funding_models(None,self.world(),region,learning,0),{71})
