"""Desktop Control Panel UI for Kalam Blog Server (no console window needed)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
PID_FILE = INSTANCE_DIR / "kalam_server.pid"
SERVICE_SCRIPT = BASE_DIR / "kalam_service.pyw"
PYTHONW_EXE = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
STARTUP_DIR = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
STARTUP_VBS = STARTUP_DIR / "KalamBlogServer.vbs"
HOST = "127.0.0.1"
PORT = 5000
URL = f"http://{HOST}:{PORT}/"


def is_server_running() -> bool:
    """Check whether Kalam server is accepting connections on port 5000."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.45)
        return sock.connect_ex((HOST, PORT)) == 0


def start_background_server() -> None:
    """Launch kalam_service.pyw completely detached via pythonw.exe."""
    if is_server_running():
        return
    exe = str(PYTHONW_EXE if PYTHONW_EXE.exists() else Path(sys.executable))
    flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    )
    subprocess.Popen(
        [exe, str(SERVICE_SCRIPT)],
        cwd=str(BASE_DIR),
        creationflags=flags,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )


def stop_background_server() -> None:
    """Terminate the running Kalam server process cleanly."""
    pid: int | None = None
    if PID_FILE.exists():
        try:
            pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            pid = None

    if pid:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        try:
            PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass


def is_autostart_enabled() -> bool:
    """Check if Windows Startup launcher exists."""
    return STARTUP_VBS.exists()


def set_autostart(enabled: bool) -> None:
    """Create or remove silent Windows Startup launcher for Kalam server."""
    if enabled:
        STARTUP_DIR.mkdir(parents=True, exist_ok=True)
        exe = str(PYTHONW_EXE if PYTHONW_EXE.exists() else Path(sys.executable))
        vbs = (
            'Set WshShell = CreateObject("WScript.Shell")\n'
            f'WshShell.CurrentDirectory = "{BASE_DIR}"\n'
            f'WshShell.Run """{exe}"" ""{SERVICE_SCRIPT}""", 0, False\n'
        )
        STARTUP_VBS.write_text(vbs, encoding="utf-8")
    else:
        if STARTUP_VBS.exists():
            STARTUP_VBS.unlink()


