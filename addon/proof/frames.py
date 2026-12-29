"""Three structures for OpenSees, the open program of the earthquake engineering center PEER at Berkeley. SimBlend compares itself with what this prints.

    pip install openseespy
    python frames.py

Newtons and meters. Steel: E 199.948 GPa, Poisson 0.3. The pieces are the same as in SimBlend's own check: solid rectangular bars.
"""
import openseespy.opensees as o

E, NU, G = 29000 * 6.894757e6, 0.3, 29000 * 6.894757e6 / 2.6
STEPS = 16


def bar(wide, high):
    """Area, twisting constant (the formula that SimBlend uses for solid shapes: A^4 / 40 Ip), and both moments of inertia."""
    a, iy, iz = wide * high, wide * high ** 3 / 12, high * wide ** 3 / 12
    return a, a ** 4 / (40 * (iy + iz)), iy, iz


def line(tag, a, b, size, turn):
    """A member from node a to node b in STEPS pieces with shear (Timoshenko)."""
    (xa, ya, za), (xb, yb, zb) = o.nodeCoord(a), o.nodeCoord(b)
    area, j, iy, iz = bar(*size)
    last = a
    for k in range(1, STEPS + 1):
        w = k / STEPS
        n = b if k == STEPS else tag * 1000 + k
        if k < STEPS:
            o.node(n, xa + (xb - xa) * w, ya + (yb - ya) * w, za + (zb - za) * w)
        o.element('ElasticTimoshenkoBeam', tag * 1000 + k, last, n, E, G, area, j, iy, iz, area * 5 / 6, area * 5 / 6, turn)
        last = n


def frame():
    """A portal: two columns of 0.12 x 0.12 x 3 m, 4 m apart, below a beam of 0.10 x 0.20 x 4.12 m. 20 kN down on the middle of the beam
    and 5 kN sideways on its end. The middle of the beam is 0.1 m above the columns, which is rigid."""
    o.wipe()
    o.model('basic', '-ndm', 3, '-ndf', 6)
    for n, x, z in ((1, 0, 0), (2, 0, 3), (3, 4, 0), (4, 4, 3), (5, 0, 3.1), (6, 4, 3.1), (7, 2, 3.1), (8, -0.06, 3.1), (9, 4.06, 3.1)):
        o.node(n, x, 0, z)
    for n in (1, 3):
        o.fix(n, 1, 1, 1, 1, 1, 1)
    o.geomTransf('Linear', 1, 1, 0, 0)          # columns: local z looks along X
    o.geomTransf('Linear', 2, 0, 0, 1)
    line(1, 1, 2, (0.12, 0.12), 1)
    line(2, 3, 4, (0.12, 0.12), 1)
    line(3, 5, 7, (0.10, 0.20), 2)
    line(4, 7, 6, (0.10, 0.20), 2)
    line(5, 8, 5, (0.10, 0.20), 2)
    line(6, 6, 9, (0.10, 0.20), 2)
    o.rigidLink('beam', 2, 5)
    o.rigidLink('beam', 4, 6)
    o.timeSeries('Linear', 1)
    o.pattern('Plain', 1, 1)
    o.load(7, 0, 0, -20000, 0, 0, 0)
    o.load(8, 5000, 0, 0, 0, 0, 0)
    solve()
    print("frame: beam goes down in the middle by", -o.nodeDisp(7, 3), "m")
    print("frame: sways by", o.nodeDisp(8, 1), "m")
    for n in (1, 3):
        print("frame: foot", n, "pushes up", o.nodeReaction(n, 3), "N, sideways", o.nodeReaction(n, 1), "N, moment", o.nodeReaction(n, 5), "N m")


