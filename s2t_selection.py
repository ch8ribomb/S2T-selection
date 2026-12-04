"""
簡體轉繁體(臺灣用語)常駐工具  v3 · v1.1 起也能繁轉簡

v1.1(Karen 2026-12-04):第二個快速鍵「繁→簡」(預設 Ctrl+Alt+S),用 OpenCC tw2sp:
    臺灣繁體 → 大陸簡體,含用語(軟體→软件、記憶體→内存),給在中國的朋友看。

功能
 1. 在任何 Windows 程式中選取簡體文字,按下快速鍵,直接替換成繁體中文。
 2. 快速鍵可自行設定(系統匣圖示 → 設定快速鍵)。
 3. 設定時由 Windows 實際註冊該組合來判斷是否衝突:
    若已被其他常駐程式註冊為全域快速鍵,會立即告知,並保留原本設定。
 4. 第一次執行(或啟動時發現快速鍵被佔用)會自動尋找可用組合。
 5. 可選擇是否開機自動啟動。
 6. 只會執行一個實例;再次開啟程式(雙擊 exe)會直接叫出設定視窗,
    不必在系統匣裡尋找圖示。啟動時也會顯示通知提示快速鍵。

安裝套件:
    pip install pyperclip opencc-python-reimplemented pystray pillow

執行:
    pythonw s2t_selection.py        (無主控台視窗)

打包成 exe:請執行 build_exe.bat(或使用 GitHub Actions)。
"""
import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import winreg
from ctypes import wintypes
from tkinter import ttk

import pyperclip
import pystray
from opencc import OpenCC
from PIL import Image, ImageDraw

