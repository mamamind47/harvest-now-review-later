"""Item 3 (R1: "account for clustering by organisation in statistical comparisons").

Every group comparison in the paper is re-estimated with hosts clustered by the organisation that runs them:
  web sample      cluster = organisation in the sampling frame (column `org`)
  app hosts       cluster = registrable domain of the host (an app's hosts and a bank's other apps share it);
                  sensitivity: cluster = app
  popular sample  cluster = registrable domain
For each comparison we report the naive host-level result next to
  (a) an organisation-cluster bootstrap 95% CI (10,000 resamples of whole clusters),
  (b) a GEE logistic model with exchangeable working correlation and robust (sandwich) SEs, when it is estimable
      (complete separation, e.g. 0/30 or 16/16, makes the GEE estimate infinite; we then rely on (a) and (c)),
  (c) the cluster-level view: one observation per organisation (share of organisations with any PQ host),
  plus the intra-cluster correlation (ANOVA estimator) and the design effect.
Run from anywhere:  python3 -I item3_cluster_stats.py      Output: ../item3_clustering/cluster_stats.txt
"""
import csv, math, collections, pathlib, warnings
import numpy as np
import statsmodels.api as sm
from statsmodels.genmod.cov_struct import Exchangeable

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "revision_r1" / "item3_clustering"; OUT.mkdir(exist_ok=True)
EDGE = {"Cloudflare", "Akamai", "Imperva", "Fastly", "CloudFront"}
SEED, B = 20261111, 10000
out = []; P = lambda *a: out.append(" ".join(str(x) for x in a))


def reg(h):  # same rule as scan/popular/crux_analysis.py
    p = h.split(".")
    if len(p) >= 3 and len(p[-1]) == 2 and p[-2] in ("co", "go", "or", "ac", "in", "mi", "net", "com", "org", "gov", "edu", "ne"):
        return ".".join(p[-3:])
    return ".".join(p[-2:])


def wilson(k, n, z=1.959964):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)


def icc(y, g):
    """ANOVA estimator of the intra-cluster correlation for a binary outcome (Donner 1986)."""
    y = np.asarray(y, float); g = np.asarray(g)
    labs, inv = np.unique(g, return_inverse=True); k = len(labs); N = len(y)
    if k < 2 or k == N:
        return float("nan"), 1.0
    n_i = np.bincount(inv); m_i = np.bincount(inv, y) / n_i; m = y.mean()
    msb = (n_i * (m_i - m) ** 2).sum() / (k - 1)
    msw = ((y - m_i[inv]) ** 2).sum() / (N - k)
    n0 = (N - (n_i ** 2).sum() / N) / (k - 1)
    r = (msb - msw) / (msb + (n0 - 1) * msw) if (msb + (n0 - 1) * msw) > 0 else float("nan")
    mbar = N / k
    return r, 1 + (mbar - 1) * max(r, 0)


def boot(groups, stat, rng):
    """Cluster bootstrap: groups = {cluster: [rows]}; stat(rows) -> float or None."""
    keys = list(groups); vals = []
    for _ in range(B):
        s = [r for c in rng.choice(len(keys), len(keys)) for r in groups[keys[c]]]
        v = stat(s)
        if v is not None and not math.isnan(v):
            vals.append(v)
    return np.percentile(vals, [2.5, 97.5]), len(vals)


def rate(rows):
    return 100 * sum(r["pq"] for r in rows) / len(rows) if rows else None


def diff(fa, fb):
    def f(rows):
        a = [r for r in rows if fa(r)]; b = [r for r in rows if fb(r)]
        return None if not a or not b else rate(a) - rate(b)
    return f


def gee(rows, xkey):
    y = np.array([r["pq"] for r in rows], float); x = np.array([1.0 if xkey(r) else 0.0 for r in rows])
    g = np.unique([r["cl"] for r in rows], return_inverse=True)[1]
    # separation check: if the outcome is constant within either x level, the OR is infinite
    if any(len(set(y[x == v])) < 2 for v in (0, 1)):
        return "not estimable (complete separation: one group is all-PQ or all-classical)"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = sm.GEE(y, sm.add_constant(x), groups=g, family=sm.families.Binomial(), cov_struct=Exchangeable()).fit()
    b, se = m.params[1], m.bse[1]
    return f"OR {math.exp(b):.2f} (95% CI {math.exp(b - 1.96 * se):.2f}-{math.exp(b + 1.96 * se):.2f}), robust p = {m.pvalues[1]:.2g}, working corr {m.cov_struct.dep_params:.2f}"


def gee_adj(rows, xkey, label):
    """PQ ~ group + CDN, exchangeable GEE with organisation clusters: is there a group effect once CDN status is held fixed?"""
    y = np.array([r["pq"] for r in rows], float)
    X = np.column_stack([np.ones(len(rows)), [1.0 if xkey(r) else 0.0 for r in rows], [1.0 if r["cdn"] else 0.0 for r in rows]])
    g = np.unique([r["cl"] for r in rows], return_inverse=True)[1]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = sm.GEE(y, X, groups=g, family=sm.families.Binomial(), cov_struct=Exchangeable()).fit()
    b, se = m.params[1], m.bse[1]
    P(f"      GEE adjusted for CDN ({label}): OR {math.exp(b):.2f} (95% CI {math.exp(b - 1.96 * se):.2f}-{math.exp(b + 1.96 * se):.2f}), robust p = {m.pvalues[1]:.2g}")


