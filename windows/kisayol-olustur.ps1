# Creates a "Todo" shortcut on the desktop that starts the app without a console window.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$lang = (Get-UICulture).TwoLetterISOLanguageName
$msg = switch ($lang) {
  'tr' { 'Masaüstü kısayolu oluşturuldu: Todo' }
  'ru' { 'Ярлык на рабочем столе создан: Todo' }
  default { 'Desktop shortcut created: Todo' }
}
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut((Join-Path $desktop 'Todo.lnk'))
$lnk.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe'
$lnk.Arguments = '//nologo "' + (Join-Path $here 'todo.vbs') + '"'
$lnk.WorkingDirectory = Split-Path -Parent $here
$lnk.IconLocation = (Join-Path $here 'todo.ico')
$lnk.Description = 'Todo'
$lnk.Save()
Write-Host $msg
