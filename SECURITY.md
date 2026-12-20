# Security

## Reporting a problem

Please don't open a public issue for a security problem. Report it privately, by email to george@hgmartist.net.

Say what you found, which version, and how to reproduce it. You'll get an answer, and a fix goes into the next release
with credit if you want it.

## What counts

Save Garage runs on your own computer, and the PS5 talks to it over your home network. A security problem is, for
example:

- a way for another device on the network to reach the app's pages, its files or the saves it holds;
- an update that installs without a valid signature (releases are signed, and the app checks `SHA256SUMS.txt.sig`);
- the app sending a save, an account ID or a sign-in anywhere it shouldn't;
- a crafted save or zip that makes the app write outside its own folders.

## Versions

Only the latest release gets security fixes. Save Garage 1.31.0 and later install updates by themselves.

## Downloads

Download Save Garage only from [savegarage.dev](https://savegarage.dev) or the
[releases on this repository](https://github.com/NotHGM/save-garage/releases). Fake "GTA 6" tools spread malware; the
site's [Safety page](https://savegarage.dev/safety) shows how to check a download.
