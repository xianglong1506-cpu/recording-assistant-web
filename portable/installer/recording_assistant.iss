; 录音分析助手 — Windows 一键安装脚本（Inno Setup 6，无需管理员权限）
; 编译示例：
;   ISCC /DAppVersion=1.0.5 /DPkgDir=..\..\dist_portable\recording-assistant-web-1.0.5-win /DOutDir=..\..\dist_portable recording_assistant.iss

#ifndef AppVersion
  #define AppVersion "1.0.5"
#endif

#ifndef PkgDir
  #define PkgDir "..\..\dist_portable\recording-assistant-web-1.0.5-win"
#endif

#ifndef OutDir
  #define OutDir "..\..\dist_portable"
#endif

[Setup]
AppId={{8F5E3A21-6C4D-4B9E-9A12-3D7E8F901234}
AppName=录音分析助手
AppVersion={#AppVersion}
AppVerName=录音分析助手 {#AppVersion}
AppPublisher=录音分析助手
DefaultDirName={localappdata}\Programs\录音分析助手
DefaultGroupName=录音分析助手
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DisableProgramGroupPage=yes
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\录音分析助手.exe
OutputDir={#OutDir}
OutputBaseFilename=RecordingAssistant-Setup
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
#ifdef UseChinese
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#else
Name: "english"; MessagesFile: "compiler:Default.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "在桌面创建「录音分析助手」快捷方式"; GroupDescription: "快捷方式："; Flags: checkedonce

[Files]
; 拷贝便携包内的全部程序文件；绝不覆盖或清空用户的 data 目录
Source: "{#PkgDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "data\*,app\data\*"

[Icons]
Name: "{autoprograms}\录音分析助手"; Filename: "{app}\录音分析助手.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\录音分析助手"; Filename: "{app}\录音分析助手.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\录音分析助手.exe"; Description: "立即启动录音分析助手"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  MarkerPath: String;
begin
  if CurStep = ssPostInstall then
  begin
    { 写入安装版标记，避免免安装逻辑重复建桌面快捷方式 }
    MarkerPath := ExpandConstant('{app}\app\.installed');
    SaveStringToFile(MarkerPath, 'installed', False);
  end;
end;
