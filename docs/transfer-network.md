# The PS5 reconnects without starting the upload

If the command connection opens repeatedly but no data connection arrives on TCP port 1005, check that the computer and PS5 are on the same home network and that client isolation is disabled. Guest Wi-Fi may isolate devices. IPv6 must be enabled on the adapter connected to the console.

On a trusted Windows home network using the Private profile, a firewall rule can allow Save Garage to receive the PS5's connections from the local subnet: its control connection on TCP port 1004 and its data on TCP port 1005. If Windows Firewall is blocking this connection, go to the Pair step and choose **Allow Save Garage through Windows Firewall** (it shows when the rules are missing): Windows asks for your permission, then Save Garage adds the rules. Or add them by hand in Windows Security, as below. Save Garage never asks you to paste a command into PowerShell or a terminal on Windows or macOS (GitHub #345).

Since 1.52.0, on Windows, the Pair step reads Windows Firewall's inbound rules (read only) and, when TCP 1004-1005 or UDP 1006 isn't allowed for Save Garage on the Private profile, offers **Allow Save Garage through Windows Firewall** (experimental). Only when clicked, it runs `netsh advfirewall firewall add rule` for both rules (`Save Garage PS5 TCP 1004-1005` and `Save Garage PS5 UDP 1006`, program Save Garage's own Python or executable, profile Private, remote addresses on the local subnet) in one elevated `netsh -f` run, through PowerShell's `Start-Process -Verb RunAs`, so Windows shows its UAC prompt. It also says when the network profile is Public and when Windows Security Center lists another firewall (Avast, Norton and others).

Since 1.53.0, when an enabled inbound Block rule covers those ports (on the Private profile, or on the profile a network uses now, so a Public network's block rules count while it is Public), the Pair step names each one as wf.msc shows it, with its program, ports, profile, group and where it comes from. Such a rule is often a broad one (program Any, from a security suite, a VPN, a game or group policy), so wf.msc lists nothing under Python. To turn one off by hand: Windows+R, `wf.msc`, Inbound Rules, find the rule by its name, right-click it, Disable Rule. The button **Turn off these block rules** does the same for the rules this computer controls, only when clicked: one elevated PowerShell run (UAC prompt) of `Disable-NetFirewallRule` for exactly those rules, matched by their unique Name in the persistent store. It never deletes a rule, and it leaves group-policy and MDM rules alone, saying an administrator controls them. On a Public network the player can also choose **Also allow Save Garage on Public networks** (off by default), which adds `Save Garage PS5 TCP 1004-1005 Public` and `Save Garage PS5 UDP 1006 Public` (profile Public, local subnet only). For a third-party firewall Windows Security Center lists (Avast, AVG, Norton, McAfee, Bitdefender, ESET, Kaspersky, Comodo, ZoneAlarm), the card says where in it to allow Save Garage's python.exe.

Since 1.56.0, when **Allow Save Garage through Windows Firewall** can't add the rules, the card says why and what to do (`winfirewall.allow` returns a `reason`; until GitHub #345 it also returned `manual`, a PowerShell command the card showed, which is gone: the card shows the steps in clicks):

| Reason | What happened | What the card says |
|---|---|---|
| `timeout` | The UAC prompt was left open for 5 minutes | Choose the button again and answer Yes; the prompt can open behind other windows |
| `elevation` | `Start-Process -Verb RunAs` itself failed (not a No): an account that can't become administrator, or elevation turned off | Use an administrator account or ask the administrator, or add the rules by hand |
| `policy` | `AllowLocalFirewallRules` is False on the Private profile in the active store: group policy, Intune or Defender for Business makes Windows ignore local rules | Ask the administrator to allow TCP 1004-1005 and UDP 1006, or use another computer |
| `service` | The Windows Defender Firewall service (`mpssvc`) isn't running | services.msc, Windows Defender Firewall, Automatic, Start |
| `third_party` | netsh failed, or the rules didn't appear, and Windows Security Center lists another firewall | Allow Save Garage in that firewall (the vendor's menu path) |
| `netsh` / `missing` | netsh ran elevated and failed, or said yes but the rules aren't there | Add the rules by hand |
| `blocked` | The rules were added, but a block rule still wins | Turn off the block rule shown |
| `powershell`, `folder`, `path`, `unchecked` | PowerShell couldn't start, the data folder couldn't be written, the program path has a `"`, or the status couldn't be read | Add the rules by hand, or move the folder |

By hand, in clicks: Windows Security, Firewall & network protection, Allow an app through firewall, Change settings, Allow another app, Browse to Save Garage's `python.exe` (the card shows its path; it is in the `app\python` folder inside the folder Save Garage is installed in), Add, tick Private, OK. To set the network to Private: Settings, Network & internet, Wi-Fi or Ethernet, your network, Network profile type: Private.

Turn on **Network discovery** and **File and printer sharing** for that network too: Settings, Network & internet, Advanced network settings, Advanced sharing settings, then both switches under Private networks (Windows 10: Control Panel, Network and Sharing Center, Change advanced sharing settings). A player whose PS5 never listed Save Garage, even on a phone hotspot, found it was "cause i didnt have sharing on" (Discord, 1.59.5). Since 1.60.0 the Pair step's check reads whether Network discovery is on for private networks from the same inbound rules it already reads (each rule's Group, which is the same in every language; read only, no administrator rights) and shows **Network discovery is off for private networks** when it isn't.

