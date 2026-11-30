"""Run gem operations on classic Lua; set PIRATIA_LUA50 to a Lua5.0 executable.

Only the existing test fixtures are translated from modern Lua syntax.
Production code is passed to the classic parser and VM unchanged.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import personal_forge
import test_gems98
import test_native


@unittest.skipUnless(os.environ.get('PIRATIA_LUA50'), 'Set PIRATIA_LUA50 for classic VM checks')
class Classic50Tests(unittest.TestCase):
    def run_classic(self, extra):
        # unsigned conversion is the fixture equivalent of native TansferNum;
        # math.mod on a negative signed field differs from modern Lua modulo.
        extra=extra.replace('return value%4294967296','return value<0 and value+4294967296 or value')
        extra=re.sub(r'(math\.floor\([^\n)]+\)|[A-Za-z_]\w*)%([A-Za-z_0-9]+)',r'math.mod(\1,\2)',extra)
        extra=re.sub(r'#([A-Za-z_]\w*(?:\[\d+\])?)',r'table.getn(\1)',extra)
        with tempfile.TemporaryDirectory() as directory:
            script=Path(directory)/'operation.lua'
            script.write_text('OwnerForge=function() end; OwnerNativeShops={forge={pages={}}}; function OwnerOpenTrade() end\n'+extra)
            result=subprocess.run([os.environ['PIRATIA_LUA50'],str(script)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_all_independent_socket_operations_on_classic_vm(self):
        with patch.object(test_native.NativeLuaTests,'runlua',lambda _,code:self.run_classic(code)):
            for name in sorted(dir(test_gems98.Gem98Tests)):
                if name.startswith('test_'):
                    with self.subTest(operation=name):getattr(test_gems98.Gem98Tests(),name)()

    def test_old98_fails_and_current_whole_forge_compiles_on_lua50(self):
        with tempfile.TemporaryDirectory() as directory:
            old=Path(directory)/'old.lua';current=Path(directory)/'current.lua';check=Path(directory)/'check.lua'
            old.write_bytes((personal_forge.ROOT/'personal-forge-alpha98.lua').read_bytes())
            current.write_bytes(personal_forge.forge_script().encode('cp1251'))
            check.write_text('assert(_VERSION=="Lua 5.0"); local old,why=loadfile('+repr(str(old))+'); assert(not old and why); assert(loadfile('+repr(str(current))+'))')
            result=subprocess.run([os.environ['PIRATIA_LUA50'],str(check)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
