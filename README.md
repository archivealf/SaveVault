# Save Vault 3.0 — full story-save editor

**Unofficial modified source version. Not made, checked or supported by NotHGM.**

Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)

GPL-3.0 with the additional terms in NOTICE. Upstream code and third-party notices are retained. See LICENSE, NOTICE, CREDITS.md and UPSTREAM-README.md. Support the original project at https://savegarage.dev/support if desired.

## Meridian workspace redesign

The story editor and archive now share a distinct compact top-level workflow header, an editor-only navigation panel, dark navy and teal defaults, and a responsive archive command bar. Existing specialized editor renderers, accessibility settings, account authorisation and console transport logic are retained. The required copyright attribution stays in the README, application footer and Credits view.

## 2.1 workspace redesign

- Fixed navigation rail with console transfer steps, snapshot library and every editor module.
- Compact status and settings toolbar, real keyboard navigation and a responsive mobile rail.
- Redesigned overview cards, input controls, editor surfaces and matching archive interface.
- New slate-and-blue default theme, retaining the original theme and accessibility choices.
- All archive/console engine files are unchanged from 2.0. New chrome labels may remain English in other locales.

## 2.2 performance and startup update

- Dedicated Performance section in Car Editor Studio, including engine, forced induction and suspension controls.
- First-launch dependency installation and verification in a local virtual environment.
- Existing garage backend and console workflows retained.

## 3.0 comparison and batch editing

Open **Snapshot Vault** from the main editor.

- **Compare saves:** choose any two archived revisions, inspect per-file SHA-256 and size, view changed bytes in paginated side-by-side hexadecimal, or compare supported JSAV field positions within matching scopes. Hex comparison is byte-position based, not an insertion-aware diff. Matching decoded field paths are not proof of matching item identity.
- **Batch edit:** choose 2–8 slots with the same platform, profile alias and game build. Load the supported fields and enter an independent value for one field in each selected slot. Review the proposed changes and commit. The whole batch is atomic; stale revisions, unsupported fields or invalid values cause the entire batch to roll back. Each original snapshot remains in history. Raw numeric field meanings may be unknown; use the full editor for named gameplay actions and linked stat updates.
- **Launcher repair:** Windows shared paths use pushd; the launcher checks the virtual environment's config, executable and actual interpreter prefix, moves an incomplete environment aside, installs packages locally and verifies imports. Use `python launch.py --check-dependencies` to prepare/check dependencies without starting the app.

These new tools work on local archives; they do not perform console uploads or add cross-platform conversion. Existing upstream console workflows and garage modules remain unchanged.

### Feature research

