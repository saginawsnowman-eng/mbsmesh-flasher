"""Checks run before anything is published. `check.py code` or `check.py data`."""
import json, os, re, subprocess, sys, tempfile, time

def read(path):
    with open(path, encoding="utf-8") as f: return f.read()

def need(ok, message):
    if not ok: sys.exit("CHECK FAILED: " + message)

# Change these here AND in site/index.html when the group changes its settings.
SETTINGS = ["set radio 910.525,62.5,7,5", "set path.hash.mode 1", "set advert.interval 240",
    "set flood.advert.interval 24", "set agc.reset.interval 500", "set flood.max.unscoped 5",
    "set guest.password ", "set guest on", "set rxdelay 3", "set dutycycle 100", "set powersaving off", "region put midwest", "region put mi midwest",
    "region put mi-central mi", "region put mbs mi-central", "region allowf *",
    "region home mbs", "region save"]

THUMB_SETTINGS = ["set radio 910.525,62.5,7,5", "set path.hash.mode 1", "set advert.interval 240",
    "set flood.advert.interval 24", "set agc.reset.interval 500", "set flood.max.unscoped 5",
    "set guest.password ", "set guest on", "set rxdelay 3.5", "set dutycycle 100", "set loop.detect moderate", "set int.thresh 8",
    "set powersaving on", "region put midwest", "region put mi midwest", "region put mi-central mi", "region put thumb mi-central",
    "region allowf *", "region home thumb", "region save", "region default mi"]

def code():
    compile(read("site/update.py"), "update.py", "exec")
    page = read("site/index.html")
    script = re.search(r'<script type="module">(.*?)</script>', page, re.S)
    need(script, "page script is missing")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "page.mjs")
        with open(path, "w", encoding="utf-8") as f: f.write(script.group(1))
        need(subprocess.run(["node", "--check", path]).returncode == 0, "page script has an error")
    found = re.search(r"const SETTINGS=(\[.*?\]);", page, re.S)
    need(found and json.loads(found.group(1)) == SETTINGS, "MBS settings differ from the expected list")
    found = re.search(r"const THUMB_SETTINGS=(\[.*?\]);", page, re.S)
    need(found and json.loads(found.group(1)) == THUMB_SETTINGS, "Thumb Mesh settings differ from the expected list")
    need('id="agree"' in page and "Use at your own risk" in page, "risk notice is missing")
    need("if(!agreed()) return;" in page, "risk box no longer guards the buttons")
    need("Credits" in page, "credits are missing")
    need(subprocess.run(["node", "--input-type=module", "--check"], input=read("site/dfu.js"), text=True).returncode == 0, "dfu.js has an error")
    need("Rastislav Vysoky" in read("site/dfu.js"), "dfu.js lost its credit")
    tools = page[page.index("async function check()"):page.index("for(const [id,fn]")]
    need("prv.key" not in tools, "the settings checker must never change the identity key")
    need("prv" not in "".join(re.findall(r"log\((.*)\);", page)), "a private key must not go to Messages")
    reader = page[page.index("async function readBackup("):page.index("async function offerBackup(")]
    need(reader.count("log(") == 1 and "cmd(" not in reader, "the backup must not put secrets in Messages")
    delays = re.search(r'<select id="delay">(.*?)</select>', page, re.S).group(1)
    need(all(0 <= float(x) <= 2 for v in re.findall(r'value="([^"]*)"', delays) for x in v.split(",")), "the firmware only accepts transmit delays from 0 to 2")
    need(read("site/licenses.txt").count("Permission is hereby granted") >= 3, "licence texts are incomplete")
    need(page.count("set radio 910.525,62.5,7,5") == 3, "companion and repeater radio settings differ")

def data():
    manifest = json.loads(read("site/manifest.json"))
    boards = manifest["boards"]
    need(len(boards) >= 20, f"only {len(boards)} boards in the firmware list")
    for path in boards.values():
        full = os.path.join("site", path)
        need(os.path.isfile(full) and os.path.getsize(full) > 10_000, "missing or tiny firmware file " + path)
    companions = manifest["companions"]
    need(len(companions) >= 20, f"only {len(companions)} companion builds")
    boot = manifest["boot"]
    need(len(boot) >= 10, f"only {len(boot)} boards have a bootloader")
    for path in list(companions.values()) + [b["file"] for b in boot.values()]:
        full = os.path.join("site", path)
        need(os.path.isfile(full) and os.path.getsize(full) > 10_000, "missing or tiny file " + path)
        need(os.path.getsize(full) < 25 * 1024 * 1024, "too big for Cloudflare: " + path)
    dfu = manifest["dfu"]
    need(len(dfu) >= 10, f"only {len(dfu)} USB update packages")
    for path in dfu.values():
        full = os.path.join("site", path)
        need(os.path.isfile(full) and 10_000 < os.path.getsize(full) < 25 * 1024 * 1024, "bad USB package " + path)
    print(f"{len(boards)} repeater builds, {len(companions)} companion builds, {len(boot)} bootloader matches, {len(dfu)} USB packages")
    if os.environ.get("SKIP_NODES"): return
    nodes = json.loads(read("site/nodes.json"))
    need(len(nodes["nodes"]) >= 10, f"only {len(nodes['nodes'])} repeaters in the ID list")
    need(time.time() - nodes["time"] < 3600, "ID list was not refreshed")
    print(f"{len(nodes['nodes'])} repeaters in the ID list")

{"code": code, "data": data}[sys.argv[1]]()
print(sys.argv[1], "checks passed")
