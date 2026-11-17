"""Summarise one item-2 capture: per SNI, (app offered hybrid?, group the server selected, transport).
Usage: python3 -I item2_summary.py <file.psv> [owner-regex]   (owner hosts are starred and listed first)"""
import csv, sys, re, collections
G = {"4588": "X25519MLKEM768", "29": "X25519", "23": "P-256", "24": "P-384", "25": "P-521"}
rows = list(csv.DictReader(open(sys.argv[1]), delimiter="|"))
own = re.compile(sys.argv[2]) if len(sys.argv) > 2 else re.compile("$^")
cl, sv = {}, {}
for r in rows:
    k = r["tcp.stream"] or "u" + r["udp.stream"]
    (cl if r["tls.handshake.type"].startswith("1") else sv)[k] = r
out = collections.defaultdict(collections.Counter)
for k, c in cl.items():
    sni = c["tls.handshake.extensions_server_name"] or "(no SNI)"
    offer = "hybrid" if "0x11ec" in c["tls.handshake.extensions_supported_group"] else "classical-only"
    s = sv.get(k)
    if not s: sel = "no ServerHello"
    elif s["tls.handshake.extensions_key_share_group"]: sel = G.get(s["tls.handshake.extensions_key_share_group"].split(",")[-1], s["tls.handshake.extensions_key_share_group"])
    else: sel = "TLS1.2"
    out[sni][(offer, sel, "quic" if c["quic.version"] else "tcp")] += 1
for sni in sorted(out, key=lambda s: (not own.search(s), s)):
    print(("* " if own.search(sni) else "  ") + sni, dict(out[sni]))
