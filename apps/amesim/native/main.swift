import AppKit

struct Failure: Error { let text: String }

/// Use the recipient's Apple Command Line Tools interpreter.
func runner(_ tail: [String]) throws -> Process {
    let py = "/usr/bin/python3"
    guard FileManager.default.isExecutableFile(atPath: py) else {
        throw Failure(text: "Ask IT to install Apple Command Line Tools.")
    }
    guard let res = Bundle.main.resourceURL else { throw Failure(text: "The app bundle is incomplete.") }
    let entry = res.appending(path: "bridge/entry.py", directoryHint: .notDirectory).path(percentEncoded: false)
    guard FileManager.default.isReadableFile(atPath: entry) else {
        throw Failure(text: "The bundled runner is missing.")
    }
    let p = Process()
    p.executableURL = URL(fileURLWithPath: py)
    p.arguments = ["-I", "-B", entry] + tail
    p.currentDirectoryURL = res
    p.standardInput = FileHandle.nullDevice
    return p
}

/// --check: no AppKit, no GUI; the runner's status becomes ours.
func check(_ args: [String]) -> Never {
    do {
        let p = try runner(args)
        try p.run()
        p.waitUntilExit()
        exit(p.terminationReason == .exit ? p.terminationStatus : 128 + p.terminationStatus)
    } catch {
        let t = (error as? Failure)?.text ?? "The runner could not be started."
        FileHandle.standardError.write(Data((t + "\n").utf8))
        exit(2)
    }
}

/// Creates a unique, private (0600) log file; never follows symlinks or reuses files.
func openLog() throws -> FileHandle {
    let dir = try FileManager.default
        .url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        .appending(path: "WindowsToMacBridge/amesim-2604/logs", directoryHint: .isDirectory)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true,
                                            attributes: [.posixPermissions: 0o700])
    let name = "launch-\(Int(Date().timeIntervalSince1970))-\(UUID().uuidString).log"
    let path = dir.appending(path: name, directoryHint: .notDirectory).path(percentEncoded: false)
    let fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0o600)
    guard fd >= 0 else { throw Failure(text: "The private launch log could not be created.") }
    return FileHandle(fileDescriptor: fd, closeOnDealloc: true)
}

@MainActor
final class Launcher: NSObject, NSApplicationDelegate {
    private var child: Process?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let bar = NSMenu(), item = NSMenuItem(), sub = NSMenu()
        sub.addItem(withTitle: "Quit Amesim 2604", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = sub
        bar.addItem(item)
        NSApp.mainMenu = bar
        NSApp.activate()

        let a = NSAlert()
        a.messageText = "Amesim 2604"
        a.informativeText = "Book a seat in License Desk. Once it’s ready, reopen this app and launch Amesim.\n\nOpen models from C:\\Models in Amesim. Close Amesim before releasing the seat."
        a.icon = NSApp.applicationIconImage
        a.addButton(withTitle: "Launch with my reservation")
        a.addButton(withTitle: "Open License Desk")
        a.addButton(withTitle: "Show Models in Finder")
        a.addButton(withTitle: "Cancel")
        a.buttons[0].keyEquivalent = ""
        a.buttons[3].keyEquivalent = "\r"   // Cancel is the default button

        switch a.runModal() {
        case .alertFirstButtonReturn: launch()
        case .alertSecondButtonReturn: openDesk()
        case .alertThirdButtonReturn: openModels()
        default: NSApp.terminate(nil)
        }
    }

    private func openModels() {
        let dir = FileManager.default.homeDirectoryForCurrentUser
            .appending(path: "Library/Application Support/WindowsToMacBridge/amesim-2604/Models", directoryHint: .isDirectory)
        if NSWorkspace.shared.open(dir) { NSApp.terminate(nil) }
        else { showError("Launch Amesim once to prepare the Models folder.") }
    }

    private func openDesk() {
        let file = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/WindowsToMacBridge/amesim-2604/desk.txt")
        let page = (try? String(contentsOf: file, encoding: .utf8))?.trimmingCharacters(in:.whitespacesAndNewlines)
            ?? Bundle.main.object(forInfoDictionaryKey: "WMBDeskURL") as? String
        guard let s = page, let url = URL(string: s), url.scheme?.lowercased() == "https", url.host != nil,
              url.user == nil, url.password == nil, url.query == nil, url.fragment == nil else {
            return showError("The License Desk address is not configured in this app.")
        }
        if NSWorkspace.shared.open(url) { NSApp.terminate(nil) }
        else { showError("License Desk could not be opened.") }
    }

    private func launch() {
        do {
            let log = try openLog()
            let p = try runner(["amesim", "launch", "--booked"])
            p.standardOutput = log
            p.standardError = log
            p.terminationHandler = { [weak self] q in
                let ok = q.terminationReason == .exit && q.terminationStatus == 0
                Task { @MainActor in self?.finished(ok) }
            }
            try p.run()
            try? log.close()
            NSApp.setActivationPolicy(.accessory)
            child = p   // the child is never signalled if this app quits
        } catch {
            showError((error as? Failure)?.text ?? "Amesim could not be started.")
        }
    }

    private func finished(_ ok: Bool) {
        if ok { NSApp.terminate(nil) }
        else { showError("Amesim or its launcher reported an error. A private log was saved on this Mac.") }
    }

    private func showError(_ text: String) {
        let a = NSAlert()
        a.alertStyle = .warning
        a.messageText = "Amesim 2604"
        a.informativeText = text
        a.icon = NSApp.applicationIconImage
        a.runModal()
        NSApp.terminate(nil)
    }
}

let args = Array(CommandLine.arguments.dropFirst())
if args.isEmpty {
    MainActor.assumeIsolated {
        let app = NSApplication.shared
        let launcher = Launcher()
        app.delegate = launcher
        withExtendedLifetime(launcher) { app.run() }
    }
} else if args == ["--check"] {
    check(["doctor", "amesim"])
} else if args == ["--package-check"] {
    check(["list"])
} else {
    FileHandle.standardError.write(Data("usage: amesim-mac [--check | --package-check]\n".utf8))
    exit(64)
}
