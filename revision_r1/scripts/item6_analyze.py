"""Item 6 (R1: "extend the analysis beyond Thailand ... whether the findings generalise").

Input: item6_crosscountry/scan_202611.jsonl + scan_202611_retry2.jsonl (hosts whose DNS failed in pass 1), both from
AS9551 (KMUTT; the retry via KMUTT-VPN full tunnel, exit IP checked before every 1,000-host chunk), 11 Nov 2026.
Same metric and CDN rule as the paper: PQ = X25519MLKEM768 negotiated under a browser-like offer; CDN-fronted =
CloudFront/Akamai by headers, else Cloudflare/Akamai/Imperva/Fastly by the ASN of the first IPv4 address.
Per country: reachable hosts, PQ rate, CDN share, PQ rate inside and outside CDNs, government and academic subsets,
all with registrable-domain cluster-bootstrap CIs; then how much of the between-country spread in PQ rates is
explained by CDN share alone (pooled within-group rates applied to each country's CDN share).
Output: item6_crosscountry/crosscountry.txt, crosscountry_hosts.csv
"""
import csv, json, pathlib, subprocess, collections, concurrent.futures as cf
import numpy as np

D = pathlib.Path(__file__).resolve().parents[1] / "item6_crosscountry"
CC = ["th", "sg", "my", "id", "vn", "ph", "jp", "kr", "de"]
NAME = dict(th="Thailand", sg="Singapore", my="Malaysia", id="Indonesia", vn="Vietnam", ph="Philippines", jp="Japan", kr="South Korea", de="Germany")
GOV = dict(th=["go.th"], sg=["gov.sg"], my=["gov.my"], id=["go.id"], vn=["gov.vn"], ph=["gov.ph"], jp=["go.jp", "lg.jp"], kr=["go.kr"], de=[])
EDU = dict(th=["ac.th"], sg=["edu.sg"], my=["edu.my"], id=["ac.id"], vn=["edu.vn"], ph=["edu.ph"], jp=["ac.jp"], kr=["ac.kr"], de=[])
EDGE_ASN = {"13335": "Cloudflare", "209242": "Cloudflare", "20940": "Akamai", "16625": "Akamai", "32787": "Akamai",
            "19551": "Imperva", "54113": "Fastly"}
EDGE = set(EDGE_ASN.values()) | {"CloudFront"}
rng = np.random.default_rng(20261111)
out = []; P = lambda *a: out.append(" ".join(str(x) for x in a))

# ---- Public Suffix List (downloaded alongside; date in public_suffix_list.date)
rules, exc, wild = set(), set(), set()
for ln in open(D / "public_suffix_list.dat", encoding="utf-8"):
    ln = ln.strip()
    if not ln or ln.startswith("//"): continue
    if ln.startswith("!"): exc.add(ln[1:])
    elif ln.startswith("*."): wild.add(ln[2:])
    else: rules.add(ln)


def reg(h):
    p = h.split(".")
    for i in range(len(p)):
        s = ".".join(p[i:])
        if s in exc: return ".".join(p[i:])
        if s in rules or ".".join(p[i + 1:]) in wild:
            return ".".join(p[i - 1:]) if i > 0 else h
    return ".".join(p[-2:])


# ---- scan + ASN
R, VANT = {}, {}
for l in open(D / "scan_202611.jsonl"):
    r = json.loads(l); R[r["host"]] = r; VANT[r["host"]] = "AS9551"
# The first pass lost DNS from ~04:20Z (resolver failure: every lookup returned NXDOMAIN, incl. all .kr/.de hosts).
# Every host with a DNS error in the first pass was rescanned from the same AS (a partial retry from AS23969 is in superseded/).
for fr in sorted(D.glob("scan_202611_retry2*.jsonl")):
    for l in open(fr):
        r = json.loads(l); R[r["host"]] = r; VANT[r["host"]] = "AS9551-retry"
