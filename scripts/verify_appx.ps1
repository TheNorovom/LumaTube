param(
    [Parameter(Mandatory = $true)]
    [string]$Path,
    [switch]$FrameworkPackage
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $Path)) {
    throw "APPX not found: $Path"
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead((Resolve-Path $Path).Path)

try {
    $manifestEntry = $archive.GetEntry('AppxManifest.xml')
    $signatureEntry = $archive.GetEntry('AppxSignature.p7x')

    if ($null -eq $manifestEntry) {
        throw 'AppxManifest.xml is missing'
    }

    if ($null -eq $signatureEntry) {
        throw 'AppxSignature.p7x is missing; the package is not signed'
    }

    $reader = [System.IO.StreamReader]::new($manifestEntry.Open())
    try {
        $xml = [xml]$reader.ReadToEnd()
    }
    finally {
        $reader.Dispose()
    }

    $namespaceManager = New-Object System.Xml.XmlNamespaceManager($xml.NameTable)
    $namespaceManager.AddNamespace('m', 'http://schemas.microsoft.com/appx/manifest/foundation/windows10')
    $identity = $xml.SelectSingleNode('/m:Package/m:Identity', $namespaceManager)
    if ($null -eq $identity -or $identity.GetAttribute('ProcessorArchitecture') -ne 'arm') {
        throw 'APPX is not ARM architecture'
    }

    if (-not $FrameworkPackage) {
        $family = $xml.SelectSingleNode('/m:Package/m:Dependencies/m:TargetDeviceFamily', $namespaceManager)

        if ($null -eq $family) {
            throw 'TargetDeviceFamily is missing'
        }

        if ($family.GetAttribute('Name') -ne 'Windows.Mobile' -or $family.GetAttribute('MinVersion') -ne '10.0.15063.0') {
            throw 'APPX does not target Windows.Mobile 10.0.15063.0'
        }
    }

    Write-Output "APPX verified: $Path"
}
finally {
    $archive.Dispose()
}
