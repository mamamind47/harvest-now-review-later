"""Item 5, phase 2 (offline). R2: "check whether possible errors in identifying CDN-hosted services could change the findings".

For every reachable host in the three samples we derive four independent CDN signals:
  asn_first  edge-CDN ASN of the FIRST resolved IPv4 address (the paper's base signal)
  asn_any    edge-CDN ASN of ANY resolved IPv4 address
  header     CDN fingerprint headers on the HEAD response (cf-ray, x-iinfo, akamai-grn, x-amz-cf-id, ...)
  cname      CNAME chain into a CDN namespace (web/app: resolved 2026-11-11; popular: resolved 2026-10-03)
The paper's attribution = headers for CloudFront/Akamai, else asn_first. We then
  (1) tabulate agreement between signals and list every host on which they disagree,
  (2) recompute each headline comparison under six alternative attributions,
  (3) compute a worst-case bound: every host whose signals disagree is put in whichever group most weakens the finding.
Output: ../item5_cdn/cdn_check.txt and ../item5_cdn/cdn_signals.csv
"""
import csv, json, pathlib, collections

ROOT = pathlib.Path(__file__).resolve().parents[2]; S = ROOT / "scan"; OUT = ROOT / "revision_r1" / "item5_cdn"
EDGE_ASN = {"13335": "Cloudflare", "209242": "Cloudflare", "20940": "Akamai", "16625": "Akamai", "32787": "Akamai",
            "19551": "Imperva", "54113": "Fastly"}
CN = [("edgekey.net", "Akamai"), ("akamaiedge.net", "Akamai"), ("akamai.net", "Akamai"), ("edgesuite.net", "Akamai"),
      ("akadns.net", "Akamai"), ("cloudfront.net", "CloudFront"), ("fastly.net", "Fastly"), ("fastlylb.net", "Fastly"),
      ("incapdns.net", "Imperva"), ("impervadns.net", "Imperva"), ("cdn.cloudflare.net", "Cloudflare")]
EDGE = {"Cloudflare", "Akamai", "Imperva", "Fastly", "CloudFront"}
asn = json.load(open(OUT / "asn_all.json"))
cn_new = json.load(open(OUT / "cnames_web_app_202611.json"))
cn_pop = json.load(open(S / "popular" / "crux_cnames.json"))
out = []; P = lambda *a: out.append(" ".join(str(x) for x in a))


def hdr(r):
    h = {k.lower(): v.lower() for k, v in (r.get("headers") or {}).items()}
    if "cf-ray" in h or "cloudflare" in h.get("server", ""): return "Cloudflare"
    if "x-amz-cf-id" in h or "cloudfront" in h.get("via", "") or "cloudfront" in h.get("server", ""): return "CloudFront"
    if "akamai-grn" in h or "x-akamai-transformed" in h or "akamai" in h.get("server", ""): return "Akamai"
    if "x-iinfo" in h or "imperva" in h.get("x-cdn", "") or "incapsula" in h.get("x-cdn", ""): return "Imperva"
    if "fastly" in h.get("x-served-by", "") or "fastly" in h.get("via", "") or "x-fastly-request-id" in h: return "Fastly"
    return ""


def signals(r, chain):
    v4 = [i for i in r.get("ips", []) if ":" not in i]
    first = EDGE_ASN.get(asn.get(v4[0], {}).get("asn", ""), "") if v4 else ""
    anyv = next((EDGE_ASN[asn[i]["asn"]] for i in v4 if asn.get(i, {}).get("asn") in EDGE_ASN), "")
    c = " ".join(chain or [])
    cname = next((p for k, p in CN if k in c), "")
    hd = hdr(r)
    paper = hd if hd in ("CloudFront", "Akamai") else (first or "")  # = analyze.py / attribute.py logic
    return dict(asn_first=first, asn_any=anyv, header=hd, cname=cname, paper=paper,
                first_as=asn.get(v4[0], {}).get("as_name", "")[:40] if v4 else "", server=(r.get("headers") or {}).get("server", "")[:25],
                chain=c[:80])


# ---- web sample
raw = {}
for l in open(S / "full_20260926.jsonl"):
    r = json.loads(l); raw.setdefault(r["host"], r)
