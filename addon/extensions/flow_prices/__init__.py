# SPDX-License-Identifier: GPL-3.0-or-later
"""What the materials of a structure cost. A page and a panel in the Structure tab, through the API that any extension can use."""
import json
import os
import threading
import time
import urllib.request

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import prices

KEY = "flow_prices"
ASK = "https://api.bls.gov/publicAPI/v1/timeseries/data/"      # the Bureau of Labor Statistics. Open to everyone, without a key
WEEK = 7 * 86400
MONTHS = "January February March April May June July August September October November December".split()
_now = {'thread': None, 'answer': None, 'table': None, 'asked': 0.0, 'fault': "", 'all': False}


class Settings(bpy.types.PropertyGroup):
    waste: FloatProperty(name="Waste (%)", default=0.0, min=0.0, max=100.0, description="Added for what is cut off or breaks. Many builders count 5 to 10")
    tax: FloatProperty(name="Sales Tax (%)", default=0.0, min=0.0, max=50.0)
    fresh: BoolProperty(name="Keep Prices Up to Date", default=False, description="Ask for the indexes by itself, once a week, while you look at the Cost page")

    def page(self):
        return [('TITLE', "Prices"), ('TEXT', "The Cost page is in the Structure tab, in the menu at the left."), ('BUTTON', "Open the Cost Page", 'flow_sim.added', {'page': f"{KEY}:cost"}, ""),
                ('SET', "waste"), ('SET', "tax"), ('SET', "fresh")]


for _name, _price in prices.LIST.items():
    Settings.__annotations__["own_" + _name] = FloatProperty(name=f"{_price.name}, a {prices.UNITS[_price.unit]}", default=0.0, min=0.0, precision=3, description="0 takes the listed price")


def _api():
    return bpy.types.WindowManager.flow_api


def _set():
    return _api().settings(KEY)


# ---- the index

def _file():
    return os.path.join(_api().folder(KEY), "index.json")


def table():
    """{'series': {series: {month: value}}, 'at': when it was asked for}, from the last update."""
    if _now['table'] is None:
        try:
            with open(_file(), encoding="utf-8") as file:
                row = json.load(file)
            good = isinstance(row, dict) and isinstance(row.get('series'), dict) and all(
                isinstance(months, dict) and all(isinstance(v, (int, float)) and v > 0 for v in months.values()) for months in row['series'].values())
            _now['table'] = {'series': row['series'], 'at': float(row.get('at', 0))} if good else {'series': {}, 'at': 0.0}
        except (OSError, ValueError, TypeError):
            _now['table'] = {'series': {}, 'at': 0.0}
    return _now['table']


def _work(years):
    body = json.dumps({"seriesid": prices.series(), "startyear": years[0], "endyear": years[1]}).encode()
    try:
        ask = urllib.request.Request(ASK, body, {'Content-Type': "application/json", 'User-Agent': "SimBlend"})
        with urllib.request.urlopen(ask, timeout=20) as answer:
            _now['answer'] = prices.read(json.loads(answer.read(4 << 20)))
    except Exception as err:        # noqa: BLE001  the page tells it, and the old prices stay
        _now['answer'] = f"{err}"[:200] or type(err).__name__


def update():
    """Ask for the latest indexes. Returns what to tell the user."""
    if not bpy.app.online_access:
        return "Blender is set to stay offline. Allow Online Access in its preferences, under System", True
    if working():
        return "It is still asking"
    oldest = min(p.date for p in prices.LIST.values() if p.series)[:4]
    _now.update(answer=None, fault="", asked=time.time(), thread=threading.Thread(target=_work, args=((oldest, time.strftime("%Y")),), daemon=True))
    _now['thread'].start()
    if not bpy.app.timers.is_registered(_wait):
        bpy.app.timers.register(_wait, first_interval=0.3)
    return "Asking the Bureau of Labor Statistics"


def working():
    return _now['thread'] is not None


def _wait():
    if _now['thread'] is None:
        return None
    if _now['thread'].is_alive():
        return 0.3
    answer, _now['thread'] = _now['answer'], None
    if isinstance(answer, dict):
        _now['table'] = {'series': answer, 'at': time.time()}
        try:
            with open(_file() + ".new", "w", encoding="utf-8") as file:
                json.dump(_now['table'], file)
            os.replace(_file() + ".new", _file())
        except OSError as err:
            _now['fault'] = str(err)
    else:
        _now['fault'] = answer or "No answer"
    _api().refresh()
    return None


