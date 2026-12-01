' GXW Projector launcher: starts run.bat with no console window.
' run.bat hands off to this file once everything is installed; the "GXW Projector" shortcut points here too.
Option Explicit
Dim fso, sh, dir, q
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
q = Chr(34)
' 0 = hidden window, False = do not wait
sh.Run "cmd /c " & q & q & dir & "\run.bat" & q & " --hidden" & q, 0, False
