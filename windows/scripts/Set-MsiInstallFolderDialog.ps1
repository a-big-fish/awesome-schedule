#Requires -Version 7.0
param([Parameter(Mandatory)][string] $Path)

$ErrorActionPreference = 'Stop'
$installer = New-Object -ComObject WindowsInstaller.Installer
$database = $null
try {
    $msi = (Resolve-Path -LiteralPath $Path).Path
    $database = $installer.GetType().InvokeMember('OpenDatabase', 'InvokeMethod', $null, $installer, @($msi, 1))

    # This screen follows Velopack's initialization of INSTALLFOLDER.
    # Reuse its directory browser and existing path validation.
    $statements = @(
        'INSERT INTO `Control` (`Dialog_`, `Control`, `Type`, `X`, `Y`, `Width`, `Height`, `Attributes`, `Text`, `Control_Next`) VALUES (''VerifyReadyDlg'', ''ChooseInstallFolder'', ''PushButton'', 25, 166, 120, 17, 2, ''Change install folder...'', ''BannerBitmap'')',
        'INSERT INTO `ControlCondition` (`Dialog_`, `Control_`, `Action`, `Condition`) VALUES (''VerifyReadyDlg'', ''ChooseInstallFolder'', ''Show'', ''NOT Installed'')',
        'INSERT INTO `ControlEvent` (`Dialog_`, `Control_`, `Event`, `Argument`, `Condition`, `Ordering`) VALUES (''VerifyReadyDlg'', ''ChooseInstallFolder'', ''[_BrowseProperty]'', ''INSTALLFOLDER'', ''NOT Installed'', 1)',
        'INSERT INTO `ControlEvent` (`Dialog_`, `Control_`, `Event`, `Argument`, `Condition`, `Ordering`) VALUES (''VerifyReadyDlg'', ''ChooseInstallFolder'', ''SpawnDialog'', ''BrowseDlg'', ''NOT Installed'', 2)',
        'UPDATE `Control` SET `Control_Next` = ''ChooseInstallFolder'' WHERE `Dialog_` = ''VerifyReadyDlg'' AND `Control` = ''Back'''
    )
    foreach ($statement in $statements) {
        $view = $database.GetType().InvokeMember('OpenView', 'InvokeMethod', $null, $database, @($statement))
        try { $view.GetType().InvokeMember('Execute', 'InvokeMethod', $null, $view, $null) | Out-Null }
        finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($view) }
    }
    $database.GetType().InvokeMember('Commit', 'InvokeMethod', $null, $database, $null) | Out-Null
} finally {
    if ($database) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($database) }
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($installer)
}