M = list(csv.DictReader(open(S / "master_20260926.csv", encoding="utf-8")))
H = []
seen = set()
for m in M:
    if m["source"] != "web" or m["reachable"] != "True" or m["host"] in seen: continue
    seen.add(m["host"]); s = signals(raw[m["host"]], cn_new.get(m["host"]))
    assert (s["paper"] in EDGE) == (m["provider"] in EDGE), (m["host"], s["paper"], m["provider"])  # reproduces the paper
    H.append(dict(sample="web", host=m["host"], pq=m["pq"] == "True", grp=m["role"], **s))
# ---- app-referenced hosts
araw = {}
for f in ["apps_20260926.jsonl", "apps2_20260926.jsonl", "apps3_20260926.jsonl", "apps_rescan_20260926.jsonl"]:
    for l in open(S / f):
        r = json.loads(l); araw[r["host"]] = r
seen = set()
for m in M:
    if m["source"] != "app" or m["app_host_class"] not in ("service", "content") or m["host"] in seen: continue
    seen.add(m["host"])
    H.append(dict(sample="app", host=m["host"], pq=m["pq"] == "True", grp=m["app_host_class"], **signals(araw[m["host"]], cn_new.get(m["host"]))))
# ---- popular sample (consensus codes)
PO = S / "popular"
EXCL = set(open(S / "eligibility_excluded_hosts.txt").read().split())  # revision R1
res = {r["host"]: r for r in csv.DictReader(open(PO / "crux_results.csv")) if r["reachable"] == "True" and r["host"] not in EXCL}
praw = {}
for l in open(PO / "crux_scan_20261003.jsonl"):
    r = json.loads(l); praw.setdefault(r["host"], r)
A = {r["host"]: r["code"] for r in csv.DictReader(open(PO / "ai_coding" / "codes_claude.csv", encoding="utf-8-sig"))}
Bc = {r["host"]: r["code"] for r in csv.DictReader(open(PO / "ai_coding" / "codes_codex.csv", encoding="utf-8-sig"))}
for h, x in res.items():
    s = signals(praw[h], cn_pop.get(h))
    assert (s["paper"] in EDGE) == (x["provider"] in EDGE), (h, s["paper"], x["provider"])
    code = A.get(h) if A.get(h) == Bc.get(h) else "disputed"
    H.append(dict(sample="popular", host=h, pq=x["pq"] == "True", grp=code, **s))

SIG = ["asn_first", "asn_any", "header", "cname"]
for h in H:
    v = [bool(h[k]) for k in SIG]
    h["n_sig"] = sum(v); h["ambiguous"] = 0 < sum(v) < 4 and not (h["cname"] == "" and sum(v) == 3)
    # A host with no CNAME but ASN + header agreement is not ambiguous: CDN customers often use A records directly.
