"""Bound GIL handoff latency for hundreds of independent I/O workers."""
import sys


def configure(population):
    original=sys.getswitchinterval()
    effective=min(original,.001) if population>=64 else original
    if effective!=original:sys.setswitchinterval(effective)
    return {'population':population,'original_switch_interval_seconds':original,
            'switch_interval_seconds':sys.getswitchinterval(),
            'network_packet_order_unchanged':True}


def restore(settings):
    if settings:sys.setswitchinterval(settings['original_switch_interval_seconds'])