# ---- counting

def own(name):
    return getattr(_set(), "own_" + name)


def month(text):
    return f"{MONTHS[int(text[5:7]) - 1]} {text[:4]}"


def money(x):
    return f"${x:,.0f}" if x >= 1000 else f"${x:,.2f}"


def count():
    """{'rows': [(piece, Cost, dollars with waste or None)], 'sum', 'tax', 'missing': {materials without a price}}"""
    s, known = _set(), table()['series']
    rows, missing = [], []
    for piece in _api().pieces()['pieces']:
        key = piece['material']
        price = prices.LIST.get(key)
        found = prices.cost(piece, own(key) if price else 0.0, prices.moved(price, known)[0] if price else 1.0)
        rows.append((piece, found, None if found.value is None else found.value * (1 + s.waste / 100)))
        if found.value is None and piece['label'] not in missing:
            missing.append(piece['label'])
    whole = sum(v for _p, _c, v in rows if v is not None)
    return {'rows': rows, 'sum': whole, 'tax': whole * s.tax / 100, 'missing': missing}


def _used(key):
    """The listed price as the field shows it while there is no own one."""
    price = prices.LIST[key]
    return "None yet" if price.value is None else f"{price.value * prices.moved(price, table()['series'])[0]:.2f}"


def _about(key):
    """Where the price of a material comes from, in a line."""
    price = prices.LIST[key]
    if own(key):
        return "Your own price" + (f". Listed: {money(price.value)}" if price.value is not None else "")
    if price.value is None:
        return f"No price yet, so type one. {price.note}"
    times, until = prices.moved(price, table()['series'])
    text = money(price.value * times) if price.low == price.high else f"{money(price.value * times)}, middle of {money(price.low * times)} to {money(price.high * times)}"
    if key in prices.BOARDS:
        text += " as 2x10"
    text += f". {price.source}, {month(price.date)}"
    if until:
        text += f". Estimate for {month(until)}: {(times - 1) * 100:+.1f}% by the index"
    return text + (f". {price.note}" if price.note else "")


# ---- the page and the panel

def _rows(_context):
    s, found = _set(), count()
    rows, known = found['rows'], table()
    if s.fresh and bpy.app.online_access and not working() and time.time() - max(known['at'], _now['asked']) > WEEK:
        update()
    used = list(dict.fromkeys(p['material'] for p, _c, _v in rows if p['material'] in prices.LIST))
    out = [('TITLE', "Total", 'BUILD', "合計")]
    if rows:
        many = sum(v is not None for _p, _c, v in rows)
        out.append(('BIG', money(found['sum'] + found['tax']), f"Material for {many} of {len(rows)} pieces", "US dollars. Only the material: no labor, bolts, delivery or rent of tools"))
        if found['missing']:
            out.append(('WARN', f"Not counted, because it has no price yet: {', '.join(found['missing'])}. Type one below"))
        if s.tax:
            out += [('FACT', "Without tax", money(found['sum'])), ('FACT', "Tax", money(found['tax']))]
        out += [('FIELD', "waste"), ('FIELD', "tax"), ('TITLE', "By Material", 'STATE', "材料")]
        parts = {}
        for piece, _c, value in rows:
            if value is not None:
                parts[piece['label']] = parts.get(piece['label'], 0.0) + value
        for name, value in sorted(parts.items(), key=lambda r: -r[1]):
            out.append(('SHARE', name, value / max(found['sum'], 1e-9), money(value)))
        out.append(('TITLE', "Pieces", 'TARGET', "部材"))
        for piece, one, value in sorted(rows, key=lambda r: -(r[2] or 0))[:60]:
            out.append(('ITEM', piece['name'], f"{piece['label']}. {one.how}", "No price" if value is None else money(value), ('PIECE', piece['name'])))
        if len(rows) > 60:
            out.append(('TEXT', f"And {len(rows) - 60} more, which are all in the total. Copy the List has every one."))
    else:
        out.append(('TEXT', "There is no structure in this scene yet. Add pieces in the Structure tab, and this page tells what they cost."))
    out.append(('TITLE', "Price List", 'BOOK', "価格表"))
    show = list(prices.LIST) if _now['all'] or not used else used
    out.append(('TEXT', "A gray price is the listed one, and it counts. Type your own over it, for example from your shop. Empty the field to go back."))
    for key in show:
        price = prices.LIST[key]
        out.append(('FIELD', "own_" + key, "", f"{price.name}, $ a {prices.UNITS[price.unit]}", _about(key), _used(key)))
    links = list(dict.fromkeys((prices.LIST[k].source.split(",")[0], prices.LIST[k].link) for k in show if prices.LIST[k].link))
    buttons = [(f"Source: {name[:24]}", 'LINKS', ('LINK', link)) for name, link in links]
    if used:
        buttons.insert(0, ("Only Those in Use" if _now['all'] else "Show All Materials", 'DOWN', 'ALL'))
    out.append(('DO', buttons))
    out.append(('TITLE', "Latest Prices", 'UPDATE', "更新"))
    if working():
        out.append(('TEXT', "Asking for the indexes now."))
    elif _now['fault']:
        out.append(('WARN', f"That did not work, so the prices stay as they were: {_now['fault']}"))
    if known['series']:
        out.append(('GOOD', f"Moved along with the indexes up to {month(max(max(r) for r in known['series'].values()))}. Asked on {time.strftime('%Y-%m-%d', time.localtime(known['at']))}"))
    else:
        out.append(('TEXT', "These are the listed prices, each from its own month."))
    out += [('TEXT', "Update Prices multiplies each listed price by how far the producer price index of its material has moved since. The Bureau of Labor Statistics publishes "
                     "these indexes each month. That gives an estimate, not a quote. Printed plastics have no index, and prices that you typed stay as they are."),
            ('DO', [("Asking" if working() else "Update Prices", 'UPDATE', 'UPDATE')]), ('SET', "fresh")]
    return out


