"""Immutable derived mob-drop IDs, keyed by source file metadata."""
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=16)
def _load(path,stamp):
    rows=json.loads(Path(path).read_text(encoding='utf-8'))['monsters']
    return frozenset(identity for row in rows.values() for identity in row['drops'])


def mob_drop_ids(assets):
    path=(Path(assets)/'world-mobs.json').absolute()
    stat=path.stat()
    return _load(str(path),(stat.st_mtime_ns,stat.st_ctime_ns,stat.st_size,stat.st_ino))
