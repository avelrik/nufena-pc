param([string]$action, [string]$a, [string]$b)
$log = 'C:\srv\inp.log'
function Log($m) { try { Add-Content -Path $log -Value ((Get-Date).ToString('HH:mm:ss') + ' ' + $m) } catch {} }
Add-Type -Namespace W -Name U -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
[DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, int e);
[DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, int extra);
'@
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class UInput {
  [StructLayout(LayoutKind.Sequential)] public struct MOUSEINPUT { public int dx; public int dy; public uint mouseData; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
  [StructLayout(LayoutKind.Sequential)] public struct KEYBDINPUT { public ushort wVk; public ushort wScan; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
  [StructLayout(LayoutKind.Explicit)] public struct INPUTUNION { [FieldOffset(0)] public MOUSEINPUT mi; [FieldOffset(0)] public KEYBDINPUT ki; }
  [StructLayout(LayoutKind.Sequential)] public struct INPUT { public uint type; public INPUTUNION u; }
  [DllImport("user32.dll", SetLastError=true)] public static extern uint SendInput(uint n, INPUT[] p, int cb);
  public static string TypeUnicode(string s) {
    int sent = 0;
    foreach (char c in s) {
      INPUT[] a = new INPUT[2];
      a[0].type = 1; a[0].u.ki.wVk = 0; a[0].u.ki.wScan = (ushort)c; a[0].u.ki.dwFlags = 0x0004;
      a[1].type = 1; a[1].u.ki.wVk = 0; a[1].u.ki.wScan = (ushort)c; a[1].u.ki.dwFlags = 0x0006;
      uint r = SendInput(2, a, Marshal.SizeOf(typeof(INPUT)));
      if (r != 2) return "SENDFAIL after " + sent + " err " + Marshal.GetLastWin32Error() + " size " + Marshal.SizeOf(typeof(INPUT));
      sent++;
      System.Threading.Thread.Sleep(2);
    }
    return "OK sent " + sent + " of " + s.Length;
  }
}
'@
if ($action -eq 'click') {
  [W.U]::SetCursorPos([int]$a, [int]$b) | Out-Null
  Start-Sleep -Milliseconds 80
  [W.U]::mouse_event(0x0002,0,0,0,0)
  [W.U]::mouse_event(0x0004,0,0,0,0)
  Log "click $a $b"
} elseif ($action -eq 'dblclick') {
  [W.U]::SetCursorPos([int]$a, [int]$b) | Out-Null
  Start-Sleep -Milliseconds 80
  [W.U]::mouse_event(0x0002,0,0,0,0); [W.U]::mouse_event(0x0004,0,0,0,0)
  Start-Sleep -Milliseconds 60
  [W.U]::mouse_event(0x0002,0,0,0,0); [W.U]::mouse_event(0x0004,0,0,0,0)
  Log "dblclick $a $b"
} elseif ($action -eq 'type') {
  $t = [IO.File]::ReadAllText('C:\srv\payload.txt', [Text.Encoding]::UTF8)
  $r = [UInput]::TypeUnicode($t)
  Log ("type " + $r)
} elseif ($action -eq 'key') {
  $vk = [byte][int]$a
  [W.U]::keybd_event($vk,0,0,0)
  [W.U]::keybd_event($vk,0,2,0)
  Log "key $vk"
} elseif ($action -eq 'combo') {
  $mods = @()
  foreach ($p in $a.Split(',')) { if ($p -ne '') { $mods += [byte][int]$p } }
  foreach ($m in $mods) { [W.U]::keybd_event($m,0,0,0) }
  Start-Sleep -Milliseconds 60
  $vk = [byte][int]$b
  [W.U]::keybd_event($vk,0,0,0)
  [W.U]::keybd_event($vk,0,2,0)
  Start-Sleep -Milliseconds 60
  foreach ($m in $mods) { [W.U]::keybd_event($m,0,2,0) }
  Log ("combo " + $a + " " + $b)
} elseif ($action -eq 'clip') {
  $t = [IO.File]::ReadAllText('C:\srv\payload.txt', [Text.Encoding]::UTF8)
  Set-Clipboard -Value $t
  Log ("clip chars " + $t.Length)
}
