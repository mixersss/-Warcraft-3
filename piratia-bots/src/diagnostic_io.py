"""Best-effort atomic diagnostic snapshots; never suppress identity/state-store errors."""
import json,os,tempfile
from pathlib import Path

def write_snapshot(path,data):
    path=Path(path);temporary=None
    try:
        descriptor,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent);temporary=Path(name)
        with os.fdopen(descriptor,'w',encoding='utf8') as stream:
            # dumps uses the C encoder for compact JSON; dump(indent=2) walks
            # every token in Python and performs thousands of tiny writes.
            # Four hundred periodic reports must not delay world packet handling.
            stream.write(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
        os.replace(temporary,path)
        return True
    except OSError:return False
    finally:
        if temporary is not None:
            try:temporary.unlink(missing_ok=True)
            except OSError:pass
