"""Item 1 (R2: "independently human-labelled reference set covering both agreements and disagreements, with explicit
treatment of unclassifiable cases and class-specific errors ... A confusion matrix").

Input : item1_validation/frozen_20261117/{A_web_78,B_app_118,C_popular_160}.csv  (one human coder, blind to AI codes)
        item1_validation/_sealed/key.csv                                         (strata, AI codes, sampling weights)
Output: item1_validation/results/validation.txt, merged.csv
A and B are censuses (weight 1). C is a stratified sample of the popular-host frame (the 1,039 popular hosts minus 48
used in an earlier human check = 991): 100 rows where the two AI coders agreed (by agreed code) + 60 where they
disagreed; weight = stratum size / stratum sample size, so weighted figures estimate the whole frame.
Personal-data group, as in the paper: P or I.
Corrected December 2026: (1) the frame is 991, not 992: one host outside the selection rule had been left in the agree_B
stratum (never sampled), so that weight is 45/10 = 4.5, not 4.6; (2) PQ rates for the web endpoints count each hostname once
(the 78 candidate rows contain 76 hostnames).
"""
import csv, pathlib, collections, re
import numpy as np

D = pathlib.Path(__file__).resolve().parents[1] / "item1_validation"
F = D / "frozen_20261117"; O = D / "results"; O.mkdir(exist_ok=True)
rng = np.random.default_rng(20261117)
key = {r["no"]: r for r in csv.DictReader(open(D / "_sealed" / "key.csv", encoding="utf-8-sig"))}
out = []; P = lambda *a: out.append(" ".join(str(x) for x in a))
APP = {"service": "S", "content": "C", "unclear": "U"}


def reason(note, code):
    """map the coder's free-text note on an X/U row to the reason categories in README_TH.md"""
    n = note.lower()
    if code not in ("X", "U"): return ""
    for k in ("unreachable", "api-reject", "blank", "ambiguous", "error"):
        if k in n: return k
    if "เลิกใช้" in note or "ย้ายไป" in note: return "retired"
    if re.search(r"blank|nginx|welcome to|ว่าง", n): return "blank"
    if re.search(r"ไม่สามารถเข้าถึง|โหลดหน้าเว็บไม่ได้|เข้าเว็บไม่ได้|เปิดไม่|เข้าไม่ได้|timeout|time out", n): return "unreachable"
    if re.search(r"ปิดปรับปรุง|ปิดให้บริการ|unavailable|ssl handshake|40[0-9]|50[0-9]|error|forbidden|cannot be displayed|"
                 r"not been defined|ไม่สามารถ|ผิดพลาด|bitly", n): return "error"
    return "ambiguous"


rows = []
for name in ("A_web_78", "B_app_118", "C_popular_160"):
    for r in csv.DictReader(open(F / f"{name}.csv", encoding="utf-8-sig")):
        k = key[r["no"]]; h = r["code"].strip().upper()
        conf = r["confidence"].strip().lower().replace("hight", "high")
        ev = r["evidence"].strip().lower()
        # rows with neither evidence nor confidence are the coder's unreachable/error rows (explained in the note)
        a1 = APP.get(k["ai_claude"], k["ai_claude"]); a2 = APP.get(k["ai_codex"], k["ai_codex"]) if k["ai_codex"] else ""
        rows.append(dict(no=r["no"], dataset=k["dataset"], host=k["host"], stratum=k["stratum"],
                         w=4.5 if k["stratum"] == "agree_B" else float(k["weight"]),   # see correction (1) above
                         human=h, evidence=ev, confidence=conf or "-", reason=reason(r["note"], h),
                         ai_claude=a1, ai_codex=a2, note=r["note"].strip().replace("\n", " ")))
        if h in ("X", "U") and not r["note"].strip():   # B113: the reason was typed into the confidence cell
            rows[-1]["reason"] = reason(r["confidence"], h); rows[-1]["confidence"] = "-"
