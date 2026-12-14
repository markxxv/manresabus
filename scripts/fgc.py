#!/usr/bin/env python3
"""Download the official FGC GTFS and build a compact calendar-aware timetable."""
import argparse
import csv
import io
import json
import re
import unicodedata
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://www.fgc.cat/google/google_transit.zip"
RENFE_URL = "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip"

def normalized(value):
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()).strip()

def endpoint(name):
    name = normalized(name)
    if "manresa" in name and "baixador" in name:
        return "manresa"
    if "espanya" in name:
        return "barcelona"
    return None

def renfe_endpoint(name):
    name = normalized(name)
    if name in {"manresa", "estacio de manresa", "manresa estacio", "manresa estacion", "estacion de manresa"}:
        return "manresa"
    if name in {"barcelona sants", "sants", "barcelona sants estacion", "barcelona sants estacio"}:
        return "barcelona"
    return None

def rail_route(route):
    try:
        kind = int(route.get("route_type", "2"))
    except ValueError:
        return False
    return kind == 2 or 100 <= kind < 200

def seconds(value):
    h, m, s = map(int, value.split(":"))
    return h * 3600 + m * 60 + s

def build(raw, today, provider="fgc"):
    is_renfe = provider == "renfe"
    identify = renfe_endpoint if is_renfe else endpoint
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = {Path(n).name.lower(): n for n in z.namelist()}
        def rows(name):
            if name not in names:
                return []
            with z.open(names[name]) as f:
                reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
                if not is_renfe:
                    return list(reader)
                # Renfe pads CSV headers and IDs inconsistently across tables.
                return [
                    {key.strip(): value.strip() if value is not None else ""
                     for key, value in row.items() if key is not None}
                    for row in reader
                ]
        routes = {}
        for r in rows("routes.txt"):
            line = r["route_short_name"].strip().upper()
            if is_renfe:
                if line in {"R4", "C4"} and rail_route(r):
                    routes[r["route_id"]] = "R4"
            elif line in {"R5", "R50"}:
                routes[r["route_id"]] = line
        trips = {t["trip_id"]: t for t in rows("trips.txt") if t["route_id"] in routes}
        stops = {s["stop_id"]: s["stop_name"] for s in rows("stops.txt")}
        times = defaultdict(list)
        for t in rows("stop_times.txt"):
            if t["trip_id"] in trips:
                times[t["trip_id"]].append(t)
        calendar = {r["service_id"]: r for r in rows("calendar.txt")}
        exceptions = defaultdict(dict)
        for r in rows("calendar_dates.txt"):
            exceptions[r["date"]][r["service_id"]] = r["exception_type"]
        pool, by_service, unique = [], defaultdict(set), {}
        for trip_id, trip in trips.items():
            ordered = sorted(times[trip_id], key=lambda x: int(x["stop_sequence"]))
            if len(ordered) < 2:
                continue
            if is_renfe:
                # R4 normally continues south of Sants; retain only the user's segment.
                matches = [(i, identify(stops.get(r["stop_id"], ""))) for i, r in enumerate(ordered)]
                matches = [(i, name) for i, name in matches if name]
                pair = next(((a, b) for a, b in zip(matches, matches[1:]) if a[1] != b[1]), None)
                if pair is None:
                    continue
                (first, start), (last, end) = pair
                ordered = ordered[first:last+1]
                if ordered[0].get("pickup_type") == "1" or ordered[-1].get("drop_off_type") == "1":
                    continue
            else:
                start = identify(stops.get(ordered[0]["stop_id"], ""))
                end = identify(stops.get(ordered[-1]["stop_id"], ""))
                if {start, end} != {"barcelona", "manresa"}:
                    continue
            try:
                stop_rows = [[stops[r["stop_id"]], seconds(r["arrival_time"] or r["departure_time"]), seconds(r["departure_time"] or r["arrival_time"])] for r in ordered]
            except (ValueError, KeyError):
                continue
            if any(a > d for _, a, d in stop_rows) or any(a[2] > b[1] for a, b in zip(stop_rows, stop_rows[1:])):
                continue
            item = {"line": routes[trip["route_id"]], "direction": start + "-" + end, "stops": stop_rows}
            key = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
            if key not in unique:
                unique[key] = len(pool)
                pool.append(item)
            by_service[trip["service_id"]].add(unique[key])
        days = {}
        for offset in range(-1, 46):
            day = today + timedelta(days=offset)
            ymd = day.strftime("%Y%m%d")
            weekday = ("monday","tuesday","wednesday","thursday","friday","saturday","sunday")[day.weekday()]
            active = {sid for sid, r in calendar.items() if r["start_date"] <= ymd <= r["end_date"] and r[weekday] == "1"}
            for sid, kind in exceptions[ymd].items():
                if kind == "1":
                    active.add(sid)
                elif kind == "2":
                    active.discard(sid)
            ids = sorted({i for sid in active for i in by_service[sid]}, key=lambda i: (pool[i]["direction"],pool[i]["stops"][0][2],i))
            if ids:
                days[day.isoformat()] = ids
        current = days.get(today.isoformat(), [])
        if not current or {pool[i]["direction"] for i in current} != {"barcelona-manresa","manresa-barcelona"}:
            raise RuntimeError(f"{provider} feed has no complete direct service for today; preserving previous timetable")
        used = sorted({i for ids in days.values() for i in ids})
        remap = {old: new for new, old in enumerate(used)}
        return {"version":1,"generatedAt":datetime.now(timezone.utc).isoformat(),"source":RENFE_URL if is_renfe else URL,"days":{d:[remap[i] for i in ids] for d,ids in days.items()},"trips":[pool[i] for i in used]}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", type=Path, help="Local GTFS ZIP for testing")
    parser.add_argument("--provider", choices=("fgc", "renfe"), default="fgc")
    parser.add_argument("--output", type=Path)
    
    args = parser.parse_args()
    if args.output is None:
        args.output = Path(args.provider + "-timetable.json")
    if args.zip:
        raw = args.zip.read_bytes()
    else:
        request = urllib.request.Request(RENFE_URL if args.provider == "renfe" else URL, headers={"User-Agent":"ManresaBus/1.0 (public timetable)"})
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    result = build(raw,today,args.provider)
    temporary = args.output.with_suffix(".tmp")
    temporary.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    temporary.replace(args.output)
    print(f"Generated {len(result['trips'])} unique trips for {len(result['days'])} service dates")

if __name__ == "__main__":
    main()
