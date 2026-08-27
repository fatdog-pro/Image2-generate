# image2-generate

A Codex skill for text-to-image generation through an image2-compatible relay API.

## What It Does

- Calls an OpenAI-compatible relay endpoint.
- Uses `gpt-image-2` by default.
- Saves generated images as local files.
- Keeps API keys out of the skill and out of GitHub.

## Install

Zip the `image2-generate` folder, drag the zip into Codex, and ask Codex to install the skill.

After installation, configure:

- `IMAGE2_BASE_URL`
- `IMAGE2_API_KEY`
- Optional `IMAGE2_MODEL`

See `references/env.md` for safe setup commands.

## Example

```powershell
py -3 "C:\Users\you\.codex\skills\image2-generate\scripts\generate_image.py" `
  --prompt "A premium cinematic product cover, vertical composition"
```

## Security

Do not commit API keys. Do not paste API keys into chat. Use environment variables or a local hidden prompt.
