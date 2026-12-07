' Launch without a console, using paths relative to this script.
' Prefer the release virtual environment and keep PATH support for older installs.

Option Explicit

Dim fso, shell, here, target, python

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

here = fso.GetParentFolderName(WScript.ScriptFullName)
target = fso.BuildPath(here, "prompt_optimizer_clipboard.py")
python = fso.BuildPath(here, ".venv\Scripts\pythonw.exe")
If Not fso.FileExists(python) And LCase(fso.GetFileName(here)) = "src" Then
    python = fso.BuildPath(fso.GetParentFolderName(here), ".venv\Scripts\pythonw.exe")
End If
If Not fso.FileExists(python) Then python = "pythonw.exe"

If Not fso.FileExists(target) Then
    MsgBox "Could not find " & target, 16, "Prompt Optimizer"
    WScript.Quit 1
End If

shell.CurrentDirectory = here

' Hide the window and return without waiting.
On Error Resume Next
shell.Run Chr(34) & python & Chr(34) & " " & Chr(34) & target & Chr(34), 0, False
If Err.Number <> 0 Then
    MsgBox "Could not start Python. Verify the release virtual environment or PATH." & vbCrLf & _
           Err.Description, 16, "Prompt Optimizer"
    WScript.Quit 1
End If
