#!/usr/bin/env python3
"""Run hourly on a server (cron). Writes manifest.json, nodes.json and fw/ next to this file."""
import hashlib, io, json, math, os, re, shutil, time, urllib.request, zipfile
os.chdir(os.path.dirname(os.path.abspath(__file__)))
CENTER, RADIUS_KM = (43.55, -84.05), 160   # Tri-Cities
MESHMAPPER = "https://mbs.meshmapper.net/"
WESTMICH = "https://map.westmichmesh.org"
THUMBMESH = "https://corescope.thumbmesh.com"

def get(url):
    headers = {"User-Agent": "mbsmesh"}
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    if url.startswith(MESHMAPPER):
        headers["X-API-Key"] = os.environ["MESHMAPPER_API_KEY"]
    # GitHub hiccups are worth waiting out. The node servers are slow, so don't keep hammering them.
    attempts = 7 if "github" in url else 2
    wait = 60 if url.startswith(("https://cs.tarratt.net/", WESTMICH, THUMBMESH)) else 300
    for attempt in range(attempts):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=wait).read()
        except OSError as e:
            print(f"retry {attempt + 1}/{attempts} {url.split('?')[0]}: {e}", flush=True)
            if attempt == attempts - 1: raise
            time.sleep(15 * (attempt + 1))

def save(path, data):
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)

def fetch(folder, name, ext, url, digest):
    """Download one file under a short name (encrypted home folders reject long ones)."""
    path = folder + "/" + name[:60] + "-" + hashlib.sha1(name.encode()).hexdigest()[:10] + ext
    if not os.path.exists(path):
        data = get(url)
        if digest and digest.split(":")[-1] != hashlib.sha256(data).hexdigest():
            raise SystemExit("Checksum mismatch: " + name)
        save(path, data)
    return path

def hardware(name):
    """Board a build is for, e.g. RAK_4631_repeater-v1... -> RAK_4631."""
    hw = re.split(r"_(?:repeater|companion)", name, flags=re.I)[0]
    return re.sub(r"_(?:unified|femon|femoff|lora_ota)$", "", hw)

def usb_package(assets, uf2_name, uf2_path, manifest):
    """The same build as a serial DFU package, so nRF52 boards can be flashed from the page."""
    zips = [a for a in assets if a["name"] == uf2_name[:-4] + ".zip"]
    if not zips: return
    path = fetch("fw", zips[0]["name"], ".zip", zips[0]["browser_download_url"], zips[0].get("digest"))
    try:
        with zipfile.ZipFile(path) as z:
            app = json.loads(z.read("manifest.json"))["manifest"]["application"]
            if {app["bin_file"], app["dat_file"]} <= set(z.namelist()):
                manifest["dfu"][uf2_path] = path
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        print(f"not a USB package: {zips[0]['name']}: {e}")

def builds(assets, manifest):
    boards = {}
    for a in assets:
        name = a["name"]
        if not (name.endswith("-merged.bin") or name.endswith(".uf2")): continue
        if "with-bootloader" in name.lower(): continue  # these also replace the bootloader
        ext = "-merged.bin" if name.endswith("-merged.bin") else ".uf2"
        # One card per build variant, so different builds never overwrite each other.
        board = re.sub(r"-v\d+\.\d+.*$|-merged\.bin$|\.uf2$", "", name)
        board = re.sub(r"_repeater|_unified|_lora_ota", "", board, flags=re.I)
        if "reduced-ota" in name: board += " reduced sensors"
        boards[board] = fetch("fw", name, ext, a["browser_download_url"], a.get("digest"))
        manifest["originals"][board] = name
        if ext == ".uf2": usb_package(assets, name, boards[board], manifest)
        manifest["hardware"][board] = hardware(name)
    return boards

def firmware():
    """Keymind Cascade builds. One version is spread over several releases."""
    rels = json.loads(get("https://api.github.com/repos/mikecarper/MeshCore/releases?per_page=100"))
    main = next((r for r in rels if r["tag_name"].startswith("lora-ota-v") and "keymind-cascade" in r["tag_name"]
                 and not r["prerelease"]), None)
    if not main: raise SystemExit("No Keymind Cascade release found; keeping the old list")
    version = main["tag_name"][len("lora-ota-"):]
    wanted = {p + version for p in ("lora-ota-", "lora-ota-2-", "lora-ota-3-", "full-profiles-")}
    repeaters = [a for r in rels if r["tag_name"] in wanted for a in r["assets"] if "_repeater" in a["name"].lower()]
    companions = [a for r in rels if r["tag_name"] == version for a in r["assets"] if "_companion_radio" in a["name"]]
    os.makedirs("fw", exist_ok=True)
    manifest = {"version": version.split("-halo")[0], "originals": {}, "hardware": {}, "dfu": {}}
    manifest["boards"] = builds(repeaters, manifest)
    manifest["companions"] = builds(companions, manifest)
    if not manifest["boards"]: raise SystemExit("No firmware found; keeping the old manifest")
    save("manifest.json", json.dumps(manifest).encode())

