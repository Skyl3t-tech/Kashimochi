# Makes the key that signs the Android app, once, on your own computer. Nothing is installed or sent anywhere.
# Double-click make_android_key.cmd beside it, or: powershell -ExecutionPolicy Bypass -File make_android_key.ps1
# Run it again to copy the same key's text once more.
# You choose a password. The key file goes to Documents, and its text form to the clipboard, ready to paste into the
# GitHub secret ANDROID_KEYSTORE_B64. The password goes into ANDROID_KEYSTORE_PASSWORD.
# Keep the file and the password safe: Android only updates an app signed with the same key.
param([string]$Out = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'android-release-key.p12'))
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $Out) {
    Set-Clipboard -Value ([Convert]::ToBase64String([IO.File]::ReadAllBytes($Out)))
    Write-Host "You have a key already: $Out"
    Write-Host 'It was not changed. Its text form is on the clipboard again: paste it into the GitHub secret ANDROID_KEYSTORE_B64.'
    exit 0
}
$plain = $env:KM_NEW_KEY_PASSWORD  # the automatic test only
if (-not $plain) {
    $asked = foreach ($q in 'Choose a password (12 characters or more)', 'The same password again') {
        (New-Object System.Net.NetworkCredential('', (Read-Host $q -AsSecureString))).Password
    }
    if ($asked[0] -cne $asked[1]) { Write-Host 'The two passwords differ. Nothing was made: start again.'; exit 1 }
    $plain = $asked[0]
}
if ($plain -notmatch '^[\x21-\x7e]{12,}$') {
    Write-Host 'Use 12 characters or more: plain letters, digits and signs, no spaces or accents. Nothing was made.'; exit 1
}
$rsa = New-Object System.Security.Cryptography.RSACng 4096
$ask = New-Object System.Security.Cryptography.X509Certificates.CertificateRequest('CN=Android release', $rsa,
    [System.Security.Cryptography.HashAlgorithmName]::SHA256, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
$now = [DateTimeOffset]::UtcNow
$cert = $ask.CreateSelfSigned($now.AddDays(-1), $now.AddYears(40))
$bytes = $cert.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx, $plain)
[IO.File]::WriteAllBytes($Out, $bytes)
if (-not $env:KM_NEW_KEY_PASSWORD) { Set-Clipboard -Value ([Convert]::ToBase64String($bytes)) }
Write-Host ''
Write-Host "Your key: $Out"
Write-Host 'Its text form is on the clipboard: paste it into the GitHub secret ANDROID_KEYSTORE_B64.'
Write-Host 'Then keep a copy of the file and the password somewhere safe, away from this computer.'
