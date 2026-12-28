exec(open('/tmp/t/t_api.py').read().split("\n")[0])
import json,re
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
api=bpy.types.WindowManager.flow_api; md=open(__import__('os').path.join(__import__('os').path.dirname(api.__file__),'API.md'),encoding="utf-8").read()
code=re.findall(r'```python\n(.*?)```',md,re.S); js=re.findall(r'```json\n(.*?)```',md,re.S)
code=[c for c in code if 'class Settings' not in c]
exec(code[1]); 
sp=json.loads(js[0]); ck('json',api.validate(sp,clear=True)==[],api.validate(sp,clear=True)); api.build(sp,clear=True); r=api.simulate(200); print(r['parts']['High'],r['findings'],r['parts']['Relay']['on'])
exec(code[3])
class Maker:
    label,text="T","t"
    def key(self,obj): return 1
    def make(self,obj,board): return Thermostat()
table=bpy.types.WindowManager.flow_brains; table['MY_KEY']=Maker()
api.build({"breadboard":[{"kind":"UNO","name":"U"},{"kind":"POT","name":"P","settings":{"turn":50} if 0 else {}},{"kind":"LED","name":"L"},{"kind":"RESISTOR","name":"R"}],"connections":[["U.5V","P.+"],["U.GND","P.-"],["U.A0","P.Out"],["U.8","R.1"],["R.2","L.+"],["L.-","U.GND"]]},clear=True)
S.objects['U'].flow_bench.brain='MY_KEY'; r=api.simulate(1); print(r['pins']['U'],r['findings']); ck('brain',r['parts']['L']['amps']['last']>.005)
bpy.context.scene.flow_net.live=True; bpy.context.scene.frame_set(1); bpy.context.scene.frame_set(5); ck('describe',api.describe('LED') and api.describe('boards'))
