[Setup]
AppName=Salvaged Component Notebook
AppVersion=1.0
DefaultDirName={%USERPROFILE}\SalvagedComponentNotebook
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=SalvagedComponentNotebook_Setup
SetupIconFile=notebook.ico
UninstallDisplayIcon={app}\notebook.ico
Compression=lzma2
SolidCompression=yes

[Files]
Source: "dist\SalvagedComponentNotebook.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "notebook.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Salvaged Component Notebook"; Filename: "{app}\SalvagedComponentNotebook.exe"; IconFilename: "{app}\notebook.ico"
Name: "{userdesktop}\Salvaged Component Notebook"; Filename: "{app}\SalvagedComponentNotebook.exe"; IconFilename: "{app}\notebook.ico"

[Run]
Filename: "{app}\SalvagedComponentNotebook.exe"; Description: "Open the app"; Flags: nowait postinstall skipifsilent
