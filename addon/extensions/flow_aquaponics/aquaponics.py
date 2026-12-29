"""Aquaponics chemistry for one container of water. Plain Python, no Blender or numpy.

    lib = Library("aquaponics.json")
    contents = lib.fill("soft_tap", volume_l=1000)           # grams of each species
    lib.dose(contents, "iron_dtpa", 15)                      # grams of an additive
    contents, report = lib.step(contents, 1000, 26, 1.0, {"fish_preset": "nile_tilapia", "fish_kg": 10})

contents is {species id: grams}. Grams are counted as the species' "counted_as" in the JSON,
so ammonia, nitrite and nitrate are grams of nitrogen, like most test kits.
step() returns a new dict and never leaves an amount below zero, for any time step.
"""
import json
import math
import os

O2_PER_C = 31.998 / 12.011
C, N, P, S = 12.011, 14.007, 30.974, 32.06


def _curve(points, x):
    """Straight lines between [x, y] points, flat outside them."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


class Library:
    def __init__(self, source=None):
        if source is None:
            source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aquaponics.json")
        if isinstance(source, str):
            with open(source, encoding="utf-8") as f:
                source = json.load(f)
        self.data = source
        self.species = source["species"]
        self.defaults = {k: v["default"] for k, v in source["context"].items()}
        self.strong = [(s, d["charge_per_mol"] / d["mol_g"], d["charge_per_mol"] ** 2 / d["mol_g"])
                       for s, d in self.species.items() if d["charge_per_mol"]]
        self.elements = source["feeds"]["tilapia_32"]["elements_g_per_kg"].keys()
        self.waste = [s for s in self.species if s.startswith("waste_")]
        self.reactions = []
        for r in source["reactions"]:
            self.add_reaction(r)

    # ---- setting up ------------------------------------------------------------------
    def add_reaction(self, r):
        """Add a reaction in the JSON shape. Raises ValueError if it is unbalanced or unknown."""
        problems = self.check_reaction(r)
        if problems:
            raise ValueError(f"{r.get('id', 'reaction')}: " + "; ".join(problems))
        self.reactions.append(r)
        self.reactions.sort(key=lambda q: q["kind"] == "growth")      # releases first, then what feeds on them

    def check_reaction(self, r):
        out, total = [], {}
        if r.get("kind") not in ("growth", "first_order"):
            out.append("kind must be growth or first_order")
        if r.get("key") not in self.species:
            out.append(f"unknown key substance {r.get('key')}")
        for name in list(r["amounts"]) + list(r.get("half", {})) + list(r.get("inhibit", {})):
            if name not in self.species and not name.startswith("air_"):
                out.append(f"unknown substance {name}")
        if abs(abs(r["amounts"].get(r.get("key"), 0)) - 1) > 1e-6:
            out.append("the key substance must have amount 1 or -1")
        for name, g in r["amounts"].items():
            for e, share in self._elements_of(name).items():
                total[e] = total.get(e, 0) + g * share
        out += [f"{e} is off by {g:+.4f} g" for e, g in total.items() if abs(g) > 2e-4]
        return out

    def _elements_of(self, name):
        if name.startswith("air_"):
            return {"air_N2": {"N": 1}, "air_N2O": {"N": 1}, "air_CH4": {"C": 1}, "air_CO2": {"C": 1},
                    "air_NH3": {"N": 1}, "air_H2S": {"S": 1}}.get(name, {})
        return self.species.get(name, {}).get("elements", {})

    def fill(self, water, volume_l):
        """Contents of a container freshly filled with a starting water."""
        out = {s: 0.0 for s in self.species}
        for s, mg in self.data["waters"][water]["mg_per_l"].items():
            out[s] = mg * volume_l / 1000
        return out

    def dose(self, contents, additive, grams):
        for s, share in self.data["additives"][additive]["gives_g_per_g"].items():
            contents[s] = contents.get(s, 0.0) + share * grams

    def totals(self, contents):
        """Grams of each chemical element, leaving out fish and plants."""
        out = {}
        for s, g in contents.items():
            for e, share in self._elements_of(s).items():
                out[e] = out.get(e, 0.0) + g * share
        return out

    # ---- water chemistry ---------------------------------------------------------------
    def _constants(self, temp_c, ionic):
        """Acid constants at this temperature, corrected for dissolved salts (Davies)."""
        t = temp_c + 273.15
        lt = math.log10(t)
        root = math.sqrt(max(ionic, 0.0))
        g1 = -0.51 * (root / (1 + root) - 0.3 * ionic)      # log10 activity, charge 1
        k2 = -(107.8871 + 0.03252849 * t - 5151.79 / t - 38.92561 * lt + 563713.9 / t ** 2)
        both = 464.1965 + 0.09344813 * t - 26986.16 / t - 165.75951 * lt + 2248628.9 / t ** 2
        kw = 293.29227 + 0.1360833 * t - 10576.913 / t - 123.73158 * lt - 6.996455e-5 * t * t
        shift = (1 / 298.15 - 1 / t) / (2.302585 * 8.314)      # van 't Hoff
        p2 = -7.207 + 990 * 4.184 * shift
        # each value turns pH (activity of H+) into ratios of concentrations
        return dict(k1=10 ** (-both - k2 - g1), k2=10 ** (k2 - 3 * g1), kw=10 ** (kw - g1),
                    kn=10 ** (-(0.09018 + 2729.92 / t) + g1), kp1=10 ** (-2.168 - g1),
                    kp2=10 ** (p2 - 3 * g1), kp3=10 ** (-12.346 - 5 * g1), ks=10 ** (-7.0 - g1),
                    g1=g1, h=10 ** g1)

    def _solve_ph(self, mol, k, k_dt=0.0, co2_eq=0.0, guess=7.0):
        """pH at which charges balance. mol is mol/L. With k_dt above 0 the CO2 exchanged with
        air over the step is solved at the same time. Returns (pH, inorganic carbon in mol/L)."""
        strong, tan, phos, sulf = mol["strong"], mol["tan"], mol["p"], mol["s"]
        rhs = mol["dic"] + k_dt * co2_eq
        k1, k2, kw, kn, kp1, kp2, kp3, ks, hc = (k["k1"], k["k2"], k["kw"], k["kn"], k["kp1"], k["kp2"],
                                                k["kp3"], k["ks"], k["h"])

        def f(ph):
            h = 10.0 ** -ph
            a = k1 / h
            b = a * k2 / h
            d = 1 + a + b
            q1 = kp1 / h
            q2 = q1 * kp2 / h
            q3 = q2 * kp3 / h
            z = (strong + h / hc - kw / h + tan * h / (h + kn) - sulf * ks / (h + ks)
                 - phos * (q1 + 2 * q2 + 3 * q3) / (1 + q1 + q2 + q3))
            a0, frac = 1 / d, (a + 2 * b) / d
            return z - rhs / (1 + k_dt * a0) * frac, rhs / (1 + k_dt * a0)

        lo, hi = max(0.0, guess - 0.2), min(14.0, guess + 0.2)
        flo, fhi = f(lo)[0], f(hi)[0]
        while flo < 0 and lo > 0:
            lo = max(0.0, lo - 1)
            flo = f(lo)[0]
        while fhi > 0 and hi < 14:
            hi = min(14.0, hi + 1)
            fhi = f(hi)[0]
        for _ in range(40):
            mid = (lo + hi) / 2 if _ % 3 == 2 or flo == fhi else hi - fhi * (hi - lo) / (fhi - flo)
            fm = f(mid)[0]
            if fm > 0:
                lo, flo = mid, fm
            else:
                hi, fhi = mid, fm
            if hi - lo < 1e-4 or abs(fm) < 1e-11:
                break
        return mid, f(mid)[1]

    def _mol(self, c, volume_l):
        strong = ionic = 0.0
        for s, per_g, sq in self.strong:
            g = c.get(s, 0.0)
            strong += g * per_g
            ionic += g * sq
        return dict(strong=strong / volume_l, ionic=min(ionic / volume_l / 2 + 0.0005, 0.7),
                    tan=c["ammonia_total"] / N / volume_l, p=c["phosphate"] / P / volume_l,
                    s=c["sulfide"] / S / volume_l, dic=c["inorganic_carbon"] / C / volume_l)

    def readouts(self, contents, volume_l, temp_c, guess=7.0, pressure_atm=1.0):
        """Everything a water test would show, in mg/L unless the name says otherwise."""
        c = dict.fromkeys(self.species, 0.0) | contents
        if volume_l <= 0:
            return {}
        m = self._mol(c, volume_l)
        k = self._constants(temp_c, m["ionic"])
        ph, _ = self._solve_ph(m, k, guess=guess)
        h = 10.0 ** -ph
        a, b = k["k1"] / h, k["k1"] * k["k2"] / h / h
        mg = 1000 / volume_l
        tan = c["ammonia_total"] * mg
        dic = m["dic"] / (1 + a + b)
        sat = self._gas(temp_c, pressure_atm, 427)[0]
        out = dict(ph=ph, ammonia_total=tan, ammonia_toxic=tan * k["kn"] / (h + k["kn"]),
                   nitrite=c["nitrite"] * mg, nitrate=c["nitrate"] * mg, oxygen=c["oxygen"] * mg,
                   oxygen_percent=100 * c["oxygen"] * mg / sat,
                   carbon_dioxide=dic * 44009, alkalinity_caco3=(dic * (a + 2 * b)) * 50043,
                   hardness_caco3=(c["calcium"] / 40.078 + c["magnesium"] / 24.305) * 100086 / volume_l,
                   phosphorus=c["phosphate"] * mg, potassium=c["potassium"] * mg, calcium=c["calcium"] * mg,
                   magnesium=c["magnesium"] * mg, iron=(c["iron_chelate"] + c["iron_ferrous"]) * mg,
                   chloride=c["chloride"] * mg, chlorine=(c["chlorine"] + c["chloramine"]) * mg,
                   sulfide_toxic=c["sulfide"] * mg * h / (h + k["ks"]),
                   solids=sum(c[s] for s in self.waste) * mg / 0.5, algae=c["algae"] * mg)
        return out

    def _gas(self, temp_c, pressure, co2_ppm):
        """Oxygen (mg/L) and CO2 (mol/L) that water holds in balance with air."""
        t = temp_c + 273.15
        dry = max(pressure - 0.006112 * math.exp(17.62 * temp_c / (243.12 + temp_c)) / 1.01325, 0.0)
        # Benson and Krause, as in the tables of the USGS. The vapor of the water takes its own share of the pressure.
        o2 = math.exp(-139.34411 + 1.575701e5 / t - 6.642308e7 / t ** 2 + 1.2438e10 / t ** 3 - 8.621949e11 / t ** 4)
        o2 *= dry / max(1 - 0.006112 * math.exp(17.62 * temp_c / (243.12 + temp_c)) / 1.01325, 1e-6)
        co2 = 10 ** (10.5624 - 2.3547e-2 * t - 3972.8 / t + 5.8746e5 / t ** 2 + 1.9194e-5 * t * t)
        return o2, co2 * co2_ppm * 1e-6 * dry

    # ---- one time step -----------------------------------------------------------------
    def step(self, contents, volume_l, temp_c, dt_hours, context=None, substep_hours=2.0):
        """Advance one container. Returns (new contents, report).

        report: volume_l (after plants and evaporation), readouts, warnings, air (grams of each
        gas released, negative when taken up), to_fish / to_plants (grams per element kept),
        fed_g, eaten_g, fish_growth_g, plant_growth_g, harvested_g, plant_oxygen_to_air_g,
        plant_limited_by, reactions (grams of each reaction's key substance used).
        """
        ctx = dict(self.defaults)
        ctx.update({k: v for k, v in (context or {}).items() if v is not None})
        c = dict.fromkeys(self.species, 0.0)
        c.update(contents)
        rep = dict(air={}, to_fish={}, to_plants={}, fed_g=0.0, eaten_g=0.0, fish_growth_g=0.0, plant_growth_g=0.0,
                   harvested_g=0.0, plant_oxygen_to_air_g=0.0, plant_limited_by="", reactions={}, warnings=[],
                   added={})
        fish = self.data["fish"].get(ctx["fish_preset"])
        plant = self.data["plants"].get(ctx["plant_preset"])
        if fish and "fish_mass" not in contents or (fish and c["fish_mass"] <= 0):
            c["fish_mass"] = ctx["fish_kg"] * 1000.0
        if plant and c["plant_mass"] <= 0:
            c["plant_mass"] = (ctx["plant_start_g_dry"] if ctx["plant_start_g_dry"] >= 0
                               else self.data["plant_uptake"]["start_g_dry_per_m2"] * ctx["plant_m2"])
        if volume_l > 1e-6 and dt_hours > 0:
            self._seed(c, volume_l, ctx, rep)
            n = max(1, math.ceil(dt_hours / substep_hours - 1e-9))
            m = self._mol(c, volume_l)
            ph = self._solve_ph(m, self._constants(temp_c, m["ionic"]))[0]
            for _ in range(n):
                ph, volume_l = self._substep(c, volume_l, temp_c, dt_hours / 24 / n, ctx, fish, plant, ph, rep)
            rep["readouts"] = self.readouts(c, volume_l, temp_c, ph, ctx["pressure_atm"])
            rep["warnings"] = self._warnings(rep["readouts"], c, volume_l, temp_c, fish, plant, rep)
        else:
            rep["readouts"] = self.readouts(c, volume_l, temp_c) if volume_l > 1e-6 else {}
        rep["volume_l"] = volume_l
        return c, rep

    def _area(self, c, volume_l, ctx):
        return ctx["biofilter_m2"] + 5 * (volume_l / 1000) ** (2 / 3) + 0.2 * c["waste_C"]

    def _seed(self, c, volume_l, ctx, rep):
        """Bacteria arrive on their own: a trace always, more when the filter starts mature."""
        area = self._area(c, volume_l, ctx)
        for b in ("bacteria_aob", "bacteria_nob", "bacteria_het"):
            if c[b] <= 0:
                c[b] = self.data["biofilm_max_g_per_m2"][b] * area * max(min(ctx["biofilter_maturity"], 1), 1e-4)
                for e, share in self.species[b]["elements"].items():
                    rep["added"][e] = rep["added"].get(e, 0.0) + c[b] * share

    @staticmethod
    def _temp(r, temp_c):
        t = r.get("temp")
        if not t:
            return 1.0
        f = t["theta"] ** (min(temp_c, t["full_below_c"]) - t["ref_c"])
        if temp_c > t["full_below_c"]:
            f *= max(0.0, 1 - (temp_c - t["full_below_c"]) / (t["zero_at_c"] - t["full_below_c"]))
        return f if temp_c > 0 else 0.0

    def _rate(self, r, c, mg, temp_c, ph, ctx):
        """Grams of key substance per day, before oxygen and the limiting substances."""
        rate = r["max_per_day"] * c[r["catalyst"]] if r["kind"] == "growth" else r["per_day"] * c[r["key"]]
        if rate <= 0:
            return 0.0
        rate *= self._temp(r, temp_c)
        if "ph" in r:
            rate *= _curve(r["ph"], ph)
        if "ph_power" in r:
            rate *= 10 ** (r["ph_power"] * (min(ph, 9) - 7))
        if "light_half_dli" in r:
            shade = 1 / (1 + c["algae"] * mg / 50)
            light = ctx["water_light_dli"] * shade
            rate *= light / (light + r["light_half_dli"])
        for s, k in r.get("inhibit", {}).items():
            if s != "oxygen":
                rate *= k / (k + c[s] * mg)
        return rate

    @staticmethod
    def _oxygen(r, o2, anoxic):
        """Share of the full rate at this oxygen level, with part of the bacteria cut off from it."""
        half, block = r.get("half", {}).get("oxygen"), r.get("inhibit", {}).get("oxygen")
        if half is not None:
            return o2 / (half + o2) * (1 - anoxic if r["kind"] == "growth" else 1)
        if block is not None:
            return (1 - anoxic) * block / (block + o2) + anoxic
        if "anoxic_factor" in r:
            return 1 - (1 - r["anoxic_factor"]) * (1 - o2 / (o2 + 0.3))
        return 1.0

    @staticmethod
    def _extent(rate_dt, used, half, c, mg):
        """How far a reaction runs in one step, using the amounts left at its end."""
        most = min((c[s] / g for s, g in used), default=math.inf)
        if most <= 0 or rate_dt <= 0:
            return 0.0

        def run(x):
            y = rate_dt
            for s, k, g in half:
                left = max(c[s] - g * x, 0.0) * mg
                y *= left / (k + left)
            return y

        x = run(0.0)
        if x < 0.02 * most or not half:
            return min(x, most)
        lo, hi = 0.0, min(x, most)
        for _ in range(24):
            mid = (lo + hi) / 2
            if run(mid) > mid:
                lo = mid
            else:
                hi = mid
            if hi - lo < 1e-4 * hi:
                break
        return lo

    def _substep(self, c, volume_l, temp_c, dt, ctx, fish, plant, ph, rep):
        mg = 1000 / volume_l
        air = rep["air"]
        anoxic = min(max(ctx["anoxic_fraction"], 0), 1)
        up = self.data["plant_uptake"]
        o2_sat, co2_sat = self._gas(temp_c, ctx["pressure_atm"], ctx["co2_ppm"])
        k_air = ctx["aeration_per_hour"] * 24 * 1.024 ** (temp_c - 20)

        # fish appetite and plant growth before the oxygen effect
        feed, offered, hungry = None, 0.0, 0.0
        if ctx["feed_g_per_day"] > 0 or (fish and c["fish_mass"] > 0 and ctx["feed_g_per_day"] < 0):
            feed = self.data["feeds"].get(ctx["feed_preset"]) or self.data["feeds"][
                fish["feed_preset"] if fish else "tilapia_32"]
            offered = ctx["feed_g_per_day"]
            if offered < 0:
                offered = c["fish_mass"] * fish["feed_percent_body_per_day"] / 100
            if fish and c["fish_mass"] > 0:
                lo, hi = fish["temp_survive_c"]
                a, b = fish["temp_best_c"]
                hungry = _curve([[lo, 0], [a, 1], [b, 1], [hi, 0]], temp_c)
                hungry *= 1 / (1 + (c["ammonia_total"] * mg / (4 * fish["ammonia_total_max"])) ** 2)
                hungry *= 1 - self.data["fish_excretion"]["uneaten"]
                hungry = min(hungry, 0.06 * c["fish_mass"] / offered)       # a fish eats 6% of its weight at most
        ex = self.data["fish_excretion"]["retained_solid_dissolved"]
        fish_o2 = 0.0
        if feed:
            respired = ex["C"][2] * (1 - self.data["fish_excretion"]["organic_share_of_dissolved_c"])
            fish_o2 = offered * hungry * feed["elements_g_per_kg"]["C"] / 1000 * respired * O2_PER_C
        need = fish["oxygen_min"] if fish else 4
        breathe = lambda o: min(1.0, max(0.0, (o - 0.25 * need) / (0.75 * need)))
        grow = self._plant_rate(c, mg, temp_c, ph, ctx, plant, up) if plant else (0.0, "")

        # oxygen level the water settles at during this step
        rates, users, made = [], [], 0.0
        for r in self.reactions:
            rate = self._rate(r, c, mg, temp_c, ph, ctx)
            rates.append(rate)
            o = r["amounts"].get("oxygen", 0.0)
            if not o or rate <= 0:
                continue
            x = rate
            for s, k in r.get("half", {}).items():
                if s != "oxygen":
                    x *= c[s] * mg / (k + c[s] * mg)
            x = min([x] + [c[s] / -g / dt for s, g in r["amounts"].items() if g < 0 and s != "oxygen"])
            if o < 0:
                users.append((r, -o * x))
            else:
                made += o * x
        root = grow[0] * up["root_oxygen_g_per_g_dry"]

        def balance(o):
            use = fish_o2 * breathe(o) + root * o / (o + up["root_oxygen_half"])
            for r, g in users:
                use += g * self._oxygen(r, o, anoxic)
            return (c["oxygen"] * mg + dt * (k_air * o2_sat + (made - use) * mg)) / (1 + dt * k_air) - o

        lo, hi = 0.0, c["oxygen"] * mg + o2_sat + dt * made * mg
        for _ in range(18):
            mid = (lo + hi) / 2
            if balance(mid) > 0:
                lo = mid
            else:
                hi = mid
        o2 = (lo + hi) / 2
        o2_before, used_o2 = c["oxygen"], 0.0

        # feeding
        if feed:
            fed = offered * dt
            ate = fed * hungry * breathe(o2)
            comp = feed["elements_g_per_kg"]
            for e in self.elements:
                g = comp[e] / 1000
                keep, solid, _ = ex[e]
                rep["to_fish"][e] = rep["to_fish"].get(e, 0.0) + ate * g * keep
                rep["added"][e] = rep["added"].get(e, 0.0) + fed * g
                c["waste_" + e] += ate * g * solid + (fed - ate) * g
                out = ate * g * (1 - keep - solid)
                if e == "N":
                    u = out * self.data["fish_excretion"]["urea_share_of_dissolved_n"]
                    c["urea"] += u
                    c["ammonia_total"] += out - u
                    urea_c = u * self.species["urea"]["elements"]["C"]
                elif e == "C":
                    org = out * self.data["fish_excretion"]["organic_share_of_dissolved_c"]
                    c["organic_dissolved"] += org
                    c["inorganic_carbon"] += out - org
                    used_o2 += (out - org) * O2_PER_C
                else:
                    c[self.ION[e]] += out
            c["inorganic_carbon"] = max(c["inorganic_carbon"] - urea_c, 0.0)
            gain = ate / fish["feed_ratio"] if fish else 0.0
            c["fish_mass"] += gain
            rep["fed_g"] += fed
            rep["eaten_g"] += ate
            rep["fish_growth_g"] += gain

        # reactions, one after another, each limited by what is left. Bacteria that compete for
        # the same food share it by how fast each would eat, not by who comes first.
        appetite, total, pool = {}, {}, {}
        for r, rate in zip(self.reactions, rates):
            if rate > 0 and r["kind"] == "growth" and r["amounts"][r["key"]] < 0:
                want = rate * self._oxygen(r, o2, anoxic)
                for s, k in r.get("half", {}).items():
                    if s not in ("oxygen", r["key"]):
                        want *= c[s] * mg / (k + c[s] * mg)
                appetite[r["id"]] = want
                total[r["key"]] = total.get(r["key"], 0.0) + want
        for r, rate in zip(self.reactions, rates):
            if rate <= 0:
                continue
            rate *= self._oxygen(r, o2, anoxic)
            if r["kind"] == "first_order":
                k = rate / c[r["key"]] if c[r["key"]] > 0 else 0.0
                rate_dt = c[r["key"]] * -math.expm1(-k * dt)
            else:
                rate_dt = rate * dt
            used = [(s, -g) for s, g in r["amounts"].items() if g < 0 and s != "oxygen"]
            half = [(s, k, max(-r["amounts"].get(s, 0.0), 0.0)) for s, k in r.get("half", {}).items() if s != "oxygen"]
            x = self._extent(rate_dt, used, half, c, mg)
            if r["id"] in appetite:
                key = r["key"]
                share = appetite[r["id"]] / total[key] if total[key] > 0 else 0.0
                left = pool.setdefault(key, (c[key], c["ammonia_total"]))
                x = min(x, left[0] * share)
                if r["amounts"].get("ammonia_total", 0.0) < 0 and key != "ammonia_total":
                    x = min(x, left[1] * share / -r["amounts"]["ammonia_total"])
            if x <= 0:
                continue
            for s, g in r["amounts"].items():
                if s == "oxygen":
                    used_o2 -= g * x
                elif s.startswith("air_"):
                    air[s[4:]] = air.get(s[4:], 0.0) + g * x
                else:
                    c[s] = max(c[s] + g * x, 0.0)
            rep["reactions"][r["id"]] = rep["reactions"].get(r["id"], 0.0) + x

        water_used = ctx["evaporation_l_per_day"] * dt
        if plant and c["plant_mass"] > 0 and ctx["plant_m2"] > 0:
            g, root_o2 = self._grow(c, volume_l, dt, grow, o2, plant, up, ctx, rep)
            used_o2 += root_o2
            water_used += g * plant["water_l_per_g_dry"]

        self._shed(c, volume_l, ctx)
        new_volume = max(volume_l - water_used, 0.02 * volume_l)

        # minerals, then pH together with CO2 exchange
        m = self._mol(c, volume_l)
        k = self._constants(temp_c, m["ionic"])
        for mineral in self.data["minerals"]:
            ph = self._mineral(mineral, c, volume_l, temp_c, dt, k, ph)
        m = self._mol(c, volume_l)
        ph, dic = self._solve_ph(m, k, k_air * 0.9 * dt, co2_sat, ph)
        before = c["inorganic_carbon"]
        c["inorganic_carbon"] = max(dic * C * volume_l, 0.0)
        air["CO2"] = air.get("CO2", 0.0) + before - c["inorganic_carbon"]
        h = 10.0 ** -ph
        for s, gas, share, speed in (("ammonia_total", "NH3", k["kn"] / (h + k["kn"]), 0.005),
                                     ("sulfide", "H2S", h / (h + k["ks"]), 0.8)):
            g = c[s] * -math.expm1(-k_air * speed * share * dt)
            c[s] -= g
            air[gas] = air.get(gas, 0.0) + g
        c["oxygen"] = o2 * volume_l / 1000
        air["O2"] = air.get("O2", 0.0) - (c["oxygen"] - o2_before + used_o2)
        return ph, new_volume

    ION = dict(P="phosphate", K="potassium", Ca="calcium", Mg="magnesium", S="sulfate", Na="sodium", Cl="chloride",
               Fe="iron_ferrous", Mn="manganese", Zn="zinc", Cu="copper", B="boron", Mo="molybdenum")

    def _supply(self, c, e):
        if e == "N":
            return c["nitrate"] + c["ammonia_total"]
        if e == "Fe":
            return c["iron_chelate"] + c["iron_ferrous"]
        return c[self.ION[e]]

    def _plant_rate(self, c, mg, temp_c, ph, ctx, plant, up):
        """Dry grams per day, and what holds growth back most."""
        if ctx["plant_m2"] <= 0 or ctx["light_dli"] <= 0 or c["plant_mass"] <= 0:
            return 0.0, "light" if ctx["light_dli"] <= 0 else ""
        cover = 1 - math.exp(-c["plant_mass"] / ctx["plant_m2"] / up["canopy_g_dry_per_m2"])
        lo, a, b, hi = plant["temp_c"]
        warm = _curve([[lo, 0], [a, 1], [b, 1], [hi, 0]], temp_c)
        best, why = min((self._supply(c, e) * mg / (self._supply(c, e) * mg + k), e)
                        for e, k in up["half_mg_l"].items())
        acid = _curve(up["ph"], ph)
        light = ctx["light_dli"] / (1 + ctx["light_dli"] / 60)
        if min(warm, acid) < best:
            why = "temperature" if warm < acid else "pH"
        elif best > 0.8:
            why = "light"
        return ctx["plant_m2"] * light * plant["growth_g_per_mol_light"] * cover * warm * acid * best, why

    def _grow(self, c, volume_l, dt, grow, o2, plant, up, ctx, rep):
        comp = plant["elements_g_per_kg_dry"]
        breath = o2 / (o2 + up["root_oxygen_half"])
        g = grow[0] * dt * breath
        for e in up["half_mg_l"]:
            if comp[e] > 0:
                have = self._supply(c, e)
                want = g * comp[e] / 1000
                g *= have / (have + want) if want > 0.02 * have else 1.0
        g = max(g, 0.0)
        for e in self.elements:
            if e == "C":
                continue
            take = g * comp[e] / 1000
            if e == "N":
                pref = c["ammonia_total"] * up["ammonia_preference"]
                share = pref / (pref + c["nitrate"]) if pref + c["nitrate"] > 0 else 0.0
                nh = min(take * share, c["ammonia_total"])
                nh = max(nh, take - c["nitrate"])
                c["ammonia_total"] -= nh
                c["nitrate"] = max(c["nitrate"] - (take - nh), 0.0)
                nitrate_used = take - nh
            elif e == "Fe":
                a = min(take, c["iron_chelate"])
                c["iron_chelate"] -= a
                c["iron_ferrous"] = max(c["iron_ferrous"] - (take - a), 0.0)
            else:
                take = min(take, c[self.ION[e]])      # sodium and chloride are taken only if there
                c[self.ION[e]] -= take
            rep["to_plants"][e] = rep["to_plants"].get(e, 0.0) + take
        carbon = g * comp["C"] / 1000
        exuded = carbon * up["exudate_share_of_carbon"]
        root_o2 = g * up["root_oxygen_g_per_g_dry"]
        c["organic_dissolved"] += exuded
        c["inorganic_carbon"] += root_o2 / O2_PER_C
        rep["added"]["C"] = rep["added"].get("C", 0.0) + exuded + root_o2 / O2_PER_C
        rep["plant_oxygen_to_air_g"] += (carbon + exuded) * O2_PER_C + nitrate_used * 2 * 31.998 / N
        c["plant_mass"] += g
        rep["plant_growth_g"] += g
        rep["plant_limited_by"] = grow[1]
        cap = plant["harvest_g_dry_per_m2"] * ctx["plant_m2"]
        if ctx["plant_auto_harvest"] and c["plant_mass"] > cap:
            rep["harvested_g"] += c["plant_mass"] - cap
            c["harvest_mass"] += c["plant_mass"] - cap
            c["plant_mass"] = cap
        return g, root_o2

    def _shed(self, c, volume_l, ctx):
        """Bacteria beyond what the surface can hold wash off as waste solids."""
        area = self._area(c, volume_l, ctx)
        for b in ("bacteria_aob", "bacteria_nob", "bacteria_het"):
            extra = c[b] - self.data["biofilm_max_g_per_m2"][b] * area
            if extra > 0:
                c[b] -= extra
                for e, share in self.species[b]["elements"].items():
                    c["waste_" + e] += extra * share

    def _saturation(self, mineral, c, volume_l, temp_c, k, ph):
        t = temp_c + 273.15
        a = mineral["log_k"]
        log_k = a[0] + a[1] * t + a[2] / t + a[3] * math.log10(t) + a[4] / t ** 2
        h = 10.0 ** -ph
        si = -log_k
        for ion, n in mineral["ions"].items():
            if ion == "Ca":
                x, z = c["calcium"] / 40.078, 2
            elif ion == "CO3":
                p, q = k["k1"] / h, k["k1"] * k["k2"] / h / h
                x, z = c["inorganic_carbon"] / C * q / (1 + p + q), 2
            else:
                q1 = k["kp1"] / h
                q2 = q1 * k["kp2"] / h
                q3 = q2 * k["kp3"] / h
                x, z = c["phosphate"] / P * q3 / (1 + q1 + q2 + q3), 3
            if x <= 0:
                return -99.0
            si += n * (math.log10(x / volume_l) + z * z * k["g1"])
        return si

    def _mineral(self, mineral, c, volume_l, temp_c, dt, k, ph):
        """Dissolve or precipitate toward balance without crossing it."""
        solid = mineral["solid"]
        parts = {"calcium": self.species[solid]["elements"]["Ca"]}
        if "C" in self.species[solid]["elements"]:
            parts["inorganic_carbon"] = self.species[solid]["elements"]["C"]
        else:
            parts["phosphate"] = self.species[solid]["elements"]["P"]
        if c["calcium"] <= 0 and c[solid] <= 0:
            return ph
        ph, _ = self._solve_ph(self._mol(c, volume_l), k, guess=ph)
        si = self._saturation(mineral, c, volume_l, temp_c, k, ph)
        if si > mineral["start_above_si"]:
            x = -min(c[s] / g for s, g in parts.items()) * -math.expm1(-mineral["precipitate_per_day"] * dt)
        elif si < 0 and c[solid] > 0:
            x = c[solid] * -math.expm1(-mineral["dissolve_per_day"] * dt * (1 - 10 ** si))
        else:
            return ph
        goal = mineral["start_above_si"] if x < 0 else 0.0
        for _ in range(12):
            trial = dict(c)
            trial[solid] -= x
            for s, g in parts.items():
                trial[s] = max(trial[s] + g * x, 0.0)
            new_ph, _ = self._solve_ph(self._mol(trial, volume_l), k, guess=ph)
            after = self._saturation(mineral, trial, volume_l, temp_c, k, new_ph)
            if (after >= goal) if x < 0 else (after <= goal):
                c.update(trial)
                return new_ph
            x /= 2
        return ph

    def _warnings(self, r, c, volume_l, temp_c, fish, plant, rep):
        lim, out = self.data["limits"], []
        def warn(id, text):
            out.append(dict(id=id, text=text))
        if fish and c["fish_mass"] > 0:
            for id, value, top, label in (("ammonia_toxic", r["ammonia_toxic"], fish["nh3_max"], "Toxic ammonia"),
                                          ("ammonia_total", r["ammonia_total"], fish["ammonia_total_max"], "Total ammonia"),
                                          ("nitrite", r["nitrite"], fish["nitrite_max"], "Nitrite"),
                                          ("nitrate", r["nitrate"], fish["nitrate_max"], "Nitrate"),
                                          ("chlorine", r["chlorine"], lim["chlorine_max"], "Chlorine"),
                                          ("sulfide", r["sulfide_toxic"], lim["sulfide_max"], "Hydrogen sulfide"),
                                          ("copper", c["copper"] * 1000 / volume_l, lim["copper_max"], "Copper"),
                                          ("zinc", c["zinc"] * 1000 / volume_l, lim["zinc_max"], "Zinc")):
                if value > top:
                    warn(id, f"{label} is {value:.3g} mg/L, above {top:g} for {fish['name']}")
            if r["nitrite"] > fish["nitrite_max"] and r["chloride"] < lim["chloride_to_nitrite"] * r["nitrite"]:
                warn("low_chloride", "Too little chloride to protect the fish from this nitrite. Add salt")
            if r["oxygen"] < fish["oxygen_min"]:
                warn("oxygen_low", f"Oxygen is {r['oxygen']:.1f} mg/L, below {fish['oxygen_min']:g} for {fish['name']}")
            lo, hi = fish["temp_survive_c"]
            if not lo <= temp_c <= hi:
                warn("temperature", f"{temp_c:g} C is outside {lo} to {hi} C, where {fish['name']} survives")
        if r["ph"] < lim["ph_low"]:
            warn("ph_low", f"pH is {r['ph']:.1f}. Nitrifying bacteria nearly stop below 6")
        elif r["ph"] > lim["ph_high"] and plant:
            warn("ph_high", f"pH is {r['ph']:.1f}. Plants take up iron and phosphorus poorly")
        if plant and rep["plant_limited_by"] in self.ION or rep["plant_limited_by"] == "N":
            warn("plant_nutrient", f"Plant growth is held back most by {rep['plant_limited_by']}")
        return out
