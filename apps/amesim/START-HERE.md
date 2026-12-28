Amesim 2604 for Mac
Internal pilot • Apple silicon • Version 1.0.0

BEFORE YOU START

Use only with an authorized Siemens installation and your own license reservation.
You need macOS 14 or later with working Rosetta 2 and Apple Command Line Tools.
Allow at least 38 GiB of free space after downloading this disk image. Plug in
your Mac. A full setup can take several minutes. Leave the image mounted.

This pilot has a local signature and has not been notarized by Apple. Verify the
SHA-256 supplied by the maintainer. If your Mac blocks setup, ask IT to review it.
Keep Gatekeeper and your organization's security policies enabled.

INSTALL

1. Open Install Amesim directly from this disk image.
2. Check the two license addresses. The offline edition includes the installer
   and runtime files. The small edition asks you for the original Windows ZIP,
   the floating server (port@hostname) and the HTTPS License Desk page. The
   small edition also retrieves about 270 MB of pinned runtime files from GitHub.
3. When Siemens Install opens, choose your privacy preferences. At its main
   screen exit Siemens Install. The Mac setup assistant then shows the terms.
   Read them and proceed only if authorized to accept them.
4. If Siemens returns code 3, open the log and review the script warnings.
   Stop and contact the maintainer if unsure. Continuing runs the full 88-item
   verification, then compiles and runs a small test using the bundled tools.
5. On success, choose Show in Finder. Eject this disk image.

USE AMESIM

Open your home folder in Finder with Command + Shift + H. Go to Applications,
then open amesim-mac. Keep the separate Sikarugir folder in place.

Choose Open License Desk. Book a seat with the Windows login matching your
Mac account. Wait for the booking to show Ready. Stay connected to the
approved license network. Open amesim-mac again and choose Launch with my
reservation. Setup and the launcher never book on your behalf.

Press Control + O in Amesim. Open C:\Models\SpringDemo.ame for a stock example.
Use Save As for your own work. Show Models in Finder opens the Mac folder.
Exit normally, check that the seat returned, then release your reservation.

IF SETUP STOPS

Reopen the same installer to resume a recorded checkpoint. Existing apps and
unexpected installations are preserved. Avoid deleting folders or copying an
installed Wine environment to another machine. Keep local logs and models private.
If you need help, report the step, macOS version and redacted error.

Five vendor examples passed on one pilot Mac. Production decisions still need
an approved Windows comparison and engineering review.
