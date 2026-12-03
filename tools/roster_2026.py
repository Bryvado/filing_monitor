#!/usr/bin/env python3
"""Bring docs/data/members.json's House roster in line with the November 2026 results,
read from the by-district table on Wikipedia's 2026 Texas House election page."""
import json, os, re, sys, unicodedata
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "data")
norm = lambda s: re.sub(r"[^a-z ]", "", "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower().replace("-", " ")).strip()
text = open(sys.argv[1], encoding="utf-8").read()
tab = text[text.index("===By district ==="):]; tab = tab[:tab.index("\n|}")]
link = lambda c: re.sub(r"\s*\(.*?\)$", "", (lambda m: (m.group(2) or m.group(1)) if m else re.sub(r".*\|", "", c))(re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", c))).strip(" '†‡")
won = {}
for row in tab.split("\n|-")[1:]:
    cells = [c.strip() for c in re.split(r"\n\s*\|", "\n" + row.strip()) if c.strip()]
    d = re.search(r"district\|(\d+)", cells[0]) if cells else None
    if not d or len(cells) < 8: continue
    party = {"Rep": "R", "Dem": "D"}.get(re.sub(r"\W", "", cells[-1])[:3], "?")
    won[int(d.group(1))] = (link(cells[5]), party)
print(len(won), "districts read")
mem = json.load(open(os.path.join(ROOT, "members.json")))
house = {m["district"]: m for m in mem if m["chamber"] == "House"}
changed = []
for d, (name, party) in sorted(won.items()):
    cur = house.get(d)
    toks = norm(name).split()
    if cur and d == 87: continue   # Caroline Fairly serves as Caroline Dunmoyer
    if cur and (norm(cur["family"]).split()[-1] in toks or toks[-1] in norm(cur["name"]).split()):
        if cur["party"] != party: changed.append((d, cur["name"], "party", cur["party"], party)); cur["party"] = party
        continue
    parts = [p for p in re.sub(r'"[^"]*"\s*', "", name).split() if p not in ("Jr.", "Sr.", "III", "II")]
    new = {"chamber": "House", "district": d, "name": name, "given": parts[0], "family": " ".join(parts[1:]) if len(parts) > 2 and len(parts[1]) > 2 else parts[-1],
           "party": party, "src": "elected Nov 2026"}
    changed.append((d, cur["name"] if cur else None, "->", name, party))
    if cur: mem[mem.index(cur)] = new
    else: mem.append(new)
mem.sort(key=lambda m: (m["chamber"], m["district"]))
open(os.path.join(ROOT, "members.json"), "w").write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in mem) + "\n]\n")
for c in changed: print(c)
