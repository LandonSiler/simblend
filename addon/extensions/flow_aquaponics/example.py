# SPDX-License-Identifier: GPL-3.0-or-later
"""A small aquaponics loop, built with Flow Network's own shapes."""
import bpy


def assign(obj, key):
    pack = bpy.types.WindowManager.flow_packs['aquaponics']
    obj.flow_part.behavior = f"aquaponics.{key}" if key else ""
    pack.assigned(obj, key)


def build(context, tools):
    """Thirty days of fish, bacteria and lettuce sharing one loop of water."""
    net = context.scene.flow_net
    net.time_scale = 30 * 86400 / (net.frames / (context.scene.render.fps
                                                 / context.scene.render.fps_base))
    net.fluid_color, net.color_chemical = 'CHEMICAL', 'nitrate'
    c, r = context, 0.04
    drum, box, tube = tools.drum, tools.box, tools.tube

    def aqua(obj, key, **settings):
        assign(obj, key)
        for name, val in settings.items():
            setattr(obj.flow_aqua, name, val)
        return obj

    made = [
        aqua(drum(c, "Fish Tank", 'TANK', (0, 0, 1.4), 0.7, 1.0, fill=70), 'FISH_TANK',
             fish_kg=20),
        tube(c, "Tank Overflow", 'PIPE', [(0.67, 0, 1.6), (1.0, 0, 1.6), (1.0, 0, 1.42),
                                          (1.33, 0, 1.42)], r),
        aqua(drum(c, "Biofilter", 'TANK', (1.6, 0, 1.1), 0.3, 0.8, fill=60), 'BIOFILTER',
             media='moving_bed', maturity=60),
        tube(c, "Filter Outlet", 'PIPE', [(1.87, 0, 1.2), (2.15, 0, 1.2), (2.15, 0, 0.95),
                                          (2.43, 0, 0.95)], r),
        aqua(box(c, "Lettuce Bed", 'TANK', (4.4, 0, 0.85), (4, 1.7, 0.3), fill=50), 'GROW_BED',
             media='raft_and_roots', media_percent=100, maturity=60),
        tube(c, "Bed Outlet", 'PIPE', [(6.37, 0, 0.85), (6.8, 0, 0.85), (6.8, 0, 0.5)], r),
        aqua(box(c, "Sump", 'TANK', (6.8, 0, 0.3), (0.8, 0.8, 0.6), fill=60), '',
             water='mature_system', top_up=True, top_up_water='hard_tap'),
        tube(c, "Suction Pipe", 'PIPE', [(6.8, -0.37, 0.2), (6.8, -1.3, 0.2),
                                         (6.43, -1.3, 0.2)], r),
        box(c, "Pump", 'PUMP', (6.3, -1.3, 0.2), (0.3, 0.3, 0.3), axis='-X', psi=5, max_gpm=15,
            volts=24, powered=True),
        tube(c, "Return Pipe", 'PIPE', [(6.17, -1.3, 0.2), (0, -1.3, 0.2), (0, -1.3, 1.75),
                                        (0, -0.66, 1.75)], r),
        box(c, "Power Supply", 'GENERATOR', (6.3, -2.3, 0.2), (0.4, 0.4, 0.4), volts=24,
            max_amps=20),
        tube(c, "Pump Cable", 'CABLE', [(6.3, -2.12, 0.2), (6.3, -1.43, 0.2)], 0.03, diameter=4),
    ]
    tools.contain(made[6], calcium_carbonate=8)       # crushed shell keeps the pH up
    tools.contain(made[0], potassium_bicarbonate=0.1)
    return made
