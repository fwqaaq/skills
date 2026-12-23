#!/usr/bin/env python3
"""Merge per-JS schema-*.json into params-schema.json, dropping non-pf noise
(CSS color tables etc. picked up as enums)."""
import glob
import json

CSS_COLORS = set("""aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond
blue blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk
crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta
darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray
darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick
floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey
honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon
lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink
lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow
lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple
mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue
mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue
purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell
sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle
tomato turquoise violet wheat white whitesmoke yellow yellowgreen""".split())

merged = {}
for fn in glob.glob("schema-*.json"):
    for p in json.load(open(fn))["params"]:
        if p["pf"] >= 1000000:
            continue
        if p.get("key") in CSS_COLORS and not p.get("label"):
            continue
        entry = merged.setdefault(p["pf"], {"pf": p["pf"], "key": p["key"]})
        for k, v in p.items():
            if v is not None and entry.get(k) is None:
                entry[k] = v

json.dump({"params": [merged[k] for k in sorted(merged)]},
          open("params-schema.json", "w"), ensure_ascii=False, indent=1)
print("pf:", len(merged),
      "labeled:", sum(1 for e in merged.values() if e.get("label")),
      "ranged:", sum(1 for e in merged.values() if e.get("min") is not None),
      "default:", sum(1 for e in merged.values() if e.get("default") is not None))
