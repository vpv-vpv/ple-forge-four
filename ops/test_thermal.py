import unittest,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import thermal,operators
class Thermal(unittest.TestCase):
    def test_peak(self):
        r=thermal.coincident({'hours':10,'bins':[{'hours':4,'kw':{'pump':6,'fan':0}},{'hours':6,'kw':{'pump':1,'fan':7}}]});self.assertEqual(r['peak_kw'],8);self.assertEqual(r['kwh'],72)
    def test_gap(self):
        with self.assertRaises(ValueError):thermal.coincident({'hours':10,'bins':[{'hours':4,'kw':{'fan':5}}]})
    def test_makeup(self):
        r=thermal.makeup(9,.2,4);self.assertAlmostEqual(r['makeup'],12);self.assertAlmostEqual(r['blowdown'],2.8)
    def test_dynamic_head(self):
        result=operators.compile_plan([dict(id='h',source='synthetic',op='variable_head',args={'reference':[100,'gpm'],'flow':[50,'gpm'],'static':[2,'ft'],'friction':[12,'ft']}),dict(id='p',op='pump_water',args=dict(flow=[50,'gpm'],head='@h.head',hydraulic=[80,'%'],motor=[95,'%']),source='synthetic')]);self.assertAlmostEqual(result['outputs']['p']['input'][0],50*5*.7457/(3960*.8*.95))
