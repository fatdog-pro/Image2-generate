param(
  [string]$BaseUrl,
  [string]$Model = "gpt-image-2"
)

if ([string]::IsNullOrWhiteSpace($BaseUrl)) {
  $BaseUrl = Read-Host "IMAGE2_BASE_URL, for example https://apinebula.ai/v1"
}

if ([string]::IsNullOrWhiteSpace($BaseUrl)) {
  throw "IMAGE2_BASE_URL is required"
}

[Environment]::SetEnvironmentVariable("IMAGE2_BASE_URL", $BaseUrl.Trim(), "User")
[Environment]::SetEnvironmentVariable("IMAGE2_MODEL", $Model.Trim(), "User")
[Environment]::SetEnvironmentVariable("IMAGE2_SYNC", "1", "User")

$secure = Read-Host -AsSecureString "Paste IMAGE2_API_KEY; input is hidden"
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
  if ([string]::IsNullOrWhiteSpace($plain)) {
    throw "IMAGE2_API_KEY is required"
  }
  [Environment]::SetEnvironmentVariable("IMAGE2_API_KEY", $plain, "User")
  "saved"
} finally {
  if ($bstr -ne [IntPtr]::Zero) {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
  }
}

"Open a new PowerShell or Codex session before testing the skill."