def bootloaders():
    """OTAFIX bootloader updates for nRF52 boards, matched by the publisher's own board list."""
    rels = json.loads(get("https://api.github.com/repos/mikecarper/Adafruit_nRF52_Bootloader_OTAFIX/releases?per_page=10"))
    rel = next(r for r in rels if not r["prerelease"])
    listing = next(a for a in rel["assets"] if a["name"] == "bootloader-manifest.json")
    with open("manifest.json") as f: manifest = json.load(f)
    os.makedirs("boot", exist_ok=True)
    manifest["boot"] = {}
    for p in json.loads(get(listing["browser_download_url"]))["profiles"]:
        u = p["files"].get("uf2")
        if not u or not (u["name"].startswith("update-") and u["name"].endswith(".uf2")): continue
        path = fetch("boot", u["name"], ".uf2", u["url"], u["sha256"])
        for hw in p.get("meshcoreHardware", []):
            manifest["boot"][hw] = {"file": path, "name": u["name"], "label": p["label"], "version": rel["tag_name"]}
    wanted = {h for h in manifest["hardware"].values()}
    print("bootloader available for:", ", ".join(sorted(wanted & set(manifest["boot"]))))
    uf2 = {manifest["hardware"][b] for k in ("boards", "companions") for b, p in manifest[k].items() if p.endswith(".uf2")}
    print("UF2 boards without one:", ", ".join(sorted(uf2 - set(manifest["boot"]))))
    save("manifest.json", json.dumps(manifest).encode())

def analyzer(base):
    """Repeaters and rooms a CoreScope analyzer has heard: {key: node}."""
    found = {}
    for role in ("repeater", "room"):
        offset = 0
        while True:
            r = json.loads(get(f"{base}/api/nodes?role={role}&limit=200&offset={offset}"))
            batch = r["nodes"]
            for n in batch:
                key = str(n.get("public_key", "")).lower()
                if len(key) == 64: found[key] = n
            offset += len(batch)
            if not batch or offset >= r.get("total", 0): break
    if not found: raise SystemExit("The analyzer returned no repeaters")
    return found

def corescope():
    return {k: n.get("name") or "?" for k, n in analyzer("https://cs.tarratt.net").items()}

def km(lat, lon):
    """Distance from the Tri-Cities."""
    a, b, y, x = map(math.radians, (*CENTER, lat, lon))
    h = math.sin((y-a)/2)**2 + math.cos(a)*math.cos(y)*math.sin((x-b)/2)**2
    return 12742*math.asin(math.sqrt(h))

def nearby(base):
    """Another group's analyzer. These cover far more than our area."""
    found = {}
    for key, n in analyzer(base).items():
        try: lat, lon = float(n.get("lat") or 0), float(n.get("lon") or 0)
        except (TypeError, ValueError): lat = lon = 0
        # Keep ones near us, and ones with no location since they could be.
        if (not lat and not lon) or km(lat, lon) <= RADIUS_KM: found[key] = n.get("name") or "?"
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
    by_hardware = {manifest["hardware"][b]: v for b, v in info.items()}
    for board in manifest["companions"]:
        if manifest["hardware"][board] in by_hardware: info[board] = by_hardware[manifest["hardware"][board]]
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
    sources = [("public map", public_map), ("CoreScope", corescope), ("West Michigan", lambda: nearby(WESTMICH)),  # used with their permission
               ("Thumb Mesh", lambda: nearby(THUMBMESH))]
    if os.environ.get("MESHMAPPER_API_KEY"): sources.append(("MeshMapper", meshmapper))
    for label, source in sources:
        try:
            found.update(source())
            print(label, "ok, total now", len(found), flush=True)
        except (Exception, SystemExit) as e:
            missing.append(label)
            print(f"::warning::{label} failed: {e}", flush=True)
    if len(missing) == len(sources): raise SystemExit("No node source answered")
    save("nodes.json", json.dumps({"time": time.time(), "nodes": found, "missing": missing}).encode())

shutil.copy("index.html", "thumb.html")  # served at /thumb; the page picks its settings from the address
errors = []
jobs = [firmware, pictures, bootloaders]
if not os.environ.get("SKIP_NODES"): jobs.append(nodes)
for job in jobs:
    print("==", job.__name__, flush=True)
    try: job()
    except (Exception, SystemExit) as e: errors.append(f"{job.__name__}: {e}")
if errors: raise SystemExit("\n".join(errors))
