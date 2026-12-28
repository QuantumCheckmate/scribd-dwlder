Option Explicit

Dim shell, fso, scriptDir, runPy, scriptLang
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptLang = GetLanguage()

Function GetLanguage()
    Dim raw
    raw = LCase(Trim(shell.ExpandEnvironmentStrings("%SCRIBD_LANG%")))
    Select Case raw
        Case "ro", "romanian", "romana"
            GetLanguage = "ro"
        Case "fr", "french", "francais"
            GetLanguage = "fr"
        Case "de", "german", "deutsch"
            GetLanguage = "de"
        Case Else
            GetLanguage = "en"
    End Select
End Function

Function Localize(ByVal text)
    text = Replace(text, "{ab}", ChrW(&H103))
    text = Replace(text, "{acirc}", ChrW(&HE2))
    text = Replace(text, "{icirc}", ChrW(&HEE))
    text = Replace(text, "{scomma}", ChrW(&H219))
    text = Replace(text, "{tcomma}", ChrW(&H21B))
    text = Replace(text, "{eacute}", ChrW(&HE9))
    text = Replace(text, "{ecirc}", ChrW(&HEA))
    text = Replace(text, "{egrave}", ChrW(&HE8))
    text = Replace(text, "{agrave}", ChrW(&HE0))
    text = Replace(text, "{ccedil}", ChrW(&HE7))
    text = Replace(text, "{ocirc}", ChrW(&HF4))
    text = Replace(text, "{auml}", ChrW(&HE4))
    text = Replace(text, "{ouml}", ChrW(&HF6))
    text = Replace(text, "{uuml}", ChrW(&HFC))
    text = Replace(text, "{eszett}", ChrW(&HDF))
    Localize = text
End Function

Function MissingRunMessage(ByVal lang)
    Select Case lang
        Case "ro"
            MissingRunMessage = Localize( _
                "Nu s-a putut g{ab}si run.py l{acirc}ng{ab} acest lansator." & vbCrLf & vbCrLf & _
                "P{ab}streaz{ab} Scribd Downloader.vbs {icirc}n acela{scomma}i dosar cu run.py.")
        Case "fr"
            MissingRunMessage = Localize( _
                "Impossible de trouver run.py {agrave} c{ocirc}t{eacute} de ce lanceur." & vbCrLf & vbCrLf & _
                "Conservez Scribd Downloader.vbs dans le m{ecirc}me dossier que run.py.")
        Case "de"
            MissingRunMessage = Localize( _
                "run.py konnte neben diesem Starter nicht gefunden werden." & vbCrLf & vbCrLf & _
                "Behalte Scribd Downloader.vbs im selben Ordner wie run.py.")
        Case Else
            MissingRunMessage = "Could not find run.py next to this launcher." & vbCrLf & vbCrLf & _
                "Keep Scribd Downloader.vbs in the same folder as run.py."
    End Select
End Function

Function PythonMissingMessage(ByVal lang)
    Select Case lang
        Case "ro"
            PythonMissingMessage = Localize( _
                "Python nu a fost g{ab}sit." & vbCrLf & vbCrLf & _
                "Instaleaz{ab} Python 3.10 sau mai nou {scomma}i asigur{ab}-te c{ab} ""pythonw"" este {icirc}n PATH," & vbCrLf & _
                "apoi ruleaz{ab}: pip install -r requirements.txt")
        Case "fr"
            PythonMissingMessage = Localize( _
                "Python est introuvable." & vbCrLf & vbCrLf & _
                "Installez Python 3.10 ou plus r{eacute}cent et assurez-vous que ""pythonw"" est dans le PATH," & vbCrLf & _
                "puis ex{eacute}cutez : pip install -r requirements.txt")
        Case "de"
            PythonMissingMessage = Localize( _
                "Python wurde nicht gefunden." & vbCrLf & vbCrLf & _
                "Installiere Python 3.10 oder neuer und stelle sicher, dass ""pythonw"" im PATH ist," & vbCrLf & _
                "f{uuml}hre dann aus: pip install -r requirements.txt")
        Case Else
            PythonMissingMessage = "Python was not found." & vbCrLf & vbCrLf & _
                "Install Python 3.10 or newer and make sure ""pythonw"" is on PATH," & vbCrLf & _
                "then run: pip install -r requirements.txt"
    End Select
End Function

