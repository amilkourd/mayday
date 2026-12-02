"""Builds data/building.json: the TU Wien package slimmed for the app, with English labels.
    python3 scripts/make_building.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
raw = json.loads((ROOT / "building" / "tuwien" / "building.json").read_text(encoding="utf-8"))
USE = {"caves": "Cellars", "garage": "Garage", "chambre": "Bedroom", "séjour-cuisine": "Living room",
       "salle de bain": "Bathroom", "wc": "WC", "entrée": "Hall", "buanderie": "Utility", "circulation": "Corridor",
       "extérieur": "Balcony", "ascenseur": "Lift", "local technique": "Plant room",
       "local électrique": "Electrical room", "local poussettes": "Pram store", "place de parking": "Parking",
       "rampe d'accès": "Ramp"}
unit_of = {}
for u in raw["units"]:
    for r in u["rooms"]:
        unit_of[r] = (u["id"], False)
    for r in u["outdoor"]:
        unit_of[r] = (u["id"], True)
rooms = []
for r in raw["rooms"]:
    uid, outdoor = unit_of.get(r["id"], (None, r.get("use") == "extérieur"))
    flat = uid[1:] if uid and r["level"] >= 0 else None
    rooms.append({"id": r["id"], "level": r["level"], "use": USE.get(r.get("use"), r.get("use")), "flat": flat,
                  "outdoor": outdoor, "zone": r["zone"]})
out = {
    "name": "Apartment building",
    "credit": "Building model: TU Wien, CC BY 4.0",
    "pxPerM": raw["model"]["plan_frame"]["px_per_m"],
    "levels": [{"level": l["level"], "elevation": l["elevation_m"], "outline": l["outline"]} for l in raw["levels"]],
    "flats": [{"id": u["id"][1:], "level": u["level"]} for u in raw["units"] if u["level"] >= 0],
    "rooms": rooms,
    "stairs": [{"id": s["id"], "zones": s["zones"]} for s in raw["stairs"]],
    "entrances": [{"id": e["id"], "level": e["level"], "side": e["side"], "x": e["plan_point"]["x"], "y": e["plan_point"]["y"]}
                  for e in raw["entrances"]],
    "stats": raw["model"]["stats"],
}
dst = ROOT / "app" / "data" / "building.json"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(dst, dst.stat().st_size, "bytes", len(rooms), "rooms", [f["id"] for f in out["flats"]])