with open(OUT / "cdn_signals.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(H[0].keys())); w.writeheader(); w.writerows(H)

# ---------------- (1) agreement ----------------
P("== 1. Agreement between CDN signals (reachable hosts)")
for smp in ["web", "app", "popular"]:
    X = [h for h in H if h["sample"] == smp]
    P(f"\n -- {smp}: {len(X)} hosts; paper attribution: {sum(h['paper'] in EDGE for h in X)} CDN-fronted")
    pat = collections.Counter(tuple(int(bool(h[k])) for k in SIG) for h in X)
    P("    asn_first asn_any header cname : hosts")
    for k, n in sorted(pat.items(), key=lambda t: -t[1]):
        P(f"        {k[0]}        {k[1]}       {k[2]}      {k[3]}   : {n}")
    for k in SIG:
        a = sum(bool(h[k]) == (h["paper"] in EDGE) for h in X)
        P(f"    agreement of {k:9} with paper attribution: {a}/{len(X)} ({100*a/len(X):.1f}%)")
    conf = [h for h in X if len({h[k] for k in SIG} - {""}) > 1]
    P(f"    hosts where two signals name DIFFERENT CDNs: {len(conf)}" + ("" if not conf else " -> " + ", ".join(f"{h['host']} {[h[k] for k in SIG]}" for h in conf[:8])))

# ---------------- (2) alternative attributions ----------------
VAR = {
    "paper (headers for CloudFront/Akamai, else first-IP ASN)": lambda h: h["paper"] in EDGE,
    "first-IP ASN only": lambda h: bool(h["asn_first"]),
    "any-IP ASN": lambda h: bool(h["asn_any"]),
    "headers only": lambda h: bool(h["header"]),
    "CNAME only": lambda h: bool(h["cname"]),
    "union: any signal": lambda h: h["n_sig"] > 0,
    "strict: paper AND >=2 signals": lambda h: h["paper"] in EDGE and h["n_sig"] >= 2,
}
pct = lambda X: (100 * sum(h["pq"] for h in X) / len(X)) if X else float("nan")
frac = lambda X: f"{sum(h['pq'] for h in X)}/{len(X)}"
P("\n== 2. Headline comparisons under alternative CDN attributions")
web = [h for h in H if h["sample"] == "web"]; app = [h for h in H if h["sample"] == "app"]
pop = [h for h in H if h["sample"] == "popular"]; popPI = [h for h in pop if h["grp"] in ("P", "I")]
home = lambda h: h["grp"] in ("homepage", "homepage-redirect"); pdat = lambda h: h["grp"] in ("public-data", "institutional-data")
P(f"{'attribution':58} | web CDN vs other        | web PD CDN-share | PD in CDN / other | popular P+I CDN vs other | app svc/content CDN-share")
for name, f in VAR.items():
    wc = [h for h in web if f(h)]; wo = [h for h in web if not f(h)]
    pd_ = [h for h in web if pdat(h)]; hm = [h for h in web if home(h)]
    pc = [h for h in popPI if f(h)]; po = [h for h in popPI if not f(h)]
    sv = [h for h in app if h["grp"] == "service"]; ct = [h for h in app if h["grp"] == "content"]
    P(f"{name:58} | {frac(wc):>7} {pct(wc):5.1f}% vs {frac(wo):>6} {pct(wo):4.1f}% | "
      f"PD {sum(map(f, pd_))}/{len(pd_)} home {sum(map(f, hm))}/{len(hm)} | "
      f"{frac([h for h in pd_ if f(h)]):>5} / {frac([h for h in pd_ if not f(h)]):>5} | "
      f"{frac(pc):>6} {pct(pc):5.1f}% vs {frac(po):>6} {pct(po):4.1f}% | {sum(map(f, sv))}/{len(sv)} vs {sum(map(f, ct))}/{len(ct)}")

# ---------------- (3) worst case ----------------
P("\n== 3. Worst case: every host whose signals disagree is moved to the group that most weakens the CDN finding")
P("   (ambiguous PQ hosts -> 'other', ambiguous classical hosts -> 'CDN')")
for lab, X in [("web", web), ("popular P+I", popPI), ("popular all", pop)]:
    amb = [h for h in X if h["ambiguous"]]
    f = lambda h: (not h["pq"]) if h["ambiguous"] else h["paper"] in EDGE
    c = [h for h in X if f(h)]; o = [h for h in X if not f(h)]
    P(f"   {lab:12} ambiguous hosts {len(amb)}/{len(X)} | CDN {frac(c)} ({pct(c):.1f}%) vs other {frac(o)} ({pct(o):.1f}%) | gap {pct(c)-pct(o):.1f} pp")

# ---------------- (4) the exceptions ----------------
P("\n== 4. Exceptions under the paper attribution")
for smp in ["web", "popular"]:
    X = [h for h in H if h["sample"] == smp]
    op = [h for h in X if h["paper"] not in EDGE and h["pq"]]; cc = [h for h in X if h["paper"] in EDGE and not h["pq"]]
    P(f"\n -- {smp}: non-CDN but PQ = {len(op)}; any other signal says CDN for {sum(h['n_sig'] > 0 for h in op)} of them")
    for h in sorted(op, key=lambda h: -h["n_sig"]):
        P(f"      {h['host'][:42]:42} sig={[h[k] or '-' for k in SIG]} AS={h['first_as']} server={h['server']} cname={h['chain'][:50]}")
    P(f"    CDN-fronted but classical = {len(cc)}")
    for h in cc:
        P(f"      {h['host'][:42]:42} sig={[h[k] or '-' for k in SIG]} server={h['server']}")

txt = "\n".join(out) + "\n"; (OUT / "cdn_check.txt").write_text(txt, encoding="utf-8"); print(txt)
