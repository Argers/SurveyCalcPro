# -*- coding: utf-8 -*-
"""验收已打包的 SurveyCalcPro.exe：启动、窗口标题、图标、自身绘制内容（PrintWindow）"""
import ctypes
import os
import subprocess
import time
from PIL import Image

import main as app_main

EXE = os.path.join(app_main.app_dir(), "SurveyCalcPro.exe")
assert os.path.isfile(EXE), "EXE 不存在"
print("EXE 大小: %.2f MB" % (os.path.getsize(EXE) / 1024 / 1024), flush=True)

u32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
u32.SetProcessDPIAware()

# 64 位指针签名
u32.GetWindowDC.restype = ctypes.c_void_p
u32.GetWindowDC.argtypes = [ctypes.c_void_p]
u32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
u32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
u32.SendMessageW.restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
                            ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


def capture_window(hwnd):
    rect = RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    hdc = u32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    ok = u32.PrintWindow(hwnd, mdc, 2)  # PW_RENDERFULLCONTENT
    buf = ctypes.create_string_buffer(w * h * 4)
    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    bi.bmiHeader.biCompression = 0
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).copy()
    gdi32.SelectObject(mdc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    u32.ReleaseDC(hwnd, hdc)
    return ok, img


proc = subprocess.Popen([EXE], cwd=app_main.app_dir())
try:
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def find_window():
        found = [0]
        def cb(h, _):
            if u32.IsWindowVisible(h):
                n = u32.GetWindowTextLengthW(h)
                if n:
                    b = ctypes.create_unicode_buffer(n + 1)
                    u32.GetWindowTextW(h, b, n + 1)
                    if "SurveyCalcPro  测量坐标反算专业版" in b.value:
                        found[0] = h
                        return False
            return True
        u32.EnumWindows(CB(cb), 0)
        return found[0]

    hwnd = 0
    for _ in range(40):
        hwnd = find_window()
        if hwnd:
            break
        time.sleep(0.3)
    assert hwnd, "未找到程序窗口（启动失败）"
    print("窗口已创建，HWND =", hwnd, flush=True)

    WM_GETICON, ICON_BIG = 0x007F, 1
    hicon = u32.SendMessageW(hwnd, WM_GETICON, ICON_BIG, 0)
    assert hicon, "窗口图标未设置"
    print("窗口图标 HICON =", hicon, flush=True)

    u32.ShowWindow(hwnd, 9)
    time.sleep(1.0)
    ok, img = capture_window(hwnd)
    assert ok, "PrintWindow 失败"
    out = os.path.join(app_main.app_dir(), "assets", "exe_running.png")
    img.save(out)
    print("EXE 自身渲染截图已保存：", out, "尺寸", img.size, flush=True)

    # 真实 F1 按键测试（模拟用户点击窗口后按下键盘）
    u32.ShowWindow(hwnd, 9)
    u32.SwitchToThisWindow(hwnd, True)
    time.sleep(0.3)
    rect = RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    u32.SetCursorPos((rect.left + rect.right) // 2, rect.top + 12)
    u32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    u32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
    time.sleep(0.3)
    fg = u32.GetForegroundWindow()
    print("前台窗口 =", fg, "目标窗口 =", hwnd, "一致 =", fg == hwnd, flush=True)
    VK_F1, KEYEVENTF_KEYUP = 0x70, 0x0002
    u32.keybd_event(VK_F1, 0, 0, 0)
    u32.keybd_event(VK_F1, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.4)
    # 直接向目标窗口投递 WM_KEYDOWN/WM_KEYUP（不依赖系统前台焦点）
    WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
    u32.PostMessageW(hwnd, WM_KEYDOWN, VK_F1, 0x00070001)
    u32.PostMessageW(hwnd, WM_KEYUP, VK_F1, 0xC0700001)
    time.sleep(0.8)
    ok2, img2 = capture_window(hwnd)
    if ok2:
        out2 = os.path.join(app_main.app_dir(), "assets", "exe_f1_help.png")
        img2.save(out2)
        print("F1 后截图已保存：", out2, flush=True)
finally:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("EXE 验收通过", flush=True)
