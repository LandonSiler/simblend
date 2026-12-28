# SPDX-License-Identifier: GPL-3.0-or-later
"""Aquaponics pack: fish, biofilters and plants for Flow Network tanks."""
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty

from . import engine, example

PURE = ('PURE', "Pure Water", "Nothing dissolved")
FIELDS = {
    'FISH_TANK': ("fish", "fish_kg", "feed", "feed_g"),
    'BIOFILTER': ("media", "media_percent", "maturity"),
    'GROW_BED': ("plant", "plant_m2", "light", "media", "media_percent", "maturity"),
}
# Aeration per hour, solids kept (%), starting water.
START = {'FISH_TANK': (4.0, 20.0, 'mature_system'), 'BIOFILTER': (10.0, 50.0, 'mature_system'),
         'GROW_BED': (2.0, 60.0, 'mature_system'), '': (0.2, 20.0, 'PURE')}


class FlowAqua(bpy.types.PropertyGroup):
    water: EnumProperty(name="Starting Water", items=engine.items('waters', PURE), default='PURE')
    top_up: BoolProperty(name="Top Up", default=False,
                         description="Replace the water that plants and air take away")
    top_up_water: EnumProperty(name="Top Up With", items=engine.items('waters', PURE),
                               default='rain')
    aeration: FloatProperty(name="Aeration (per hour)", default=0.2, min=0.0, soft_max=20.0,
                            description="How fast oxygen and CO2 exchange with the air. "
                                        "Still tank 0.2, aerated tank 2 to 5, trickling 10")
    keep_solids: FloatProperty(name="Solids Kept", default=20.0, min=0.0, max=100.0,
                               subtype='PERCENTAGE',
                               description="Share of settling waste that stays in this part")
    water_light: FloatProperty(name="Light in Water (DLI)", default=0.0, min=0.0,
                               description="mol per m2 per day. Above 0 lets algae grow")
    evaporation: FloatProperty(name="Evaporation (L/day)", default=0.0, min=0.0)
    fish: EnumProperty(name="Fish", items=engine.items('fish'), default='nile_tilapia')
    fish_kg: FloatProperty(name="Fish at Start (kg)", default=10.0, min=0.0)
    feed: EnumProperty(name="Feed", default='AUTO', items=engine.items(
        'feeds', ('AUTO', "Usual for the Fish", "")))
    feed_g: FloatProperty(name="Feed (g/day)", default=-1.0, min=-1.0,
                          description="-1 feeds the usual share of body weight")
    media: EnumProperty(name="Media", items=engine.items('media'), default='expanded_clay')
    media_percent: FloatProperty(name="Media Fill", default=60.0, min=0.0, max=100.0,
                                 subtype='PERCENTAGE')
    maturity: FloatProperty(name="Bacteria at Start", default=0.0, min=0.0, max=100.0,
                            subtype='PERCENTAGE', description="0 is new, 100 is fully cycled")
    plant: EnumProperty(name="Plant", items=engine.items('plants'), default='lettuce')
    plant_m2: FloatProperty(name="Growing Area (m2)", default=0.0, min=0.0,
                            description="0 measures the mesh")
    light: FloatProperty(name="Light (DLI)", default=17.0, min=0.0, soft_max=60.0,
                         description="mol per m2 per day. Sunny day 30, grow light 15")


class Pack:
    api = 1
    name = "Aquaponics"
    behaviors = [
        ('FISH_TANK', "Fish Tank", "Fish that eat, grow and make waste"),
        ('BIOFILTER', "Biofilter", "Media whose bacteria turn ammonia into nitrate"),
        ('GROW_BED', "Grow Bed", "Plants that take up nutrients"),
    ]
    # Live, a change to one of these starts the tank again
    starting = ("flow_aqua.water", "flow_aqua.fish", "flow_aqua.fish_kg", "flow_aqua.plant",
                "flow_aqua.maturity")
    examples = [('EXAMPLE', "Aquaponics", example.build)]

    def assigned(self, obj, key):
        aqua = obj.flow_aqua
        aqua.aeration, aqua.keep_solids, aqua.water = START[key]

    def copy(self, source, target):
        for key in FlowAqua.__annotations__:
            setattr(target.flow_aqua, key, getattr(source.flow_aqua, key))

    def color(self, name):
        return engine.color(name) if name in engine.DATA['species'] else None

    def open_share(self, obj):
        """Media takes up room that water cannot use."""
        if engine.role_of(obj) not in {'BIOFILTER', 'GROW_BED'}:
            return 1.0
        aqua = obj.flow_aqua
        return 1 - (1 - engine.VOID.get(aqua.media, 1.0)) * aqua.media_percent / 100

    def engine(self, sim, parts):
        if any(engine.role_of(p.obj) for p in parts):
            return engine.Engine(sim, parts)
        return None

    def draw(self, layout, context, obj):
        if not any(engine.role_of(o) for o in context.scene.objects if o.type == 'MESH'):
            return
        aqua = obj.flow_aqua
        box = layout.box()
        box.label(text="Aquaponics")
        for key in FIELDS.get(engine.role_of(obj), ()):
            box.prop(aqua, key)
        box.prop(aqua, "water")
        if obj.flow_part.role == 'TANK':
            for key in ("aeration", "keep_solids", "water_light", "evaporation", "top_up"):
                box.prop(aqua, key)
            if aqua.top_up:
                box.prop(aqua, "top_up_water")
        box.prop(context.scene, "flow_aqua_water_temp")


def register():
    bpy.utils.register_class(FlowAqua)
    bpy.types.Object.flow_aqua = PointerProperty(type=FlowAqua)
    bpy.types.Scene.flow_aqua_water_temp = FloatProperty(
        name="Water Temperature (C)", default=26.0, min=0.5, max=45.0,
        description="For the fish, plants and bacteria of the whole scene")
    packs = getattr(bpy.types.WindowManager, 'flow_packs', None)
    if packs is None:
        packs = bpy.types.WindowManager.flow_packs = {}
    packs['aquaponics'] = Pack()


def unregister():
    getattr(bpy.types.WindowManager, 'flow_packs', {}).pop('aquaponics', None)
    del bpy.types.Scene.flow_aqua_water_temp
    del bpy.types.Object.flow_aqua
    bpy.utils.unregister_class(FlowAqua)