def report_rate(label, rows, rng):
    k, n = sum(r["pq"] for r in rows), len(rows)
    cl = collections.defaultdict(list)
    for r in rows: cl[r["cl"]].append(r)
    (lo, hi), _ = boot(cl, rate, rng); lo_w, hi_w = wilson(k, n)
    r_icc, deff = icc([r["pq"] for r in rows], [r["cl"] for r in rows])
    anyc = sum(any(r["pq"] for r in v) for v in cl.values())
    P(f"   {label:34} {k}/{n} = {100*k/n:5.1f}% | naive Wilson {lo_w:4.1f}-{hi_w:4.1f} | cluster-bootstrap {lo:4.1f}-{hi:4.1f} "
      f"| {len(cl)} clusters, {anyc} with any PQ host ({100*anyc/len(cl):.1f}%) | ICC {r_icc:.2f}, design effect {deff:.2f}")


def report_cmp(label, rows, fa, fb, rng, naive_p=None):
    a = [r for r in rows if fa(r)]; b = [r for r in rows if fb(r)]
    cl = collections.defaultdict(list)
    for r in a + b: cl[r["cl"]].append(r)
    (lo, hi), nb = boot(cl, diff(fa, fb), rng)
    P(f"   {label}")
    P(f"      difference {rate(a) - rate(b):+.1f} pp; organisation-cluster bootstrap 95% CI {lo:+.1f} to {hi:+.1f} ({len(cl)} clusters, {nb} valid resamples)")
    P(f"      GEE: {gee(a + b, fa)}")
    # cluster-level: share of clusters with any PQ host, among clusters that have hosts of the group
    ca = collections.defaultdict(list); cb = collections.defaultdict(list)
    for r in a: ca[r["cl"]].append(r["pq"])
    for r in b: cb[r["cl"]].append(r["pq"])
    P(f"      cluster level: {sum(map(any, ca.values()))}/{len(ca)} clusters with any PQ host vs {sum(map(any, cb.values()))}/{len(cb)}")
    if naive_p:
        P(f"      (naive host-level test in the submitted paper: {naive_p})")


rng = np.random.default_rng(SEED)

# ---------------- web sample (NT vantage, as in the paper) ----------------
M = [r for r in csv.DictReader(open(ROOT / "scan" / "master_20260926.csv", encoding="utf-8")) if r["reachable"] == "True"]
web = {}
for r in M:
    if r["source"] == "web" and r["host"] not in web:
        web[r["host"]] = dict(host=r["host"], cl=r["org"], pq=r["pq"] == "True", cdn=r["provider"] in EDGE, role=r["role"], sector=r["sector"])
web = list(web.values())
home = lambda r: r["role"] in ("homepage", "homepage-redirect")
pd = lambda r: r["role"] in ("public-data", "institutional-data")
P("== 1. Organisational web sample (cluster = organisation; NT vantage, 26 Sep)")
report_rate("all reachable web hosts", web, rng)
report_rate("homepages", [r for r in web if home(r)], rng)
report_rate("personal-data endpoints (P+I)", [r for r in web if pd(r)], rng)
report_rate("CDN-fronted", [r for r in web if r["cdn"]], rng)
report_rate("other", [r for r in web if not r["cdn"]], rng)
report_cmp("CDN-fronted vs other (all web hosts)", web, lambda r: r["cdn"], lambda r: not r["cdn"], rng, "Fisher p < 1e-70")
report_cmp("homepages vs personal-data endpoints", web, home, pd, rng, "Fisher p = 0.054")
gee_adj([r for r in web if home(r) or pd(r)], pd, "personal-data endpoint vs homepage")
for lab, f in [("CDN-fronted", lambda r: r["cdn"]), ("other", lambda r: not r["cdn"])]:
    h_ = [r for r in web if f(r) and home(r)]; d_ = [r for r in web if f(r) and pd(r)]
    P(f"   {lab} hosts only: homepages {sum(r['pq'] for r in h_)}/{len(h_)} vs personal-data {sum(r['pq'] for r in d_)}/{len(d_)}")

# ---------------- app-referenced hosts ----------------
# CDN status of app hosts was never attributed in the submitted paper; take it from item 5 (same rule as the web sample)
SIGF = ROOT / "revision_r1" / "item5_cdn" / "cdn_signals.csv"
APPCDN = {r["host"]: r["paper"] in EDGE for r in csv.DictReader(open(SIGF)) if r["sample"] == "app"}
apps_by_host = collections.defaultdict(set); app = {}
for r in M:
    if r["source"] == "app" and r["app_host_class"] in ("service", "content"):
        apps_by_host[r["host"]].add(r["org"])
        app.setdefault(r["host"], dict(host=r["host"], pq=r["pq"] == "True", cdn=APPCDN[r["host"]],
                                       svc=r["app_host_class"] == "service", app=r["org"], cl=reg(r["host"])))