def table(cells=(160, 120)):
    """A steel plate of 1.6 x 1.2 x 0.02 m that is held stiffly by four legs of 0.06 x 0.06 x 0.8 m, whose middles are 0.1 m from its edges.
    10 kN/m2 on its top."""
    o.wipe()
    o.model('basic', '-ndm', 3, '-ndf', 6)
    nx, ny = cells
    top = lambda i, j: 1 + i * (ny + 1) + j
    for i in range(nx + 1):
        for j in range(ny + 1):
            o.node(top(i, j), 1.6 * i / nx, 1.2 * j / ny, 0.81)
    o.section('ElasticMembranePlateSection', 1, E, NU, 0.02, 0.0)
    for i in range(nx):
        for j in range(ny):
            o.element('ShellMITC4', 1 + i * ny + j, top(i, j), top(i + 1, j), top(i + 1, j + 1), top(i, j + 1), 1)
    o.geomTransf('Linear', 1, 1, 0, 0)
    for k, (x, y) in enumerate(((0.1, 0.1), (1.5, 0.1), (1.5, 1.1), (0.1, 1.1))):
        foot, head = 900001 + k, 900101 + k
        o.node(foot, x, y, 0)
        o.node(head, x, y, 0.8)
        o.fix(foot, 1, 1, 1, 1, 1, 1)
        line(1001 + k, foot, head, (0.06, 0.06), 1)
        for i in range(nx + 1):         # the plate is stiff where the leg stands
            for j in range(ny + 1):
                if abs(1.6 * i / nx - x) < 0.031 and abs(1.2 * j / ny - y) < 0.031:
                    o.rigidLink('beam', head, top(i, j))
    o.timeSeries('Linear', 1)
    o.pattern('Plain', 1, 1)
    for i in range(nx + 1):
        for j in range(ny + 1):
            share = (0.5 if i in (0, nx) else 1) * (0.5 if j in (0, ny) else 1)
            o.load(top(i, j), 0, 0, -10000 * 1.6 / nx * 1.2 / ny * share, 0, 0, 0)
    solve()
    print("table: goes down in the middle by", -o.nodeDisp(top(nx // 2, ny // 2), 3), "m")
    print("table: foot pushes up", o.nodeReaction(900001, 3), "N, moments", o.nodeReaction(900001, 4), o.nodeReaction(900001, 5), "N m")


def ground(cells=400):
    """A bar of 0.1 x 0.1 x 4 m that lies on moist clay, 100 lb/in3 = 27.14 MN/m3, with 20 kN down at 0.4 m from one end. The ground is a bed of
    springs that only push (ENT, "elastic no tension"), so the far end lifts off. The bar weighs 7850 kg/m3."""
    o.wipe()
    o.model('basic', '-ndm', 2, '-ndf', 3)
    long, step = 4.0, 4.0 / cells
    area, _j, inertia, _iz = bar(0.1, 0.1)
    soil, weight = 100 * 6894.757 / 0.0254 * 0.1, 7850 * 9.80665 * area
    o.geomTransf('Linear', 1)
    for k in range(cells + 1):
        o.node(k + 1, k * step, 0)
        o.node(10001 + k, k * step, 0)
        o.fix(10001 + k, 1, 1, 1)
        share = step * (0.5 if k in (0, cells) else 1)
        o.uniaxialMaterial('ENT', k + 1, soil * share)
        o.element('zeroLength', 10001 + k, 10001 + k, k + 1, '-mat', k + 1, '-dir', 2)
    o.fix(1, 1, 0, 0)
    for k in range(cells):
        o.element('ElasticTimoshenkoBeam', k + 1, k + 1, k + 2, E, G, area, inertia, area * 5 / 6, 1)
    o.timeSeries('Linear', 1)
    o.pattern('Plain', 1, 1)
    for k in range(cells + 1):
        o.load(k + 1, 0, -weight * step * (0.5 if k in (0, cells) else 1), 0)
    o.load(round(0.4 / step) + 1, 0, -20000, 0)
    o.system('UmfPack')
    o.numberer('RCM')
    o.constraints('Transformation')
    o.integrator('LoadControl', 0.01)
    o.test('NormDispIncr', 1e-10, 500)
    o.algorithm('NewtonLineSearch', 0.5)
    o.analysis('Static')
    print("ground: solved", o.analyze(100) == 0)
    print("ground: loaded end sinks by", -o.nodeDisp(1, 2), "m, far end rises by", o.nodeDisp(cells + 1, 2), "m")
    print("ground: most bending", max(abs(o.eleResponse(k + 1, 'force')[2]) for k in range(cells)), "N m")


def solve():
    o.system('UmfPack')
    o.numberer('RCM')
    o.constraints('Transformation')
    o.integrator('LoadControl', 1.0)
    o.algorithm('Linear')
    o.analysis('Static')
    o.analyze(1)
    o.reactions()


frame()
table()
ground()