Function StartInterpreter(ByVal interpreter)
    Dim command, windowInterpreter
    windowInterpreter = fso.BuildPath( _
        fso.GetParentFolderName(interpreter), "pythonw.exe")
    If fso.FileExists(windowInterpreter) Then
        command = """" & windowInterpreter & """ """ & runPy & """"
    Else
        command = """" & interpreter & """ """ & runPy & """"
    End If
    On Error Resume Next
    shell.Run command, 0, False
    StartInterpreter = (Err.Number = 0)
End Function

Function FindPathPythonw()
    Dim folder, pythonPath
    FindPathPythonw = ""
    ' Match the first PATH installation of python.exe and its windowless sibling.
    For Each folder In Split(scriptDir & ";" & shell.ExpandEnvironmentStrings("%PATH%"), ";")
        folder = Replace(Trim(folder), """", "")
        If folder <> "" Then
            pythonPath = fso.BuildPath(folder, "python.exe")
            If fso.FileExists(pythonPath) Then
                pythonPath = fso.BuildPath(folder, "pythonw.exe")
                If fso.FileExists(pythonPath) Then FindPathPythonw = pythonPath
                Exit Function
            End If
        End If
    Next
End Function

Sub TryPathPythonw()
    Dim pythonPath, exitCode
    pythonPath = FindPathPythonw()
    If pythonPath = "" Then Exit Sub

    ' On a normal launch, run.py validates its environment and opens the GUI
    ' in this process. If Python cannot run the app, try the probes below.
    On Error Resume Next
    exitCode = shell.Run("""" & pythonPath & """ """ & runPy & """ --try-environment", 0, True)
    If Err.Number = 0 Then
        If exitCode = 0 Then WScript.Quit 0
        If exitCode = 3 Then WScript.Quit 1
    End If
End Sub

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
runPy = fso.BuildPath(scriptDir, "run.py")

If Not fso.FileExists(runPy) Then
    MsgBox MissingRunMessage(scriptLang), vbCritical, "Scribd PDF Downloader"
    WScript.Quit 1
End If

shell.CurrentDirectory = scriptDir
TryPathPythonw

Dim consoleCommands, launcherArgs
Dim checkCode, candidate, started, interpreterPath, firstPath, healthyPath
consoleCommands = Array("python", "py")
launcherArgs = Array("", " -3")
firstPath = ""
healthyPath = ""
started = False

' Check the actual environment before launching. The newest Python is not
' necessarily the one where the user installed the dependencies.
checkCode = "import sys; from pathlib import Path; Path(sys.argv[1]).write_text(sys.executable, encoding='utf-16'); sys.version_info >= (3, 10) or sys.exit(1); import tkinter, run; run._check_packages()"

Function ProbeInterpreter(ByVal executable, ByRef interpreter)
    Dim probeFile, output, command, returnCode
    interpreter = ""
    ProbeInterpreter = False

    ' Run can hide the console. Use a temporary file to retrieve sys.executable.
    On Error Resume Next
    probeFile = fso.BuildPath(fso.GetSpecialFolder(2), fso.GetTempName())
    Set output = fso.CreateTextFile(probeFile, False)
    If Err.Number <> 0 Then Exit Function
    output.Close

    command = executable & " -c """ & checkCode & """ """ & probeFile & """"
    returnCode = shell.Run(command, 0, True)
    If Err.Number = 0 Then
        If fso.GetFile(probeFile).Size > 0 Then
            Set output = fso.OpenTextFile(probeFile, 1, False, -1)
            If Err.Number = 0 Then
                interpreter = output.ReadAll()
                output.Close
            End If
        End If
    End If
    fso.DeleteFile probeFile
    ProbeInterpreter = (returnCode = 0 And fso.FileExists(interpreter))
End Function

For candidate = 0 To UBound(consoleCommands)
    If ProbeInterpreter(consoleCommands(candidate) & launcherArgs(candidate), interpreterPath) Then
        healthyPath = interpreterPath
        Exit For
    End If
    If firstPath = "" And fso.FileExists(interpreterPath) Then
        firstPath = interpreterPath
    End If
Next

If healthyPath <> "" Then
    started = StartInterpreter(healthyPath)
End If

' If every installed interpreter is missing something, launch the first
' available one so run.py can show the precise package/Tkinter/version error.
If Not started And firstPath <> "" Then
    started = StartInterpreter(firstPath)
End If

If Not started Then
    MsgBox PythonMissingMessage(scriptLang), vbCritical, "Scribd PDF Downloader"
    WScript.Quit 1
End If

WScript.Quit 0
