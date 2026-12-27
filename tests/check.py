"""Checks run before anything is published. `check.py code` or `check.py data`."""
import json, os, re, subprocess, sys, tempfile, time

def read(path):
    with open(path, encoding="utf-8") as f: return f.read()

def need(ok, message):
    if not ok: sys.exit("CHECK FAILED: " + message)

# Change these here AND in site/index.html when the group changes its settings.
SETTINGS = ["set radio 910.525,62.5,7,5", "set path.hash.mode 1", "set advert.interval 240",
    "set flood.advert.interval 24", "set agc.reset.interval 500", "set flood.max.unscoped 5",
    "set guest.password ", "set rxdelay 3", "region put midwest", "region put mi midwest",
    "region put mi-central mi", "region put mbs mi-central", "region allowf *",
    "region home mbs", "region save"]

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
    need('id="agree"' in page and "Use at your own risk" in page, "risk notice is missing")
    need("if(!agreed()) return;" in page, "risk box no longer guards the buttons")
    need("Credits" in page, "credits are missing")
    need(read("site/licenses.txt").count("Permission is hereby granted") == 2, "licence texts are incomplete")

def data():
    manifest = json.loads(read("site/manifest.json"))
    boards = manifest["boards"]
    need(len(boards) >= 20, f"only {len(boards)} boards in the firmware list")
    for path in boards.values():
        full = os.path.join("site", path)
        need(os.path.isfile(full) and os.path.getsize(full) > 10_000, "missing or tiny firmware file " + path)
    nodes = json.loads(read("site/nodes.json"))
    need(len(nodes["nodes"]) >= 10, f"only {len(nodes['nodes'])} repeaters in the ID list")
    need(time.time() - nodes["time"] < 3600, "ID list was not refreshed")
    print(f"{len(boards)} boards, {len(nodes['nodes'])} repeaters")

{"code": code, "data": data}[sys.argv[1]]()
print(sys.argv[1], "checks passed")
