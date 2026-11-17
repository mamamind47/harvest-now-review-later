"""Item 5, phase 1 (network): gather independent CDN-attribution evidence for every host in the three samples.
  - ASN of EVERY resolved IPv4 address in the original scans (the paper used only the first), via Team Cymru bulk whois
  - CNAME chains for web and app hosts, resolved now with dig (the popular sample already has chains from 3 Oct)
Writes ../item5_cdn/{asn_all.json, cnames_web_app_202611.json}. Phase 2 is item5_cdn_check.py (offline)."""
import json, pathlib, subprocess, concurrent.futures as cf, csv

ROOT = pathlib.Path(__file__).resolve().parents[2]; S = ROOT / "scan"
OUT = ROOT / "revision_r1" / "item5_cdn"; OUT.mkdir(exist_ok=True)
files = ["full_20260926.jsonl", "apps_20260926.jsonl", "apps2_20260926.jsonl", "apps3_20260926.jsonl",
         "apps_rescan_20260926.jsonl", "popular/crux_scan_20261003.jsonl"]
ips, hosts = set(), set()
for f in files:
    for l in open(S / f):
        r = json.loads(l)
        ips.update(i for i in r.get("ips", []) if ":" not in i)
        if not f.startswith("popular"):
            hosts.add(r["host"])

asn_path = OUT / "asn_all.json"
if not asn_path.exists():
    # reuse the ASN maps from the original scans, then look up the rest via Cymru's DNS interface
    asn = {}
    for f in ["asn_20260926.json", "popular/crux_asn.json"]:
        for ip, a in json.load(open(S / f)).items():
            asn[ip] = {"asn": str(a.get("asn", "")), "as_name": a.get("as_name") or a.get("name", "")}
    def txt(q):
        o = subprocess.run(["dig", "+short", "+time=3", "+tries=2", q, "TXT"], capture_output=True, text=True).stdout
        return o.strip().strip('"').split("\n")[0].strip('"')
    def look(ip):
        t = txt(".".join(reversed(ip.split("."))) + ".origin.asn.cymru.com")
        return ip, t.split("|")[0].strip().split()[0] if t else ""
    miss = sorted(ips - set(asn))
    with cf.ThreadPoolExecutor(16) as ex:
        got = dict(ex.map(look, miss))
    names = {}
    for n in set(got.values()) - {""}:
        t = txt(f"AS{n}.asn.cymru.com"); names[n] = t.split("|")[-1].strip() if t else ""
    for ip, n in got.items():
        asn[ip] = {"asn": n, "as_name": names.get(n, "")}
    print("looked up", len(miss), "new IPs")
    asn_path.write_text(json.dumps(asn, indent=0))
    print("ASN:", len(asn), "of", len(ips), "IPs")


def chain(h):
    o = subprocess.run(["dig", "+noall", "+answer", "+time=3", "+tries=2", h, "A"], capture_output=True, text=True).stdout
    return h, [ln.split()[-1].rstrip(".").lower() for ln in o.splitlines() if "\tCNAME\t" in ln or " CNAME " in ln]


cn_path = OUT / "cnames_web_app_202611.json"
if not cn_path.exists():
    with cf.ThreadPoolExecutor(16) as ex:
        cn = dict(ex.map(chain, sorted(hosts)))
    cn_path.write_text(json.dumps(cn, indent=0))
    print("CNAME chains:", sum(bool(v) for v in cn.values()), "of", len(cn), "hosts have a CNAME")
