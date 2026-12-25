Option Explicit

Dim shell, fso, scriptDir, runPy
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
runPy = fso.BuildPath(scriptDir, "run.py")

If Not fso.FileExists(runPy) Then
    MsgBox "Could not find run.py next to this launcher." & vbCrLf & vbCrLf & _
           "Keep Scribd Downloader.vbs in the same folder as run.py.", _
           vbCritical, "Scribd PDF Downloader"
    WScript.Quit 1
End If

shell.CurrentDirectory = scriptDir

Dim started
started = False

' wscript is a GUI process, and pythonw is a GUI process, so no console
' window is ever created. The window style 0 also keeps the fallback
' python.exe (and any helper console) completely hidden.
On Error Resume Next

Err.Clear
shell.Run "pythonw """ & runPy & """", 0, False
If Err.Number = 0 Then started = True

If Not started Then
    Err.Clear
    shell.Run "pyw -3 """ & runPy & """", 0, False
    If Err.Number = 0 Then started = True
End If

If Not started Then
    Err.Clear
    shell.Run "python """ & runPy & """", 0, False
    If Err.Number = 0 Then started = True
End If

On Error GoTo 0

If Not started Then
    MsgBox "Python was not found." & vbCrLf & vbCrLf & _
           "Install Python 3.10 or newer and make sure ""pythonw"" is on PATH," & vbCrLf & _
           "then run: pip install -r requirements.txt", _
           vbCritical, "Scribd PDF Downloader"
    WScript.Quit 1
End If

WScript.Quit 0
