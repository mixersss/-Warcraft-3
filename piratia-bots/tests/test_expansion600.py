"""Preserve400 identities/builds; add exactly200 once, with resumable receipts."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from population_growth import PopulationGrowth,balanced_additions,prefix_digest
from roles import RoleStore
from population import ALLOWED,plan_population
from builds import BuildStore,DEFAULT
from classic_wire import ProtocolError
import test_alpha41


class Expansion600Tests(unittest.TestCase):
    def initial(self,folder):
        fixture=test_alpha41.GrowthTests();state,roles=fixture.initial(folder)
        plans=balanced_additions(roles,200)
        state=fixture.extend(folder,state,400)
        for i,plan in enumerate(plans,200):roles[state['bots'][i]['character']]=plan
        RoleStore(Path(folder)/'bot-roles.json').save_records(roles)
        return state,roles

    def test_exactly200_new_old400_secrets_roles_and_backups_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            state,roles=self.initial(folder);original=copy.deepcopy(state)
            growth=PopulationGrowth(folder,600)
            new=test_alpha41.GrowthTests().extend(folder,state,600);growth.assign(new['bots'])
            self.assertEqual(growth.existing_count,400)
            self.assertTrue(all(b['preserve_existing'] for b in new['bots'][:400]))
            self.assertTrue(all(not b['preserve_existing'] for b in new['bots'][400:]))
            records=RoleStore(Path(folder)/'bot-roles.json').read_records()
            self.assertEqual({name:records[name] for name in roles},roles)
            self.assertEqual(Counter(r['target_job'] for r in records.values()),{j:100 for j in (8,9,12,13,14,16)})
            self.assertTrue(all(r['target_job'] in ALLOWED[r['body']] for r in records.values()))
            disk=json.loads((Path(folder)/'bot-local.json').read_text())
            self.assertEqual(disk['bots'][:400],original['bots'])
            backup=Path(folder)/'backups/before-growth-600/bot-local.json'
            self.assertEqual(json.loads(backup.read_text()),original)

    def test_partial_resume_confirmations_and_repeated_start_never_add_more(self):
        with tempfile.TemporaryDirectory() as folder:
            state,_=self.initial(folder);g=PopulationGrowth(folder,600);plans=copy.deepcopy(g.ledger['plans'])
            test_alpha41.GrowthTests().extend(folder,state,535)
            g=PopulationGrowth(folder,600);self.assertEqual(g.ledger['plans'],plans)
            new=test_alpha41.GrowthTests().extend(folder,state,600);g.assign(new['bots'])
            g.confirm(401);g.confirm(401)
            resumed=PopulationGrowth(folder,600);resumed.assign(new['bots'])
            self.assertTrue(new['bots'][400]['preserve_existing']);self.assertFalse(new['bots'][401]['preserve_existing'])
            for i in range(402,601):resumed.confirm(i)
            done=PopulationGrowth(folder,600);done.assign(new['bots'])
            self.assertTrue(all(b['preserve_existing'] for b in new['bots']))
            self.assertEqual(len({b['character'] for b in new['bots']}),600)
            self.assertEqual(done.ledger['confirmed_indices'],list(range(401,601)))

    def test_unfinished400_is_refused_before_any_new_state_or_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            state,roles=self.initial(folder);path=Path(folder)/'population-growth-400.json'
            ledger={'version':1,'base_count':300,'target_count':400,'prefix_digest':prefix_digest(state,300),
                    'plans':[roles[b['character']] for b in state['bots'][300:]],'confirmed_indices':list(range(301,400))}
            path.write_text(json.dumps(ledger));before={p.name:p.read_bytes() for p in Path(folder).glob('*.json')}
            with self.assertRaises(RuntimeError):PopulationGrowth(folder,600)
            self.assertEqual(before,{p.name:p.read_bytes() for p in Path(folder).glob('*.json')})
            self.assertFalse((Path(folder)/'backups/before-growth-600').exists())
            ledger['confirmed_indices'].append(400);path.write_text(json.dumps(ledger));old=path.read_bytes()
            g=PopulationGrowth(folder,600);new=test_alpha41.GrowthTests().extend(folder,state,600)
            g.assign(new['bots']);g.confirm(401)
            self.assertEqual(path.read_bytes(),old)

    def test_changed_protected_identity_and_missing_journal_never_replace_accounts(self):
        with tempfile.TemporaryDirectory() as folder:
            state,_=self.initial(folder);PopulationGrowth(folder,600)
            state['bots'][0]['password_dpapi']='changed-placeholder'
            Path(folder,'bot-local.json').write_text(json.dumps(state))
            with self.assertRaises(RuntimeError):PopulationGrowth(folder,600)
        with tempfile.TemporaryDirectory() as folder:
            state,_=self.initial(folder)
            test_alpha41.GrowthTests().extend(folder,state,501)
            with self.assertRaises(RuntimeError):PopulationGrowth(folder,600)

    def test_duplicate_new_identities_are_refused_before_roles_change(self):
        with tempfile.TemporaryDirectory() as folder:
            state,_=self.initial(folder);g=PopulationGrowth(folder,600)
            new=test_alpha41.GrowthTests().extend(folder,state,600)
            new['bots'][599]['account']=new['bots'][598]['account']
            Path(folder,'bot-local.json').write_text(json.dumps(new));path=Path(folder)/'bot-roles.json';before=path.read_bytes()
            with self.assertRaises(RuntimeError):g.assign(new['bots'])
            self.assertEqual(path.read_bytes(),before)

    def test_all600_saved_builds_survive_and_overflow_cannot_corrupt_store(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'builds.json'
            records={hashlib.sha256(f'pilot-{i}'.encode()).hexdigest():{'job':9,'build':DEFAULT[9]} for i in range(600)}
            path.write_text(json.dumps({'version':1,'profiles':records}));before=path.read_bytes()
            self.assertEqual(BuildStore(path).resolve('pilot-599',9),DEFAULT[9])
            self.assertEqual(path.read_bytes(),before)
            with self.assertRaises(ProtocolError):BuildStore(path).resolve('new-601',9)
            self.assertEqual(path.read_bytes(),before)

    def test_600_quota_planner_respects_all_native_body_restrictions(self):
        rows=plan_population({1:200,2:100,3:150,4:150},{j:100 for j in (8,9,12,13,14,16)})
        self.assertEqual(len(rows),600)
        self.assertTrue(all(r['target_job'] in ALLOWED[r['body']] for r in rows))


if __name__=='__main__':unittest.main()
