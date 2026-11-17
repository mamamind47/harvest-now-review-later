"""Item 6 (R1: generalisation beyond Thailand). Build pqscan input from CrUX country lists (Aug 2026,
zakird/crux-top-lists), with the SAME rule as the Thai popular-host sample: rank <= 10000, default port,
hostname under the country's ccTLD. (The Thai sample also added frame-org .com hosts; those are excluded
here so that every country is selected identically, TH included.)
Output: item6_crosscountry/hosts_all.csv  (sector = "<cc>|<rank bucket>", host)"""
import csv, gzip, pathlib, urllib.parse
D = pathlib.Path(__file__).resolve().parents[1] / "item6_crosscountry"
CC = "th sg my id vn ph jp de kr".split()
rows = []
for c in CC:
    best = {}
    for r in csv.DictReader(gzip.open(D / "crux" / f"{c}_202608.csv.gz", "rt")):
        rank = int(r["rank"])
        if rank > 10000:
            continue
        u = urllib.parse.urlsplit(r["origin"])
        if u.port or not u.hostname.endswith("." + c):
            continue
        best[u.hostname] = min(rank, best.get(u.hostname, rank))   # http+https origins collapse to one host
    rows += [(f"{c}|{rk}", h) for h, rk in sorted(best.items())]
with open(D / "hosts_all.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["sector", "host"]); w.writerows(rows)
print(len(rows), "hosts")