with open(O / "merged.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def kappa(pairs, wts=None):
    wts = wts or [1] * len(pairs)
    labs = sorted({x for p in pairs for x in p}); i = {l: n for n, l in enumerate(labs)}
    M = np.zeros((len(labs), len(labs)))
    for (a, b), ww in zip(pairs, wts): M[i[a], i[b]] += ww
    M /= M.sum(); po = np.trace(M); pe = (M.sum(1) * M.sum(0)).sum()
    return (po - pe) / (1 - pe) if pe < 1 else np.nan


def boot(rs, stat, B=2000, gen=None):
    """bootstrap within strata (C) or simple (A, B)"""
    gen = gen or rng
    g = collections.defaultdict(list)
    for r in rs: g[r["stratum"] if r["dataset"] == "popular" else "all"].append(r)
    v = []
    for _ in range(B):
        s = [x for grp in g.values() for x in (grp[j] for j in gen.integers(0, len(grp), len(grp)))]
        try:
            x = stat(s)
        except ZeroDivisionError:
            continue
        if x == x: v.append(x)
    return np.percentile(v, [2.5, 97.5])


def matrix(rs, ai, labs_ai, labs_h, weighted=False):
    M = collections.Counter((r[ai], r["human"]) for r in rs) if not weighted else None
    if weighted:
        M = collections.defaultdict(float)
        for r in rs: M[(r[ai], r["human"])] += r["w"]
    P(f"      {'AI \\ human':<12}" + "".join(f"{l:>8}" for l in labs_h) + f"{'total':>8}")
    for a in labs_ai:
        tot = sum(M[(a, h)] for h in labs_h)
        fmt = (lambda x: f"{x:8.1f}") if weighted else (lambda x: f"{int(x):8d}")
        P(f"      {a:<12}" + "".join(fmt(M[(a, h)]) for h in labs_h) + fmt(tot))
    fmt = (lambda x: f"{x:8.1f}") if weighted else (lambda x: f"{int(x):8d}")
    P(f"      {'total':<12}" + "".join(fmt(sum(M[(a, h)] for a in labs_ai)) for h in labs_h) + fmt(sum(M.values())))


def acc(rs, ai, w=False):
    W = [r["w"] if w else 1 for r in rs]
    return 100 * sum(ww for r, ww in zip(rs, W) if r[ai] == r["human"]) / sum(W)


def pd(c): return c in ("P", "I")


def binary(rs, ai, w=False):
    """personal-data (P/I) vs rest: sensitivity, specificity, PPV, and prevalence by AI vs by human"""
    W = lambda r: r["w"] if w else 1
    tp = sum(W(r) for r in rs if pd(r[ai]) and pd(r["human"])); fp = sum(W(r) for r in rs if pd(r[ai]) and not pd(r["human"]))
    fn = sum(W(r) for r in rs if not pd(r[ai]) and pd(r["human"])); tn = sum(W(r) for r in rs if not pd(r[ai]) and not pd(r["human"]))
    n = tp + fp + fn + tn
    return dict(sens=100 * tp / (tp + fn), spec=100 * tn / (tn + fp), ppv=100 * tp / (tp + fp),
                prev_ai=100 * (tp + fp) / n, prev_h=100 * (tp + fn) / n)


def sec_common(rs, ai, labs_ai, labs_h, w=False, title=""):
    P(f"\n   {title}confusion matrix ({'weighted to the frame' if w else 'counts'}; rows = AI, columns = human)")
    matrix(rs, ai, labs_ai, labs_h, w)
    lo, hi = boot(rs, lambda s: acc(s, ai, w))
    P(f"   exact agreement {acc(rs, ai, w):.1f}% [{lo:.1f}-{hi:.1f}]   Cohen's kappa "
      f"{kappa([(r[ai], r['human']) for r in rs], [r['w'] for r in rs] if w else None):.2f}")
    both = [r for r in rs if r[ai] not in ("X", "U") and r["human"] not in ("X", "U")]
    P(f"   excluding rows either side left unclassifiable (n={len(both)}): agreement {acc(both, ai, w):.1f}%, "
      f"kappa {kappa([(r[ai], r['human']) for r in both], [r['w'] for r in both] if w else None):.2f}")
    hi_c = [r for r in rs if r["confidence"] == "high"]
    P(f"   human high-confidence rows only (n={len(hi_c)}): agreement {acc(hi_c, ai, w):.1f}%")
    P("   per-class (human reference): " + ", ".join(
        f"{c}: AI recall {sum((r['w'] if w else 1) for r in rs if r['human']==c and r[ai]==c)/max(sum((r['w'] if w else 1) for r in rs if r['human']==c),1e-9)*100:.0f}% "
        f"(n={sum(r['human']==c for r in rs)})" for c in labs_h if any(r["human"] == c for r in rs)))


def unclass(rs):
    c = collections.Counter((r["human"], r["reason"]) for r in rs if r["human"] in ("X", "U"))
    P("   human-unclassifiable rows by reason: " + (", ".join(f"{k[0]}/{k[1]} {v}" for k, v in sorted(c.items())) or "none"))
    ev = collections.Counter(r["evidence"] or "-" for r in rs); cf = collections.Counter(r["confidence"] for r in rs)
    P(f"   human evidence: {dict(ev)}; confidence: {dict(cf)}")


CODES = ["P", "I", "B", "S", "N", "X"]
P("Item 1. Human validation of the AI codes. One human coder, blind to the AI codes, PQ status and CDN; coding finished 17 Nov 2026.")
P("Rows coded from the live page unless noted; X/U reasons mapped from the coder's notes (see merged.csv).")

A = [r for r in rows if r["dataset"] == "web"]
P(f"\n== A. Organisational web endpoints (census of the {len(A)} Thai-facing candidates; AI = Claude, the operative codes)")
sec_common(A, "ai_claude", CODES, CODES)
b = binary(A, "ai_claude")
P(f"   personal-data group (P or I): AI {sum(pd(r['ai_claude']) for r in A)}, human {sum(pd(r['human']) for r in A)}, both "
  f"{sum(pd(r['ai_claude']) and pd(r['human']) for r in A)}; sensitivity {b['sens']:.1f}%, specificity {b['spec']:.1f}%, PPV {b['ppv']:.1f}%")
unclass(A)

B = [r for r in rows if r["dataset"] == "app"]
P(f"\n== B. App-referenced hosts (census of {len(B)} non-test hosts; AI = Claude's service/content label)")
sec_common(B, "ai_claude", ["S", "C", "U"], ["S", "C", "U"])
unclass(B)

C = [r for r in rows if r["dataset"] == "popular"]
P(f"\n== C. Popular hosts (stratified sample of {len(C)}; frame = {sum(r['w'] for r in C):.0f} hosts)")
for ai, nm in (("ai_claude", "Claude"), ("ai_codex", "Codex")):
    P(f"\n  -- coder {nm}")
    sec_common(C, ai, CODES, CODES, w=True)
    b = binary(C, ai, True); lo, hi = boot(C, lambda s: binary(s, ai, True)["prev_h"])
    P(f"   personal-data (P/I), weighted: sensitivity {b['sens']:.1f}%, specificity {b['spec']:.1f}%, PPV {b['ppv']:.1f}%; "
      f"prevalence by {nm} {b['prev_ai']:.1f}% vs by human {b['prev_h']:.1f}% [{lo:.1f}-{hi:.1f}]")
P("\n  -- by stratum (unweighted): human agrees with the agreed AI code / with either coder in the disagreement stratum")
for s in sorted({r["stratum"] for r in C}):
    S = [r for r in C if r["stratum"] == s]
    if s == "disagree":
        P(f"   {s:10} n={len(S):3}  = Claude {sum(r['human']==r['ai_claude'] for r in S)}, = Codex {sum(r['human']==r['ai_codex'] for r in S)}, "
          f"neither {sum(r['human'] not in (r['ai_claude'], r['ai_codex']) for r in S)}")
    else:
        P(f"   {s:10} n={len(S):3}  agree {sum(r['human']==r['ai_claude'] for r in S)}  human codes {dict(collections.Counter(r['human'] for r in S))}")
unclass(C)

txt = "\n".join(out) + "\n"; (O / "validation.txt").write_text(txt, encoding="utf-8"); print(txt)

# ===================== does the coding error change the headline PQ results? =====================
ROOT = D.parents[1]
pq = {}
for r in csv.DictReader(open(ROOT / "scan" / "master_20260926.csv")):
    if r["reachable"] == "True": pq.setdefault(r["host"], r["pq"] == "True")
for r in csv.DictReader(open(ROOT / "scan" / "popular" / "crux_results.csv")):
    if r["reachable"] == "True": pq[r["host"]] = r["pq"] == "True"
out2 = []; Q = lambda *a: out2.append(" ".join(str(x) for x in a))


def pqrate(rs, sel, w=False):
    s = [r for r in rs if sel(r) and r["host"] in pq]
    W = lambda r: r["w"] if w else 1
    den = sum(W(r) for r in s)
    return (100 * sum(W(r) for r in s if pq[r["host"]]) / den if den else float("nan")), len(s)


# correction (2): one row per hostname for PQ rates. These intervals use their own generator; the calls on A that follow keep
# the shared generator in step, so the intervals of the other samples are the same as before the correction.
seen = set(); A1 = [r for r in A if not (r["host"] in seen or seen.add(r["host"]))]


def boot_web(stat):
    boot(A, stat)
    return boot(A1, stat, B=10000, gen=np.random.default_rng(20261117))


Q("\n== Headline results under AI vs human codes (PQ = X25519MLKEM768 in the original scans)")
for nm, rs, w in (("A web endpoints", A, False), ("C popular frame (weighted)", C, True)):
    for lab, f in (("AI Claude", lambda r: pd(r["ai_claude"])), ("AI Codex", lambda r: pd(r["ai_codex"])),
                   ("human", lambda r: pd(r["human"])), ("human, high confidence", lambda r: pd(r["human"]) and r["confidence"] == "high"),
                   ("human P/I or X (worst case X counted as PD)", lambda r: r["human"] in ("P", "I", "X"))):
        if lab == "AI Codex" and nm.startswith("A"): continue
        web = rs is A
        v, n = pqrate(A1 if web else rs, f, w); st = lambda s: pqrate(s, f, w)[0]
        lo, hi = boot_web(st) if web else boot(rs, st)
        Q(f"   {nm:28} PD by {lab:44} n={n:3}  PQ {v:5.1f}% [{lo:.1f}-{hi:.1f}]")
    v, n = pqrate(A1 if rs is A else rs, lambda r: not pd(r["human"]) and r["human"] != "X", w)
    Q(f"   {nm:28} non-PD by human (B/S/N){'':24} n={n:3}  PQ {v:5.1f}%")
for lab, f in (("AI service", lambda r: r["ai_claude"] == "S"), ("human service", lambda r: r["human"] == "S"),
               ("AI content", lambda r: r["ai_claude"] == "C"), ("human content", lambda r: r["human"] == "C")):
    v, n = pqrate(B, f); lo, hi = boot(B, lambda s: pqrate(s, f)[0])
    Q(f"   {'B app hosts':28} {lab:52} n={n:3}  PQ {v:5.1f}% [{lo:.1f}-{hi:.1f}]")
Q(f"   (hosts with no reachable scan record are left out: A {sum(r['host'] not in pq for r in A1)}, "
  f"B {sum(r['host'] not in pq for r in B)}, C {sum(r['host'] not in pq for r in C)})")
txt2 = "\n".join(out2) + "\n"
(O / "validation.txt").write_text(txt + txt2, encoding="utf-8"); print(txt2)

# The 25 agree_P hosts drawn happen to have a lower PQ rate (8/25) than their stratum (105/223), so absolute PQ rates in
# C are noisy. The paired difference (human codes minus AI codes, same sampled hosts) is the quantity of interest; adding
# it to the AI codes' exact frame rate gives a difference estimator of the human-coded rate for the whole frame.
rd = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig")))
un = {r["pseudonym"]: r["host"] for r in rd(ROOT / "paper/_private/pseudonym_key_crux.csv")}
pop = {un.get(r["host"], r["host"]): r for r in rd(ROOT / "release/data/popular_hosts.csv")}
old48 = {r["host"] for r in rd(ROOT / "scan/popular/ai_coding/human_check_50.csv")}
frame = [r for h, r in pop.items() if h not in old48 and r["reachable"] == "True"]
out3 = []; Q = lambda *a: out3.append(" ".join(str(x) for x in a))
Q("\n== C: paired difference and difference estimator for the frame (PD = P or I)")
for ai, col in (("ai_claude", "code_claude"), ("ai_codex", "code_codex")):
    ex = [r for r in frame if r[col] in ("P", "I")]; exact = 100 * sum(r["pq"] == "True" for r in ex) / len(ex)
    dif = lambda s: pqrate(s, lambda r: pd(r["human"]), True)[0] - pqrate(s, lambda r: pd(r[ai]), True)[0]
    d = dif(C); lo, hi = boot(C, dif)
    Q(f"   {ai:10} exact frame PQ|PD {exact:5.1f}% ({len(ex)} hosts); human minus AI on the sample {d:+5.1f} pp [{lo:+.1f} to {hi:+.1f}]; "
      f"human-coded frame estimate {exact + d:5.1f}% [{exact + lo:.1f}-{exact + hi:.1f}]")
for nm, rs in (("A web endpoints", A),):
    dif = lambda s: pqrate(s, lambda r: pd(r["human"]))[0] - pqrate(s, lambda r: pd(r["ai_claude"]))[0]
    lo, hi = boot_web(dif); Q(f"   A web (each hostname once): human minus AI {dif(A1):+5.1f} pp [{lo:+.1f} to {hi:+.1f}]")
dif = lambda s: pqrate(s, lambda r: r["human"] == "S")[0] - pqrate(s, lambda r: r["ai_claude"] == "S")[0]
lo, hi = boot(B, dif); Q(f"   B app service hosts: human minus AI {dif(B):+5.1f} pp [{lo:+.1f} to {hi:+.1f}]")
gap = lambda s, k: pqrate(s, lambda r: r[k] == "S")[0] - pqrate(s, lambda r: r[k] == "C")[0]
for k in ("ai_claude", "human"):
    lo, hi = boot(B, lambda s: gap(s, k)); Q(f"   B service minus content gap under {k:9}: {gap(B, k):+5.1f} pp [{lo:+.1f} to {hi:+.1f}]")
txt3 = "\n".join(out3) + "\n"
(O / "validation.txt").write_text(txt + txt2 + txt3, encoding="utf-8"); print(txt3)
