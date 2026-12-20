# Code signing

Save Garage is maintained by one person, NotHGM, who holds the signing and release keys and has multi factor
authentication on the GitHub account and the release infrastructure.

## Status

Save Garage has applied to the [SignPath Foundation](https://signpath.org/) free code signing programme for open
source projects. Approval is pending. Until it is approved and turned on, the Windows installer and app are not
Authenticode signed, so Windows SmartScreen may warn the first time you run them. This document describes how signing
works once it is live, and the integrity checks that already protect every release today.

## How Windows signing will work

When SignPath approval is granted, the Windows app and installer are signed by a trusted build that runs entirely on
GitHub hosted runners:

1. A maintainer starts the `Windows release` workflow (`.github/workflows/windows-release.yml`) by hand
   (`workflow_dispatch`). The workflow always builds the exact commit it was started on. It never accepts an outside
   reference, so no arbitrary code can be fed into a signed build.
2. The workflow builds the unsigned `Save Garage.exe` and the installer, and checks that the built version matches
   `engine/app.py`.
3. The first party `Save Garage.exe` is submitted to SignPath for signing under a policy that requires a maintainer to
   approve each signing request. The installer is then repackaged around the signed exe and submitted in turn.
4. Third party binaries are never re-signed. `WebView2Loader.dll` keeps its Microsoft signature and the bundled
   `python*.dll` files keep their Python Software Foundation signatures.
5. The signed files are verified with `signtool verify /pa` before they can be published. If signing or verification
   fails, the run fails and nothing is published: the release stops rather than shipping an unsigned file as if it were
   signed.

Signing is held behind a repository variable that is off until approval, so an unsigned artifact can never be mistaken
for a signed one.

## What already protects every release

Signing on Windows is an extra layer on top of the integrity checks Save Garage has shipped with since version 1.30.0,
which are independent of any certificate authority:

- Every release carries a `SHA256SUMS.txt` that lists each file and its SHA-256.
- `SHA256SUMS.txt` is signed with the project's Ed25519 release key into `SHA256SUMS.txt.sig`. The private key is held
  only by the maintainer and never leaves that machine.
- The matching public key is pinned inside the app, in `engine/updater.py`. The in app updater downloads a new release
  only after it has checked the Ed25519 signature with that pinned key and confirmed every file in the signed list
  carries the one new version. An update that does not verify is refused.

This means an attacker would have to hold the maintainer's private Ed25519 key to get the app to install a tampered
update, regardless of code signing.

## Reporting

Please report security issues as described in [SECURITY.md](SECURITY.md).
