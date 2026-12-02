import AppKit
import Foundation
import WebKit

final class TabDeckWindowDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, NSWindowDelegate {
    let url: URL
    let initialTitle: String
    let width: CGFloat
    let height: CGFloat
    let initialPinned: Bool
    var window: NSWindow!
    var webView: WKWebView!

    init(url: URL, title: String, width: CGFloat, height: CGFloat, pinned: Bool) {
        self.url = url
        self.initialTitle = title
        self.width = max(360, width)
        self.height = max(320, height)
        self.initialPinned = pinned
        super.init()
    }

    func buildMainMenu() {
        let mainMenu = NSMenu()
        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        appMenu.addItem(withTitle: "Quit TabDeck Window", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu

        let editMenuItem = NSMenuItem()
        mainMenu.addItem(editMenuItem)
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu

        NSApp.mainMenu = mainMenu
    }

    func computeInitialFrame() -> NSRect {
        let mouse = NSEvent.mouseLocation
        let screen = NSScreen.screens.first(where: { NSMouseInRect(mouse, $0.frame, false) }) ?? NSScreen.main
        let visible = screen?.visibleFrame ?? NSRect(x: 100, y: 100, width: 1280, height: 800)

        var x = mouse.x - width * 0.5
        var y = mouse.y - height * 0.85
        if x < visible.minX + 16 { x = visible.minX + 16 }
        if x + width > visible.maxX - 16 { x = visible.maxX - width - 16 }
        if y < visible.minY + 16 { y = visible.minY + 16 }
        if y + height > visible.maxY - 16 { y = visible.maxY - height - 16 }
        return NSRect(x: x, y: y, width: width, height: height)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMainMenu()

        let cfg = WKWebViewConfiguration()
        let ucc = WKUserContentController()
        ucc.add(self, name: "tabdeckNative")
        cfg.userContentController = ucc

        let frame = computeInitialFrame()
        let style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView]
        window = NSWindow(contentRect: frame, styleMask: style, backing: .buffered, defer: false)
        window.title = initialTitle
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isMovableByWindowBackground = false
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width: 360, height: 320)
        window.delegate = self
        window.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
        if initialPinned {
            window.level = .floating
        }

        webView = WKWebView(frame: NSRect(origin: .zero, size: frame.size), configuration: cfg)
        webView.autoresizingMask = [.width, .height]
        window.contentView = webView
        webView.load(URLRequest(url: url))

        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let dict = message.body as? [String: Any],
              let action = dict["action"] as? String else { return }
        DispatchQueue.main.async {
            switch action {
            case "setAlwaysOnTop":
                let pinned = (dict["value"] as? Bool) ?? false
                self.window.level = pinned ? .floating : .normal
            case "setTitle":
                if let title = dict["value"] as? String, !title.isEmpty {
                    self.window.title = title
                }
            case "startDrag":
                if let event = NSApp.currentEvent {
                    self.window.performDrag(with: event)
                }
            case "close":
                self.window.close()
                NSApp.terminate(nil)
            default:
                break
            }
        }
    }

    func windowWillClose(_ notification: Notification) {
        NSApp.terminate(nil)
    }
}

let args = CommandLine.arguments
guard args.count >= 2, let targetURL = URL(string: args[1]) else {
    fputs("Usage: tabdeck-window <url> [title] [width] [height] [pinned]\n", stderr)
    exit(1)
}
let winTitle = args.count >= 3 ? args[2] : "TabDeck"
let winW = args.count >= 4 ? CGFloat(Double(args[3]) ?? 580) : 580
let winH = args.count >= 5 ? CGFloat(Double(args[4]) ?? 720) : 720
let winPinned = args.count >= 6 ? (args[5] == "1" || args[5].lowercased() == "true") : false

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = TabDeckWindowDelegate(url: targetURL, title: winTitle, width: winW, height: winH, pinned: winPinned)
app.delegate = delegate
app.run()