class KalamManagerApp:
    """Minimalist Notion-inspired desktop server manager window."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Kalam — Server Manager")
        ico_path = BASE_DIR / "public" / "static" / "icons" / "kalam.ico"
        if ico_path.exists():
            try:
                self.root.iconbitmap(str(ico_path))
            except tk.TclError:
                pass
        self.root.geometry("460x350")
        self.root.resizable(False, False)
        self.root.configure(bg="#fcfbf9")

        container = tk.Frame(root, bg="#fcfbf9", padx=26, pady=22)
        container.pack(fill="both", expand=True)

        tk.Label(
            container,
            text="Kalam Blog Server",
            font=("Segoe UI", 17, "bold"),
            bg="#fcfbf9",
            fg="#191918",
        ).pack(anchor="w")

        tk.Label(
            container,
            text="Antigravity band karne ke baad bhi website chalane ke liye control panel.",
            font=("Segoe UI", 9.5),
            bg="#fcfbf9",
            fg="#5f5e59",
        ).pack(anchor="w", pady=(2, 16))

        status_card = tk.Frame(
            container,
            bg="#ffffff",
            highlightbackground="#e6e3db",
            highlightthickness=1,
            padx=16,
            pady=14,
        )
        status_card.pack(fill="x")

        self.status_label = tk.Label(
            status_card,
            text="Checking...",
            font=("Segoe UI", 11, "bold"),
            bg="#ffffff",
            fg="#191918",
        )
        self.status_label.pack(anchor="w")

        self.url_label = tk.Label(
            status_card,
            text=f"Address: {URL}",
            font=("Segoe UI", 9.5),
            bg="#ffffff",
            fg="#5f5e59",
        )
        self.url_label.pack(anchor="w", pady=(3, 0))

        btn_row1 = tk.Frame(container, bg="#fcfbf9")
        btn_row1.pack(fill="x", pady=(16, 8))

        self.open_btn = tk.Button(
            btn_row1,
            text="Website Browser Mein Kholein",
            command=self.open_browser,
            font=("Segoe UI", 10, "bold"),
            bg="#191918",
            fg="#ffffff",
            activebackground="#30302d",
            activeforeground="#ffffff",
            relief="flat",
            padx=14,
            pady=9,
            cursor="hand2",
        )
        self.open_btn.pack(fill="x")

        btn_row2 = tk.Frame(container, bg="#fcfbf9")
        btn_row2.pack(fill="x", pady=(2, 14))

        self.start_btn = tk.Button(
            btn_row2,
            text="Start Server",
            command=self.handle_start,
            font=("Segoe UI", 9.5, "bold"),
            bg="#ffffff",
            fg="#191918",
            relief="solid",
            bd=1,
            pady=6,
            cursor="hand2",
        )
        self.start_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.stop_btn = tk.Button(
            btn_row2,
            text="Stop Server",
            command=self.handle_stop,
            font=("Segoe UI", 9.5),
            bg="#ffffff",
            fg="#b83232",
            relief="solid",
            bd=1,
            pady=6,
            cursor="hand2",
        )
        self.stop_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.restart_btn = tk.Button(
            btn_row2,
            text="Restart",
            command=self.handle_restart,
            font=("Segoe UI", 9.5),
            bg="#ffffff",
            fg="#191918",
            relief="solid",
            bd=1,
            pady=6,
            cursor="hand2",
        )
        self.restart_btn.pack(side="left", expand=True, fill="x")

        self.autostart_var = tk.BooleanVar(value=is_autostart_enabled())
        self.autostart_chk = tk.Checkbutton(
            container,
            text="Windows start hote hi server automatically chalayein",
            variable=self.autostart_var,
            command=self.toggle_autostart,
            font=("Segoe UI", 9.5),
            bg="#fcfbf9",
            fg="#191918",
            activebackground="#fcfbf9",
            cursor="hand2",
        )
        self.autostart_chk.pack(anchor="w", pady=(2, 8))

        tk.Label(
            container,
            text="Admin Managing Panel: http://127.0.0.1:5000/admin/",
            font=("Segoe UI", 8.5),
            bg="#fcfbf9",
            fg="#8c8a82",
        ).pack(anchor="w")

        self.refresh_status()

    def refresh_status(self) -> None:
        running = is_server_running()
        if running:
            self.status_label.config(text="● Server Chal Raha Hai (Live)", fg="#1d7a53")
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
        else:
            self.status_label.config(text="○ Server Band Hai (Stopped)", fg="#b83232")
            self.start_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
        self.root.after(1800, self.refresh_status)

    def _open_when_ready(self, attempts_left: int = 20) -> None:
        if is_server_running() or attempts_left <= 0:
            webbrowser.open(URL)
            self.refresh_status()
            return
        self.root.after(300, lambda: self._open_when_ready(attempts_left - 1))

    def open_browser(self) -> None:
        if not is_server_running():
            start_background_server()
            self._open_when_ready()
        else:
            webbrowser.open(URL)

    def handle_start(self) -> None:
        start_background_server()
        self.root.after(700, self.refresh_status)

    def handle_stop(self) -> None:
        stop_background_server()
        self.root.after(500, self.refresh_status)

    def handle_restart(self) -> None:
        stop_background_server()
        self.root.after(600, start_background_server)
        self.root.after(1300, self.refresh_status)

    def toggle_autostart(self) -> None:
        try:
            set_autostart(self.autostart_var.get())
        except OSError as exc:
            messagebox.showerror("Error", f"Auto-start update nahi ho saka: {exc}")
            self.autostart_var.set(is_autostart_enabled())


def main() -> None:
    root = tk.Tk()
    KalamManagerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