def _line(_context):
    return "Asking for the latest prices" if working() else "What the material of this structure costs, in US dollars"


def _buttons(_context):
    return [("Copy the List", 'COPY', 'COPY'), ("Update Prices", 'UPDATE', 'UPDATE', True)]


def _click(context, what):
    if what == 'UPDATE':
        return update()
    if what == 'ALL':
        _now['all'] = not _now['all']
    elif what == 'COPY':
        found = count()
        lines = ["Piece\tMaterial\tCounted as\tUS dollars"] + [f"{p['name']}\t{p['label']}\t{c.how}\t{'' if v is None else format(v, '.2f')}" for p, c, v in found['rows']]
        lines += [f"Tax\t\t\t{found['tax']:.2f}", f"Total\t\t\t{found['sum'] + found['tax']:.2f}"]
        context.window_manager.clipboard = "\n".join(lines)
        return "Copied. Paste it into a spreadsheet"
    elif what[0] == 'LINK':
        bpy.ops.wm.url_open(url=what[1])
    elif what[0] == 'PIECE':
        obj = context.scene.objects.get(what[1])
        if obj and context.mode == 'OBJECT' and obj.visible_get():
            for other in context.selected_objects:
                other.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
            return f"{obj.name} is selected"
    return None


def _piece(context):
    """The panel beside the settings of the selected piece."""
    obj = context.view_layer.objects.active
    row = next((r for r in count()['rows'] if obj and r[0]['name'] == obj.name), None)
    if row is None:
        return []
    piece, one, value = row
    out = [('TITLE', "What it costs", 'BUILD', "価格")]
    if value is None:
        out.append(('WARN', f"There is no price for {piece['label']} yet"))
    else:
        out.append(('BIG', money(value), one.how, "Material only, without tax"))
    if piece['material'] in prices.LIST:
        price = prices.LIST[piece['material']]
        out.append(('FIELD', "own_" + piece['material'], "", f"Your price, $ a {prices.UNITS[price.unit]}", _about(piece['material']), _used(piece['material'])))
    return out + [('DO', [("See All Costs", 'NEXT', 'OPEN')])]


def _open(_context, _what):
    _api().show_page(f"{KEY}:cost")


def register():
    api = _api()
    api.add_page(KEY, 'STRUCTURE', "cost", "Cost", _rows, line=_line, icon='BUILD', buttons=_buttons, click=_click)
    api.add_panel(KEY, 'STRUCTURE', 'EDIT', _piece, click=_open)


def unregister():
    if bpy.app.timers.is_registered(_wait):
        bpy.app.timers.unregister(_wait)
    _now.update(thread=None, table=None)
