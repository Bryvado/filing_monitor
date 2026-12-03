#!/usr/bin/env python3
"""Work out who left and who arrived between consecutive sessions, per chamber.

Rosters come from docs/data/sessions/<label>.json (and members.json for the live session).
Reasons for leaving come from the retirement and defeat lists on Wikipedia's Texas House and
Senate election pages; a departed member the lists do not cover is filed as "left".
Writes docs/data/sessions/turnover.json.
"""
import json, os, re, sys, time, unicodedata, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "data")
ORDER = ["85R", "86R", "87R", "88R", "89R", "90R"]
YEAR = {"86R": 2018, "87R": 2020, "88R": 2022, "89R": 2024, "90R": 2026}
PAGE = {"House": "House_of_Representatives", "Senate": "Senate"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("-", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", s)).strip()


def key(m):
    return m.get("k") or norm(m["family"]) + "|" + norm(m["given"])[:3]


def roster(label):
    if label == "90R":
        ms = json.load(open(os.path.join(ROOT, "members.json")))
    else:
        ms = json.load(open(os.path.join(ROOT, "sessions", label + ".json")))["members"]
    out = {"House": {}, "Senate": {}}
    for m in ms:
        out[m["chamber"]][key(m)] = m
    return out


def wiki(year, chamber, cache):
    path = os.path.join(cache, "%d_%s.txt" % (year, PAGE[chamber]))
    if not os.path.exists(path):
        url = "https://en.wikipedia.org/w/index.php?title=%d_Texas_%s_election&action=raw" % (year, PAGE[chamber])
        req = urllib.request.Request(url, headers={"User-Agent": "txfiling-monitor/1.0"})
        open(path, "wb").write(urllib.request.urlopen(req, timeout=60).read()); time.sleep(1)
    return open(path, encoding="utf-8").read()


def reasons(text):
    """{district: (why, wikipedia name)} from the Retirements and Incumbents defeated sections."""
    out, sec, sub = {}, None, ""
    for line in text.splitlines():
        h = re.match(r"^(=+)\s*(.*?)\s*=+\s*$", line)
        if h:
            if len(h.group(1)) == 2:
                t = h.group(2).lower()
                sec = "ret" if t.startswith("retire") else "lost" if t.startswith("incumbents defeated") else None
                sub = ""
            elif sec:
                sub = h.group(2).lower() if "primar" in h.group(2).lower() or "runoff" in h.group(2).lower() or "general" in h.group(2).lower() else sub
            continue
        if not sec or not re.match(r"^[*#]", line):
            continue
        line = re.sub(r"<ref[^>]*/>|<ref.*?(</ref>|$)", "", line)
        d = re.search(r"District (\d+)", line)
        rest = line[d.end():] if d else ""
        nm = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", rest)
        if not d or not nm:
            continue
        name, low = (nm.group(2) or nm.group(1)), rest.lower()
        if sec == "ret":
            why = "office" if re.search(r"\bran for\b|to (\[\[[^\]]*\]\]\s*)?run for|\brun for\b|to serve as", low) else "retired"
        else:
            why = "general" if "general" in sub else "primary"
        out[int(d.group(1))] = (why, re.sub(r"\s*\(.*?\)", "", name))
    return out


def main():
    cache = sys.argv[1] if len(sys.argv) > 1 else "/tmp/txwiki"
    os.makedirs(cache, exist_ok=True)
    R = {s: roster(s) for s in ORDER}
    out, alias = {}, {}
    for prev, cur in zip(ORDER, ORDER[1:]):
        out[cur] = {}
        for ch in ("House", "Senate"):
            a, b = R[prev][ch], R[cur][ch]
            why = reasons(wiki(YEAR[cur], ch, cache))
            gone, came = set(a) - set(b), set(b) - set(a)
            for k in list(gone):   # same seat and first name under a new surname is the same person
                tw = [j for j in came if b[j]["district"] == a[k]["district"] and norm(b[j]["given"])[:3] == norm(a[k]["given"])[:3]]
                tw = tw or [j for j in came if b[j]["district"] == a[k]["district"] and norm(b[j]["family"]).split()[-1] == norm(a[k]["family"]).split()[-1]]
                if tw:
                    gone.discard(k); came.discard(tw[0])
                    if cur == "90R": alias[(ch, b[tw[0]]["district"])] = k   # the live roster spells this member differently
            i = ORDER.index(cur)
            if i + 1 < len(ORDER): gone = {k for k in gone if k not in R[ORDER[i + 1]][ch]}
            if i >= 2: came = {k for k in came if k not in R[ORDER[i - 2]][ch]}
            other = "Senate" if ch == "House" else "House"   # a member of the other chamber listed here by mistake
            gone = {k for k in gone if not (k in R[prev][other] and k in R[cur][other])}
            came = {k for k in came if not (k in R[prev][other] and k in R[cur][other])}
            g = {"won": [], "retired": [], "office": [], "primary": [], "general": [], "left": []}
            used = set()
            for k in sorted(gone, key=lambda k: a[k]["family"]):
                m = a[k]; w = why.get(m["district"])
                ok = w and (norm(m["family"]).split()[-1] in norm(w[1]) or norm(w[1]).split()[-1] in norm(m["name"]))
                if ok:
                    used.add(m["district"])
                g[w[0] if ok else "left"].append({"name": m["name"], "family": m["family"], "party": m["party"], "district": m["district"]})
            for k in sorted(came, key=lambda k: b[k]["family"]):
                m = b[k]; g["won"].append({"name": m["name"], "family": m["family"], "party": m["party"], "district": m["district"]})
            g["sourced"] = bool(why)
            out[cur][ch] = g
            miss = {d: v for d, v in why.items() if d not in used}
            print(cur, ch, {k: len(v) for k, v in g.items() if isinstance(v, list)}, "| listed but still on roster or unmatched:",
                  [(d, v[1], v[0]) for d, v in sorted(miss.items())])
    json.dump(out, open(os.path.join(ROOT, "sessions", "turnover.json"), "w"), separators=(",", ":"))
    mem = json.load(open(os.path.join(ROOT, "members.json")))
    for m in mem:
        if (m["chamber"], m["district"]) in alias: m["k"] = alias[(m["chamber"], m["district"])]
    open(os.path.join(ROOT, "members.json"), "w").write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in mem) + "\n]\n")


if __name__ == "__main__":
    main()
