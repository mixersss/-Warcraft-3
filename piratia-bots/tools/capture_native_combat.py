"""Capture classic combat writers with synthetic actors (development only).

No live process, private packets, game code or executable is included in output.
Run with Unicorn installed and the separately supplied, hash-checked executable.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from inspect_pdb import pe_info


def capture(exe):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EIP
    raw = exe.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != 'f60aa51c8a8d08ee097bc4a6003b5a07dd97f6dc5d6ea8ae4c8425fa3660f6c5':
        raise ValueError('Unexpected executable; addresses apply only to the audited classic build')
    base, sections, *_ = pe_info(raw)
    u = Uc(UC_ARCH_X86, UC_MODE_32)
    u.mem_map(0, 0x1000)
    u.mem_map(base, 0x400000)
    for section in sections:
        u.mem_write(base+section['rva'], raw[section['raw']:section['raw']+section['raw_size']])
    u.mem_map(0x1000000, 0x200000)
    u.mem_map(0x2000000, 0x100000)
    actor, source, effect, skill, pos, node = (0x2000000, 0x2020000, 0x2040000,
                                              0x2041000, 0x2042000, 0x2043000)
    state, output = {}, bytearray()

    def put(address, value, fmt='<I'):
        u.mem_write(address, struct.pack(fmt, value))

    def arg(index):
        return struct.unpack('<I', u.mem_read(u.reg_read(UC_X86_REG_ESP)+4*index, 4))[0]

    def ret(value=0, pop=0):
        sp, address = u.reg_read(UC_X86_REG_ESP), arg(0)
        u.reg_write(UC_X86_REG_ESP, sp+4+pop)
        u.reg_write(UC_X86_REG_EAX, value)
        u.reg_write(UC_X86_REG_EIP, address)

    def actor_for(ecx, offset):
        return ecx-offset

    def hook(uc, address, size, unused):
        ecx = u.reg_read(UC_X86_REG_ECX)
        if address in (0x504575, 0x504b2b):  # complete body, before eyeshot broadcast
            u.emu_stop()
        elif address in (0x524a30, 0x524b30, 0x524c40):
            width = {0x524a30: 1, 0x524b30: 2, 0x524c40: 4}[address]
            output.extend((arg(1) & ((1 << (8*width))-1)).to_bytes(width, 'big'))
            ret(1, 4)
        elif address == 0x529ce0:
            ret(arg(1), 4)
        elif address == 0x523a40:  # command is stored separately from payload
            assert arg(1) == 508
            ret(1, 4)
        elif address == 0x5040e0:
            ret(len(state['attrs'].get(actor_for(ecx, 0x28c), {})))
        elif address == 0x504100:
            ret(int(arg(1) in state['attrs'].get(actor_for(ecx, 0x28c), {})), 4)
        elif address == 0x4013c0:
            ret(state['attrs'].get(actor_for(ecx, 0x28c), {}).get(arg(1), 0), 4)
        elif address in (0x5041c0, 0x4b8250):
            ret(len(state['states'].get(actor_for(ecx, 0x5f8), {})))
        elif address == 0x4b94b0:
            state['iterator'][ecx] = iter(state['states'].get(actor_for(ecx, 0x5f8), {}).items())
            ret()
        elif address == 0x4b96b0:
            pair = next(state['iterator'][ecx], None)
            if pair:
                put(node, pair[0]); put(node+4, pair[1])
            ret(node if pair else 0)
        elif address in (0x4b8480, 0x415f30):
            ret(struct.unpack('<I', u.mem_read(ecx+(4 if address == 0x415f30 else 0), 4))[0])
        elif address == 0x504830:
            ret(1, 4)
        elif address == 0x5037d0:
            ret(1200, 4)
        elif address == 0x49c830:
            ret(actor, 4)
        elif address in (0x431cf0, 0x416bb0):
            ret(pos)

    u.hook_add(UC_HOOK_CODE, hook)
    own_attrs = {0: 40, 1: 1250, 2: 320, 12: 3, 13: 2, 15: 1324567,
                 25: 35, 29: 60, 31: 1400, 32: 400, 43: 700, 44: 500}
    fixtures = {}
    for label, start, fight_state, same, knockback in (
            ('source_entity_level_up', 0x5041e0, 0, False, False),
            ('source_position_stop', 0x5041e0, 1, False, False),
            ('source_death_stop', 0x5041e0, 0x100, False, False),
            ('source_no_changes', 0x5041e0, 0, False, False),
            ('target_kill_level_up', 0x5048f0, 0x100, False, False),
            ('target_knockback', 0x5048f0, 0, False, True),
            ('target_no_state_changes', 0x5048f0, 0, False, False),
            ('target_self', 0x5048f0, 0, True, False)):
        for pointer in (actor, source):
            u.mem_write(pointer, bytes(0x1000))
        state.update(attrs={actor: own_attrs if start == 0x5041e0 or same else {1: 0 if fight_state else 90},
                            source: own_attrs}, states={actor: {20: 1}, source: {37: 2, 38: 3}}, iterator={})
        if label in ('source_no_changes','target_no_state_changes'):
            state['states']={};state['attrs'][source]={}
            if label=='source_no_changes':state['attrs'][actor]={}
        put(actor+0x48, 123 if start == 0x5041e0 or same else 456)
        put(actor+0x238, 7); put(actor+0x240, skill)
        put(actor+0x25c, fight_state, '<H'); put(actor+0x258, 2, '<H')
        put(actor+0x24c, 0 if label=='source_no_changes' else 2 if label == 'source_position_stop' else 1, '<B')
        put(actor+0x250, 456); put(actor+0x254, 789)
        put(skill+0x6c, 28, '<H')
        put(source+0x48, 123); put(source+0x25c, 0, '<H')
        u.mem_write(pos, struct.pack('<II', 210000, 270000))
        u.mem_write(effect, struct.pack('<IB3xIIIIIIH2xI', 7, 1, actor if same else source,
                                        123, 210100, 270100, 456, 789, 0, skill))
        put(0x7703c4, int(knockback), '<B')
        output.clear()
        u.mem_write(0x1100000, struct.pack('<II', 0, effect if start == 0x5048f0 else 0))
        u.reg_write(UC_X86_REG_ESP, 0x1100000)
        u.reg_write(UC_X86_REG_ECX, actor)
        u.emu_start(start, 0, count=1000000)
        fixtures[label] = bytes(output).hex()
    return {'executable_sha256': digest, 'command': 508,
            'scope': 'Complete classic source/target action payloads before native broadcast; synthetic actors and changed attributes/states only',
            'writers': {'source': '0x5041e0..0x504575', 'target': '0x5048f0..0x504b2b',
                        'changed_attrs': '0x505f00', 'states': '0x505e80'}, 'fixtures': fixtures}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(capture(args.exe), indent=2)+'\n', encoding='utf-8')
