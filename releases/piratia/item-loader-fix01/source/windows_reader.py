"""Query metadata and read audited process fields. No process-write/debug APIs."""
import ctypes,os
from ctypes import wintypes as w
if os.name!='nt':raise RuntimeError('This reader requires Windows')
k=ctypes.WinDLL('kernel32',use_last_error=True)
class PROCESSENTRY32W(ctypes.Structure):
 _fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ProcessID',w.DWORD),('th32DefaultHeapID',ctypes.c_size_t),('th32ModuleID',w.DWORD),('cntThreads',w.DWORD),('th32ParentProcessID',w.DWORD),('pcPriClassBase',w.LONG),('dwFlags',w.DWORD),('szExeFile',w.WCHAR*260)]
class MODULEENTRY32W(ctypes.Structure):
 _fields_=[('dwSize',w.DWORD),('th32ModuleID',w.DWORD),('th32ProcessID',w.DWORD),('GlblcntUsage',w.DWORD),('ProccntUsage',w.DWORD),('modBaseAddr',ctypes.POINTER(w.BYTE)),('modBaseSize',w.DWORD),('hModule',w.HMODULE),('szModule',w.WCHAR*256),('szExePath',w.WCHAR*260)]
def bind(name,args,result):
 f=getattr(k,name);f.argtypes=args;f.restype=result;return f
snapshot=bind('CreateToolhelp32Snapshot',[w.DWORD,w.DWORD],w.HANDLE)
first=bind('Process32FirstW',[w.HANDLE,ctypes.POINTER(PROCESSENTRY32W)],w.BOOL)
next_process=bind('Process32NextW',[w.HANDLE,ctypes.POINTER(PROCESSENTRY32W)],w.BOOL)
module_first=bind('Module32FirstW',[w.HANDLE,ctypes.POINTER(MODULEENTRY32W)],w.BOOL)
module_next=bind('Module32NextW',[w.HANDLE,ctypes.POINTER(MODULEENTRY32W)],w.BOOL)
close=bind('CloseHandle',[w.HANDLE],w.BOOL)
open_process=bind('OpenProcess',[w.DWORD,w.BOOL,w.DWORD],w.HANDLE)
query_path=bind('QueryFullProcessImageNameW',[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)],w.BOOL)
rpm=bind('ReadProcessMemory',[w.HANDLE,w.LPCVOID,w.LPVOID,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)],w.BOOL)
INVALID=ctypes.c_void_p(-1).value
def checked_snapshot(flags,pid):
 for _ in range(3):
  h=snapshot(flags,pid)
  if h!=INVALID:return h
  if ctypes.get_last_error()!=24:break
 raise ctypes.WinError(ctypes.get_last_error())
def processes():
 h=checked_snapshot(2,0)
 try:
  p=PROCESSENTRY32W();p.dwSize=ctypes.sizeof(p);ok=first(h,ctypes.byref(p))
  while ok:
   if p.szExeFile.casefold() in ('gameserver.exe','game.exe'):yield int(p.th32ProcessID),str(p.szExeFile)
   ok=next_process(h,ctypes.byref(p))
 finally:close(h)
class Process:
 def __init__(self,pid,name):
  self.pid=pid;self.handle=open_process(0x0400|0x0010,False,pid)
  if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
  try:
   buf=ctypes.create_unicode_buffer(32768);n=w.DWORD(len(buf))
   if not query_path(self.handle,0,buf,ctypes.byref(n)):raise ctypes.WinError(ctypes.get_last_error())
   self.path=buf.value;self.base=None;h=checked_snapshot(8|16,pid)
   try:
    m=MODULEENTRY32W();m.dwSize=ctypes.sizeof(m);ok=module_first(h,ctypes.byref(m))
    while ok:
     if m.szModule.casefold()==name.casefold():self.base=ctypes.cast(m.modBaseAddr,ctypes.c_void_p).value;break
     ok=module_next(h,ctypes.byref(m))
   finally:close(h)
   if self.base is None:raise ValueError('Main module not found')
  except BaseException:self.close();raise
 def read(self,address,size):
  buf=ctypes.create_string_buffer(size);n=ctypes.c_size_t()
  if not rpm(self.handle,ctypes.c_void_p(address),buf,size,ctypes.byref(n)):raise ctypes.WinError(ctypes.get_last_error())
  if n.value!=size:raise ValueError('Short process read')
  return buf.raw
 def close(self):
  if self.handle:close(self.handle);self.handle=None
