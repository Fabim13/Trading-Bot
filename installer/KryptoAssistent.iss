; Inno Setup – erzeugt KryptoAssistent-Setup.exe (Installation ohne Administratorrechte)
#ifndef Version
  #define Version "1.0.0"
#endif

[Setup]
AppId={{6B1B4C0E-6D52-4D77-A3B6-0C7F5C9E4A11}
AppName=Krypto-Assistent
AppVersion={#Version}
AppPublisher=Krypto-Assistent
DefaultDirName={autopf}\KryptoAssistent
DefaultGroupName=Krypto-Assistent
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=KryptoAssistent-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\KryptoAssistent.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Symbol auf dem Desktop anlegen"; GroupDescription: "Zusätzliche Symbole:"
Name: "autostart"; Description: "Mit Windows starten (empfohlen, damit der Wächter regelmäßig läuft)"; GroupDescription: "Zusätzliche Symbole:"; Flags: unchecked

[Files]
Source: "..\dist\KryptoAssistent\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Krypto-Assistent"; Filename: "{app}\KryptoAssistent.exe"
Name: "{autodesktop}\Krypto-Assistent"; Filename: "{app}\KryptoAssistent.exe"; Tasks: desktopicon
Name: "{userstartup}\Krypto-Assistent"; Filename: "{app}\KryptoAssistent.exe"; Tasks: autostart

[Run]
Filename: "{app}\KryptoAssistent.exe"; Description: "Krypto-Assistent jetzt starten (Tipp: erst nach ein paar Sekunden, Windows prüft neue Dateien noch)"; Flags: nowait postinstall skipifsilent unchecked

[UninstallDelete]
; Einstellungen und Protokolle in %APPDATA%\KryptoAssistent bleiben bewusst erhalten.
Type: filesandordirs; Name: "{app}"
