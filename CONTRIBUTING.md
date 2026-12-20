# Contributing to Save Garage

Thanks for wanting to help. Save Garage is a free, open-source save editor for GTA VI story mode, and it gets better
because players report what works, what doesn't, and send fixes.

A pull request changes saves that people care about, on a console they can't easily repair. So the rules below are
strict. They are short, and every one of them is checked.

## Nobody here will ask you to run a command

- Save Garage and its maintainers **never** ask anyone to paste a command into PowerShell, Terminal, the Run box or a
  browser, or to download a "fix" from a link in a comment.
- Comments like that have been posted on our issues recently. They are malware. Don't run them. Report the comment and
  we'll delete it.
- Download Save Garage only from [savegarage.dev](https://savegarage.dev) or the
  [releases on this repository](https://github.com/NotHGM/save-garage/releases).

## Reporting a problem or asking for a feature

- Use the [issue forms](https://github.com/NotHGM/save-garage/issues/new/choose). They ask for the version, how you
  run Save Garage, where the save is from and which step went wrong, which is usually enough to find the cause.
- Check the [troubleshooting guide](https://savegarage.dev/guide#troubleshooting) first. It covers every error message
  the app shows.
- **Never attach a save file or a backup.** A GTA VI save holds your PlayStation account ID. If a save is needed, it
  will be asked for privately. Hide account names in screenshots.
- A security problem goes through [SECURITY.md](SECURITY.md), not a public issue.

## Pull requests

### Keep it small and on one topic

- **One topic per pull request.** Larger changes are easier to agree on in an issue first.
- **Keep it small.** A small change gets read and merged. A large one waits.
- **No unrelated changes.** No reformatting, renaming, reordering or "while I was here" fixes. Send those separately.
- **Story mode only.** Nothing for GTA Online, trophies or PSN data.
- **Edits that match what the game writes.** Save Garage changes a save the way the game itself would. A change that
  writes rows or values no game-written save has needs evidence from real saves, and is offered as experimental until
  it has been loaded on a console.
- **Don't change evidence notes or test results.** Notes in the code that say what was seen on a real save or a
  console, and the expected values in tests, are evidence. Don't edit them to make your change pass. If you think one
  is wrong, open an issue and show what you found.
- **No prebuilt binaries.** No `.exe`, `.dll`, `.so`, `.dylib`, installers, zips or minified bundles. Send source only.
  Releases are built and signed by the maintainer.
- **Never ask users to run scripts or commands.** Not in the code, the page, the docs, the description or a comment. If
  a change only works when someone runs something by hand, it isn't ready.
- **No save files, backups, account names or IDs** in the code, tests, screenshots or the description.
- **Text in the page:** English is enough. The 14 translations can be left to the maintainer.
- **Code from other projects:** say where it comes from and under which licence, so its notice can be kept.

### Testing is required

Every pull request says exactly what was tested and how. The template has a place for each of these.

1. **The full test suite.** Run all of it, from the repository root:

   ```
   python3 -m pytest tests -q
   ```

   (or `cd tests && python3 -m unittest discover -s .`). Paste the command and the last line of the output, with the
   pass count. Everything must pass. A fix or a new feature comes with a test that fails without your change.
2. **`node --check` on every UI file you changed**, for example `node --check ui/app.js`. List the files.
3. **A real console test for anything that changes what's written to a save.** Load the edited save on a PS5 or an
   Xbox and say:
   - the console, its system software and the game version;
   - the save before: what the game showed for the thing you changed;
   - what you did in Save Garage;
   - the save after: what you saw in the game once it loaded.

   Screenshots or a short clip from the console help a lot. Never attach the save itself.

   If you couldn't test it on a console, write **"Not tested on a console"** plainly. That's allowed. The change then
   stays experimental, and it may wait until someone has loaded it on a console.
4. **Screenshots for any change to the page**, before and after.

"Tested on a PS5" with nothing to show for it counts as not tested on a console. Pull requests that are untested, or
only partly tested without saying which parts, are closed.

### Say which AI tools you used

Using AI tools is allowed. Hiding it isn't. Every pull request fills in the AI section of the template:

- whether AI tools were used: **none, some, most or all** of the change;
- which tools and models, for example Claude Code with the model it ran, Cursor with its model, GitHub Copilot, or
  ChatGPT with the model;
- which parts they wrote: the code, the tests, the description, or which files;
- a confirmation that a human read, understood and tested every line.

You are responsible for every line you send, whoever or whatever wrote it.

**Disclosures are checked.** A pull request with undisclosed or misstated AI use is closed, and anyone who does it
again can't contribute again.

### What gets a pull request closed

- No test results, or tests that weren't run in full.
- A console test claimed with no evidence.
- The AI section missing, or not true.
- More than one topic, or unrelated changes mixed in.
- Edited evidence notes or test results.
- Prebuilt binaries.
- Asking users to run scripts or commands.
- Save files, backups, account names or IDs.

## Running it from source

- Windows: `scripts\run_from_source.bat`
- macOS and Linux: `scripts/run_from_source.sh`

See the README for what each needs.

## Credit

Everyone whose pull request, report or research goes into a release is named in the release notes, and contributors are
listed in [CREDITS.md](CREDITS.md) and the app's Credits view.

## Licence

Save Garage is released under the GNU GPL v3 with the additional terms in [NOTICE](NOTICE). By sending a pull request,
you agree that your contribution is released under the same terms.
