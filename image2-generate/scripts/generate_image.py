#!/usr/bin/env python3
import argparse
import base64
import binascii
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Tuple


DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def die(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def join_url(base: str, endpoint: str) -> str:
    base = base.rstrip("/")
    endpoint = endpoint if endpoint.startswith("/") else f"/{endpoint}"
    if endpoint.startswith("/v1/"):
        parsed = urllib.parse.urlsplit(base)
        if parsed.path.rstrip("/") == "/v1":
            return urllib.parse.urlunsplit(
                (parsed.scheme, parsed.netloc, endpoint, "", "")
            )
    return base + endpoint


def guess_ext(content_type: Optional[str], fallback: str = ".png") -> str:
    if content_type:
        ext = mimetypes.guess_extension(content_type.split(";")[0].strip())
        if ext:
            return ".jpg" if ext == ".jpe" else ext
    return fallback


def resolve_url(base: str, reference: str) -> str:
    if urllib.parse.urlsplit(reference).scheme:
        return reference
    if reference.startswith("/"):
        parsed = urllib.parse.urlsplit(base)
        return urllib.parse.urlunsplit(
            (parsed.scheme, parsed.netloc, reference, "", "")
        )
    return urllib.parse.urljoin(base.rstrip("/") + "/", reference)


def request_json(
    url: str,
    api_key: str,
    payload: Optional[dict],
    timeout: float,
    method: str = "POST",
) -> Tuple[int, Dict[str, str], Any]:
    body = (
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None
    )
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": os.getenv("IMAGE2_USER_AGENT", DEFAULT_USER_AGENT),
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            headers = {key.lower(): value for key, value in resp.headers.items()}
            text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        status = e.code
        headers = {key.lower(): value for key, value in e.headers.items()}
        text = e.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as e:
        die(f"Failed to reach image2 relay: {e}")
    try:
        response = json.loads(text)
    except json.JSONDecodeError:
        die(f"Image2 relay returned non-JSON response:\n{text[:2000]}")
    return status, headers, response


def download_url(url: str, timeout: int) -> Tuple[bytes, Optional[str]]:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "image/*,*/*",
            "User-Agent": os.getenv("IMAGE2_USER_AGENT", DEFAULT_USER_AGENT),
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.headers.get("Content-Type")


def iter_image_items(obj: Any) -> Iterator[Dict[str, Any]]:
    if isinstance(obj, dict):
        yield obj
        for key in ("data", "output", "images", "result"):
            value = obj.get(key)
            if isinstance(value, (dict, list)):
                yield from iter_image_items(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_image_items(item)


def decode_base64(value: str) -> Optional[bytes]:
    try:
        if value.startswith("data:image/"):
            _, encoded = value.split(",", 1)
        else:
            encoded = value
        return base64.b64decode(encoded)
    except (ValueError, binascii.Error):
        return None


def extract_images(resp: Any, timeout: int):
    images = []
    seen_urls = set()
    for item in iter_image_items(resp):
        if not isinstance(item, dict):
            continue
        for key in ("b64_json", "image", "result", "base64"):
            value = item.get(key)
            if isinstance(value, str) and value:
                decoded = decode_base64(value)
                if decoded is None:
                    continue
                if value.startswith("data:image/"):
                    meta, _ = value.split(",", 1)
                    mime = meta.split(";")[0].replace("data:", "")
                    images.append((decoded, guess_ext(mime)))
                else:
                    images.append((decoded, ".png"))
                break
        else:
            url = item.get("url") or item.get("image_url")
            if isinstance(url, dict):
                url = url.get("url")
            if isinstance(url, str) and url and url not in seen_urls:
                seen_urls.add(url)
                data, content_type = download_url(url, timeout)
                parsed_ext = Path(urllib.parse.urlparse(url).path).suffix
                images.append((data, parsed_ext or guess_ext(content_type)))
    return images


def has_image_data(resp: Any) -> bool:
    for item in iter_image_items(resp):
        for key in ("b64_json", "image", "result", "base64"):
            if isinstance(item.get(key), str) and item[key]:
                return True
        url = item.get("url") or item.get("image_url")
        if isinstance(url, dict):
            url = url.get("url")
        if isinstance(url, str) and url:
            return True
    return False


def error_body(body: Any) -> str:
    if isinstance(body, (dict, list)):
        return json.dumps(body, ensure_ascii=False, indent=2)
    return str(body)


def retry_after(headers: Dict[str, str], fallback: float) -> float:
    try:
        value = float(headers.get("retry-after", ""))
    except ValueError:
        value = fallback
    return max(0.1, min(value, 60.0))


def async_image_request(
    submit_url: str,
    base_url: str,
    api_key: str,
    payload: dict,
    timeout: float,
    poll_interval: float,
) -> Any:
    status, headers, response = request_json(submit_url, api_key, payload, timeout)
    if not 200 <= status < 300:
        die(f"HTTP {status} from image2 relay:\n{error_body(response)}")
    if has_image_data(response):
        return response
    task_id = None
    if isinstance(response, dict):
        for key in ("task_id", "id"):
            if isinstance(response.get(key), str) and response[key]:
                task_id = response[key]
                break
    if not task_id:
        die("Async response did not contain task_id or image data:\n" + error_body(response))
    reference = response.get("poll_url") if isinstance(response, dict) else None
    reference = reference or headers.get("location")
    if reference:
        poll_url = resolve_url(base_url, str(reference))
    else:
        poll_url = join_url(base_url, f"/images/tasks/{urllib.parse.quote(task_id, safe='')}")
    deadline = time.monotonic() + timeout
    interval = retry_after(headers, poll_interval)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            die(f"Image task {task_id} did not complete within {int(timeout)} seconds")
        time.sleep(min(interval, remaining))
        status, headers, response = request_json(
            poll_url, api_key, None, min(timeout, max(1.0, remaining)), method="GET"
        )
        if not 200 <= status < 300:
            die(f"HTTP {status} while polling image task {task_id}:\n{error_body(response)}")
        if has_image_data(response):
            return response
        state = str(response.get("status", "")).lower() if isinstance(response, dict) else ""
        if state in {"failed", "error", "cancelled", "canceled", "expired"}:
            die(f"Image task {task_id} failed:\n{error_body(response)}")
        interval = retry_after(headers, poll_interval)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate images through an image2 relay.")
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--model", default=os.getenv("IMAGE2_MODEL", "gpt-image-2"))
    parser.add_argument("--size", default=os.getenv("IMAGE2_SIZE", "1024x1024"))
    parser.add_argument("--n", type=int, default=1)
    parser.add_argument("--output-dir", default=os.getenv("IMAGE2_OUTPUT_DIR", "."))
    parser.add_argument("--prefix", default="image2")
    parser.add_argument("--extra-json", default="{}")
    parser.add_argument("--timeout", type=float, default=env_float("IMAGE2_TIMEOUT", 1800))
    parser.add_argument("--poll-interval", type=float, default=env_float("IMAGE2_POLL_INTERVAL", 3))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sync", dest="sync_mode", action="store_true", help="Use /images/generations")
    mode.add_argument("--async", dest="sync_mode", action="store_false", help="Use /images/generations/async")
    parser.set_defaults(sync_mode=env_bool("IMAGE2_SYNC", True))
    args = parser.parse_args()

    base_url = os.getenv("IMAGE2_BASE_URL")
    api_key = os.getenv("IMAGE2_API_KEY")
    if not base_url:
        die("Missing IMAGE2_BASE_URL")
    if not api_key:
        die("Missing IMAGE2_API_KEY")

    try:
        extra = json.loads(args.extra_json)
        if not isinstance(extra, dict):
            raise ValueError("extra JSON must be an object")
    except Exception as e:
        die(f"Invalid --extra-json: {e}")

    payload = {
        "model": args.model,
        "prompt": args.prompt,
        "size": args.size,
        "n": args.n,
    }
    payload.update(extra)

    if args.timeout <= 0:
        die("--timeout must be greater than zero")
    if args.poll_interval <= 0:
        die("--poll-interval must be greater than zero")

    endpoint = "/images/generations" if args.sync_mode else "/images/generations/async"
    url = join_url(base_url, endpoint)
    if args.sync_mode:
        status, _, resp = request_json(url, api_key, payload, args.timeout)
        if not 200 <= status < 300:
            die(f"HTTP {status} from image2 relay:\n{error_body(resp)}")
    else:
        resp = async_image_request(url, base_url, api_key, payload, args.timeout, args.poll_interval)

    images = extract_images(resp, int(args.timeout))
    if not images:
        print(json.dumps(resp, ensure_ascii=False, indent=2), file=sys.stderr)
        die("No image data found in image2 relay response")

    out_dir = Path(args.output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    paths = []
    for idx, (data, ext) in enumerate(images, start=1):
        ext = ext if ext.startswith(".") else f".{ext}"
        path = out_dir / f"{args.prefix}-{stamp}-{idx}{ext}"
        path.write_bytes(data)
        paths.append(str(path))
    print(json.dumps({"files": paths, "count": len(paths)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
