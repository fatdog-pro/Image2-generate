# Image2 Generate Environment

This skill reads configuration from environment variables. Keep API keys local. Do not paste real keys into chat, commit them to GitHub, or place them in skill files.

## Required Values

- `IMAGE2_BASE_URL`: relay base URL, for example `https://apinebula.ai/v1`
- `IMAGE2_API_KEY`: relay API key or bearer token

## Optional Values

- `IMAGE2_MODEL`: default `gpt-image-2`
- `IMAGE2_SIZE`: default `1024x1024`
- `IMAGE2_SYNC`: default `1`; set to `0` for async
- `IMAGE2_TIMEOUT`: default `1800`
- `IMAGE2_POLL_INTERVAL`: default `3`
- `IMAGE2_OUTPUT_DIR`: default current directory

## Windows PowerShell

Set non-secret values:

```powershell
[Environment]::SetEnvironmentVariable("IMAGE2_BASE_URL", "https://your-relay.example/v1", "User")
[Environment]::SetEnvironmentVariable("IMAGE2_MODEL", "gpt-image-2", "User")
```

Set the API key through hidden input:

```powershell
$k = Read-Host -AsSecureString "Paste IMAGE2_API_KEY; input is hidden"
$b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($k)
try {
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)
  [Environment]::SetEnvironmentVariable("IMAGE2_API_KEY", $plain, "User")
  "saved"
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b)
}
```

Open a new PowerShell window after setting user environment variables.

Check whether the key exists without printing it:

```powershell
if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable("IMAGE2_API_KEY","User"))) { "missing" } else { "present" }
```

## macOS/Linux

Temporary setup for the current shell:

```bash
export IMAGE2_BASE_URL="https://your-relay.example/v1"
export IMAGE2_API_KEY="sk-..."
export IMAGE2_MODEL="gpt-image-2"
```

For persistent setup, add those exports to your shell profile, such as `~/.zshrc`, but never commit that file to a public repository.
