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
from types import MappingProxyType

_lock=threading.Lock()
_cache=OrderedDict()
_validated={}


class RegistryChangedError(ValueError):
    pass


def _freeze(value):
    if isinstance(value,dict):return MappingProxyType({k:_freeze(v) for k,v in value.items()})
    if isinstance(value,list):return tuple(_freeze(v) for v in value)
    return value


def validated_snapshot(path,validate):
    """Immutable validated registry, with a lock-free unchanged-file read path.

    Actual registry mutations still use their original writer locks. File
    replacement, corruption or disappearance never returns an old snapshot.
    """
    path=Path(path);key=(str(path.absolute()),validate)
    for _ in range(3):
        stat=path.stat();stamp=(stat.st_mtime_ns,stat.st_ctime_ns,stat.st_size,stat.st_ino)
        cached=_validated.get(key)
        if cached and cached[0]==stamp:return cached[1]
        data=json.loads(path.read_text(encoding='utf-8'));validate(data)
        after=path.stat()
        if stamp!=(after.st_mtime_ns,after.st_ctime_ns,after.st_size,after.st_ino):continue
        frozen=_freeze(data);_validated[key]=(stamp,frozen)
        if len(_validated)>32:
            for old in list(_validated)[:16]:_validated.pop(old,None)
        return frozen
    raise RegistryChangedError('Registry changed repeatedly while being validated')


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
