#!/usr/bin/env python3
"""Fetch past Texas sessions from LegiScan bulk datasets and write compact network files.

Needs LEGISCAN_API_KEY in the environment. Writes docs/data/sessions/<label>.json and
docs/data/sessions/index.json. Each file holds the members who sponsored anything that
session (LegiScan people_id, party, chamber, district) and one row per bill with its
primary authors and cosponsors as people_id lists, plus a caption-only category.
"""
import argparse, base64, io, json, os, re, sys, time, urllib.parse, urllib.request, zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import monitor

API = "https://api.legiscan.com/"
PARTY = {"D": "D", "R": "R", "I": "I"}


def call(key, **kw):
    url = API + "?" + urllib.parse.urlencode(dict(key=key, **kw))
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; txfiling-monitor)"})
            with urllib.request.urlopen(req, timeout=300) as r:
                d = json.load(r)
            if d.get("status") != "OK":
                raise RuntimeError(d.get("alert", {}).get("message", "API error"))
            return d
        except Exception as e:
            if i == 3:
                raise
            print("  retry:", e, file=sys.stderr); time.sleep(5 * (i + 1))


def label(ds):
    """'89R' style label from a dataset-list row (regular sessions only, special ones keep their number)."""
    nth = re.search(r"(\d+)(?:st|nd|rd|th)", ds.get("session_name", ""))
    n = nth.group(1) if nth else str(ds["year_start"])
    special = ds.get("special") or re.search(r"Special", ds.get("session_name", ""), re.I)
    return n + ("S" if special else "R")


def build(zbytes, lab):
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    members, rows = {}, []
    for name in z.namelist():
        if "/bill/" not in name or not name.endswith(".json"):
            continue
        b = json.loads(z.read(name))["bill"]
        m = re.match(r"([A-Z]+)\s*0*(\d+)$", b["bill_number"].replace(" ", ""))
        if not m or m.group(1) not in ("HB", "SB", "HJR", "SJR"):
            continue
        btype, num = m.group(1), int(m.group(2))
        au, co = [], []
        for s in sorted(b.get("sponsors", []), key=lambda s: s.get("sponsor_order", 0)):
            pid = s.get("people_id")
            if not pid:
                continue
            district = re.sub(r"\D", "", s.get("district", "") or "")
            members[pid] = {"pid": pid, "name": s.get("name", ""), "family": s.get("last_name", ""),
                            "given": s.get("first_name", ""), "party": PARTY.get(s.get("party", "")[:1], "?"),
                            "chamber": "House" if (s.get("role", "") or "").lower().startswith("rep") else "Senate",
                            "district": int(district) if district else None}
            (au if s.get("sponsor_type_id") in (0, 1) else co).append(pid)
        title = b.get("title") or b.get("description") or ""
        rows.append({"id": f"{btype} {num}", "chamber": "House" if btype[0] == "H" else "Senate",
                     "au": au, "co": co, "category": monitor.classify(title, None)["category"],
                     "filed": next((h["date"] for h in b.get("history", [])), None)})
    votes = {}   # LegiScan's role can lag a member who changed chambers, so trust the bills they author
    for r in rows:
        for pid in r["au"]:
            votes.setdefault(pid, {"House": 0, "Senate": 0})[r["chamber"]] += 1
    for pid, v in votes.items():
        members[pid]["chamber"] = max(v, key=v.get)
    rows.sort(key=lambda r: (r["id"].split()[0], int(r["id"].split()[1])))
    return {"session": lab, "members": sorted(members.values(), key=lambda m: (m["chamber"], m["district"] or 0)),
            "bills": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-year", type=int, default=2017)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "data", "sessions"))
    ap.add_argument("--skip", nargs="*", default=["90R"])
    ap.add_argument("--zip", help="build from a local dataset zip instead of the API (testing)")
    ap.add_argument("--label", default="TEST")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.zip:
        out = build(open(a.zip, "rb").read(), a.label)
        json.dump(out, open(os.path.join(a.out, a.label + ".json"), "w")); return
    key = os.environ.get("LEGISCAN_API_KEY")
    if not key:
        sys.exit("LEGISCAN_API_KEY is not set")
    index = []
    for ds in call(key, op="getDatasetList", state="TX")["datasetlist"]:
        if ds["year_start"] < a.min_year:
            continue
        lab = label(ds)
        if lab.endswith("S") or lab in a.skip:   # regular sessions only; the live session comes from the monitor
            continue
        print("fetching", lab, ds["session_name"])
        d = call(key, op="getDataset", id=ds["session_id"], access_key=ds["access_key"])["dataset"]
        out = build(base64.b64decode(d["zip"]), lab)
        out["name"] = ds["session_name"]; out["year"] = ds["year_start"]
        json.dump(out, open(os.path.join(a.out, lab + ".json"), "w"), separators=(",", ":"))
        index.append({"session": lab, "name": ds["session_name"], "year": ds["year_start"],
                      "bills": len(out["bills"]), "members": len(out["members"])})
        print("  %d bills, %d members" % (len(out["bills"]), len(out["members"])))
    index.sort(key=lambda r: r["year"])
    json.dump(index, open(os.path.join(a.out, "index.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
