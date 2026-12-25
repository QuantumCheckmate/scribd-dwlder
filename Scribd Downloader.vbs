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

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
runPy = fso.BuildPath(scriptDir, "run.py")

If Not fso.FileExists(runPy) Then
    MsgBox MissingRunMessage(scriptLang), vbCritical, "Scribd PDF Downloader"
    WScript.Quit 1
End If

shell.CurrentDirectory = scriptDir

Dim started
started = False

' wscript is a GUI process, and pythonw is a GUI process, so no console
' window is ever created. The window style 0 also keeps the fallback
' python.exe (and any helper console) completely hidden.
On Error Resume Next

' Prefer the Python launcher so the newest installed Python 3 is selected.
Err.Clear
shell.Run "pyw -3 """ & runPy & """", 0, False
If Err.Number = 0 Then started = True

If Not started Then
    Err.Clear
    shell.Run "pythonw """ & runPy & """", 0, False
    If Err.Number = 0 Then started = True
End If

If Not started Then
    Err.Clear
    shell.Run "python """ & runPy & """", 0, False
    If Err.Number = 0 Then started = True
End If

On Error GoTo 0

If Not started Then
    MsgBox PythonMissingMessage(scriptLang), vbCritical, "Scribd PDF Downloader"
    WScript.Quit 1
End If

WScript.Quit 0