sector = {r["host"]: r["sector"] for r in csv.DictReader(open(D / "hosts_all.csv"))}
first = {h: next((i for i in r.get("ips", []) if ":" not in i), None) for h, r in R.items()}
asn_p = D / "asn_202611.json"
asn = json.loads(asn_p.read_text()) if asn_p.exists() else {}
miss = sorted({ip for ip in first.values() if ip} - set(asn))


def look(ip):
    q = ".".join(reversed(ip.split("."))) + ".origin.asn.cymru.com"
    o = subprocess.run(["dig", "+short", "+time=3", "+tries=2", q, "TXT"], capture_output=True, text=True).stdout.strip()
    return ip, (o.split("\n")[0].strip('"').split("|")[0].strip().split() or [""])[0] if o else ""


if miss:
    with cf.ThreadPoolExecutor(24) as ex:
        asn.update(dict(ex.map(look, miss)))
    asn_p.write_text(json.dumps(asn))


def provider(r, h):
    hd = {k.lower(): v.lower() for k, v in (r.get("headers") or {}).items()}
    if "x-amz-cf-id" in hd or "cloudfront" in hd.get("via", ""): return "CloudFront"
    if "akamai-grn" in hd or "x-akamai-transformed" in hd or "akamai" in hd.get("server", ""): return "Akamai"
    return EDGE_ASN.get(asn.get(first[h] or "", ""), "other")


H = []
for h, sec in sector.items():
    c, rank = sec.split("|"); r = R.get(h)
    ok = bool(r and r.get("default_ok") and not r.get("dns_err"))
    H.append(dict(cc=c, host=h, rank=rank, reachable=ok, pq=ok and r.get("default_curve") == "X25519MLKEM768",
                  kx=r.get("default_curve", "") if r else "", provider=provider(r, h) if ok else "-",
                  dom=reg(h), sld=".".join(h.split(".")[-2:]), vantage=VANT.get(h, "")))
