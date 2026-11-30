"""Intermediate travel never advances before native arrival/payment evidence."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from hunt_itinerary import HuntItinerary
from hunt_travel import HuntTravel
from inventory import BagItem


class Itinerary97Tests(unittest.TestCase):
    def test_ticket_requires_full_resources_and_cancels_when_no_recovery_happens(self):
        graph,world,t,p=self.make()
        world.own.values.update({1:850,31:1000,2:200,32:500})
        t.plan=graph.find(t,p,100)
        self.assertFalse(t.prepare_ticket(100,p))
        self.assertTrue(p.resting and p.mana_resting)
        world.own.values[1]=1000;world.own.values[2]=400
        self.assertFalse(t.prepare_ticket(130,p))
        world.own.values[2]=500
        self.assertTrue(t.prepare_ticket(160,p))
        self.assertEqual(t.target_started,160)
        world.own.values[2]=200
        self.assertFalse(t.prepare_ticket(200,p))
        self.assertFalse(t.prepare_ticket(246,p))
        self.assertIsNone(t.plan)
        self.assertIsNone(t.journey)

    def make(self):
        door={'kind':'event','map':'B','to_map':'C','position':[5000,0],
              'arrival_cm':[0,0],'event_id':1,'model':9,'name':'B to C','fare':0}
        regions=SimpleNamespace(hunting_travel_data={'entrances':[door],'island_nodes':[]},
            map_catalog={key:{} for key in ('A','B','C')},
            mob_knowledge=SimpleNamespace(monsters={77:{'level':77}}))
        regions.nav=lambda name:SimpleNamespace(land_component=lambda p:2 if p[0]<0 else 1)
        region={'farms':{'77':{'level':77,'points':[(10000,10000)]}}}
        regions.get=lambda name:region if name=='C' else {'farms':{}}
        graph=regions.hunt_itinerary=HuntItinerary(regions)
        world=SimpleNamespace(map='A',own=SimpleNamespace(position=(2000,2000),values={0:80,44:700,8:5000}),
                              bag_ready=True,bag={0:BagItem(1,1,0,0,0,0,0,True)})
        travel=HuntTravel(world,regions,None,None,Mock(),'saved actor')
        ticket={'kind':'ticket','map':'A','to_map':'B','item_id':1,'arrival_cm':[0,0],
                'fare':0,'name':'Ticket to B'}
        travel.routes=lambda *args:[ticket] if world.map=='A' else [dict(door,event_model=9)]
        travel.rate=lambda *args:1
        policy=SimpleNamespace(position=lambda now:world.own.position)
        return graph,world,travel,policy

    def test_two_legs_wait_for_real_arrival_and_ticket_consumption(self):
        graph,world,t,p=self.make()
        before=world.own.position
        first=graph.find(t,p,100)
        self.assertEqual(first['remaining_transitions'],2)
        self.assertIsNone(first['model'])
        self.assertEqual(world.own.position,before)
        t.plan=first;t.pending={'deadline':120,'item_count':1,'gold':5000}
        self.assertTrue(t.tick(101,p,False));self.assertEqual(t.confirmed,0)
        world.map='B';world.own.position=(0,0)
        self.assertTrue(t.tick(102,p,False));self.assertEqual(t.confirmed,0)
        world.bag.clear()
        self.assertFalse(t.tick(103,p,False));self.assertEqual(t.confirmed,1)
        self.assertIsNotNone(t.journey);self.assertEqual(t.next_check,103)
        last=graph.find(t,p,104)
        self.assertEqual(last['model'],77);self.assertEqual(last['to_map'],'C')
        t.plan=last;t.pending={'deadline':120,'item_count':None,'gold':5000}
        self.assertTrue(t.tick(105,p,False));self.assertEqual(t.confirmed,1)
        world.map='C';world.own.position=(0,0)
        self.assertFalse(t.tick(106,p,False));self.assertEqual(t.confirmed,2)
        self.assertIsNone(t.journey);self.assertEqual(t.site_camp,('C',77,((10000,10000),)))

    def test_unavailable_or_disconnected_route_is_not_an_itinerary(self):
        graph,world,t,p=self.make()
        t.blocked[t.route_key(graph.edges[0])]=1000
        self.assertIsNone(graph.find(t,p,100))
        t.blocked.clear()
        graph.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(-100,0)]}}} if name=='C' else {'farms':{}}
        graph.camps.cache_clear()
        self.assertIsNone(graph.find(t,p,100))

    def test_early_levels_keep_existing_travel_policy(self):
        graph,world,t,p=self.make();world.own.values[0]=39
        self.assertIsNone(graph.find(t,p,100))
