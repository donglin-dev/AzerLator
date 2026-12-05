#ifndef AppVersion
  #error 缺少 /DAppVersion=
#endif
#ifndef SourceDir
  #error 缺少 /DSourceDir=
#endif
#ifndef OutputDir
  #error 缺少 /DOutputDir=
#endif
#ifndef OutputBaseFilename
  #error 缺少 /DOutputBaseFilename=
#endif

#define InstallDir "{localappdata}\Programs\AzerLingo"

[Setup]
AppId={{E79C89D3-B393-4990-A390-BBF18FEB5B24}
AppName=AzerLingo
AppVersion={#AppVersion}
UninstallDisplayName=AzerLingo
DefaultDirName={#InstallDir}
PrivilegesRequired=lowest
DisableDirPage=yes
UsePreviousAppDir=no
DisableProgramGroupPage=yes
AppMutex=AzerLingo.Instance
CloseApplications=no
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\assets\icon\azerlingo.ico
UninstallDisplayIcon={app}\AzerLingo.exe
Compression=lzma2
WizardStyle=modern
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage
UsePreviousLanguage=yes
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseFilename}

[Languages]
Name: "english"; MessagesFile: "Default.isl"
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "chinesetraditional"; MessagesFile: "ChineseTraditional.isl"
Name: "japanese"; MessagesFile: "Japanese.isl"

[CustomMessages]
english.LaunchProgram=Launch AzerLingo and install the color block in the game
chinesesimplified.LaunchProgram=启动 AzerLingo 并安装游戏里的色块
chinesetraditional.LaunchProgram=啟動 AzerLingo 並安裝遊戲裡的色塊
japanese.LaunchProgram=AzerLingo を起動して、ゲーム内のカラーブロックをインストールする
english.SameVersionQuestion=AzerLingo %1 is already installed. Install it again?
chinesesimplified.SameVersionQuestion=AzerLingo %1 已经安装。要重新安装吗？
chinesetraditional.SameVersionQuestion=AzerLingo %1 已經安裝。要重新安裝嗎？
japanese.SameVersionQuestion=AzerLingo %1 はすでにインストールされています。再インストールしますか？
english.NewerVersionNotice=A newer AzerLingo %1 is already installed on this computer. This installer is %2 and will not install.
chinesesimplified.NewerVersionNotice=这台电脑上已经安装了更新的 AzerLingo %1。这个安装程序是 %2，不会安装。
chinesetraditional.NewerVersionNotice=這台電腦上已經安裝了較新的 AzerLingo %1。這個安裝程式是 %2，不會安裝。
japanese.NewerVersionNotice=このPCには、より新しい AzerLingo %1 がインストールされています。このインストーラーは %2 のため、インストールしません。
english.FixedLocation=AzerLingo can only be installed to its fixed location. The install location cannot be changed.
chinesesimplified.FixedLocation=AzerLingo 只能安装到固定的位置，不支持更改安装位置。
chinesetraditional.FixedLocation=AzerLingo 只能安裝到固定的位置，不支援變更安裝位置。
japanese.FixedLocation=AzerLingo は決まった場所にしかインストールできません。インストール先は変更できません。
english.UninstallTitle=Uninstall AzerLingo
chinesesimplified.UninstallTitle=卸载 AzerLingo
chinesetraditional.UninstallTitle=解除安裝 AzerLingo
japanese.UninstallTitle=AzerLingo のアンインストール
english.DataQuestion=Also delete settings, the API key, logs, translation history and usage statistics?
chinesesimplified.DataQuestion=是否同时删除设置、API Key、日志、翻译历史和用量统计？
chinesetraditional.DataQuestion=是否同時刪除設定、API Key、日誌、翻譯歷史和用量統計？
japanese.DataQuestion=設定、APIキー、ログ、翻訳履歴、使用量の記録も削除しますか？
english.KeepData=Keep
chinesesimplified.KeepData=保留
chinesetraditional.KeepData=保留
japanese.KeepData=残す
english.DeleteData=Delete
chinesesimplified.DeleteData=删除
chinesetraditional.DeleteData=刪除
japanese.DeleteData=削除する
english.ContinueButton=Continue
chinesesimplified.ContinueButton=继续
chinesetraditional.ContinueButton=繼續
japanese.ContinueButton=続行
english.CancelButton=Cancel
chinesesimplified.CancelButton=取消
chinesetraditional.CancelButton=取消
japanese.CancelButton=キャンセル
english.Uninstalled=AzerLingo has been uninstalled.
chinesesimplified.Uninstalled=AzerLingo 已卸载。
chinesetraditional.Uninstalled=AzerLingo 已解除安裝。
japanese.Uninstalled=AzerLingo をアンインストールしました。
english.BlockLocations=The color block files are in the _forever_\Interface\AddOns\AzerLingo folder of the game folder. The size and position settings of the color block are in a file named AzerLingo.lua under the _forever_\WTF folder of the game folder. Delete them by hand if needed.
chinesesimplified.BlockLocations=游戏里的色块文件在游戏目录的 _forever_\Interface\AddOns\AzerLingo 文件夹；色块的大小和位置设置在游戏目录的 _forever_\WTF 文件夹下名为 AzerLingo.lua 的文件里，需要时请手动删除。
chinesetraditional.BlockLocations=遊戲裡的色塊檔案在遊戲目錄的 _forever_\Interface\AddOns\AzerLingo 資料夾；色塊的大小和位置設定在遊戲目錄的 _forever_\WTF 資料夾下名為 AzerLingo.lua 的檔案裡，需要時請手動刪除。
japanese.BlockLocations=ゲーム内のカラーブロックのファイルは、ゲームフォルダーの _forever_\Interface\AddOns\AzerLingo フォルダーにあります。カラーブロックの大きさと位置の設定は、ゲームフォルダーの _forever_\WTF フォルダーにある AzerLingo.lua というファイルに保存されています。必要なときは手動で削除してください。
english.CleanupIncomplete=The automatic cleanup did not finish this time. Delete the _forever_\Interface\AddOns\AzerLingo folder in the game folder by hand. If you had turned on starting with Windows, check under Startup apps in Task Manager that AzerLingo is no longer listed.
chinesesimplified.CleanupIncomplete=这次没能自动清理完：请手动删除游戏目录里的 _forever_\Interface\AddOns\AzerLingo 文件夹；如果开启过开机自动启动，请在任务管理器的「启动应用」里确认 AzerLingo 已不在列表中。
chinesetraditional.CleanupIncomplete=這次沒能自動清理完：請手動刪除遊戲目錄裡的 _forever_\Interface\AddOns\AzerLingo 資料夾；如果開啟過開機自動啟動，請在工作管理員的「啟動應用程式」裡確認 AzerLingo 已不在清單中。
japanese.CleanupIncomplete=今回は自動で片付けきれませんでした。ゲームフォルダーの _forever_\Interface\AddOns\AzerLingo フォルダーを手動で削除してください。Windows の起動時に自動で起動する設定をオンにしていた場合は、タスクマネージャーの「スタートアップ アプリ」に AzerLingo が残っていないことを確認してください。
english.BlockRemoved=The color block files that could be found were deleted.
chinesesimplified.BlockRemoved=已删除能找到的色块文件。
chinesetraditional.BlockRemoved=已刪除能找到的色塊檔案。
japanese.BlockRemoved=見つかったカラーブロックのファイルは削除しました。
english.DataKept=Settings, the API key, logs, translation history and usage statistics were kept in %LOCALAPPDATA%\AzerLingo.
chinesesimplified.DataKept=设置、API Key、日志、翻译历史和用量统计保留在 %LOCALAPPDATA%\AzerLingo。
chinesetraditional.DataKept=設定、API Key、日誌、翻譯歷史和用量統計保留在 %LOCALAPPDATA%\AzerLingo。
japanese.DataKept=設定、APIキー、ログ、翻訳履歴、使用量の記録は %LOCALAPPDATA%\AzerLingo に残してあります。
english.DataMaybeLeft=Settings, the API key, logs, translation history and usage statistics may not have been fully deleted. Check the %LOCALAPPDATA%\AzerLingo folder and delete it by hand.
chinesesimplified.DataMaybeLeft=设置、API Key、日志、翻译历史和用量统计可能没有删除干净，请检查并手动删除 %LOCALAPPDATA%\AzerLingo 文件夹。
chinesetraditional.DataMaybeLeft=設定、API Key、日誌、翻譯歷史和用量統計可能沒有刪除乾淨，請檢查並手動刪除 %LOCALAPPDATA%\AzerLingo 資料夾。
japanese.DataMaybeLeft=設定、APIキー、ログ、翻訳履歴、使用量の記録が残っている可能性があります。%LOCALAPPDATA%\AzerLingo フォルダーを確認し、手動で削除してください。
english.DataDeleted=Settings, the API key, logs, translation history and usage statistics were deleted.
chinesesimplified.DataDeleted=设置、API Key、日志、翻译历史和用量统计已删除。
chinesetraditional.DataDeleted=設定、API Key、日誌、翻譯歷史和用量統計已刪除。
japanese.DataDeleted=設定、APIキー、ログ、翻訳履歴、使用量の記録を削除しました。
english.ReloadHint=If the game is running, type /reload in the chat box to make the color block disappear.
chinesesimplified.ReloadHint=游戏正在运行时，请在聊天框输入 /reload，色块才会消失。
chinesetraditional.ReloadHint=遊戲正在執行時，請在聊天框輸入 /reload，色塊才會消失。
japanese.ReloadHint=ゲームの実行中は、チャット欄に /reload と入力するとカラーブロックが消えます。
english.ApiKeyHint=If you no longer use it, delete this API key in the dashboard of the provider that issued it.
chinesesimplified.ApiKeyHint=不再使用时，请到提供 API Key 的服务商后台删除这个 API Key。
chinesetraditional.ApiKeyHint=不再使用時，請到提供 API Key 的服務商後台刪除這個 API Key。
japanese.ApiKeyHint=今後使わない場合は、APIキーの提供元の管理画面でこの APIキーを削除してください。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\addon"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\AzerLingo"; Filename: "{app}\AzerLingo.exe"
Name: "{autodesktop}\AzerLingo"; Filename: "{app}\AzerLingo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AzerLingo.exe"; Parameters: "--install-addon"; Description: "{cm:LaunchProgram}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\addon"
Type: files; Name: "{app}\install-language.txt"

[Code]
var
  DeleteData: Boolean;
  CleanupFailed: Boolean;
  ContinueButton: TNewButton;

function ProgramFile: String;
begin
  Result := ExpandConstant('{app}\AzerLingo.exe');
end;

procedure QuitRunningProgram(const ExePath: String);
var
  ResultCode: Integer;
begin
  if FileExists(ExePath) then
  begin
    if not Exec(ExePath, '--quit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
      Log('AzerLingo.exe --quit could not run: ' + SysErrorMessage(ResultCode))
    else if ResultCode <> 0 then
      Log('AzerLingo.exe --quit exit code ' + IntToStr(ResultCode));
  end;
end;

function IsPlainVersion(const Text: String): Boolean;
var
  Index: Integer;
  Dots: Integer;
begin
  Result := Length(Text) > 0;
  Dots := 0;
  for Index := 1 to Length(Text) do
  begin
    if Text[Index] = '.' then
    begin
      if (Index = 1) or (Index = Length(Text)) or (Text[Index - 1] = '.') then
        Result := False;
      Dots := Dots + 1;
    end
    else if (Text[Index] < '0') or (Text[Index] > '9') then
      Result := False;
  end;
  Result := Result and (Dots = 2);
end;

function InstalledVersion(var Version: String): Boolean;
begin
  Result := RegQueryStringValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{E79C89D3-B393-4990-A390-BBF18FEB5B24}_is1', 'DisplayVersion', Version) and IsPlainVersion(Version);
end;

function InstallAllowed: Boolean;
var
  Installed: String;
  InstalledPacked: Int64;
  OwnPacked: Int64;
  Order: Integer;
begin
  Result := True;
  if not InstalledVersion(Installed) then
    exit;
  if not StrToVersion(Installed, InstalledPacked) then
    exit;
  if not StrToVersion('{#AppVersion}', OwnPacked) then
    exit;
  Order := ComparePackedVersion(InstalledPacked, OwnPacked);
  if Order = 0 then
  begin
    if WizardSilent then
      Result := False
    else
      Result := SuppressibleMsgBox(FmtMessage(CustomMessage('SameVersionQuestion'), [Installed]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  end
  else if Order > 0 then
  begin
    if not WizardSilent then
      SuppressibleMsgBox(FmtMessage(CustomMessage('NewerVersionNotice'), [Installed, '{#AppVersion}']), mbInformation, MB_OK, IDOK);
    Result := False;
  end;
end;

function InitializeSetup: Boolean;
begin
  Result := InstallAllowed;
  if Result then
    QuitRunningProgram(ExpandConstant('{#InstallDir}\AzerLingo.exe'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if CompareText(ExpandConstant('{app}'), ExpandConstant('{#InstallDir}')) <> 0 then
  begin
    Result := CustomMessage('FixedLocation');
    exit;
  end;
  QuitRunningProgram(ProgramFile);
  Result := '';
end;

function ProgramLanguage: String;
begin
  if ActiveLanguage = 'chinesesimplified' then
    Result := 'zh-Hans'
  else if ActiveLanguage = 'chinesetraditional' then
    Result := 'zh-Hant'
  else if ActiveLanguage = 'japanese' then
    Result := 'ja'
  else
    Result := 'en';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not SaveStringToFile(ExpandConstant('{app}\install-language.txt'), ProgramLanguage, False) then
      Log('The chosen language could not be written next to the program');
  end;
end;

procedure ChoiceClick(Sender: TObject);
begin
  ContinueButton.Enabled := True;
end;

function ShowDataQuestion: Boolean;
var
  Form: TSetupForm;
  Question: TNewMemo;
  KeepButton: TNewRadioButton;
  DeleteButton: TNewRadioButton;
  CancelButton: TNewButton;
  ButtonWidth: Integer;
begin
  Form := CreateCustomForm(380, 176, False, True);
  try
    Form.Caption := CustomMessage('UninstallTitle');

    Question := TNewMemo.Create(Form);
    Question.Parent := Form;
    Question.Left := ScaleX(16);
    Question.Top := ScaleY(16);
    Question.Width := Form.ClientWidth - ScaleX(32);
    Question.Height := ScaleY(40);
    Question.ReadOnly := True;
    Question.BorderStyle := bsNone;
    Question.Color := Form.Color;
    Question.WordWrap := True;
    Question.ScrollBars := ssNone;
    Question.Text := CustomMessage('DataQuestion');
    Question.TabStop := True;
    Question.TabOrder := 0;

    KeepButton := TNewRadioButton.Create(Form);
    KeepButton.Parent := Form;
    KeepButton.Left := ScaleX(16);
    KeepButton.Top := ScaleY(64);
    KeepButton.Width := Form.ClientWidth - ScaleX(32);
    KeepButton.Height := ScaleY(20);
    KeepButton.Caption := CustomMessage('KeepData');
    KeepButton.Checked := False;
    KeepButton.TabOrder := 1;
    KeepButton.OnClick := @ChoiceClick;

    DeleteButton := TNewRadioButton.Create(Form);
    DeleteButton.Parent := Form;
    DeleteButton.Left := ScaleX(16);
    DeleteButton.Top := ScaleY(92);
    DeleteButton.Width := Form.ClientWidth - ScaleX(32);
    DeleteButton.Height := ScaleY(20);
    DeleteButton.Caption := CustomMessage('DeleteData');
    DeleteButton.Checked := False;
    DeleteButton.TabOrder := 2;
    DeleteButton.OnClick := @ChoiceClick;

    ContinueButton := TNewButton.Create(Form);
    ContinueButton.Parent := Form;
    ContinueButton.Caption := CustomMessage('ContinueButton');
    ContinueButton.ModalResult := mrOk;
    ContinueButton.Default := False;
    ContinueButton.Enabled := False;
    ContinueButton.TabOrder := 3;

    CancelButton := TNewButton.Create(Form);
    CancelButton.Parent := Form;
    CancelButton.Caption := CustomMessage('CancelButton');
    CancelButton.ModalResult := mrCancel;
    CancelButton.Cancel := True;
    CancelButton.Default := False;
    CancelButton.TabOrder := 4;

    ButtonWidth := Form.CalculateButtonWidth([ContinueButton.Caption, CancelButton.Caption]);
    ContinueButton.Width := ButtonWidth;
    ContinueButton.Height := ScaleY(23);
    ContinueButton.Left := Form.ClientWidth - ScaleX(16 + 6) - 2 * ButtonWidth;
    ContinueButton.Top := Form.ClientHeight - ScaleY(23 + 12);
    CancelButton.Width := ButtonWidth;
    CancelButton.Height := ScaleY(23);
    CancelButton.Left := Form.ClientWidth - ScaleX(16) - ButtonWidth;
    CancelButton.Top := Form.ClientHeight - ScaleY(23 + 12);

    Form.ActiveControl := Question;

    Result := Form.ShowModal = mrOk;
    DeleteData := Result and DeleteButton.Checked;
  finally
    Form.Free;
  end;
end;

function InitializeUninstall: Boolean;
begin
  DeleteData := False;
  CleanupFailed := False;
  if UninstallSilent then
    Result := True
  else
    Result := ShowDataQuestion;
end;

procedure RunCleanup;
var
  Parameters: String;
  ResultCode: Integer;
begin
  Parameters := '--uninstall-cleanup';
  if DeleteData then
    Parameters := Parameters + ' --delete-data';
  if not Exec(ProgramFile, Parameters, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    CleanupFailed := True;
    Log('AzerLingo.exe ' + Parameters + ' could not run: ' + SysErrorMessage(ResultCode));
  end
  else if ResultCode <> 0 then
  begin
    CleanupFailed := True;
    Log('AzerLingo.exe ' + Parameters + ' exit code ' + IntToStr(ResultCode));
  end;
end;

function FinishedMessage: String;
var
  ParagraphBreak: String;
begin
  ParagraphBreak := #13#10#13#10;
  Result := CustomMessage('Uninstalled');
  Result := Result + ParagraphBreak + CustomMessage('BlockLocations');
  if CleanupFailed then
    Result := Result + ParagraphBreak + CustomMessage('CleanupIncomplete')
  else
    Result := Result + ParagraphBreak + CustomMessage('BlockRemoved');
  if not DeleteData then
    Result := Result + ParagraphBreak + CustomMessage('DataKept')
  else if CleanupFailed then
    Result := Result + ParagraphBreak + CustomMessage('DataMaybeLeft')
  else
    Result := Result + ParagraphBreak + CustomMessage('DataDeleted');
  Result := Result + ParagraphBreak + CustomMessage('ReloadHint');
  Result := Result + ParagraphBreak + CustomMessage('ApiKeyHint');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usAppMutexCheck then
  begin
    QuitRunningProgram(ProgramFile);
  end;
  if CurUninstallStep = usUninstall then
  begin
    RunCleanup;
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'AzerLingo');
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    if not UninstallSilent then
      MsgBox(FinishedMessage, mbInformation, MB_OK);
  end;
end;
