# Who Gets Post-Quantum TLS? — replication package

Code and data for *Who Gets Post-Quantum TLS? Measuring Thai Personal-Data and Popular Hosts*, by Badeesorn Sittikong and Tuul Triyason, accepted for publication in *Computers & Security* (Elsevier) on 18 December 2026. The DOI will be added here when the article is published.

The study measures whether the web endpoints of 288 Thai banks, insurers, hospitals, government agencies and regulators, and service hosts referenced by 20 banking and government Android apps, negotiate hybrid post-quantum key exchange (X25519MLKEM768) with a browser-like TLS client. Scans were run from two Thai networks: NT fixed broadband on 26 September 2026 and AIS mobile on 27 September 2026.

## Reproduce the paper's figures

```
python3 recompute.py
```

This prints the headline figures of Sections 4.1–4.5 from the released data, including the server-software breakdown, Wilson intervals and the matched within-organisation comparison. It needs Python 3 and no extra packages. The app and popular-host figures match the paper. The web figures are those of the originally submitted version; the paper removes four more web hosts (see *Revision R1* below), so some counts differ slightly, for example homepages 127/250 instead of 128/252.

## Contents

| Path | What it is |
|---|---|
| `scanner/pqscan.go` | Go 1.25 `crypto/tls` scanner. It runs a PQ-only probe, a browser-like probe (X25519MLKEM768, X25519, P-256, P-384) and one `HEAD` request per host. Build with `go build`. `controls.csv` lists the six control hosts. |
| `pipeline/discover.py` | Finds candidate personal-data endpoints by keyword-matching links on each organisation's homepage. |
| `pipeline/analyze.py` | Attributes each host to a TLS-terminating CDN by origin ASN and response headers. It documents the method but cannot be run here, because its raw scan inputs contain withheld hostnames. |
| `pipeline/extract_hosts.py` | Static hostname extraction from Android packages, with signer verification via `apksigner`. |
| `frame/frame.csv` | The sampling frame: 288 organisations with their homepage hosts and the list each came from. |
| `coding/CODEBOOK.md`, `CODEBOOK_TH.md` | Codebook for classifying candidate endpoints (English and Thai). |
| `coding/endpoint_codes.csv` | Codes for the 93 candidate endpoints, assigned by an AI model applying the codebook (see the paper, Section 3.2). Blind human re-codes of the 78 Thai-facing candidates are in `revision_r1/human_validation/`. |
| `data/web_hosts.csv` | Per-host results for all web hosts at both vantage points. |
| `data/app_aggregates.csv` | Per-app counts of service and content hosts and how many negotiated PQ. |
| `data/app_unique_host_totals.csv` | App-host totals counting each host once, even if several apps reference it. The paper's app figures use this file. |
| `data/popular_hosts.csv` | CrUX-derived popular-host sample: Thailand list, August 2026, top 10,000, `.th` or frame-organisation domains (1,102 unique hosts after removing one outside the selection rule). The file has one row per host reachable on 3 October 2026 (1,039), with CDN attribution and the role and sector codes of two independent AI coders (`coding/AI_CODING_INSTRUCTIONS.md`). Hosts are unweighted. Bank hosts appear as `bank-crux-NN`. |

### Columns of `data/web_hosts.csv`

- `role`: `homepage`, `homepage-redirect`, `public-data` (P), `institutional-data` (I), `b2b`, `staff`, `no-personal-data` or `unclear`. The paper's "personal-data endpoints" are P and I.
- `pq_*`: whether X25519MLKEM768 was negotiated under the browser-like offer.
- `kx_nt`: the group that was negotiated.
- `cdn_nt`: whether the host sits behind a TLS-terminating CDN (Cloudflare, Akamai, Imperva, Fastly or CloudFront).
- `server_family_nt`: server software named in the HTTP `Server` header (nginx, Apache, IIS, other, or not disclosed). Self-reported and unverified.

