' 无控制台窗口启动 Prompt Optimizer。
' 用脚本自身所在目录定位主程序，不写死任何绝对路径。
' 需要 pythonw.exe 在 PATH 上；否则改下面的 CMD 为完整路径。

Option Explicit

Dim fso, shell, here, target

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

here = fso.GetParentFolderName(WScript.ScriptFullName)
target = fso.BuildPath(here, "prompt_optimizer_clipboard.py")

If Not fso.FileExists(target) Then
    MsgBox "找不到 " & target, 16, "Prompt Optimizer"
    WScript.Quit 1
End If

shell.CurrentDirectory = here

' 0 = 隐藏窗口, False = 不等待退出
On Error Resume Next
shell.Run "pythonw.exe """ & target & """", 0, False
If Err.Number <> 0 Then
    MsgBox "启动失败，请确认 pythonw.exe 在 PATH 上。" & vbCrLf & vbCrLf & _
           "错误：" & Err.Description, 16, "Prompt Optimizer"
    WScript.Quit 1
End If
