# Verify only. Never launch the installer from this script.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExpectedSha256,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$PublisherThumbprint
)
$ErrorActionPreference = 'Stop'
$file = Get-Item -LiteralPath $Installer
if ($file.Name -notmatch '^NEXUS-Setup-(\d+\.\d+\.\d+)\.exe$') { throw 'Unexpected installer name.' }
$version = $Matches[1]
$hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
if ($hash -ne $ExpectedSha256) { throw 'Installer checksum mismatch.' }
$signature = Get-AuthenticodeSignature -LiteralPath $file.FullName
if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate -or
    $signature.SignerCertificate.Thumbprint -ne $PublisherThumbprint) {
    throw 'Valid timestamped signature from the expected publisher required.'
}
if ($file.VersionInfo.ProductName -ne 'NEXUS' -or $file.VersionInfo.FileVersion -ne "$version.0") {
    throw 'Unexpected product or version.'
}
Write-Output "Verified signed NEXUS $version installer."
