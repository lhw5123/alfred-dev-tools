#!/usr/bin/env python3
"""Alfred 6 Dev Tools workflow backend.

Zero-dependency Python 3 script providing common software engineering utilities:
- uuid: UUID v4, UUID v7, random tokens, bulk generation
- ts:   Unix timestamp and date/time conversion
- json: JSON pretty-print, minify, sort keys, escape/unescape, validate
- b64:  Base64 and URL-safe Base64 encode/decode
- url:  URL encode/decode
- hash: MD5, SHA-1, SHA-256, SHA-512 hashes
- jwt:  JWT header/payload decoder with expiration check
- case: Identifier case converter (camel, Pascal, snake, kebab, etc.)
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import http
import ipaddress
import json
import os
import re
import secrets
import string
import subprocess
import sys
import time
import urllib.parse
import uuid
from typing import Any


def make_item(
    title: str,
    subtitle: str,
    arg: str = "",
    *,
    valid: bool = True,
    largetype: str | None = None,
    copy_text: str | None = None,
) -> dict[str, Any]:
    """Build a single Alfred Script Filter item."""
    item: dict[str, Any] = {
        "title": title,
        "subtitle": subtitle,
        "arg": arg,
        "valid": valid,
        "text": {
            "copy": copy_text if copy_text is not None else arg,
            "largetype": largetype if largetype is not None else arg,
        },
    }
    return item


def get_clipboard() -> str:
    """Read current macOS clipboard text via pbpaste."""
    try:
        result = subprocess.run(
            ["pbpaste"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return result.stdout
    except Exception:
        return ""


def resolve_input(query: str) -> tuple[str, bool]:
    """Return (text, from_clipboard). Uses clipboard when query is empty."""
    if query:
        return query, False
    clip = get_clipboard()
    return clip, True


# ---------------------------------------------------------------------------
# 1. UUID & ID Generator
# ---------------------------------------------------------------------------

def generate_uuid_v7() -> str:
    """Generate a time-ordered UUID v7 per RFC 9562."""
    timestamp_ms = int(time.time() * 1000)
    rand_a = secrets.randbits(12)
    rand_b = secrets.randbits(62)

    uuid_int = (timestamp_ms & 0xFFFFFFFFFFFF) << 80
    uuid_int |= 0x7 << 76  # version 7
    uuid_int |= (rand_a & 0xFFF) << 64
    uuid_int |= 0x2 << 62  # RFC 4122 variant (10xx)
    uuid_int |= rand_b & 0x3FFFFFFFFFFFFFFF

    return str(uuid.UUID(int=uuid_int))


def handle_uuid(query: str) -> list[dict[str, Any]]:
    query = query.strip()

    if query.isdigit():
        count = max(1, min(int(query), 100))
        v4_list = "\n".join(str(uuid.uuid4()) for _ in range(count))
        v7_list = "\n".join(generate_uuid_v7() for _ in range(count))
        return [
            make_item(
                f"Generate {count} UUID v4s",
                "Press Enter to copy newline-separated UUID v4 list",
                v4_list,
            ),
            make_item(
                f"Generate {count} UUID v7s",
                "Press Enter to copy newline-separated time-ordered UUID v7 list",
                v7_list,
            ),
        ]

    u4 = str(uuid.uuid4())
    u4_upper = u4.upper()
    u4_nodash = u4.replace("-", "")
    u7 = generate_uuid_v7()
    token_hex = secrets.token_hex(16)
    token_urlsafe = secrets.token_urlsafe(16)

    return [
        make_item(u4, "UUID v4 (lowercase) - Enter to copy, Cmd+Enter to paste", u4),
        make_item(u7, "UUID v7 (time-ordered, RFC 9562)", u7),
        make_item(u4_upper, "UUID v4 (uppercase)", u4_upper),
        make_item(u4_nodash, "UUID v4 (no hyphens, 32 hex chars)", u4_nodash),
        make_item(token_hex, "Random 128-bit hex token (32 chars)", token_hex),
        make_item(token_urlsafe, "Random URL-safe token (22 chars)", token_urlsafe),
    ]


# ---------------------------------------------------------------------------
# 2. Timestamp & Time Converter
# ---------------------------------------------------------------------------

def format_relative(delta_seconds: float) -> str:
    """Format a time delta in seconds into a human-readable relative string."""
    abs_sec = abs(int(delta_seconds))
    if abs_sec < 5:
        return "just now"

    units = [
        (31536000, "year"),
        (2592000, "month"),
        (86400, "day"),
        (3600, "hour"),
        (60, "minute"),
        (1, "second"),
    ]
    for unit_sec, name in units:
        if abs_sec >= unit_sec:
            val = abs_sec // unit_sec
            plural = "s" if val != 1 else ""
            if delta_seconds < 0:
                return f"{val} {name}{plural} ago"
            return f"in {val} {name}{plural}"
    return "just now"


def parse_timestamp_number(raw: str) -> tuple[float, str] | None:
    """Parse numeric Unix timestamp and auto-detect unit (s, ms, us, ns)."""
    if not re.fullmatch(r"-?\d+(\.\d+)?", raw):
        return None
    val = float(raw)
    digits = len(raw.lstrip("-").split(".")[0])
    if digits <= 10:
        return val, "seconds"
    if digits <= 13:
        return val / 1_000.0, "milliseconds"
    if digits <= 16:
        return val / 1_000_000.0, "microseconds"
    return val / 1_000_000_000.0, "nanoseconds"


def parse_datetime_string(raw: str) -> datetime.datetime | None:
    """Parse common ISO 8601 and date/time string formats."""
    normalized = raw.strip()
    if normalized.endswith("Z") or normalized.endswith("z"):
        normalized = normalized[:-1] + "+00:00"

    # Try Python 3.11+ fromisoformat first
    try:
        dt = datetime.datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return dt
    except ValueError:
        pass

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
        "%Y%m%d%H%M%S",
        "%Y%m%d",
    ]
    for fmt in formats:
        try:
            dt = datetime.datetime.strptime(raw.strip(), fmt)
            return dt.astimezone()
        except ValueError:
            continue
    return None


def build_time_items(dt_utc: datetime.datetime, label_prefix: str = "") -> list[dict[str, Any]]:
    """Build Alfred items for a given timezone-aware UTC datetime."""
    epoch_s = int(dt_utc.timestamp())
    epoch_ms = int(dt_utc.timestamp() * 1000)
    dt_local = dt_utc.astimezone()
    now_s = time.time()
    rel = format_relative(dt_utc.timestamp() - now_s)

    iso_utc = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    iso_local = dt_local.isoformat(timespec="seconds")
    human_local = dt_local.strftime("%Y-%m-%d %H:%M:%S %Z")
    human_utc = dt_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

    prefix = f"{label_prefix} - " if label_prefix else ""
    return [
        make_item(str(epoch_s), f"{prefix}Unix timestamp (seconds) [{rel}]", str(epoch_s)),
        make_item(str(epoch_ms), f"{prefix}Unix timestamp (milliseconds)", str(epoch_ms)),
        make_item(human_local, f"{prefix}Local time ({rel})", human_local),
        make_item(iso_utc, f"{prefix}ISO 8601 (UTC)", iso_utc),
        make_item(iso_local, f"{prefix}ISO 8601 (Local)", iso_local),
        make_item(human_utc, f"{prefix}UTC time", human_utc),
    ]


def handle_ts(query: str) -> list[dict[str, Any]]:
    raw = query.strip()
    if not raw or raw.lower() == "now":
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        return build_time_items(now_utc, "Current time")

    parsed_num = parse_timestamp_number(raw)
    if parsed_num is not None:
        epoch_sec, unit = parsed_num
        try:
            dt_utc = datetime.datetime.fromtimestamp(epoch_sec, tz=datetime.timezone.utc)
            return build_time_items(dt_utc, f"Parsed as {unit}")
        except (OverflowError, OSError, ValueError) as exc:
            return [make_item("Timestamp out of range", str(exc), valid=False)]

    parsed_dt = parse_datetime_string(raw)
    if parsed_dt is not None:
        dt_utc = parsed_dt.astimezone(datetime.timezone.utc)
        return build_time_items(dt_utc, "Parsed date/time")

    return [
        make_item(
            "Unrecognized timestamp or date format",
            "Try: 1700000000, 1700000000000, 2026-12-14 15:30:00, or 2026-12-14T15:30:00Z",
            valid=False,
        )
    ]


# ---------------------------------------------------------------------------
# 3. JSON Formatter / Validator / Minifier
# ---------------------------------------------------------------------------

def handle_json(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    source_label = "clipboard" if from_clip else "input"
    stripped = text.strip()

    if not stripped:
        return [
            make_item(
                "No JSON input",
                "Pass JSON as an argument or copy JSON to your clipboard first",
                valid=False,
            )
        ]

    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return [
            make_item(
                f"Invalid JSON ({source_label})",
                f"Line {exc.lineno}, Col {exc.colno}: {exc.msg}",
                valid=False,
                largetype=f"JSON Error at line {exc.lineno}, col {exc.colno}:\n{exc.msg}",
            )
        ]

    items: list[dict[str, Any]] = []

    # If the JSON value itself is a string containing JSON, offer unescaping it
    if isinstance(parsed, str):
        try:
            inner = json.loads(parsed)
            unescaped_pretty = json.dumps(inner, indent=2, ensure_ascii=False)
            items.append(
                make_item(
                    "Unescape & Pretty-Print (2 spaces)",
                    f"Decoded JSON string from {source_label} ({len(unescaped_pretty)} chars)",
                    unescaped_pretty,
                )
            )
        except json.JSONDecodeError:
            pass

    pretty_2 = json.dumps(parsed, indent=2, ensure_ascii=False)
    pretty_4 = json.dumps(parsed, indent=4, ensure_ascii=False)
    minified = json.dumps(parsed, separators=(",", ":"), ensure_ascii=False)
    sorted_2 = json.dumps(parsed, indent=2, sort_keys=True, ensure_ascii=False)
    escaped = json.dumps(minified, ensure_ascii=False)

    preview = minified[:80] + ("..." if len(minified) > 80 else "")

    items.extend(
        [
            make_item(
                "Pretty-Print JSON (2 spaces)",
                f"Valid JSON from {source_label} | {len(pretty_2)} chars | {preview}",
                pretty_2,
            ),
            make_item(
                "Minify JSON (compact)",
                f"{len(minified)} chars | {preview}",
                minified,
            ),
            make_item(
                "Pretty-Print JSON (4 spaces)",
                f"{len(pretty_4)} chars",
                pretty_4,
            ),
            make_item(
                "Pretty-Print with Sorted Keys",
                f"Keys sorted alphabetically | {len(sorted_2)} chars",
                sorted_2,
            ),
            make_item(
                "Escape as JSON String",
                f"Wrapped and escaped for code/logs | {len(escaped)} chars",
                escaped,
            ),
        ]
    )
    return items


# ---------------------------------------------------------------------------
# 4. Base64 Encode / Decode
# ---------------------------------------------------------------------------

def handle_b64(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    source_label = "clipboard" if from_clip else "input"
    if not text:
        return [
            make_item(
                "No input for Base64",
                "Type text after 'b64' or copy text to your clipboard",
                valid=False,
            )
        ]

    raw_bytes = text.encode("utf-8")
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    encoded_url = base64.urlsafe_b64encode(raw_bytes).decode("ascii")

    items: list[dict[str, Any]] = []

    # Attempt decode if input looks like Base64
    candidate = text.strip()
    if len(candidate) >= 2 and re.fullmatch(r"[A-Za-z0-9+/=_\-]+", candidate):
        padded = candidate + "=" * ((4 - len(candidate) % 4) % 4)
        for decoder, label in [
            (base64.b64decode, "Base64 Decode (UTF-8)"),
            (base64.urlsafe_b64decode, "URL-Safe Base64 Decode (UTF-8)"),
        ]:
            try:
                decoded_bytes = decoder(padded.encode("ascii"))
                decoded_str = decoded_bytes.decode("utf-8")
                items.append(
                    make_item(
                        decoded_str.splitlines()[0][:120] if decoded_str else "(empty)",
                        f"{label} from {source_label}",
                        decoded_str,
                    )
                )
                break
            except Exception:
                continue

    items.append(make_item(encoded[:120], f"Base64 Encode ({source_label})", encoded))
    items.append(
        make_item(
            encoded_url[:120],
            f"URL-Safe Base64 Encode ({source_label})",
            encoded_url,
        )
    )
    return items


# ---------------------------------------------------------------------------
# 5. URL Encode / Decode
# ---------------------------------------------------------------------------

def handle_url(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    source_label = "clipboard" if from_clip else "input"
    if not text:
        return [
            make_item(
                "No input for URL encode/decode",
                "Type text after 'url' or copy text to your clipboard",
                valid=False,
            )
        ]

    decoded = urllib.parse.unquote(text)
    encoded = urllib.parse.quote(text, safe="")
    encoded_plus = urllib.parse.quote_plus(text)

    items: list[dict[str, Any]] = []
    if decoded != text:
        items.append(
            make_item(decoded[:120], f"URL Decode ({source_label})", decoded)
        )
    items.append(
        make_item(encoded[:120], f"URL Encode - percent (%20) ({source_label})", encoded)
    )
    items.append(
        make_item(
            encoded_plus[:120],
            f"URL Encode - form (+) ({source_label})",
            encoded_plus,
        )
    )
    return items


# ---------------------------------------------------------------------------
# 6. Hash Generator
# ---------------------------------------------------------------------------

def handle_hash(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    source_label = "clipboard" if from_clip else "input"
    if not text:
        return [
            make_item(
                "No input to hash",
                "Type text after 'hash' or copy text to your clipboard",
                valid=False,
            )
        ]

    data = text.encode("utf-8")
    algorithms = [
        ("SHA-256", hashlib.sha256(data).hexdigest()),
        ("SHA-1", hashlib.sha1(data).hexdigest()),
        ("MD5", hashlib.md5(data).hexdigest()),
        ("SHA-512", hashlib.sha512(data).hexdigest()),
    ]
    return [
        make_item(digest, f"{name} ({source_label}, {len(digest)} hex chars)", digest)
        for name, digest in algorithms
    ]


# ---------------------------------------------------------------------------
# 7. JWT Decoder
# ---------------------------------------------------------------------------

def _b64url_decode_json(segment: str) -> dict[str, Any]:
    padded = segment + "=" * ((4 - len(segment) % 4) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def handle_jwt(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    source_label = "clipboard" if from_clip else "input"
    token = text.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    if not token:
        return [
            make_item(
                "No JWT provided",
                "Pass a JWT as an argument or copy one to your clipboard",
                valid=False,
            )
        ]

    parts = token.split(".")
    if len(parts) < 2:
        return [
            make_item(
                f"Invalid JWT ({source_label})",
                "Expected at least 2 dot-separated Base64URL segments",
                valid=False,
            )
        ]

    try:
        header = _b64url_decode_json(parts[0])
        payload = _b64url_decode_json(parts[1])
    except Exception as exc:
        return [
            make_item(
                f"Failed to decode JWT ({source_label})",
                str(exc),
                valid=False,
            )
        ]

    header_pretty = json.dumps(header, indent=2, ensure_ascii=False)
    payload_pretty = json.dumps(payload, indent=2, ensure_ascii=False)
    combined_pretty = json.dumps(
        {"header": header, "payload": payload}, indent=2, ensure_ascii=False
    )

    items: list[dict[str, Any]] = [
        make_item(
            "Copy JWT Payload (JSON)",
            f"alg={header.get('alg', '?')} | {len(payload)} claims ({source_label})",
            payload_pretty,
        ),
        make_item(
            "Copy JWT Header (JSON)",
            json.dumps(header, separators=(",", ":")),
            header_pretty,
        ),
        make_item(
            "Copy Full Decoded JWT (Header + Payload)",
            "Combined JSON object",
            combined_pretty,
        ),
    ]

    # Show human-readable expiration if `exp` claim is present
    if isinstance(payload, dict) and isinstance(payload.get("exp"), (int, float)):
        exp_ts = float(payload["exp"])
        exp_dt = datetime.datetime.fromtimestamp(exp_ts, tz=datetime.timezone.utc)
        rel = format_relative(exp_ts - time.time())
        status = "EXPIRED" if exp_ts < time.time() else "VALID"
        exp_str = exp_dt.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        items.insert(
            0,
            make_item(
                f"Token {status} ({rel})",
                f"exp: {exp_str} ({int(exp_ts)})",
                exp_str,
            ),
        )

    return items


# ---------------------------------------------------------------------------
# 8. Case Converter
# ---------------------------------------------------------------------------

def split_words(text: str) -> list[str]:
    """Split an identifier or phrase into lowercase words."""
    # Insert space before transitions like fooBar -> foo Bar, HTMLParser -> HTML Parser
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    words = re.findall(r"[A-Za-z0-9]+", s)
    return [w.lower() for w in words if w]


def handle_case(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    source_label = "clipboard" if from_clip else "input"
    words = split_words(text.strip())
    if not words:
        return [
            make_item(
                "No text for case conversion",
                "Type an identifier after 'case' or copy text to your clipboard",
                valid=False,
            )
        ]

    camel = words[0] + "".join(w.capitalize() for w in words[1:])
    pascal = "".join(w.capitalize() for w in words)
    snake = "_".join(words)
    screaming = "_".join(w.upper() for w in words)
    kebab = "-".join(words)
    title = " ".join(w.capitalize() for w in words)

    return [
        make_item(camel, f"camelCase ({source_label})", camel),
        make_item(pascal, f"PascalCase ({source_label})", pascal),
        make_item(snake, f"snake_case ({source_label})", snake),
        make_item(screaming, f"SCREAMING_SNAKE_CASE ({source_label})", screaming),
        make_item(kebab, f"kebab-case ({source_label})", kebab),
        make_item(title, f"Title Case ({source_label})", title),
    ]


# ---------------------------------------------------------------------------
# 9. IP / CIDR Subnet Calculator
# ---------------------------------------------------------------------------

def _ip_scope(obj: ipaddress.IPv4Address | ipaddress.IPv6Address | ipaddress.IPv4Network | ipaddress.IPv6Network) -> str:
    flags: list[str] = []
    if obj.is_loopback:
        flags.append("Loopback")
    if obj.is_private:
        flags.append("Private")
    if obj.is_global:
        flags.append("Global")
    if obj.is_link_local:
        flags.append("Link-Local")
    if obj.is_multicast:
        flags.append("Multicast")
    if obj.is_reserved:
        flags.append("Reserved")
    return ", ".join(flags) if flags else "Standard"


def handle_cidr(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    raw = text.strip()
    source_label = "clipboard" if from_clip else "input"

    if not raw:
        return [
            make_item(
                "No IP or CIDR provided",
                "Try: cidr 10.0.0.0/24, cidr 192.168.1.42/20, or cidr 2001:db8::/32",
                valid=False,
            )
        ]

    if "/" not in raw:
        try:
            addr = ipaddress.ip_address(raw)
        except ValueError as exc:
            return [make_item(f"Invalid IP/CIDR ({source_label})", str(exc), valid=False)]

        scope = _ip_scope(addr)
        int_val = str(int(addr))
        hex_val = hex(int(addr))
        items = [
            make_item(str(addr), f"IPv{addr.version} Address | Scope: {scope}", str(addr)),
            make_item(int_val, "Integer representation", int_val),
            make_item(hex_val, "Hexadecimal representation", hex_val),
        ]
        if addr.version == 4:
            bin_val = ".".join(f"{b:08b}" for b in addr.packed)
            items.append(make_item(bin_val, "Binary representation", bin_val))
        else:
            items.append(make_item(addr.exploded, "Expanded IPv6", addr.exploded))
        return items

    try:
        iface = ipaddress.ip_interface(raw)
        net = iface.network
    except ValueError as exc:
        return [make_item(f"Invalid CIDR ({source_label})", str(exc), valid=False)]

    scope = _ip_scope(net)
    total = net.num_addresses
    if net.version == 4:
        if net.prefixlen <= 30:
            usable_hosts = total - 2
            first_host = str(ipaddress.IPv4Address(int(net.network_address) + 1))
            last_host = str(ipaddress.IPv4Address(int(net.broadcast_address) - 1))
            host_range = f"{first_host} - {last_host}"
        elif net.prefixlen == 31:
            usable_hosts = 2
            host_range = f"{net.network_address} - {net.broadcast_address} (RFC 3021)"
        else:
            usable_hosts = 1
            host_range = str(net.network_address)

        return [
            make_item(str(net), f"IPv4 Network | Scope: {scope} ({source_label})", str(net)),
            make_item(host_range, f"Usable Host Range ({usable_hosts:,} usable / {total:,} total)", host_range),
            make_item(str(net.netmask), f"Subnet Mask (/{net.prefixlen})", str(net.netmask)),
            make_item(str(net.hostmask), "Wildcard Mask", str(net.hostmask)),
            make_item(str(net.broadcast_address), "Broadcast Address", str(net.broadcast_address)),
            make_item(str(net.network_address), "Network Address", str(net.network_address)),
        ]

    # IPv6
    host_range = f"{net.network_address} - {net.broadcast_address}"
    return [
        make_item(str(net), f"IPv6 Network | Scope: {scope} ({source_label})", str(net)),
        make_item(host_range, f"Address Range ({total:,} addresses)", host_range),
        make_item(str(net.netmask), f"Prefix Mask (/{net.prefixlen})", str(net.netmask)),
        make_item(str(net.network_address.exploded), "Expanded Network Address", str(net.network_address.exploded)),
    ]


# ---------------------------------------------------------------------------
# 10. HTTP Status Code Lookup
# ---------------------------------------------------------------------------

COMMON_HTTP_CODES = [200, 201, 204, 301, 302, 304, 400, 401, 403, 404, 409, 422, 429, 500, 502, 503, 504]


def handle_http(query: str) -> list[dict[str, Any]]:
    raw = query.strip().lower()
    all_statuses = list(http.HTTPStatus)

    if not raw:
        by_code = {s.value: s for s in all_statuses}
        selected = [by_code[c] for c in COMMON_HTTP_CODES if c in by_code]
    else:
        selected = []
        for s in all_statuses:
            code_str = str(s.value)
            if (
                code_str.startswith(raw)
                or raw in s.phrase.lower()
                or raw in (s.description or "").lower()
            ):
                selected.append(s)

    if not selected:
        return [
            make_item(
                f"No HTTP status matching '{query.strip()}'",
                "Try a status code (e.g. 429, 502) or keyword (e.g. gateway, timeout)",
                valid=False,
            )
        ]

    items: list[dict[str, Any]] = []
    for s in selected[:25]:
        label = f"{s.value} {s.phrase}"
        desc = s.description or s.phrase
        items.append(
            make_item(
                label,
                desc,
                label,
                largetype=f"{label}\n\n{desc}",
            )
        )
    return items


# ---------------------------------------------------------------------------
# 11. Password & Secret Generator
# ---------------------------------------------------------------------------

def _generate_strong_password(length: int) -> str:
    symbols = "!@#$%^&*()-_=+[]{}|;:,.<>?"
    alphabet = string.ascii_letters + string.digits + symbols
    if length < 4:
        return "".join(secrets.choice(alphabet) for _ in range(length))

    chars = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
        secrets.choice(symbols),
    ]
    chars.extend(secrets.choice(alphabet) for _ in range(length - 4))
    # Fisher-Yates shuffle with secrets
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)


def handle_pw(query: str) -> list[dict[str, Any]]:
    raw = query.strip()
    length = 20
    if raw:
        if not raw.isdigit():
            return [
                make_item(
                    "Invalid password length",
                    "Pass an integer length between 4 and 128 (e.g. pw 32)",
                    valid=False,
                )
            ]
        length = max(4, min(int(raw), 128))

    strong = _generate_strong_password(length)
    alnum = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(length))
    grouped_chars = string.ascii_lowercase + string.digits
    groups = max(2, min(8, length // 4))
    grouped = "-".join(
        "".join(secrets.choice(grouped_chars) for _ in range(4)) for _ in range(groups)
    )
    urlsafe = secrets.token_urlsafe(max(16, length))[:length]
    hex_secret = secrets.token_hex(max(16, (length + 1) // 2))[:length]

    return [
        make_item(strong, f"Strong password ({length} chars, letters + digits + symbols)", strong),
        make_item(alnum, f"Alphanumeric password ({length} chars, no symbols)", alnum),
        make_item(grouped, f"Grouped key ({groups}x4 lowercase alphanumeric)", grouped),
        make_item(urlsafe, f"URL-safe secret ({len(urlsafe)} chars)", urlsafe),
        make_item(hex_secret, f"Hex secret ({len(hex_secret)} chars)", hex_secret),
    ]


# ---------------------------------------------------------------------------
# 12. Cron Expression Explainer
# ---------------------------------------------------------------------------

CRON_MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

DOW_NAMES = {
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6,
}

DOW_LABELS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _parse_cron_field(
    field: str, min_val: int, max_val: int, names: dict[str, int] | None = None
) -> set[int]:
    result: set[int] = set()
    for part in field.split(","):
        part = part.strip().lower()
        if not part:
            raise ValueError(f"Empty segment in '{field}'")

        step = 1
        if "/" in part:
            base, step_str = part.split("/", 1)
            if not step_str.isdigit() or int(step_str) <= 0:
                raise ValueError(f"Invalid step '{step_str}' in '{field}'")
            step = int(step_str)
        else:
            base = part

        if base == "*":
            start, end = min_val, max_val
        elif "-" in base:
            s_str, e_str = base.split("-", 1)
            start = _parse_cron_atom(s_str, min_val, max_val, names)
            end = _parse_cron_atom(e_str, min_val, max_val, names)
            if start > end:
                raise ValueError(f"Range start > end in '{field}'")
        else:
            val = _parse_cron_atom(base, min_val, max_val, names)
            if "/" in part:
                start, end = val, max_val
            else:
                start, end = val, val

        for v in range(start, end + 1, step):
            # Map Sunday 7 -> 0 for day-of-week
            if max_val == 7 and v == 7:
                result.add(0)
            else:
                result.add(v)

    if not result:
        raise ValueError(f"No matching values in '{field}'")
    return result


def _parse_cron_atom(
    token: str, min_val: int, max_val: int, names: dict[str, int] | None
) -> int:
    if names and token in names:
        return names[token]
    if not token.isdigit():
        raise ValueError(f"Invalid token '{token}'")
    val = int(token)
    if val < min_val or val > max_val:
        raise ValueError(f"Value {val} out of range [{min_val}, {max_val}]")
    return val


def _describe_cron(fields: list[str]) -> str:
    minute, hour, dom, month, dow = fields
    parts: list[str] = []

    if minute == "*" and hour == "*":
        parts.append("Every minute")
    elif minute.startswith("*/") and hour == "*":
        parts.append(f"Every {minute[2:]} minutes")
    elif minute == "0" and hour == "*":
        parts.append("Every hour, on the hour")
    elif minute == "0" and hour.startswith("*/"):
        parts.append(f"Every {hour[2:]} hours")
    elif minute.isdigit() and hour.isdigit():
        parts.append(f"At {int(hour):02d}:{int(minute):02d}")
    else:
        parts.append(f"At minute {minute}, hour {hour}")

    if dom != "*":
        parts.append(f"on day-of-month {dom}")
    if month != "*":
        parts.append(f"in month {month}")
    if dow != "*":
        if dow == "1-5" or dow.lower() == "mon-fri":
            parts.append("Monday through Friday")
        elif dow in ("0,6", "6,0"):
            parts.append("on weekends")
        elif dow.isdigit() and 0 <= int(dow) <= 7:
            parts.append(f"on {DOW_LABELS[int(dow) % 7]}")
        else:
            parts.append(f"on day-of-week {dow}")

    return ", ".join(parts)


def _next_cron_runs(
    minutes: set[int],
    hours: set[int],
    doms: set[int],
    months: set[int],
    dows: set[int],
    dom_wild: bool,
    dow_wild: bool,
    count: int = 5,
    start_dt: datetime.datetime | None = None,
) -> list[datetime.datetime]:
    dt = (start_dt or datetime.datetime.now().astimezone()).replace(second=0, microsecond=0)
    dt += datetime.timedelta(minutes=1)
    runs: list[datetime.datetime] = []
    # Cap search to ~2 years of iterations to stay fast
    limit = dt + datetime.timedelta(days=731)

    while len(runs) < count and dt < limit:
        if dt.month not in months:
            # Jump to first day of next month
            if dt.month == 12:
                dt = dt.replace(year=dt.year + 1, month=1, day=1, hour=0, minute=0)
            else:
                dt = dt.replace(month=dt.month + 1, day=1, hour=0, minute=0)
            continue

        # Standard cron: Sunday=0; Python weekday(): Monday=0..Sunday=6
        cron_dow = (dt.weekday() + 1) % 7
        dom_match = dt.day in doms
        dow_match = cron_dow in dows
        if dom_wild and dow_wild:
            day_ok = True
        elif dom_wild:
            day_ok = dow_match
        elif dow_wild:
            day_ok = dom_match
        else:
            day_ok = dom_match or dow_match

        if not day_ok:
            dt = (dt + datetime.timedelta(days=1)).replace(hour=0, minute=0)
            continue

        if dt.hour not in hours:
            dt = (dt + datetime.timedelta(hours=1)).replace(minute=0)
            continue

        if dt.minute not in minutes:
            dt += datetime.timedelta(minutes=1)
            continue

        runs.append(dt)
        dt += datetime.timedelta(minutes=1)

    return runs


def handle_cron(query: str) -> list[dict[str, Any]]:
    text, from_clip = resolve_input(query)
    raw = text.strip()
    source_label = "clipboard" if from_clip else "input"

    if not raw:
        return [
            make_item(
                "No cron expression provided",
                "Try: cron */15 9-17 * * 1-5  or  cron @daily",
                valid=False,
            )
        ]

    expr = CRON_MACROS.get(raw.lower(), raw)
    fields = expr.split()
    if len(fields) != 5:
        return [
            make_item(
                f"Invalid cron expression ({source_label})",
                "Expected 5 fields: minute hour day-of-month month day-of-week",
                valid=False,
            )
        ]

    try:
        minutes = _parse_cron_field(fields[0], 0, 59)
        hours = _parse_cron_field(fields[1], 0, 23)
        doms = _parse_cron_field(fields[2], 1, 31)
        months = _parse_cron_field(fields[3], 1, 12, MONTH_NAMES)
        dows = _parse_cron_field(fields[4], 0, 7, DOW_NAMES)
    except ValueError as exc:
        return [make_item(f"Invalid cron field ({source_label})", str(exc), valid=False)]

    summary = _describe_cron(fields)
    runs = _next_cron_runs(
        minutes,
        hours,
        doms,
        months,
        dows,
        dom_wild=(fields[2] == "*"),
        dow_wild=(fields[4] == "*"),
        count=5,
    )

    items = [
        make_item(
            summary,
            f"Expression: {expr} ({source_label})",
            summary,
        )
    ]
    for idx, run_dt in enumerate(runs, start=1):
        run_str = run_dt.strftime("%Y-%m-%d %H:%M %a %Z")
        rel = format_relative(run_dt.timestamp() - time.time())
        items.append(
            make_item(
                run_str,
                f"Next run #{idx} ({rel})",
                run_str,
            )
        )
    return items


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

COMMANDS = {
    "uuid": handle_uuid,
    "ts": handle_ts,
    "json": handle_json,
    "b64": handle_b64,
    "url": handle_url,
    "hash": handle_hash,
    "jwt": handle_jwt,
    "case": handle_case,
    "cidr": handle_cidr,
    "http": handle_http,
    "pw": handle_pw,
    "cron": handle_cron,
}


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args or args[0] not in COMMANDS:
        items = [
            make_item(
                "Unknown command",
                f"Available commands: {', '.join(COMMANDS.keys())}",
                valid=False,
            )
        ]
    else:
        cmd = args[0]
        query = args[1] if len(args) > 1 else ""
        items = COMMANDS[cmd](query)

    print(json.dumps({"items": items}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
