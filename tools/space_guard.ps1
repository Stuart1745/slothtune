<#
.SYNOPSIS
Lets you type spaces in a chat window on the Driver Station laptop without e-stopping the robot.

.DESCRIPTION
Decision 203 (Stuart 12-04). The FRC Driver Station e-stops the robot on the space bar from any keyboard
and any window, so a space typed into a Claude prompt on this laptop e-stops it (all 11 of Black team's
e-stops on 12-03). While one of -Apps is the window you're typing in, this catches the space-bar key
before the Driver Station sees it and types a space character instead, which the window still shows as a
space. Everywhere else the space bar is untouched and still e-stops the robot.

It is an experiment until it has been tried with a robot: it works only if the Driver Station watches the
key through Windows' keyboard hook, and Windows asks the newest hook first, so START IT AFTER THE DRIVER
STATION (and start it again after the Driver Station restarts). Try it with the robot on blocks and
disabled: the worst case is one e-stop and a Restart Robot Code.

Enter is left alone: it still disables the robot from any window, as it always has (sending a prompt
with Enter disables it; enable again). Ctrl+Space and Alt+Space in those windows are dropped, not typed.

.PARAMETER Apps
Process names of the windows whose spaces are made safe. Default: VS Code, Claude, and the editors built on VS Code (Antigravity IDE, Cursor, Windsurf).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File tools\space_guard.ps1
Runs until you close its window (Ctrl+C can't interrupt it while it waits for keys).
#>
# Decision 214d (12-05: the guard saw 30 spaces go to "Antigravity IDE" and matched none): the editors
# built on VS Code are named after themselves, not "Code".
# Decision 251 (12-05: the guard saw a space go to Slack): the chat apps too. Chrome stays out: there the
# space bar is still the Driver Station's e-stop, as everywhere on a driver station.
param([string[]]$Apps = @("Code", "Claude", "Antigravity IDE", "Antigravity", "Cursor", "Windsurf", "slack", "Teams", "ms-teams", "Discord"))

$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

public static class SpaceGuard {
  const int WH_KEYBOARD_LL = 13, WM_KEYDOWN = 0x100, WM_SYSKEYDOWN = 0x104, VK_SPACE = 0x20;
  const int VK_CONTROL = 0x11, VK_MENU = 0x12, WM_TIMER = 0x113;
  const uint LLKHF_INJECTED = 0x10, INPUT_KEYBOARD = 1, KEYEVENTF_UNICODE = 0x4, KEYEVENTF_KEYUP = 0x2;

  [StructLayout(LayoutKind.Sequential)]
  struct KBDLLHOOKSTRUCT { public uint vkCode, scanCode, flags, time; public IntPtr extra; }
  [StructLayout(LayoutKind.Sequential)]
  struct KEYBDINPUT { public ushort wVk, wScan; public uint dwFlags, time; public IntPtr dwExtraInfo; }
  // INPUT is a union whose largest member (MOUSEINPUT) makes it 40 bytes on 64-bit Windows.
  [StructLayout(LayoutKind.Explicit, Size = 40)]
  struct INPUT { [FieldOffset(0)] public uint type; [FieldOffset(8)] public KEYBDINPUT ki; }
  [StructLayout(LayoutKind.Sequential)]
  struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam, lParam; public uint time; public int x, y; }

  delegate IntPtr HookProc(int nCode, IntPtr wParam, IntPtr lParam);
  [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SetWindowsHookEx(int id, HookProc proc, IntPtr hMod, uint thread);
  [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr hook);
  [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr hook, int nCode, IntPtr wParam, IntPtr lParam);
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
  [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);
  [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
  [DllImport("user32.dll")] static extern int GetMessage(out MSG msg, IntPtr hwnd, uint min, uint max);
  [DllImport("kernel32.dll")] static extern IntPtr GetModuleHandle(string name);
  [DllImport("user32.dll")] static extern UIntPtr SetTimer(IntPtr hwnd, UIntPtr id, uint ms, IntPtr proc);

  static readonly HookProc proc = Hook;   // kept alive: the hook calls it for as long as it is installed
  static IntPtr hook = IntPtr.Zero;
  static string[] apps = new string[0];
  public static int Caught, Renewed, Seen;
  public static string LastFront = "";
  // Decision 214b (12-05, 11:18: a space typed into VS Code e-stopped the robot with this running):
  // Windows silently removes a low-level hook whose callback is ever too slow, and the newest hook is
  // asked first, so a Driver Station that hooks again (a robot code restart) goes ahead of it. So the
  // callback stays cheap (each process's answer is remembered, never looked up on every key) and the
  // hook is installed again every second: always the newest, and back within a second if removed.
  static readonly System.Collections.Generic.Dictionary<uint, bool> chatPids = new System.Collections.Generic.Dictionary<uint, bool>();

  static readonly System.Collections.Generic.Dictionary<uint, string> pidNames = new System.Collections.Generic.Dictionary<uint, string>();

  // Decision 214c (12-05: 0 spaces made safe in two hours, and two more e-stops): which program the
  // space went to, so a name that doesn't match is seen, not guessed.
  static string FrontName() {
    uint pid;
    GetWindowThreadProcessId(GetForegroundWindow(), out pid);
    string name;
    if (pidNames.TryGetValue(pid, out name)) return name;
    try { name = Process.GetProcessById((int)pid).ProcessName; } catch (ArgumentException) { name = "?"; }
    if (pidNames.Count > 500) pidNames.Clear();
    pidNames[pid] = name;
    return name;
  }

  static bool ChatInFront() {
    uint pid;
    GetWindowThreadProcessId(GetForegroundWindow(), out pid);
    bool chat;
    if (chatPids.TryGetValue(pid, out chat)) return chat;
    chat = false;
    try {
      string name = Process.GetProcessById((int)pid).ProcessName;
      foreach (string a in apps) {
        if (string.Equals(a, name, StringComparison.OrdinalIgnoreCase)) chat = true;
      }
    } catch (ArgumentException) { }
    if (chatPids.Count > 500) chatPids.Clear();
    chatPids[pid] = chat;
    return chat;
  }

  /** Installs the hook again (the new one first, then the old one goes: never a moment without). */
  static void Renew() {
    IntPtr fresh = SetWindowsHookEx(WH_KEYBOARD_LL, proc, GetModuleHandle(null), 0);
    if (fresh == IntPtr.Zero) return;
    IntPtr old = hook;
    hook = fresh;
    if (old != IntPtr.Zero) UnhookWindowsHookEx(old);
    Renewed++;
  }

  static void TypeSpaceCharacter() {
    INPUT[] ins = new INPUT[2];
    ins[0].type = INPUT_KEYBOARD; ins[0].ki.wScan = 0x20; ins[0].ki.dwFlags = KEYEVENTF_UNICODE;
    ins[1].type = INPUT_KEYBOARD; ins[1].ki.wScan = 0x20; ins[1].ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;
    SendInput(2, ins, Marshal.SizeOf(typeof(INPUT)));
  }

  static IntPtr Hook(int nCode, IntPtr wParam, IntPtr lParam) {
    if (nCode >= 0) {
      KBDLLHOOKSTRUCT k = (KBDLLHOOKSTRUCT)Marshal.PtrToStructure(lParam, typeof(KBDLLHOOKSTRUCT));
      if (k.vkCode == VK_SPACE && (k.flags & LLKHF_INJECTED) == 0 && ((int)wParam == WM_KEYDOWN || (int)wParam == WM_SYSKEYDOWN)) {
        Seen++;
        LastFront = FrontName();
      }
      if (k.vkCode == VK_SPACE && (k.flags & LLKHF_INJECTED) == 0 && ChatInFront()) {
        int msg = (int)wParam;
        bool chord = (GetAsyncKeyState(VK_CONTROL) & 0x8000) != 0 || (GetAsyncKeyState(VK_MENU) & 0x8000) != 0;
        if ((msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN) && !chord) {
          TypeSpaceCharacter();
          Caught++;
        }
        return (IntPtr)1;   // the space-bar key itself goes no further: not to the window, not to the Driver Station
      }
    }
    return CallNextHookEx(hook, nCode, wParam, lParam);
  }

  public static void Run(string[] appNames) {
    apps = appNames;
    hook = SetWindowsHookEx(WH_KEYBOARD_LL, proc, GetModuleHandle(null), 0);
    if (hook == IntPtr.Zero) throw new InvalidOperationException("Windows refused the keyboard hook (error " + Marshal.GetLastWin32Error() + ").");
    SetTimer(IntPtr.Zero, UIntPtr.Zero, 1000, IntPtr.Zero);
    DateTime said = DateTime.Now;
    try {
      MSG m;
      while (GetMessage(out m, IntPtr.Zero, 0, 0) > 0) {
        if (m.message != WM_TIMER) continue;
        Renew();
        if ((DateTime.Now - said).TotalSeconds >= 60) {
          said = DateTime.Now;
          Console.WriteLine(DateTime.Now.ToString("h:mm tt") + "  on: " + Seen + " spaces seen, " + Caught + " made safe"
            + (Seen > 0 ? "; the last went to '" + LastFront + "'" : "") + ". Hook renewed every second.");
        }
      }
    } finally {
      UnhookWindowsHookEx(hook);
    }
  }
}
'@

$ds = Get-Process DriverStation -ErrorAction SilentlyContinue | Select-Object -First 1
if ($ds) {
    Write-Host "Driver Station running since $($ds.StartTime.ToString('h:mm tt')): good, this starts after it." -ForegroundColor Green
} else {
    Write-Host "The Driver Station isn't running. Start it first, then start this again: it only works when it starts after the Driver Station." -ForegroundColor Yellow
}
Write-Host "Space guard on for: $($Apps -join ', '). Spaces typed there are typed as text, not the space-bar key."
Write-Host "Everywhere else the space bar still e-stops the robot. Enter still disables it everywhere."
Write-Host "Restart this after the Driver Station restarts. Close this window to stop."
# Decision 214b: a busy laptop must not make the hook's callback slow (Windows drops a slow hook).
try { [System.Diagnostics.Process]::GetCurrentProcess().PriorityClass = 'High' } catch { }
[SpaceGuard]::Run($Apps)
