param([switch]$CheckPrerequisites)
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -ne 5 -or
    -not [Environment]::Is64BitProcess -or
    [Threading.Thread]::CurrentThread.ApartmentState -ne 'STA') {
    throw 'Windows PowerShell 5.1 x64 STA requis.'
}
. (Join-Path $PSScriptRoot 'Navigation.ps1')
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
$lib = Join-Path $PSScriptRoot 'lib'
# Only the packaged SDK directory is added to the process search path.
$env:PATH = "$lib;$env:PATH"
foreach ($name in @('Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.Wpf.dll')) {
    $assembly = Join-Path $lib $name
    if (-not (Test-Path -LiteralPath $assembly -PathType Leaf)) {
        throw 'SDK absent : utiliser le paquet complet valide.'
    }
    Add-Type -Path $assembly
}
$version = [Microsoft.Web.WebView2.Core.CoreWebView2Environment]::GetAvailableBrowserVersionString()
if (-not $version) { throw 'Runtime WebView2 absent.' }
if ($CheckPrerequisites) {
    Write-Output "SDK charge ; runtime $version"
    return
}

[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Document Reviewer - Prototype WebView2 0.4.0"
        Width="1200" Height="800" MinWidth="650" MinHeight="480"
        WindowStartupLocation="CenterScreen">
  <Grid Margin="8">
    <Grid.ColumnDefinitions>
      <ColumnDefinition Width="*" MinWidth="180"/>
      <ColumnDefinition Width="8"/>
      <ColumnDefinition Width="*" MinWidth="300"/>
    </Grid.ColumnDefinitions>
    <Border BorderBrush="Gray" BorderThickness="1" Padding="12">
      <StackPanel>
        <TextBlock FontWeight="Bold" FontSize="18" Text="DAL - Word"/>
        <TextBlock Margin="0,10,0,0" TextWrapping="Wrap"
                   Text="Lecteur Word non inclus dans cette recette. Valider d'abord les deux vues et leur authentification."/>
      </StackPanel>
    </Border>
    <GridSplitter Grid.Column="1" Width="8" HorizontalAlignment="Stretch" VerticalAlignment="Stretch" Background="LightGray"/>
    <Grid Grid.Column="2">
      <Grid.RowDefinitions>
        <RowDefinition Height="*" MinHeight="160"/>
        <RowDefinition Height="8"/>
        <RowDefinition Height="*" MinHeight="160"/>
      </Grid.RowDefinitions>
      <ContentControl x:Name="MegaSlot" Grid.Row="0"/>
      <GridSplitter Grid.Row="1" Height="8" HorizontalAlignment="Stretch" VerticalAlignment="Stretch" Background="LightGray"/>
      <ContentControl x:Name="WikiSlot" Grid.Row="2"/>
    </Grid>
  </Grid>
</Window>
'@
$window = [Windows.Markup.XamlReader]::Load([System.Xml.XmlNodeReader]::new($xaml))
$window.FindName('MegaSlot').HorizontalContentAlignment = 'Stretch'
$window.FindName('MegaSlot').VerticalContentAlignment = 'Stretch'
$window.FindName('WikiSlot').HorizontalContentAlignment = 'Stretch'
$window.FindName('WikiSlot').VerticalContentAlignment = 'Stretch'

# Separate local session profiles; never reuse an Edge profile or a Git folder.
$session = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) ('DocumentReviewer\Sessions\' + [Guid]::NewGuid().ToString('N'))
$script:panels = @()
$script:byCore = @{}
$script:byButton = @{}
$script:timer = [Windows.Threading.DispatcherTimer]::new()
$script:timer.Interval = [TimeSpan]::FromMilliseconds(150)

function New-SourcePanel {
    param([string]$Title, [string]$Id, $Slot)
    $panel = [Windows.Controls.DockPanel]::new()
    $header = [Windows.Controls.StackPanel]::new()
    [Windows.Controls.DockPanel]::SetDock($header, 'Top')
    $titleBlock = [Windows.Controls.TextBlock]::new()
    $titleBlock.Text = $Title
    $titleBlock.FontWeight = 'Bold'
    $titleBlock.FontSize = 16
    $null = $header.Children.Add($titleBlock)
    $urlLabel = [Windows.Controls.Label]::new()
    $urlLabel.Content = 'URL HTTPS de la source'
    $url = [Windows.Controls.TextBox]::new()
    $urlLabel.Target = $url
    $null = $header.Children.Add($urlLabel)
    $null = $header.Children.Add($url)
    $extraLabel = [Windows.Controls.Label]::new()
    $extraLabel.Content = 'Origines SSO autorisees (facultatif, espaces)'
    $extra = [Windows.Controls.TextBox]::new()
    $extraLabel.Target = $extra
    $null = $header.Children.Add($extraLabel)
    $null = $header.Children.Add($extra)
    $button = [Windows.Controls.Button]::new()
    $button.Content = 'Ouvrir'
    $button.IsEnabled = $false
    $button.Margin = '0,4,0,4'
    $null = $header.Children.Add($button)
    $status = [Windows.Controls.TextBlock]::new()
    $status.Text = 'Initialisation du navigateur...'
    $status.TextWrapping = 'Wrap'
    $null = $header.Children.Add($status)
    $null = $panel.Children.Add($header)
    $view = [Microsoft.Web.WebView2.Wpf.WebView2]::new()
    $props = [Microsoft.Web.WebView2.Wpf.CoreWebView2CreationProperties]::new()
    $props.UserDataFolder = Join-Path $session $Id
    $props.IsInPrivateModeEnabled = $true
    $view.CreationProperties = $props
    $null = $panel.Children.Add($view)
    $Slot.Content = $panel
    $state = [PSCustomObject]@{
        View = $view; Url = $url; Extra = $extra; Button = $button
        Status = $status; Origins = @(); Task = $null; Started = $null
        Ready = $false; Finished = $false
    }
    $script:byButton[$button] = $state
    $script:panels += $state
    $button.Add_Click({
        param($sender, $eventArgs)
        $state = $script:byButton[$sender]
        try {
            $uri = Get-SecureUri $state.Url.Text
            $state.Origins = @(Get-AllowedOrigins $uri $state.Extra.Text)
            $state.Status.Text = 'Navigation demandee...'
            $state.View.CoreWebView2.Navigate($uri.AbsoluteUri)
        } catch {
            $state.Status.Text = 'URL ou origine invalide, ou navigation impossible.'
        }
    })
}

function Initialize-Source {
    param($State)
    $core = $State.View.CoreWebView2
    $script:byCore[$core] = $State
    $core.Settings.AreHostObjectsAllowed = $false
    $core.Settings.IsWebMessageEnabled = $false
    $core.Settings.IsPasswordAutosaveEnabled = $false
    $core.Settings.IsGeneralAutofillEnabled = $false
    $core.Add_NavigationStarting({
        param($sender, $eventArgs)
        $state = $script:byCore[$sender]
        if (-not (Test-AllowedNavigation $eventArgs.Uri $state.Origins)) {
            $eventArgs.Cancel = $true
            $state.Status.Text = 'Navigation bloquee : origine non autorisee. Verifier la configuration SSO.'
        }
    })
    $core.Add_NavigationCompleted({
        param($sender, $eventArgs)
        $state = $script:byCore[$sender]
        if ($eventArgs.IsSuccess) {
            $state.Status.Text = 'Page chargee (authentification a verifier).'
        } elseif ($eventArgs.WebErrorStatus.ToString() -ne 'OperationCanceled') {
            $state.Status.Text = 'Navigation en echec. Verifier acces et authentification.'
        }
    })
    $core.Add_NewWindowRequested({
        param($sender, $eventArgs)
        $eventArgs.Handled = $true
        $script:byCore[$sender].Status.Text = 'Fenetre secondaire refusee dans cette recette.'
    })
    $core.Add_PermissionRequested({
        param($sender, $eventArgs)
        $eventArgs.State = [Microsoft.Web.WebView2.Core.CoreWebView2PermissionState]::Deny
    })
    $core.Add_DownloadStarting({
        param($sender, $eventArgs)
        $eventArgs.Cancel = $true
    })
    $State.Ready = $true
    $State.Button.IsEnabled = $true
    $State.Status.Text = 'Pret. Saisir une URL autorisee.'
}

New-SourcePanel 'MegaOPEX' 'mega' ($window.FindName('MegaSlot'))
New-SourcePanel 'Confluence' 'wiki' ($window.FindName('WikiSlot'))
$window.Add_Loaded({
    foreach ($state in $script:panels) {
        try {
            $state.Started = [DateTime]::UtcNow
            $state.Task = $state.View.EnsureCoreWebView2Async($null)
        } catch {
            $state.Finished = $true
            $state.Status.Text = 'Initialisation WebView2 refusee ou impossible.'
        }
    }
    $script:timer.Start()
})
$script:timer.Add_Tick({
    foreach ($state in $script:panels) {
        if ($state.Finished) { continue }
        if ($state.Task.IsCompleted) {
            $state.Finished = $true
            try {
                $state.Task.GetAwaiter().GetResult()
                Initialize-Source $state
            } catch {
                $state.Status.Text = 'Initialisation WebView2 impossible.'
            }
        } elseif (([DateTime]::UtcNow - $state.Started).TotalSeconds -gt 30) {
            $state.Finished = $true
            $state.Status.Text = 'Initialisation trop longue. Fermer puis relancer.'
        }
    }
    if (@($script:panels | Where-Object { -not $_.Finished }).Count -eq 0) {
        $script:timer.Stop()
    }
})
try {
    $null = $window.ShowDialog()
} finally {
    $script:timer.Stop()
    foreach ($state in $script:panels) { $state.View.Dispose() }
    if (Test-Path -LiteralPath $session) {
        try {
            Remove-Item -LiteralPath $session -Recurse -Force -ErrorAction Stop
        } catch {
            Write-Warning 'Profil temporaire non supprime. Fermer WebView2 puis purger le dossier de session local.'
        }
    }
}