## Revision R1 (November 2026)

Materials added in response to the reviewers, in `revision_r1/`. Section numbers refer to the revised manuscript.

| Path | What it is |
|---|---|
| `human_validation/web_endpoint_codes_r1.csv` | AI and blind human codes for the 78 Thai-facing candidate endpoints (`endpoint_id` matches `coding/endpoint_codes.csv`), with the evidence the human used, a confidence level and the reason for any unclassifiable code (Section 3.5). |
| `human_validation/popular_host_codes_r1.csv` | Both AI coders' codes and the human code for a stratified sample of 160 popular hosts, with sampling stratum and weight. |
| `human_validation/app_host_confusion_r1.csv` | AI against human service/content classes for the 118 app hosts, as counts only (app hostnames are not released). |
| `human_validation/validation.txt` | Confusion matrices, agreement, κ, and the effect of the human codes on the headline rates (Section 4.7). |
| `clustering/cluster_stats.txt` | Cluster-bootstrap intervals and GEE results for every headline comparison (Section 3.7). |
| `cdn_attribution/` | CDN signals per web and popular host (ASN of first and of any address, headers, CNAME chain) and the recomputation under alternative attributions (Section 4.8). |
| `in_app/` | Per-app summary of handshakes observed in app use on iOS: main host (government apps only), connections, hybrid offers and negotiated group (Section 4.5). Raw captures were not retained. |
| `cross_country/` | Per-host results for 22,616 popular hosts in nine countries, scanned from Bangkok on 11 November 2026, and the country summary (Section 4.9). |
| `scripts/` | The analysis scripts. Several read inputs that are withheld for the reasons below, so they document the method rather than run here. |

During the revision, two abroad-facing hosts and two redirect targets outside the frame were removed from the web sample, and one host outside the selection rule from the popular sample; `data/web_hosts.csv` still holds the web sample of the original submission, while `data/popular_hosts.csv` now matches the paper (1,039 hosts; `dcs2w.honda.th.com` was removed in December 2026). Pseudonyms are unchanged; in the in-app summary, banking apps C and I belong to the same bank.

**Correction (December 2026).** Two errors in the human-validation files were fixed after acceptance. No conclusion changes.

- The popular-host validation frame is 991 hosts, not 992. The excluded host outside the selection rule had been left in one stratum (it was never sampled), so the `agree_B` weight is 4.5, not 4.6. The weighted percentages reported in the paper move by at most 0.1 points.
- One web endpoint with an inferred personal-data function appeared twice among the 78 candidates and was counted twice in the PQ rates. Counting each hostname once, the human-minus-AI difference is +6.9 points (95% CI −1.6 to +16.0), not +5.5.

## What is not released, and why

- **Banks are pseudonymised.** Bank hosts and organisations in `data/` and `coding/` appear as `bank-host-NN` and `bank-NN`, and bank subsectors are blank. Bank apps appear as `banking app A`–`N`.
  - Apps A–G correspond to Banks A–G in the paper. H–N have no counterpart in the paper. One bank has two apps in the sample.
  - The frame lists the banks sampled, because it is needed for replication; it does not link them to results.
  - The key is available to the journal editor on request.
- **Hostnames extracted from apps are not released**, not even for government apps. This avoids publishing internal and test-environment hosts. Only aggregates are given.
- **Application packages (APKs) are not redistributed.**
- **Raw scan logs and the script that merges web and app results are withheld**, because they contain the hostnames above.
- **No personal data was collected.**

## Measurement scope

The metric describes only the connection between a browser-like client and the first TLS endpoint. For hosts behind a CDN, that is the CDN edge; the onward connection from the CDN to the organisation's origin server was not observable. Older clients, and apps built on older TLS libraries, may negotiate classical key exchange even where the server supports the hybrid group.

## Licence

Code is released under the MIT licence (`LICENSE`); data under CC BY 4.0 (`LICENSE-DATA`).
