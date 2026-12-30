; Installer di Upmix51 per Windows 10/11 a 64 bit. Si installa per il solo utente, senza diritti di amministratore.
#define Versione "1.11.1"
[Setup]
AppId={{7C0C9F3E-52B1-4D0B-9B53-0A5C51E0D151}
AppName=Upmix51
AppVersion={#Versione}
AppVerName=Upmix51 {#Versione}
AppPublisher=Pietrogramma
AppPublisherURL=https://github.com/Pietrogramma/upmix51-webui
VersionInfoVersion={#Versione}
DefaultDirName={autopf}\Upmix51
DefaultGroupName=Upmix51
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=Upmix51_aperto
CloseApplications=no
LicenseFile=licenze\LEGGIMI.txt
SetupIconFile=..\app\upmix51.ico
UninstallDisplayIcon={app}\Upmix51.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
LZMADictionarySize=262144
LZMAUseSeparateProcess=yes
OutputDir=uscita
OutputBaseFilename=Upmix51-Setup-{#Versione}

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
it.SoloCpu=Usa solo il processore (più lento; consigliato se il PC si è già bloccato durante le conversioni)
en.SoloCpu=Use the processor only (slower; recommended if this PC has frozen during conversions)
fr.SoloCpu=Utiliser uniquement le processeur (plus lent ; conseillé si le PC s’est déjà bloqué pendant une conversion)
es.SoloCpu=Usar solo el procesador (más lento; recomendado si el PC ya se ha bloqueado durante una conversión)
de.SoloCpu=Nur den Prozessor verwenden (langsamer; empfohlen, wenn der PC beim Konvertieren schon einmal eingefroren ist)
it.Hardware=Conversione video (potrai cambiare questa scelta in qualsiasi momento dalle Impostazioni):
en.Hardware=Video conversion (you can change this choice at any time in Settings):
fr.Hardware=Conversion vidéo (vous pourrez modifier ce choix à tout moment dans les Paramètres) :
es.Hardware=Conversión de vídeo (podrás cambiar esta elección en cualquier momento en los Ajustes):
de.Hardware=Videokonvertierung (diese Auswahl kannst du jederzeit in den Einstellungen ändern):

it.WebView=Per mostrare la sua finestra, Upmix51 usa «Microsoft Edge WebView2 Runtime», un componente gratuito di Windows che su questo PC sembra mancare.%n%nPuoi continuare l’installazione, ma prima di aprire Upmix51 scarica il componente dal sito di Microsoft.
en.WebView=To show its window, Upmix51 uses “Microsoft Edge WebView2 Runtime”, a free Windows component that seems to be missing on this PC.%n%nYou can continue the installation, but download the component from Microsoft’s website before opening Upmix51.
fr.WebView=Pour afficher sa fenêtre, Upmix51 utilise « Microsoft Edge WebView2 Runtime », un composant gratuit de Windows qui semble absent de ce PC.%n%nVous pouvez continuer l’installation, mais téléchargez ce composant sur le site de Microsoft avant d’ouvrir Upmix51.
es.WebView=Para mostrar su ventana, Upmix51 usa «Microsoft Edge WebView2 Runtime», un componente gratuito de Windows que parece faltar en este PC.%n%nPuedes continuar la instalación, pero descarga el componente del sitio de Microsoft antes de abrir Upmix51.
de.WebView=Für sein Fenster verwendet Upmix51 die „Microsoft Edge WebView2 Runtime“, eine kostenlose Windows-Komponente, die auf diesem PC zu fehlen scheint.%n%nDu kannst die Installation fortsetzen, lade die Komponente aber vor dem Öffnen von Upmix51 von der Microsoft-Website herunter.

[Tasks]
Name: "solocpu"; Description: "{cm:SoloCpu}"; GroupDescription: "{cm:Hardware}"; Flags: unchecked
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\solo_processore.txt"

[Files]
Source: "dist\Upmix51\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "licenze\*"; DestDir: "{app}\licenze"; Flags: ignoreversion
Source: "licenze\LEGGIMI.txt"; DestDir: "{app}"; DestName: "solo_processore.txt"; Tasks: solocpu; Flags: ignoreversion

[Icons]
Name: "{group}\Upmix51"; Filename: "{app}\Upmix51.exe"
Name: "{autodesktop}\Upmix51"; Filename: "{app}\Upmix51.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Upmix51.exe"; Description: "{cm:LaunchProgram,Upmix51}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Upmix51.exe"; Flags: nowait skipifnotsilent; Check: Aggiornamento

[Code]
function HaWebView(Radice: Integer; Base: String): Boolean;
var V: String;
begin
  Result := RegQueryStringValue(Radice, Base + '\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

// avviato dal programma stesso: alla fine lo riapre
function Aggiornamento(): Boolean;
begin
  Result := ExpandConstant('{param:AGGIORNA|0}') = '1';
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not (HaWebView(HKLM32, 'SOFTWARE') or HaWebView(HKLM64, 'SOFTWARE') or HaWebView(HKCU, 'Software')) then
    SuppressibleMsgBox(CustomMessage('WebView'), mbInformation, MB_OK, IDOK);
end;