- [ViceHex](https://github.com/spk-c/ViceHex): documents offline multi-save editing and file comparison. These inspired the new independently implemented compare and batch workflows; its preview conversion codec was not ported.
- [LeonidaSaveEditor](https://github.com/Stenda-Group/LeonidaSaveEditor): documents money, stats, inventory, weapons/parts and garage editing. Save Vault 2.2 already has these categories.
- [Vice City Studio](https://github.com/DVS-code/Vice-City-Studio/blob/main/savetool/README.md): documents an editor based on Save Garage with wardrobe, weapons and vehicle recipes. These overlap the existing full editor.

No new third-party code from these three repositories is included. Their documented workflows were compared against the 2.2 code and the new features were implemented in the existing Vault bridge.

## Start the app

Requires Windows 10/11 or macOS/Linux, Python 3.10+ and curl. Windows is required for the Xbox cloud workflow.

1. Extract this archive to a writable folder.
2. On Windows, run `Start-Windows.bat`. On Mac, run `Start-Mac.command` (or open Terminal in this folder and use `python3 launch.py`). On Linux, run `./Start-Linux.sh`.
3. On the first launch it creates an isolated Python environment on the local disk and installs and verifies cryptography and psutil. An internet connection is needed for that installation. The launcher opens an authenticated, loopback-only browser session. Keep the terminal open.
4. Pick the console or open an accessible local save through the editor. The **Snapshot Vault** link opens the existing Save Vault workspace in the same session.
5. Stop the service with Ctrl+C when finished.

This is a source package, not a signed Windows or Mac installer. The fork keeps its console workspace separately at `~/.save-vault/console-editor`. It reuses the previous Save Vault database at `~/.save-vault/vault.sqlite3` (v1.0/v1.1 archives and snapshots remain separate from any live console operation). Avoid running two versions against a live console at the same time.

## What the inherited engine includes

The entire upstream story editor and compatible-platform modules retain their original functionality, including cash and bank balances, weapons and ammunition, tools and consumables, garments and wardrobe, saved outfits, character changes, vehicles and garage configuration, player stats and skills, story/checklist, collectibles, challenges, missions, progress export, map-based options, and the upstream recovery and backup flows. Experimental features and game-build/platform restrictions are not removed.

| Workflow | Requirements | Status |
|---|---|---|
| PlayStation 5 | Same local network, stock PS5's Data Transfer, GarlicSaves account/device authorization or upstream-supported personal crypto worker | Original transfer and encryption client code included. Requires the external service/worker to be available. |
| Xbox Series X/S | Windows 10/11 x64, Xbox app signed in to your own account, upstream supported save key file and cloud workflow | Original download, edit and send-back implementation included. Experimental and Windows-only; no direct physical USB connection. |
| Local saves | An accessible file or folder supported by the upstream engine | Full upstream local editor, plus the independent Vault archive. |

Do not delete console saves in advance. Use the upstream UI's preparation/backup checks and restore workflow. On Xbox, close the game and allow normal synchronization before requesting a download or a send. Neither console has been connected in this build environment, and no real save was transferred or written during testing. Do not treat a successful local/synthetic test as a real console round-trip.

### External dependencies and source-build restrictions

The original PS5 workflow needs external save crypto; this fork does not supply it, impersonate an official release, or override service authorization. The Xbox workflow needs Windows and its existing account sign-in, so the Mac version cannot send to Xbox (use a real supported Windows installation; VM compatibility has not been verified). Xbox cloud replacement is not a Microsoft-supported feature and can stop working.

Official-release-only hosted 3D assets, backup relay/service and community-pool features are subject to the upstream's own grants, tokens and policies. This modified source build has **no official release token** and does not bypass those controls. It is not a promise of parity with those hosted features. Save Vault uses an original folded shield monogram. The bundled character art, in-game captures and catalogue pictures are separate from the code licence. See [image credits](ui/art/CREDITS.md) before redistributing images. The named editing controls and the locally rendered editor data remain available. The original project's asset attribution files are retained for source traceability.

## Snapshot Vault — integrated from version 1.1

- **Capture open save:** select a decrypted story save opened in the full editor. Save existing edits in the full editor first, then capture. This creates an independently stored, verified copy of the saved plaintext bytes, never sends anything to a console.
- **Open full editor:** select an archive snapshot and a plaintext story file. This opens a separate working copy; the original remains immutable. If a standalone file is already open in the full editor, close it first.
- **Copy, exchange, branch, import/export and restore:** all the previous Vault functions work on offline snapshots with SHA-256 deduplication and SQLite transactions. Copy/exchange requires matching platform, game build and personal profile labels.
- **Export:** local snapshots are not native console-ready containers. For console restoration or transfer, use the full editor's explicit upstream preparation, sign-in and send controls.

## Source and verification

Upstream: NotHGM/save-garage, main source archive commit `60c7546279557b72b93d5385a8674f98139f04a2` (upstream app version 1.66.0). The source archive SHA-256 was `5f7b83d665da9662706a2782d2a7dd6c94147570eb03e84e0ba2e468414c95ad`. The archive's ZIP integrity test passed. This fork adds a separate branded UI, session launcher, authenticated archive routes and the previous Vault's snapshot database. No upstream Xbox/PS5 security or sign-in flow was replaced. Upstream build scripts and documents are kept for source reference; use the new launchers rather than running the original project's installer-generation scripts.

Read TEST-RESULTS.txt for actual automated checks and limits.

Run tests in the virtual environment with pytest installed:

```sh
python3 -m pytest tests/test_money_cash.py tests/test_xboxsave.py tests/test_xbox_cloud.py tests/test_api_guards.py tests/test_savevault_bridge.py -q
```