APP = "S2TSelection"
OPENCC_CONFIG = "s2twp"   # 簡體→臺灣繁體(含詞彙轉換,如 软件→軟體);只轉字形可改 "s2t"
OPENCC_T2S = "tw2sp"      # v1.1 繁→簡:臺灣繁體→大陸簡體(含用語,如 軟體→软件);只轉字形可改 "t2s"
SLOTS = ("s2t", "t2s")    # 兩個快速鍵:簡→繁、繁→簡
SLOT_NAME = {"s2t": "簡→繁", "t2s": "繁→簡"}
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", "."), APP)
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def resource_path(rel):
    """同時支援原始碼執行與 PyInstaller 打包後的資源路徑。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


ICON_PATH = resource_path(os.path.join("assets", "s2t_icon.ico"))

# ───────────────────────── Win32 基礎 ─────────────────────────
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
ERROR_ALREADY_EXISTS = 183

MOD_ALT, MOD_CTRL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_APP, WM_USER, PM_NOREMOVE = 0x0312, 0x8000, 0x0400, 0
ERROR_HOTKEY_ALREADY_REGISTERED = 1409
HOTKEY_ID = 0x5251
HOTKEY_IDS = {"s2t": 0x5251, "t2s": 0x5252}

VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, VK_C, VK_V = 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x43, 0x56
KEYEVENTF_KEYUP = 0x0002


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _key_event(vk, up=False):
    i = _INPUT(type=1)
    i.ki = _KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, 0)
    return i


def send_ctrl_combo(vk):
    seq = [_key_event(VK_CONTROL), _key_event(vk), _key_event(vk, True), _key_event(VK_CONTROL, True)]
    arr = (_INPUT * len(seq))(*seq)
    user32.SendInput(len(seq), ctypes.byref(arr), ctypes.sizeof(_INPUT))


def wait_keys_released(extra_vk, timeout=1.5):
    """等使用者放開快速鍵(含修飾鍵),避免干擾後續模擬的 Ctrl+C / Ctrl+V。"""
    watch = (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, extra_vk)
    end = time.time() + timeout
    while time.time() < end:
        if not any(user32.GetAsyncKeyState(v) & 0x8000 for v in watch):
            return
        time.sleep(0.02)


# ───────────────────────── 快速鍵顯示 / 驗證 ─────────────────────────
def vk_name(vk):
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    names = {0x20: "Space", 0x09: "Tab", 0x0D: "Enter", 0x2D: "Insert", 0x2E: "Delete",
             0x24: "Home", 0x23: "End", 0x21: "PageUp", 0x22: "PageDown",
             0xC0: "`", 0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xBA: ";", 0xDE: "'",
             0xBC: ",", 0xBE: ".", 0xBF: "/", 0xDC: "\\"}
    return names.get(vk, f"VK_{vk:02X}")


def hotkey_text(mods, vk):
    parts = []
    if mods & MOD_CTRL:
        parts.append("Ctrl")
    if mods & MOD_ALT:
        parts.append("Alt")
    if mods & MOD_SHIFT:
        parts.append("Shift")
    if mods & MOD_WIN:
        parts.append("Win")
    parts.append(vk_name(vk))
    return "+".join(parts)


# Windows 與常見軟體保留的組合,不建議(也無法)佔用
RESERVED = {
    (MOD_ALT, 0x73), (MOD_ALT, 0x09), (MOD_CTRL | MOD_SHIFT, 0x1B),
    (MOD_CTRL, 0x1B), (MOD_ALT, 0x1B), (MOD_ALT, 0x20),
}


def static_check(mods, vk):
    """靜態規則:回傳 (是否可接受, 訊息)。"""
    n = sum(bool(mods & m) for m in (MOD_CTRL, MOD_ALT, MOD_SHIFT, MOD_WIN))
    if n == 0:
        return False, "必須包含至少一個修飾鍵(Ctrl / Alt / Shift)。"
    if (mods, vk) in RESERVED:
        return False, "此組合為 Windows 或常用軟體保留的快捷鍵,請改用其他組合。"
    if n == 1 and not (0x70 <= vk <= 0x87):
        return False, "「單一修飾鍵 + 一般按鍵」幾乎都是各程式的內建快捷鍵,請改用兩個以上修飾鍵。"
    return True, ""


# ───────────────────────── 全域快速鍵管理(獨立執行緒) ─────────────────────────
class HotkeyManager(threading.Thread):
    """在專屬執行緒上呼叫 RegisterHotKey 並跑訊息迴圈。
    RegisterHotKey 若失敗且錯誤碼為 1409,代表該組合已被其他程式註冊 → 即為衝突。"""

    def __init__(self, on_trigger):
        super().__init__(daemon=True)
        self.on_trigger = on_trigger
        self.cmds = queue.Queue()
        self.ready = threading.Event()
        self.tid = None
        self.cur = {}        # slot -> (mods, vk)

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, PM_NOREMOVE)  # 建立訊息佇列
        self.ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                for slot, hid in HOTKEY_IDS.items():
                    if msg.wParam == hid:
                        self.on_trigger(slot)
            elif msg.message == WM_APP:
                self._drain()

    @property
    def current(self):                              # 簡→繁(舊程式碼沿用)
        return self.cur.get("s2t")

    def _try_register(self, mods, vk, slot="s2t"):
        if user32.RegisterHotKey(None, HOTKEY_IDS[slot], mods | MOD_NOREPEAT, vk):
            return True, ""
        err = ctypes.get_last_error()
        if err == ERROR_HOTKEY_ALREADY_REGISTERED:
            return False, "衝突:此組合已被其他常駐程式註冊為全域快速鍵。"
        return False, f"無法註冊此組合(Windows 錯誤碼 {err})。"

    def _drain(self):
        while True:
            try:
                cmd, args, reply = self.cmds.get_nowait()
            except queue.Empty:
                return
            if cmd == "set":
                slot, mods, vk = args
                old = self.cur.pop(slot, None)
                if old:
                    user32.UnregisterHotKey(None, HOTKEY_IDS[slot])
                ok, why = self._try_register(mods, vk, slot)
                if ok:
                    self.cur[slot] = (mods, vk)
                elif old:                       # 失敗 → 還原舊設定
                    if self._try_register(*old, slot)[0]:
                        self.cur[slot] = old
                reply.put((ok, why))
            elif cmd == "unset":
                for slot in list(self.cur):
                    user32.UnregisterHotKey(None, HOTKEY_IDS[slot])
                self.cur = {}
                reply.put((True, ""))

    def request(self, cmd, *args):
        reply = queue.Queue()
        self.cmds.put((cmd, args, reply))
        user32.PostThreadMessageW(self.tid, WM_APP, 0, 0)
        return reply.get(timeout=3)

    def set(self, mods, vk, slot="s2t"):
        return self.request("set", slot, mods, vk)


# 自動尋找可用組合時的候選清單(三鍵組合優先,較不容易與其他程式衝突)
def candidate_hotkeys(slot="s2t"):
    three = MOD_CTRL | MOD_ALT | MOD_SHIFT
    if slot == "t2s":                               # T = 繁 (Traditional) → S = 簡 (Simplified)
        yield MOD_CTRL | MOD_ALT, ord("S")
        for ch in "SJKYZQWXEUIOP":
            yield three, ord(ch)
        for f in range(0x78, 0x7C):
            yield MOD_CTRL | MOD_ALT, f
        return
    for ch in "TSFJKYZQWXEUIOP":
        yield three, ord(ch)
    for f in range(0x78, 0x7C):                 # F9~F12
        yield MOD_CTRL | MOD_ALT, f
    for ch in "JKYQ":
        yield MOD_CTRL | MOD_ALT, ord(ch)


# ───────────────────────── 設定檔 / 開機啟動 ─────────────────────────
def _read_cfg():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load_config(slot="s2t"):
    d = _read_cfg()
    k = "" if slot == "s2t" else "2"
    try:
        return int(d["mods" + k]), int(d["vk" + k])
    except Exception:
        return None


def save_config(mods, vk, slot="s2t"):
    d = _read_cfg()
    k = "" if slot == "s2t" else "2"
    d["mods" + k], d["vk" + k] = mods, vk
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(d, f)


def autostart_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        exe = exe[:-10] + "pythonw.exe"
    return f'"{exe}" "{os.path.abspath(__file__)}" --autostart'


def acquire_single_instance():
    """取得單一實例鎖。若已有實例在執行,通知它顯示設定視窗並回傳 None。"""
    mutex = kernel32.CreateMutexW(None, False, f"Local\\{APP}_mutex")
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        ev = kernel32.OpenEventW(0x0002, False, f"Local\\{APP}_show")  # EVENT_MODIFY_STATE
        if ev:
            kernel32.SetEvent(ev)
        return None
    ev = kernel32.CreateEventW(None, False, False, f"Local\\{APP}_show")
    return mutex, ev


def get_autostart():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
            return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP)
            except FileNotFoundError:
                pass


# ───────────────────────── 主程式 ─────────────────────────
class App:
    def __init__(self, instance):
        self._mutex, self.show_event = instance
        self.root = tk.Tk()
        self.root.withdraw()
        self.cc = OpenCC(OPENCC_CONFIG)
        self.cc_t2s = OpenCC(OPENCC_T2S)
        self.ui_q = queue.Queue()
        self.busy = threading.Lock()
        self.win = None

        self.hk = HotkeyManager(self.trigger)
        self.hk.start()
        self.hk.ready.wait()

        self.startup_note = None
        notes = []
        for slot in SLOTS:
            cfg = load_config(slot)
            if cfg is None:
                ok, name = self.auto_pick(slot)
                if slot == "s2t":
                    notes.append("已自動為你挑選一組不衝突的快速鍵,可在設定中修改。" if ok
                                 else "找不到可用的預設組合,請手動設定快速鍵。")
                elif ok:
                    self.t2s_new = name                 # v1.1 第一次:告訴她新的繁→簡快速鍵
                else:
                    notes.append("找不到可用的「繁→簡」快速鍵,請手動設定。")
            else:
                ok, why = self.hk.set(*cfg, slot)
                if not ok:
                    notes.append(f"原本的{SLOT_NAME[slot]}快速鍵 {hotkey_text(*cfg)} 無法使用:{why}\n請重新設定。")
        self.startup_note = "\n".join(notes) or None

        self.icon = pystray.Icon(
            "s2t", self._make_icon(), "簡轉繁 / 繁轉簡",
            menu=pystray.Menu(
                pystray.MenuItem("設定快速鍵", lambda i, m: self.ui_q.put("settings"), default=True),
                pystray.MenuItem("結束", lambda i, m: self.ui_q.put("quit")),
            ),
        )
        self.icon.run_detached()
        self.update_tip()
        self.root.after(100, self.poll)
        if self.startup_note or not self.hk.current:
            self.ui_q.put("settings")
        elif "--autostart" not in sys.argv or getattr(self, "t2s_new", None):   # 手動開啟/新功能時提示
            self.root.after(1200, self.notify_running)
        self.root.mainloop()

    # ── 圖示 / 佇列 ──
    @staticmethod
    def _make_icon():
        try:
            return Image.open(ICON_PATH).convert("RGBA")
        except Exception:                               # 找不到 ico 時的備用圖示
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            ImageDraw.Draw(img).rectangle([10, 10, 54, 54], outline=(30, 136, 255, 255), width=6)
            return img

    def update_tip(self):
        if not hasattr(self, "icon"):
            return
        a, b = self.hk.cur.get("s2t"), self.hk.cur.get("t2s")
        self.icon.title = (f"簡→繁 {hotkey_text(*a) if a else '(未設定)'} / "
                           f"繁→簡 {hotkey_text(*b) if b else '(未設定)'}")

    def notify_running(self):
        cur = self.hk.current
        if not cur:
            return
        try:
            b = self.hk.cur.get("t2s")
            self.icon.notify(
                f"選取文字後按 {hotkey_text(*cur)} 轉成繁體"
                + (f",按 {hotkey_text(*b)} 轉成簡體" if b else "") + "。\n"
                "圖示在右下角系統匣(^ 內),雙擊可開啟設定。",
                "新功能:繁轉簡" if getattr(self, "t2s_new", None) else "簡轉繁已在背景執行",
            )
            self.t2s_new = None
        except Exception:
            pass

    def poll(self):
        if kernel32.WaitForSingleObject(self.show_event, 0) == 0:   # 其他實例要求顯示設定
            self.open_settings()
        try:
            while True:
                m = self.ui_q.get_nowait()
                if m == "settings":
                    self.open_settings()
                elif m == "quit":
                    self.hk.request("unset")
                    self.icon.stop()
                    self.root.quit()
                    return
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    # ── 快速鍵邏輯 ──
    def auto_pick(self, slot="s2t"):
        other = self.hk.cur.get("t2s" if slot == "s2t" else "s2t")
        for mods, vk in candidate_hotkeys(slot):
            if (mods, vk) == other:
                continue
            if self.hk.set(mods, vk, slot)[0]:
                save_config(mods, vk, slot)
                self.update_tip()
                return True, hotkey_text(mods, vk)
        return False, ""

    def apply_hotkey(self, mods, vk, slot="s2t"):
        ok, why = static_check(mods, vk)
        if not ok:
            return False, why
        if self.hk.cur.get("t2s" if slot == "s2t" else "s2t") == (mods, vk):
            return False, "這個組合已經用在另一個方向了(簡→繁 / 繁→簡 要用不同的鍵)。"
        ok, why = self.hk.set(mods, vk, slot)        # 以 Windows 實際註冊結果判斷衝突
        if not ok:
            return False, why
        save_config(mods, vk, slot)
        self.update_tip()
        n = sum(bool(mods & m) for m in (MOD_CTRL, MOD_ALT, MOD_SHIFT, MOD_WIN))
        tip = "" if n >= 3 else "(建議使用三個修飾鍵,更不易與軟體內建快捷鍵相撞)"
        return True, f"{SLOT_NAME[slot]}已套用 {hotkey_text(mods, vk)},目前沒有偵測到全域衝突。{tip}"

    # ── 轉換動作 ──
    def trigger(self, slot="s2t"):
        threading.Thread(target=self.convert_selection, args=(slot,), daemon=True).start()

    def convert_selection(self, slot="s2t"):
        if not self.busy.acquire(blocking=False):
            return
        try:
            cur = self.hk.cur.get(slot)
            wait_keys_released(cur[1] if cur else 0)
            original = pyperclip.paste()
            pyperclip.copy("")
            send_ctrl_combo(VK_C)
            text = ""
            for _ in range(20):
                time.sleep(0.05)
                text = pyperclip.paste()
                if text:
                    break
            if not text:
                pyperclip.copy(original)
                return
            converted = (self.cc_t2s if slot == "t2s" else self.cc).convert(text)
            if converted == text:
                pyperclip.copy(original)
                return
            pyperclip.copy(converted)
            time.sleep(0.05)
            send_ctrl_combo(VK_V)
            time.sleep(0.3)
            pyperclip.copy(original)
        finally:
            self.busy.release()

    # ── 設定視窗 ──
    def open_settings(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.lift()
            self.win.focus_force()
            return
        w = tk.Toplevel(self.root)
        self.win = w
        w.title("簡轉繁 / 繁轉簡 - 快速鍵設定")
        w.resizable(False, False)
        try:
            w.iconbitmap(ICON_PATH)
        except Exception:
            pass
        font = ("Microsoft JhengHei UI", 10)
        frm = ttk.Frame(w, padding=18)
        frm.pack()

        cur_vars = {}
        for r, slot in ((0, "s2t"), (10, "t2s")):
            ttk.Label(frm, text=f"{SLOT_NAME[slot]}快速鍵:", font=font).grid(row=r, column=0, sticky="w",
                                                                         pady=(0 if r == 0 else 14, 0))
            cur_vars[slot] = tk.StringVar()
            ttk.Label(frm, textvariable=cur_vars[slot], font=("Microsoft JhengHei UI", 12, "bold")).grid(
                row=r, column=1, sticky="w", padx=8, pady=(0 if r == 0 else 14, 0))

        def refresh_cur():
            for slot in SLOTS:
                c = self.hk.cur.get(slot)
                cur_vars[slot].set(hotkey_text(*c) if c else "(未設定)")
        refresh_cur()

        status = tk.StringVar(value=self.startup_note or "")
        self.startup_note = None
        status_lbl = tk.Label(frm, textvariable=status, font=font, wraplength=380, justify="left",
                              fg="#b42318")
        status_lbl.grid(row=14, column=0, columnspan=3, sticky="w", pady=(10, 0))

        def show(ok, text):
            status_lbl.config(fg="#067647" if ok else "#b42318")
            status.set(text)

        capturing = {"on": False, "slot": "s2t"}
        IDLE = "按此後,直接按下新的快速鍵"
        btn_vars = {}
        for r, slot in ((1, "s2t"), (11, "t2s")):
            btn_vars[slot] = tk.StringVar(value=IDLE)
            ttk.Button(frm, textvariable=btn_vars[slot], width=28,
                       command=lambda sl=slot: start_capture(sl)).grid(row=r, column=0, columnspan=2,
                                                                       sticky="w", pady=(8, 0))

        def start_capture(slot):
            capturing["on"], capturing["slot"] = True, slot
            for sl in SLOTS:
                btn_vars[sl].set(IDLE)
            btn_vars[slot].set("請按下組合鍵…(Esc 取消)")
            status.set("")
            focus_dummy.focus_set()

        def reset_btns():
            for b in btn_vars.values():
                b.set(IDLE)
        focus_dummy = tk.Label(frm)
        focus_dummy.grid(row=19, column=0)

        MOD_KEYSYMS = {"Control_L", "Control_R", "Shift_L", "Shift_R", "Alt_L", "Alt_R",
                       "Win_L", "Win_R", "Caps_Lock", "Num_Lock", "Super_L", "Super_R", "Menu"}

        def on_key(e):
            if not capturing["on"]:
                return
            if e.keysym in MOD_KEYSYMS:
                return "break"
            if e.keysym == "Escape" and not (e.state & (0x4 | 0x1 | 0x20000)):
                capturing["on"] = False
                reset_btns()
                return "break"
            mods = 0
            if e.state & 0x4:
                mods |= MOD_CTRL
            if e.state & 0x1:
                mods |= MOD_SHIFT
            if e.state & 0x20000:
                mods |= MOD_ALT
            capturing["on"] = False
            reset_btns()
            ok, msg = self.apply_hotkey(mods, e.keycode, capturing["slot"])
            if not ok:
                msg = f"{hotkey_text(mods, e.keycode)}:{msg}"
            show(ok, msg)
            refresh_cur()
            return "break"

        w.bind("<KeyPress>", on_key)
        w.bind("<Alt-KeyPress>", on_key)
        w.bind("<F10>", on_key)

        def do_auto(slot):
            ok, name = self.auto_pick(slot)
            show(ok, f"{SLOT_NAME[slot]}已自動套用不衝突的組合:{name}" if ok else "找不到可用的組合,請手動設定。")
            refresh_cur()

        for r, slot in ((2, "s2t"), (12, "t2s")):
            ttk.Button(frm, text="自動尋找可用組合", command=lambda sl=slot: do_auto(sl)).grid(
                row=r, column=0, sticky="w", pady=(6, 0))
        ttk.Label(frm, font=("Microsoft JhengHei UI", 9), foreground="#555",
                  text="繁→簡會連用語一起換(軟體→软件、記憶體→内存)。").grid(row=13, column=0, columnspan=3,
                                                                         sticky="w", pady=(4, 0))

        auto_var = tk.BooleanVar(value=get_autostart())

        def toggle_auto():
            try:
                set_autostart(auto_var.get())
            except OSError as ex:
                show(False, f"設定開機啟動失敗:{ex}")

        ttk.Checkbutton(frm, text="開機時自動啟動", variable=auto_var, command=toggle_auto).grid(
            row=15, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Label(
            frm, font=("Microsoft JhengHei UI", 9), foreground="#555", wraplength=380,
            text="說明:衝突偵測以 Windows 全域快速鍵註冊結果為準。若某軟體只在自己視窗內使用該組合,"
                 "此工具無法預先得知;但本工具註冊成功後,該組合會優先由本工具處理。",
        ).grid(row=16, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Button(frm, text="關閉", command=w.destroy).grid(row=17, column=2, sticky="e", pady=(12, 0))
        w.lift()
        w.focus_force()


if __name__ == "__main__":
    inst = acquire_single_instance()
    if inst is not None:
        App(inst)
