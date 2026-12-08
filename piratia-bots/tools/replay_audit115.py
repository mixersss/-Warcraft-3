"""Reproduce two Alpha115 stalls locally; never connects to a game server.

Run from the repository root: python piratia-bots/tools/replay_audit115.py
This is an audit of existing behaviour, not a fix or a live fleet benchmark.
"""
import concurrent.futures
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from cooperation import Cooperation, HelpDirectory
from service_budget import ServiceBudget


def replay():
    directory = HelpDirectory()
    own = SimpleNamespace(values={0: 50, 1: 100, 31: 100}, alive=True)
    world = SimpleNamespace(own=own, entities={}, own_id=1, map='garner',
                            position=lambda now: (220000, 278000))
    policy = SimpleNamespace(target=None, resting=False, helper=None, market=None,
                             adventure=None, career=None, story=None, town=None,
                             vendor=None, travel=None)
    cooperation = Cooperation(world, policy, SimpleNamespace(name='audit-replay'),
                              None, directory)
    started = threading.Event()
    blocked = False
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    directory.lock.acquire()
    try:
        def pulse():
            started.set()
            cooperation.tick(100)
        future = pool.submit(pulse)
        assert started.wait(5), 'Synthetic worker did not start'
        try:
            future.result(timeout=.1)
        except concurrent.futures.TimeoutError:
            blocked = True
    finally:
        directory.lock.release()
        pool.shutdown(wait=True)
    future.result()

    budget = ServiceBudget()
    actor = SimpleNamespace(values={0: 50, 15: 10000})
    budget.defer(0, actor)
    actor.values[15] = 1000  # A real cumulative XP loss would have this effect.
    actor.values[15] += 100  # Positive new XP, below the older cumulative value.
    blocked_after_new_xp = not budget.allowed(121, actor)
    actor.values[15] = 10001
    unlocks_above_old_xp = budget.allowed(122, actor)
    assert blocked and blocked_after_new_xp and unlocks_above_old_xp
    return {'cooperation_tick_waits_on_held_directory_lock': blocked,
            'optional_purchases_blocked_despite_new_xp_after_loss': blocked_after_new_xp,
            'only_unlock_after_exceeding_old_cumulative_xp': unlocks_above_old_xp,
            'network_or_actual_character_actions': False,
            'runtime_fix_applied': False}


if __name__ == '__main__':
    print(json.dumps(replay(), indent=2))
