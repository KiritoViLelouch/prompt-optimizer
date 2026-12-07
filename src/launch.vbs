Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\o\.prompt-optimizer"
WshShell.Run """C:\Users\o\AppData\Local\Programs\Python\Python312\pythonw.exe"" ""C:\Users\o\.prompt-optimizer\prompt_optimizer_clipboard.py""", 0, False
