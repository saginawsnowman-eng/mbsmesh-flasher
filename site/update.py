#!/usr/bin/env python3
"""Run hourly on a server (cron). Writes manifest.json, nodes.json and fw/ next to this file."""
import hashlib, json, math, os, re, time, urllib.request
os.chdir(os.path.dirname(os.path.abspath(__file__)))
CENTER, RADIUS_KM = (43.55, -84.05), 160   # Tri-Cities
MESHMAPPER = "https://mbs.meshmapper.net/"

def get(url):
    headers = {"User-Agent": "mbsmesh"}
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    if url.startswith(MESHMAPPER):
        headers["X-API-Key"] = os.environ["MESHMAPPER_API_KEY"]
    for attempt in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=300).read()
        except OSError:
            if attempt == 3: raise
            time.sleep(15 * (attempt + 1))

def save(path, data):
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)

def firmware():
    """Keymind Cascade repeater builds. One version is spread over several releases."""
    rels = json.loads(get("https://api.github.com/repos/mikecarper/MeshCore/releases?per_page=100"))
    main = next((r for r in rels if r["tag_name"].startswith("lora-ota-v") and "keymind-cascade" in r["tag_name"]
                 and not r["prerelease"]), None)
    if not main: raise SystemExit("No Keymind Cascade release found; keeping the old list")
    version = main["tag_name"][len("lora-ota-"):]
    wanted = {p + version for p in ("lora-ota-", "lora-ota-2-", "lora-ota-3-", "full-profiles-")}
    assets = [a for r in rels if r["tag_name"] in wanted for a in r["assets"] if "_repeater" in a["name"].lower()]
    rel = {"tag_name": version.split("-halo")[0]}
    os.makedirs("fw", exist_ok=True)
    boards, originals = {}, {}
    for a in assets:
        name = a["name"]
        if not (name.endswith("-merged.bin") or name.endswith(".uf2")): continue
        if "with-bootloader" in name.lower(): continue  # these also replace the bootloader
        # Encrypted home folders reject long names, so save under a short one.
        ext = "-merged.bin" if name.endswith("-merged.bin") else ".uf2"
        path = "fw/" + name[:60] + "-" + hashlib.sha1(name.encode()).hexdigest()[:10] + ext
        if not os.path.exists(path):
            data = get(a["browser_download_url"])
            digest = a.get("digest")
            if digest and digest != "sha256:" + hashlib.sha256(data).hexdigest():
                raise SystemExit("Checksum mismatch: " + name)
            save(path, data)
        # One card per build variant, so different builds never overwrite each other.
        board = re.sub(r"-v\d+\.\d+.*$|-merged\.bin$|\.uf2$", "", name)
        board = re.sub(r"_repeater|_unified|_lora_ota", "", board, flags=re.I)
        if "reduced-ota" in name: board += " reduced sensors"
        boards[board], originals[board] = path, name
    if not boards: raise SystemExit("No firmware found; keeping the old manifest")
    save("manifest.json", json.dumps({"version": rel["tag_name"], "boards": boards, "originals": originals}).encode())

def corescope():
    """Repeaters and rooms your own analyzer has heard, with or without a location."""
    found = {}
    for role in ("repeater", "room"):
        offset = 0
        while True:
            r = json.loads(get(f"https://cs.tarratt.net/api/nodes?role={role}&limit=200&offset={offset}"))
            batch = r["nodes"]
            for n in batch:
                key = str(n.get("public_key", "")).lower()
                if len(key) == 64: found[key] = n.get("name") or "?"
            offset += len(batch)
            if not batch or offset >= r.get("total", 0): break
    if not found: raise SystemExit("CoreScope returned no repeaters; keeping the old list")
    return found

FLASHER = "https://raw.githubusercontent.com/meshcore-dev/flasher.meshcore.io/main/"

def pictures():
    """Board names and drawings from the official flasher (MIT licensed)."""
    with open("manifest.json") as f: manifest = json.load(f)
    devices = json.loads(get(FLASHER + "config.json"))["device"]
    os.makedirs("img", exist_ok=True)
    info = {}
    for d in devices:
        img = re.search(r"/img/([\w.-]+)", d.get("tooltip", ""))
        patterns = [p for fw in d.get("firmware", []) if fw.get("role") == "repeater"
                    for p in fw.get("github", {}).get("files", {}).values()]
        for board, path in manifest["boards"].items():
            name = manifest["originals"][board]
            if not any(re.match(p, name) for p in patterns): continue
            entry = {"name": d["name"]}
            if img:
                local = "img/" + img.group(1)
                if not os.path.exists(local): save(local, get(FLASHER + local))
                entry["img"] = local
            info[board] = entry
    manifest["info"] = info
    save("manifest.json", json.dumps(manifest).encode())

def public_map():
    data = json.loads(get("https://map.meshcore.io/api/v1/nodes"))
    if isinstance(data, dict): data = data.get("nodes") or data.get("data") or []
    found, usable = {}, 0
    for n in data:
        key = str(n.get("public_key", "")).lower()
        try:
            y = math.radians(float(n.get("adv_lat", n.get("lat"))))
            x = math.radians(float(n.get("adv_lon", n.get("lon"))))
        except (TypeError, ValueError): continue
        if len(key) != 64 or str(n.get("type")) not in ("2", "3"): continue
        usable += 1
        a, b = map(math.radians, CENTER)
        h = math.sin((y-a)/2)**2 + math.cos(a)*math.cos(y)*math.sin((x-b)/2)**2
        if 12742*math.asin(math.sqrt(h)) <= RADIUS_KM:
            found[key] = n.get("adv_name") or "?"
    if not usable: raise SystemExit("Map format changed; keeping the old list")
    return found

def meshmapper():
    """Repeaters in MeshMapper's MBS zone. Needs a key from the zone admin."""
    found = {}
    for n in json.loads(get(MESHMAPPER + "get_repeaters.php")):
        key = str(n.get("hex_id", "")).lower()
        if re.fullmatch(r"[0-9a-f]{4,64}", key): found[key] = n.get("name") or "?"
    if not found: raise SystemExit("MeshMapper returned no repeaters")
    return found

def nodes():
    found, missing = {}, []
    sources = [("public map", public_map), ("CoreScope", corescope)]
    if os.environ.get("MESHMAPPER_API_KEY"): sources.append(("MeshMapper", meshmapper))
    for label, source in sources:
        try:
            found.update(source())
            print(label, "ok", flush=True)
        except (Exception, SystemExit) as e:
            missing.append(label)
            print(f"::warning::{label} failed: {e}", flush=True)
    if len(missing) == len(sources): raise SystemExit("No node source answered")
    save("nodes.json", json.dumps({"time": time.time(), "nodes": found, "missing": missing}).encode())

errors = []
for job in (firmware, pictures, nodes):
    try: job()
    except (Exception, SystemExit) as e: errors.append(f"{job.__name__}: {e}")
if errors: raise SystemExit("\n".join(errors))
