"""Project archived flight coordinates into the actual SUMO network CRS.

This is spatial alignment of independent simulations, not synchronized co-simulation.
"""
import math

R=6371008.8

def flight_lonlat(east,north,origin):
    lat,lon=map(float,origin)
    if not (-89<lat<89 and -180<=lon<=180):raise ValueError("Invalid flight origin")
    return lon+math.degrees(east/(R*math.cos(math.radians(lat)))),lat+math.degrees(north/R)

def aligned_flight(traffic,flight):
    from pyproj import CRS,Transformer
    if flight["manifest"]["osm_sha256"]!=traffic["manifest"]["osm_sha256"]:
        raise ValueError("Cannot align different OSM extracts")
    location=traffic.get("location")
    if not location or location.get("projParameter") in (None,"","!","-","."):
        raise ValueError("SUMO network lacks a supported explicit projection")
    crs=CRS.from_user_input(location["projParameter"])
    if not crs.is_projected or any(abs(a.unit_conversion_factor-1)>1e-8 for a in crs.axis_info[:2]):
        raise ValueError("SUMO projected metre CRS required")
    transformer=Transformer.from_crs("EPSG:4326",crs,always_xy=True)
    offsets=list(map(float,location["netOffset"].split(",")))
    if len(offsets)!=2 or not all(math.isfinite(x) for x in offsets):raise ValueError("Invalid SUMO offset")
    origin=flight["manifest"]["route"]["origin_latlon"]
    def project(e,n):
        x,y=transformer.transform(*flight_lonlat(e,n,origin),errcheck=True)
        p=[x+offsets[0],y+offsets[1]]
        if not all(math.isfinite(v) for v in p):raise ValueError("Invalid projected point")
        return p
    frames=[[r[0],*project(r[1],r[2]),r[3]] for r in flight["frames"]]
    if not frames:raise ValueError("No flight samples")
    route=[project(*r) for r in flight["manifest"]["route"]["points_xy"]]
    return {"origin":"simulation","coordinate_system":"SUMO network local projected metres","projection":location["projParameter"],"net_offset_m":offsets,"frames":frames,"route":route,"source_flight_sha256":flight["sha256"],"source_traffic_sha256":traffic["sha256"],"limitations":"Independent simulation clocks. Flight coordinates invert the original local spherical approximation, then use SUMO CRS and offset. Altitude is relative to flat simulated ground, not geodetic elevation. No synchronized mission or field position claimed."}
