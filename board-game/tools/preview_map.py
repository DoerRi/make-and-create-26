import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shapely import wkt
from boxgen.export import write_svg
name, out = sys.argv[1], sys.argv[2]
d = json.load(open(f"assets/maps/{name}.json"))
W, H = d["size"]
g = wkt.loads(d["fills"])
write_svg(out, W, H, name, fills=[g])