Keep Save Garage open, then search again on the console. A line containing `[data] connection from` in the transfer log indicates that the connection reached the data listener.

# Pairing on a Mac: the PS5 doesn't find Save Garage (CE-112025-1)

Pairing needs the PS5's search (UDP 1006, a broadcast) and its connection (TCP 1004) to reach Save Garage. On macOS two settings can stop them:

1. **Firewall**: System Settings, Network, Firewall (macOS 12 and older: System Preferences, Security & Privacy, Firewall). If it is on, click Options, turn off **Block all incoming connections**, and set Save Garage (the desktop app) or Python (the zip, which runs Save Garage's Python from Terminal) to **Allow incoming connections**; add it with **+** if it isn't listed. Answering Deny to macOS's "accept incoming network connections?" question puts it in that list as blocked.
2. **Local Network** (macOS 15 and later): System Settings, Privacy & Security, Local Network. Turn on Save Garage, or Terminal for the zip. Without it Save Garage can't answer the PS5 on the local network.

Close Save Garage and open it again after changing either. Some Wi-Fi networks don't pass the PS5's broadcast on to a Mac: a cable, or both on a phone's hotspot, is a quick test.

# CE-112025-1 when pairing, on any computer

What helped players (7 Dec 2026), in order: click **Start pairing** first and open Data Transfer on the PS5 within 5 minutes (back out and open it again if the PS5 already shows the error); let Save Garage through this computer's firewall; on Windows, turn on Network discovery and File and printer sharing (Settings, Network & internet, Advanced network settings, Advanced sharing settings, under Private networks; added 1.60.0); use the home network, not guest, school, college or hotel Wi-Fi, which keep devices apart (client isolation or AP isolation); test with both on a phone's hotspot (pairing only has to work once); and pair again from the start (Forget pairing, restart the PS5 and Save Garage).

Since 1.56.0 the pairing log says `PS5 search received; Save Garage Pairing answered.` the first time the PS5's search reaches Save Garage, and a pairing that times out says in its details whether it did (`the PS5's search reached this computer` or `no search from the PS5 reached this computer`). No search: the broadcast is stopped by a firewall (UDP 1006), the Mac's settings above, or a network that keeps devices apart. A search but no pairing: the PS5's connection on TCP 1004 is stopped, nearly always by a firewall or a security suite.

To remove the rules: press Windows+R, type `wf.msc` and press Enter. Click Inbound Rules, then right-click each rule whose name starts with `Save Garage PS5` and pick Delete. A rule added in Allow an app through firewall is removed there: Change settings, pick it, Remove.

The rule in versions before 1.37.2 covered TCP 1005 only (`Save Garage PS5 data TCP 1005`); it is removed the same way.

# The PS5 shows a network error as soon as Save Garage is picked

Some PS5s (so far hardware-3 consoles on system software 14.23, such as the PS5 Pro and Slim) ask to get the save over IPv6. Save Garage then gives them the computer's link-local IPv6 address for the data, which some home networks, often on Wi-Fi, don't carry. Versions before 1.31.0 gave every PS5 the IPv4 answer instead. To try that, turn on **Send over IPv4** on the Send back step (Experimental). Show details lists how far the PS5 got: that it searched for Save Garage, its control connection, which answer it got, and its data connection.

# "This transfer needs IPv6 on the local network"

The PS5 asked for the newer kind of answer, with its data over IPv6, and the network adapter this computer uses for the PS5 has no IPv6 address. Show details then reads "The PS5 asked for the newer kind of answer: its data comes over IPv6." Do one of these, then search again on the PS5 and pick Save Garage:

1. Turn on IPv6 for the adapter the page names. On Windows: press Win + R, open `ncpa.cpl`, open that adapter's properties and tick Internet Protocol Version 6 (TCP/IPv6). On a Mac: System Settings, Network, the connection, Details, TCP/IP, and set Configure IPv6 to Automatically or Link-local only. On Linux: set the connection's IPv6 to automatic or link-local.
2. Or switch on **Send over IPv4, the way older versions did** (Experimental). It is on the Send back step, under the numbered steps and above **Send save to PS5**. The page's message has a button that switches it on and starts the send-back again.

# Send-back on PS5 system software 14.40 never completes (issue #126)

On one PS5 on 14.40.00.05 the console opens the data connection, downloads the transfer catalogue (`0xb2`, file type 1), then sends `0x92` (Echo) with `body=4000000` and nothing else. Save Garage echoes what the console sends on `0x92`, as the earlier firmware expects, so it waits for those 4,000,000 bytes until the socket's 310 s timeout, and the console reports NW-102232-0. The console never asks for a save file (`0xb2` with file type 2), so pushing save bytes as the Echo's answer, as tried in the issue, isn't a send-back the console accepts, and its final header is refused.

Since 1.52.0 Show details has the Echo's lines: the size and flags the console asked for, and how many bytes came in how many records before it stopped (or that nothing came). Each record is now read at its own sequence number.

What is still needed to change the behaviour safely (older consoles need the Echo as it is):

1. A timestamped log from 1.52.0 of a failed send-back on 14.40, with Show details copied in full: the `echo request` line with its flags, and the `echo stopped` line.
2. A download (PS5 to PC) log from the same console, which shows how this firmware sends records.
3. The system software of a console where send-back works, for comparison.
4. Please don't try workarounds that cut the body short or change the GFP5 framing on a console whose only copy of the save is on the PC.
