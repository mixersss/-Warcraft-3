"""Read-through JSON snapshots; callers retain validation and write ownership.

No account data is reported. Return independent copies so changes remain local
until the existing atomic writer commits them. External file changes invalidate
the snapshot; invalid JSON never falls back to a previously accepted snapshot.
"""
import copy
import json
import threading
from collections import OrderedDict
from pathlib import Path

_lock=threading.Lock()
_cache=OrderedDict()


def read_json(path):
    path=Path(path)
    stat=path.stat() # Missing/denied/changed files keep their normal error path.
    stamp=(stat.st_mtime_ns,stat.st_ctime_ns,stat.st_size,stat.st_ino)
    key=str(path.absolute())
    with _lock:cached=_cache.get(key)
    if cached and cached[0]==stamp:return copy.deepcopy(cached[1])
    # Disk reads and parsing do not hold the cross-registry cache lock.
    data=json.loads(path.read_text(encoding='utf-8'))
    with _lock:
        _cache[key]=(stamp,data);_cache.move_to_end(key)
        while len(_cache)>16:_cache.popitem(last=False)
    return copy.deepcopy(data)
