# MBSmesh flasher

A web page that installs [Keymind Cascade](https://github.com/mikecarper/MeshCore/releases) MeshCore
firmware and applies a mesh group's voluntary settings. **Experimental. Use at your own risk.**

| Page | For | Address |
|---|---|---|
| Main | MBS Mesh (Midland, Bay City, Saginaw) | https://mbsmesh-flasher.saginawsnowman.workers.dev |
| `/thumb` | Thumb Mesh (test page) | https://mbsmesh-flasher.saginawsnowman.workers.dev/thumb |

Needs Chrome or Edge on a computer, and a USB data cable.

Questions or problems? Email [flasher@mbsmesh.com](mailto:flasher@mbsmesh.com).

## What it does

- Flashes repeater and companion firmware (ESP32 from the page; nRF52 over USB or by drag and drop).
- Offers the OTAFIX bootloader for nRF52 boards.
- Sets radio, region and routing settings, name and location.
- Checks a repeater's new ID against known nearby repeaters.
- Can put an existing private key on a repeater, to keep its identity after an erase or on a new board.
- Offers a backup file at the end of setup, with the private key, password or PIN, and the settings read back
  from the board. **Keep that file private.** It is made in the browser and isn't uploaded. Companion backups don't
  include contacts, channels or messages. The settings it reads are the `BACKUP` lists in `site/index.html`.
- Checks or changes the settings on a board that is already running. It never changes the identity key there.

## Settings applied to repeaters

**These are the MBS group's voluntary choices. Check each one if you make your own copy.**

| Command | What it does |
|---|---|
| `set radio 910.525,62.5,7,5` | Frequency, bandwidth, spreading factor, coding rate |
| `set dutycycle 100` | **No transmit time limit** (firmware default is 50%). Check your local rules |
| `set powersaving off` | **Device stays awake.** Uses more battery |
| `set radio.fem.rxgain off` | **Receive amplifier off**, on boards that have one. Less receive sensitivity |
| `set agc.reset.interval 500` | Resets the receiver's gain control every 500 seconds |
| `set battery.alert on mbs` | **Low-battery warnings to `#repeaters`** (`thumb` region on `/thumb`) |
| `set flood.max.unscoped 5` | Messages with no region stop after 5 hops |
| `set path.hash.mode 1` | 2-byte path IDs; repeaters on the route need firmware 1.14 or newer |
| `set advert.interval 240`, `set flood.advert.interval 24` | How often the repeater announces itself (minutes, hours) |
| `set rxdelay 3` | Receive processing delay |
| `set guest.password` (blank), `set guest on` | **Anyone can log in as a guest without a password** to read status and basic telemetry. Guests can't change settings |
| `region ...` | midwest → mi → mi-central → mbs (`thumb` on `/thumb`), home region `mbs` |

`/thumb` has its own list, `THUMB_SETTINGS`. It differs from the table in these: `set rxdelay 3.5`,
`set loop.detect moderate`, `set int.thresh 8`, **`set powersaving on`**, `region default mi`, a standard timing of
`txdelay 1.5` and `direct.txdelay 0.8`, and `set tx 22`. Boards that ship below 22 keep their own power, because
most of them have an amplifier that 22 could overdrive.

Transmit delays depend on the site type picked on the page. The firmware also limits `#wardriving`
relaying to 3 hops by default; the flasher does not change that.

## How it stays up to date

GitHub Actions runs `.github/workflows/publish.yml` every 6 hours and on every push to `main`.
Each run downloads the newest firmware, bootloaders and node lists, checks them, and publishes to
Cloudflare. If a check fails, nothing is published and the previous version stays live.
**Nothing needs doing for a normal firmware release.**

Look after these:

- **Failed runs.** GitHub emails you. Open the Actions tab and read the red step. Setting up a
  repeater is refused once the ID list is more than a day old, so fix failures within a day.
- **Quiet repositories.** GitHub switches off scheduled runs in a public repository after 60 days
  with no activity. Re-enable the workflow in the Actions tab, or push any small change.
- **Warnings.** A node source that doesn't answer is only a warning; the page tells the user which one was skipped.
- **Cloudflare token.** If it expires or is revoked, make a new one and replace the secret.
- **New firmware behaviour.** A new release can change a command. After a big release, flash one test
  board and run "Check this board".
- **New boards.** They appear by themselves. Add reset-button wording to `RESET` in `site/index.html` if needed.

## Changing settings or wording

1. Work on the `next` branch. A push there publishes a test copy to `mbsmesh-flasher-dev` and leaves the live
   pages alone. In your own fork, change that name in `.github/workflows/preview.yml` and `site/index.html`.
2. Settings are the `SETTINGS` and `THUMB_SETTINGS` lists in `site/index.html`. Change the matching list in `tests/check.py`
   too, or the check will stop the publish. The radio line also appears in `setupCompanion` in the page.
3. Run `python3 tests/check.py code`.
4. Merge `next` into `main` to publish.

## Make your own copy

1. **Fork** this repository, then open the **Actions** tab and enable workflows (forks start with them off).
2. Create a free [Cloudflare](https://dash.cloudflare.com) account. Make an API token from the
   **Edit Cloudflare Workers** template, and note your Account ID.
3. In your fork: **Settings → Secrets and variables → Actions**, add `CLOUDFLARE_API_TOKEN` and
   `CLOUDFLARE_ACCOUNT_ID`. `MESHMAPPER_API_KEY` is optional. Never put keys in a file or a chat.
4. Edit these:

   | File | Change |
   |---|---|
   | `wrangler.jsonc` | `name`, which sets your web address |
   | `site/index.html` | `SETTINGS`, `DOMAIN`, the radio line in `setupCompanion`, region names in `regionsWrong`, map start point, titles, About text, disclaimer, contact email, links |
   | `tests/check.py` | The same settings |
   | `site/update.py` | `CENTER`, `RADIUS_KM`, `MESHMAPPER`, and the node sources in `nodes()` |
   | `site/logo.png`, `site/favicon.png` | Your artwork |

5. **Ask before using another group's node list.** Remove the Thumb Mesh source and its credit
   unless they have agreed to your use. The MBS logo belongs to MBS Mesh.
6. Commit to `main`. The first publish takes several minutes; your address is shown at the end of the run.

If your group only differs by a few settings, you may not need a fork: see `THUMB` in `site/index.html`
for how one copy serves two groups.

## Try it on your computer

```
SKIP_NODES=1 python3 site/update.py     # downloads firmware into site/
cd site && python3 -m http.server 8000  # then open http://localhost:8000
```

Without the node step there is no ID list, so repeater setup won't run locally.
To include it, leave out `SKIP_NODES=1`.

## Files

| File | Purpose |
|---|---|
| `site/index.html` | The whole page and the board commands |
| `site/dfu.js` | USB flashing for nRF52 boards |
| `site/update.py` | Downloads firmware, pictures, bootloaders and node lists |
| `tests/check.py` | Checks that must pass before publishing |

## Licence

The code in this repository is under the [MIT licence](LICENSE). Two things are not covered: the MBS
Mesh logo and artwork (`site/logo.png`, `site/favicon.png`), which belong to MBS Mesh, and the
firmware, bootloaders and pictures the page downloads, which keep their own authors' terms.

## Credits

MeshCore is © Scott Powell / rippleradios.com and contributors. Keymind Cascade builds are published
by mikecarper. The OTAFIX bootloader is by oltaco and mikecarper, building on Adafruit's. USB flashing
and board pictures come from the MeshCore web flasher by Rastislav Vysoky. Node list thanks to
Thumb Mesh. See `site/licenses.txt`.
