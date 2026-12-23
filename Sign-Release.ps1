# Release maintainer step. Run only on an installer from a trusted build.
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$CertificateThumbprint,
    [Parameter(Mandatory)][ValidatePattern('^https?://')][string]$TimestampServer
)
$ErrorActionPreference = 'Stop'
$file = Get-Item -LiteralPath $Installer
if ($file.Name -notmatch '^NEXUS-Setup-[0-9]+\.[0-9]+\.[0-9]+\.exe$') { throw 'Unexpected installer name.' }
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object {
    $_.Thumbprint -eq $CertificateThumbprint -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date)
}
if (!$cert) { throw 'A current Windows code signing certificate with a private key is required.' }
if ($PSCmdlet.ShouldProcess($file.Name, 'Sign installer and generate checksum')) {
    $signature = Set-AuthenticodeSignature -LiteralPath $file.FullName -Certificate $cert -HashAlgorithm SHA256 -TimestampServer $TimestampServer
    if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate) { throw 'Signing or timestamp verification failed.' }
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    & "$PSScriptRoot\Verify-Update.ps1" -Installer $file.FullName -ExpectedSha256 $hash -PublisherThumbprint $CertificateThumbprint
    Set-Content -LiteralPath ($file.FullName + '.sha256') -Value "$hash  $($file.Name)" -Encoding ascii
}