app = list(app.values())
svc = lambda r: r["svc"]; con = lambda r: not r["svc"]
P("\n== 2. App-referenced hosts (cluster = registrable domain of the host)")
report_rate("service hosts", [r for r in app if svc(r)], rng)
report_rate("content hosts", [r for r in app if con(r)], rng)
report_cmp("service vs content hosts", app, svc, con, rng, "Fisher p = 0.0003")
gee_adj(app, svc, "service vs content")
P("   sensitivity, cluster = app (first app that referenced the host):")
app2 = [dict(r, cl=r["app"]) for r in app]
report_cmp("service vs content hosts (cluster = app)", app2, svc, con, rng)
# within-app paired comparison: apps with at least one service and one content host
per = collections.defaultdict(lambda: {"s": [], "c": []})
for r in M:
    if r["source"] == "app" and r["app_host_class"] in ("service", "content") and r["reachable"] == "True":
        per[r["org"]]["s" if r["app_host_class"] == "service" else "c"].append(r["pq"] == "True")
pairs = [(np.mean(v["s"]), np.mean(v["c"])) for v in per.values() if v["s"] and v["c"]]
lower = sum(s < c for s, c in pairs); higher = sum(s > c for s, c in pairs); tie = len(pairs) - lower - higher
n_ = lower + higher; p_sign = min(1.0, 2 * sum(math.comb(n_, i) for i in range(0, min(lower, higher) + 1)) / 2 ** n_) if n_ else float("nan")
P(f"   within-app paired view: {len(pairs)} apps with both kinds of host; service rate lower in {lower}, higher in {higher}, tied in {tie}; exact sign test p = {p_sign:.3f}")
P(f"   composition: CDN share service {sum(r['cdn'] for r in app if svc(r))}/{sum(map(svc, app))}, content {sum(r['cdn'] for r in app if con(r))}/{sum(map(con, app))}")
for lab, f in [("CDN-fronted", lambda r: r["cdn"]), ("other", lambda r: not r["cdn"])]:
    s_ = [r for r in app if f(r)]
    P(f"   {lab}: service {sum(r['pq'] for r in s_ if svc(r))}/{sum(map(svc, s_))} | content {sum(r['pq'] for r in s_ if con(r))}/{sum(map(con, s_))}")

# ---------------- popular-host sample ----------------
PO = ROOT / "scan" / "popular"
res = {r["host"]: r for r in csv.DictReader(open(PO / "crux_results.csv")) if r["reachable"] == "True"}
EXCL = set(open(ROOT / "scan" / "eligibility_excluded_hosts.txt").read().split())  # revision R1
rows, seen = [], set()
for r in csv.DictReader(open(PO / "crux_to_code.csv", encoding="utf-8-sig")):
    if r["host"] in seen or r["host"] not in res or r["host"] in EXCL: continue
    seen.add(r["host"]); rows.append(r)
A = {r["no"]: r for r in csv.DictReader(open(PO / "ai_coding" / "codes_claude.csv", encoding="utf-8-sig"))}
Bc = {r["no"]: r for r in csv.DictReader(open(PO / "ai_coding" / "codes_codex.csv", encoding="utf-8-sig"))}
pop = []
for r in rows:
    x = res[r["host"]]; a, b = A[r["no"]]["code"], Bc[r["no"]]["code"]
    pop.append(dict(host=r["host"], cl=reg(r["host"]), pq=x["pq"] == "True", cdn=x["provider"] in EDGE,
                    cons=a if a == b else None, claude=a, codex=b,
                    sector=A[r["no"]]["sector"] if A[r["no"]]["sector"] == Bc[r["no"]]["sector"] else "sector-disputed"))
P(f"\n== 3. Popular-host sample (cluster = registrable domain; {len(pop)} reachable hosts in {len({r['cl'] for r in pop})} domains)")
report_rate("all reachable popular hosts", pop, rng)
for name, key in [("consensus", "cons"), ("Claude", "claude"), ("Codex", "codex")]:
    P(f" -- codes: {name}")
    pi = [r for r in pop if r[key] in ("P", "I")]
    report_rate("personal-data (P+I)", pi, rng)
    report_rate("public-facing (P)", [r for r in pop if r[key] == "P"], rng)
    report_rate("institutional (I)", [r for r in pop if r[key] == "I"], rng)
    report_cmp("P+I: CDN-fronted vs other", pi, lambda r: r["cdn"], lambda r: not r["cdn"], rng)
    report_cmp("P vs I", pi, lambda r, k=key: r[k] == "P", lambda r, k=key: r[k] == "I", rng)
P(" -- sector rates among consensus P+I hosts (cluster bootstrap)")
pi = [r for r in pop if r["cons"] in ("P", "I")]
for sec in ["ecommerce", "gov", "education"]:
    report_rate(sec, [r for r in pi if r["sector"] == sec], rng)

txt = "\n".join(out) + "\n"
(OUT / "cluster_stats.txt").write_text(txt, encoding="utf-8")
print(txt)
