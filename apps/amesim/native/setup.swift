import AppKit
import UniformTypeIdentifiers

let resources = Bundle.main.resourceURL!
let defaultsFile = resources.appendingPathComponent("OrgDefaults.plist")
let fm = FileManager.default
let zipName = "Simcenter_Amesim_v2604.zip"

func worker(_ args: [String]) -> Process {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
    p.arguments = ["-I", "-B", "-u", resources.appendingPathComponent("worker.py").path] + args
    p.currentDirectoryURL = resources
    p.environment = ["PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                     "HOME": fm.homeDirectoryForCurrentUser.path,
                     "USER": NSUserName(), "LOGNAME": NSUserName(), "LANG": "en_US.UTF-8",
                     "TMPDIR": fm.temporaryDirectory.path]
    return p
}

@MainActor
final class Setup: NSObject, NSApplicationDelegate {
    private let window = NSWindow(contentRect: NSRect(x:0, y:0, width:492, height:148),
                                  styleMask:[.titled, .miniaturizable], backing:.buffered, defer:false)
    private let status = NSTextField(wrappingLabelWithString: "Checking prerequisites")
    private var running = false

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if running { NSSound.beep(); return .terminateCancel }
        return .terminateNow
    }

    private func dialog(_ title: String, _ detail: String) -> NSAlert {
        NSApp.activate()
        let a = NSAlert()
        a.messageText = title
        a.informativeText = detail
        a.icon = NSApp.applicationIconImage
        return a
    }

    private func approve(_ title: String, _ text: String, _ action: String) -> Bool {
        let a = dialog(title, text)
        a.addButton(withTitle: action).keyEquivalent = ""
        a.addButton(withTitle: "Cancel").keyEquivalent = "\r"
        return a.runModal() == .alertFirstButtonReturn
    }

    private func stop(_ message: String) {
        running = false
        window.orderOut(nil)
        let a = dialog("Setup stopped", message)
        a.alertStyle = .warning
        a.runModal()
        NSApp.terminate(nil)
    }

    private func parameters() throws -> [String: String]? {
        let offline = fm.fileExists(atPath: defaultsFile.path)
        let preset = offline ? try PropertyListDecoder().decode([String:String].self,
                                                              from: Data(contentsOf: defaultsFile)) : [:]
        let note = offline
            ? "This disk contains the Windows installer and the required Wine runtime. Check the two addresses below before continuing."
            : "Select your approved Siemens 2604 Windows ZIP in the next window. Setup downloads about 270 MB of verified runtime files from GitHub."
        let form = dialog("Install Simcenter Amesim 2604", note +
                          "\n\nUse a licensed Apple silicon Mac with Rosetta, Apple Command Line Tools and 38 GiB free. Setup uses your home folder and does not reserve a seat.")
        let fields = NSView(frame:NSRect(x:0, y:0, width:400, height:113))
        func field(_ label: String, _ hint: String, _ key: String, _ y: CGFloat) -> NSTextField {
            let name = NSTextField(labelWithString: label)
            name.frame = NSRect(x:0, y:y+29, width:400, height:20)
            let input = NSTextField(frame:NSRect(x:0, y:y, width:400, height:26))
            input.placeholderString = hint
            input.stringValue = preset[key] ?? ""
            fields.addSubview(name)
            fields.addSubview(input)
            return input
        }
        let server = field("Floating license server", "port@hostname", "server", 62)
        let desk = field("License Desk", "https://…", "desk", 3)
        form.accessoryView = fields
        form.window.initialFirstResponder = server
        server.nextKeyView = desk
        form.addButton(withTitle: "Continue")
        form.addButton(withTitle: "Cancel")
        while true {
            guard form.runModal() == .alertFirstButtonReturn else { return nil }
            let address = server.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
            let page = desk.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
            guard address.contains("@"), page.hasPrefix("https://") else {
                form.informativeText = "Enter the port@hostname and the HTTPS booking page supplied by your administrator."
                continue
            }
            var media = Bundle.main.bundleURL.deletingLastPathComponent()
                            .appendingPathComponent("Media").appendingPathComponent(zipName)
            if !offline || !fm.isReadableFile(atPath: media.path) {
                let panel = NSOpenPanel()
                panel.allowedContentTypes = [.zip]
                panel.canChooseDirectories = false
                panel.message = offline ? "Select \(zipName) in the disk image’s Media folder." : "Select your original \(zipName)."
                guard panel.runModal() == .OK, let selected = panel.url else { return nil }
                media = selected
            }
            return ["media":media.path, "server":address, "desk":page]
        }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu(), appItem = NSMenuItem(), editItem = NSMenuItem()
        let appMenu = NSMenu(), editMenu = NSMenu(title:"Edit")
        appMenu.addItem(withTitle:"Quit Setup", action:#selector(NSApplication.terminate(_:)), keyEquivalent:"q")
        for (title, key, sel) in [("Cut","x","cut:"),("Copy","c","copy:"),("Paste","v","paste:"),("Select All","a","selectAll:")] {
            editMenu.addItem(withTitle:title, action:Selector(sel), keyEquivalent:key)
        }
        appItem.submenu = appMenu
        editItem.submenu = editMenu
        menu.addItem(appItem)
        menu.addItem(editItem)
        NSApp.mainMenu = menu
        let app = fm.homeDirectoryForCurrentUser.appendingPathComponent("Applications/amesim-mac.app")
        if fm.fileExists(atPath:app.path) {
            if approve("Amesim launcher already installed", "Setup preserves your current app, settings and models.", "Show in Finder") {
                NSWorkspace.shared.activateFileViewerSelecting([app])
            }
            return NSApp.terminate(nil)
        }
        do {
            guard let options = try parameters() else { return NSApp.terminate(nil) }
            window.title = "Amesim 2604 Setup"
            window.center()
            let icon = NSImageView(frame:NSRect(x:20, y:40, width:74, height:74))
            icon.image = NSApp.applicationIconImage
            status.frame = NSRect(x:110, y:77, width:350, height:46)
            status.font = .systemFont(ofSize:15,weight:.medium)
            let bar = NSProgressIndicator(frame:NSRect(x:110, y:56, width:350, height:16))
            bar.isIndeterminate = true
            let hint = NSTextField(labelWithString:"Keep the disk image open until setup finishes.")
            hint.frame = NSRect(x:110, y:26, width:360, height:22)
            hint.textColor = .secondaryLabelColor
            for view in [icon,status,bar,hint] as [NSView] { window.contentView?.addSubview(view) }
            window.makeKeyAndOrderFront(nil)
            bar.startAnimation(nil)
            running = true
            Task { await run(options) }
        } catch { stop(error.localizedDescription) }
    }

    private func decision(_ kind: String, _ text: String) -> Bool {
        switch kind {
        case "initialize":
            return approve("Initialize Siemens Install", text, "Open Siemens Install")
        case "terms":
            return approve("Review the Siemens terms", text, "I agree and want to install")
        case "warning":
            let body = "Siemens Install returned code 3. Read the log. Proceed only after you’ve reviewed the script warnings. Setup will require a complete verification and compiler test."
            let a = dialog("Review installation warnings", body)
            a.addButton(withTitle:"Open Log")
            a.addButton(withTitle:"Stop")
            guard a.runModal() == .alertFirstButtonReturn,
                  NSWorkspace.shared.open(URL(fileURLWithPath:text)) else { return false }
            return approve("Continue after reviewing the log?",body,"Verify Installation")
        default: return false
        }
    }

    private func run(_ parameters: [String:String]) async {
        let p = worker([])
        let input = Pipe(), output = Pipe()
        p.standardInput = input
        p.standardOutput = output
        let writer = input.fileHandleForWriting
        defer { try? writer.close() }
        do {
            try p.run()
            try writer.write(contentsOf:JSONEncoder().encode(parameters) + Data([10]))
            var final: [String:String]?
            for try await line in output.fileHandleForReading.bytes.lines {
                let message = try JSONDecoder().decode([String:String].self, from:Data(line.utf8))
                guard let kind = message["kind"], let text = message["text"] else { continue }
                switch kind {
                case "progress": status.stringValue = text
                case "error", "done": final = message
                case "initialize", "terms", "warning":
                    let reply = decision(kind,text) ? "accept-" + kind : "stop"
                    try writer.write(contentsOf:Data((reply + "\n").utf8))
                default: break
                }
            }
            p.waitUntilExit()
            guard p.terminationStatus == 0, final?["kind"] == "done", let path = final?["text"] else {
                return stop(final?["text"] ?? "Check Apple Command Line Tools, Rosetta and the original setup disk.")
            }
            running = false
            window.orderOut(nil)
            let finish = dialog("Amesim is installed", "Open amesim-mac in your Applications folder. Reserve a seat in License Desk before launching. Your starter model is C:\\Models\\SpringDemo.ame.")
            finish.addButton(withTitle:"Show in Finder")
            finish.addButton(withTitle:"Done")
            if finish.runModal() == .alertFirstButtonReturn {
                NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:path)])
            }
            NSApp.terminate(nil)
        } catch { stop(error.localizedDescription) }
    }
}

let args = Array(CommandLine.arguments.dropFirst())
if args.isEmpty {
    MainActor.assumeIsolated {
        let app = NSApplication.shared
        let assistant = Setup()
        app.delegate = assistant
        withExtendedLifetime(assistant) { app.run() }
    }
} else if args == ["--check"] || (args.count == 2 && args[0] == "--check-media") {
    let process = worker(args)
    do { try process.run(); process.waitUntilExit(); exit(process.terminationStatus) }
    catch { exit(1) }
} else { exit(64) }
