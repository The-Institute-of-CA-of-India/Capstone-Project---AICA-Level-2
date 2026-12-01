"""Builds web/goa_geo.json: projected SVG paths for Goa talukas (GADM, via geohacker/india), neighbours, district line."""
import json, math, sys
from pathlib import Path
from shapely.geometry import shape, box, Point
from shapely.ops import unary_union
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fm import geo
SRC = Path("/tmp/geo/taluk.geojson")
NAME = {"Dicholi": "Bicholim", "Mapuca": "Bardez", "Panaji": "Tiswadi", "n.a. ( 1882)": "Tiswadi", "Pernem": "Pernem", "Ponda": "Ponda", "Valpoy": "Sattari",
        "Chauri": "Canacona", "Madgaon": "Salcete", "Quepem": "Quepem", "Sambaji": "Mormugao", "Sanguem": "Sanguem"}
DIST = {"Bicholim": "North Goa", "Bardez": "North Goa", "Tiswadi": "North Goa", "Pernem": "North Goa", "Ponda": "North Goa", "Sattari": "North Goa",
        "Canacona": "South Goa", "Salcete": "South Goa", "Quepem": "South Goa", "Mormugao": "South Goa", "Sanguem": "South Goa"}
FILL = {"Pernem": "#fbf3c8", "Bardez": "#dcebb0", "Bicholim": "#f8d58f", "Sattari": "#bfe3b4", "Tiswadi": "#f6c9cf", "Ponda": "#f5dd7e",
        "Mormugao": "#ef8f8f", "Salcete": "#e3d3cf", "Sanguem": "#cfd8ef", "Quepem": "#dfe9c4", "Canacona": "#f6d8b8"}
d = json.load(open(SRC))["features"]
BB = box(73.55, 14.84, 74.42, 15.86)
goa = {}
nbr = []
for f in d:
    g = shape(f["geometry"]).buffer(0)
    if f["properties"]["NAME_1"] == "Goa":
        t = NAME[f["properties"]["NAME_3"]]
        goa[t] = unary_union([goa[t], g]) if t in goa else g
    elif g.intersects(BB):
        nbr.append((f["properties"]["NAME_1"], g.intersection(BB)))
LBL = {"Bardez": (73.835, 15.645), "Tiswadi": (73.905, 15.475), "Quepem": (74.06, 15.20), "Sanguem": (74.22, 15.23), "Sattari": (74.14, 15.60), "Ponda": (73.995, 15.455), "Canacona": (74.06, 14.98), "Mormugao": (73.925, 15.372)}
LAT0 = 15.35; K = 1000; CX = math.cos(math.radians(LAT0)); LON0, LAT1 = 73.55, 15.86
def P(lon, lat): return ((lon - LON0) * CX * K, (LAT1 - lat) * K)
W, H = P(74.42, 14.84)
def path(g, tol=0.0012):
    g = g.simplify(tol, preserve_topology=True)
    polys = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
    out = []
    for p in polys:
        if p.geom_type != "Polygon" or p.area < 2e-6: continue
        for ring in [p.exterior, *p.interiors]:
            out.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (P(*c) for c in ring.coords)) + "Z")
    return "".join(out)
states = {}
for s, g in nbr:
    states[s] = unary_union([states[s], g]) if s in states else g
north = unary_union([g for t, g in goa.items() if DIST[t] == "North Goa"]); south = unary_union([g for t, g in goa.items() if DIST[t] == "South Goa"])
line = north.buffer(0.0008).intersection(south.buffer(0.0008)).buffer(-0.0001)
border = north.boundary.intersection(south.buffer(0.002))
def lpath(g):
    g = g.simplify(0.001)
    lines = [g] if g.geom_type == "LineString" else [x for x in getattr(g, "geoms", []) if x.geom_type == "LineString"]
    return "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (P(*c) for c in l.coords)) for l in lines)
tal = []
for t, g in goa.items():
    c = g.representative_point()
    lx, ly = P(*LBL[t]) if t in LBL else P(c.x, c.y)
    tal.append(dict(name=t, district=DIST[t], fill=FILL[t], d=path(g), lx=round(lx, 1), ly=round(ly, 1), area_km2=round(g.area * 111 * 111 * CX)))
# check sites / localities fall inside their taluka
bad = []
for loc, (t, la, lo, _) in geo.LOCALITIES.items():
    pt = Point(lo, la)
    if not goa[t].buffer(0.004).contains(pt):
        inside = [k for k, g in goa.items() if g.contains(pt)]
        bad.append((loc, t, inside, round(min(g.distance(pt) for g in goa.values()), 4)))
lab = []
for txt, lon, lat, cls, rot in [("MAHARASHTRA", 73.98, 15.835, "st", 0), ("KARNATAKA", 74.395, 15.30, "st", 90), ("ARABIAN SEA", 73.63, 15.20, "sea", 90),
                                ("North Goa", 74.13, 15.50, "dist", 0), ("South Goa", 74.13, 15.08, "dist", 0)]:
    x, y = P(lon, lat)
    lab.append(dict(t=txt, x=round(x, 1), y=round(y, 1), c=cls, r=rot))
gx0, gy1, gx1, gy0 = unary_union(list(goa.values())).bounds
ax, ay = P(gx0, gy0); bx, by = P(gx1, gy1)
out = dict(goa_box=[round(ax - 25), round(ay - 25), round(bx - ax + 50), round(by - ay + 50)], labels=lab, w=round(W, 1), h=round(H, 1), lon0=LON0, lat1=LAT1, cx=CX, k=K, talukas=tal, district_line=lpath(border),
           states=[dict(name=s, d=path(g, 0.002)) for s, g in states.items()])
(Path(__file__).parent / "goa_geo.json").write_text(json.dumps(out, separators=(",", ":")))
print("size", len((Path(__file__).parent / "goa_geo.json").read_text()) // 1024, "KB; states", list(states), "; W,H", round(W), round(H))
print("localities outside their taluka:", bad)
