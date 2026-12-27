import json, os, re, urllib.request
def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "mbsmesh",
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}), timeout=120))
rels = get("https://api.github.com/repos/mikecarper/MeshCore/releases?per_page=100")
for r in rels:
    names = [a["name"] for a in r["assets"]]
    comp = [n for n in names if "companion" in n.lower()]
    print("REL", r["tag_name"], r["prerelease"], len(names), "companion", len(comp))
    if "keymind-cascade" in r["tag_name"] and "1.19.0" in r["tag_name"]:
        for n in comp: print("  C", n)
        if not comp: print("  sample", names[:3])
for repo in ("oltaco", "mikecarper"):
    rels = get(f"https://api.github.com/repos/{repo}/Adafruit_nRF52_Bootloader_OTAFIX/releases?per_page=5")
    print("BOOT", repo, [(r["tag_name"], r["prerelease"]) for r in rels])
    r = next(r for r in rels if not r["prerelease"])
    for a in r["assets"]:
        if a["name"].startswith("update-") : print("  U", a["name"])
    print("  other", [a["name"] for a in r["assets"] if not a["name"].startswith("update-")][:8])
    try: print("  LICENSE", get(f"https://api.github.com/repos/{repo}/Adafruit_nRF52_Bootloader_OTAFIX")["license"])
    except Exception as e: print(e)