with open(D / "crosscountry_hosts.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(H[0])); w.writeheader(); w.writerows(H)


def cboot(rows, stat, B=2000):
    g = collections.defaultdict(list)
    for r in rows: g[r["dom"]].append(r)
    keys = list(g); v = []
    for _ in range(B):
        s = [r for i in rng.integers(0, len(keys), len(keys)) for r in g[keys[i]]]
        x = stat(s)
        if x is not None: v.append(x)
    return np.percentile(v, [2.5, 97.5]) if v else (np.nan, np.nan)


rate = lambda s: 100 * sum(r["pq"] for r in s) / len(s) if s else None


def cell(s):
    if not s: return f"{'-':>22}"
    lo, hi = cboot(s, rate)
    return f"{sum(r['pq'] for r in s):>4}/{len(s):<4} {rate(s):5.1f}% [{lo:4.1f}-{hi:4.1f}]"


P("Cross-country popular-host comparison. CrUX country lists Aug 2026, rank <= 10,000, hosts under the national ccTLD.")
P("Scan: one vantage (AS9551, KMUTT, Bangkok), 11 Nov 2026; hosts whose DNS failed in pass 1 were rescanned the same day. Brackets = 95% CI, cluster bootstrap over registrable domains.\n")
P(f"{'country':12} {'selected':>8} {'reach':>6} {'PQ, all reachable':>28} {'CDN share':>10} {'PQ | CDN':>28} {'PQ | other':>28}")
summary = {}
for c in CC:
    X = [h for h in H if h["cc"] == c]; Y = [h for h in X if h["reachable"]]
    cd = [h for h in Y if h["provider"] in EDGE]; ot = [h for h in Y if h["provider"] not in EDGE]
    summary[c] = (len(Y), sum(h["pq"] for h in Y), len(cd), sum(h["pq"] for h in cd), len(ot), sum(h["pq"] for h in ot))
    P(f"{NAME[c]:12} {len(X):>8} {len(Y):>6} {cell(Y):>28} {100*len(cd)/max(len(Y),1):9.1f}% {cell(cd):>28} {cell(ot):>28}")

P("\nGovernment and academic second-level domains")
P(f"{'country':12} {'gov SLD':10} {'PQ gov':>28} {'CDN share gov':>14} {'edu SLD':8} {'PQ edu':>28} {'CDN share edu':>14}")
for c in CC:
    Y = [h for h in H if h["cc"] == c and h["reachable"]]
    g = [h for h in Y if h["sld"] in GOV[c] or any(h["host"].endswith("." + s) for s in GOV[c])]
    e = [h for h in Y if any(h["host"].endswith("." + s) for s in EDU[c])]
    sh = lambda s: f"{100*sum(h['provider'] in EDGE for h in s)/len(s):13.1f}%" if s else f"{'-':>14}"
    P(f"{NAME[c]:12} {'/'.join(GOV[c]) or '-':10} {cell(g):>28} {sh(g)} {'/'.join(EDU[c]) or '-':8} {cell(e):>28} {sh(e)}")

P("\nHow much of the between-country spread does CDN share explain?")
tot = np.array(list(summary.values()), float)
pc = tot[:, 3].sum() / tot[:, 2].sum(); po = tot[:, 5].sum() / tot[:, 4].sum()
P(f"   pooled PQ rate inside CDNs {100*pc:.1f}%, outside {100*po:.1f}%")
act, pred = [], []
for c in CC:
    n, k, nc, kc, no, ko = summary[c]
    a = 100 * k / n; p = 100 * (nc / n * pc + no / n * po); act.append(a); pred.append(p)
    P(f"   {NAME[c]:12} actual {a:5.1f}%  predicted from CDN share alone {p:5.1f}%  residual {a-p:+5.1f} pp")
act, pred = np.array(act), np.array(pred)
r2 = 1 - ((act - pred) ** 2).sum() / ((act - act.mean()) ** 2).sum()
P(f"   between-country variance in PQ rate explained by CDN share alone: R^2 = {r2:.2f}; actual range {act.min():.1f}-{act.max():.1f}%")

P("\nRank buckets (all countries pooled): PQ | CDN and PQ | other")
for b in ["1000", "5000", "10000"]:
    Y = [h for h in H if h["reachable"] and h["rank"] == b]
    cd = [h for h in Y if h["provider"] in EDGE]; ot = [h for h in Y if h["provider"] not in EDGE]
    P(f"   top {b:>6}: CDN {sum(h['pq'] for h in cd)}/{len(cd)} ({rate(cd):.1f}%) | other {sum(h['pq'] for h in ot)}/{len(ot)} ({rate(ot):.1f}%)")

# Thai hosts: stability against the 3 Oct NT-vantage scan used in the paper
old = {r["host"]: r for r in csv.DictReader(open(D.parents[1] / "scan" / "popular" / "crux_results.csv")) if r["reachable"] == "True"}
both = [h for h in H if h["cc"] == "th" and h["reachable"] and h["host"] in old]
same = sum(h["pq"] == (old[h["host"]]["pq"] == "True") for h in both)
up = sum(h["pq"] and old[h["host"]]["pq"] != "True" for h in both); down = sum((not h["pq"]) and old[h["host"]]["pq"] == "True" for h in both)
vc = collections.Counter((h["cc"], h["vantage"]) for h in H if h["reachable"])
P("\nReachable hosts by scan pass: " + ", ".join(f"{c} {vc[(c,'AS9551')]}/{vc[(c,'AS9551-retry')]}" for c in CC) + "  (pass 1 / retry)")
P(f"\nThai hosts measured on 3 Oct (NT vantage) and in this scan (KMUTT vantage): {len(both)}; same PQ status {same} "
  f"({100*same/len(both):.1f}%); classical->PQ {up}, PQ->classical {down}")

txt = "\n".join(out) + "\n"; (D / "crosscountry.txt").write_text(txt, encoding="utf-8"); print(txt)
