# Alfred Dev Tools

A zero-dependency Alfred 6 workflow for common software engineering tasks, written in Python 3 (standard library only).

## Requirements

- macOS with Alfred 6 (Powerpack)
- Python 3.10+ (standard library only, no third-party packages required)

## Features & Keywords

| Keyword | Usage | Description |
| --- | --- | --- |
| `uuid` | `uuid` or `uuid 5` | Generate UUID v4 (lowercase, uppercase, no hyphens), UUID v7 (RFC 9562), random 128-bit hex/URL-safe tokens, or bulk-generate up to 100 UUIDs. |
| `ts` | `ts`, `ts 1700000000`, `ts 2026-12-14T15:30:00Z` | Show current time or convert between Unix timestamps (auto-detects seconds, milliseconds, microseconds, nanoseconds) and ISO 8601 / local / UTC dates with relative time. |
| `json` | `json {"a":1}` or `json` (reads clipboard) | Validate, pretty-print (2 or 4 spaces), minify, sort keys, escape as a JSON string, or unescape a JSON-encoded string. |
| `b64` | `b64 <text>` or `b64` (reads clipboard) | Base64 and URL-safe Base64 encode/decode. |
| `url` | `url <text>` or `url` (reads clipboard) | URL percent-encode (`%20`), form-encode (`+`), and decode. |
| `hash` | `hash <text>` or `hash` (reads clipboard) | Compute SHA-256, SHA-1, MD5, and SHA-512 hashes. |
| `jwt` | `jwt <token>` or `jwt` (reads clipboard) | Decode JWT header and payload as pretty JSON, and display human-readable `exp` expiration status. |
| `case` | `case myVarName` or `case` (reads clipboard) | Convert between `camelCase`, `PascalCase`, `snake_case`, `SCREAMING_SNAKE_CASE`, `kebab-case`, and `Title Case`. |
| `cidr` | `cidr 10.0.0.0/24` or `cidr` (reads clipboard) | Calculate IPv4/IPv6 CIDR network, broadcast, netmask, wildcard mask, usable host range, or inspect a single IP address. |
| `http` | `http`, `http 429`, `http gateway` | Search standard HTTP status codes by number or keyword, with descriptions. |
| `pw` | `pw` or `pw 32` | Generate cryptographically strong passwords, alphanumeric passwords, grouped keys, URL-safe secrets, and hex secrets (length 4-128, default 20). |
| `cron` | `cron */15 9-17 * * 1-5` or `cron @daily` | Explain 5-field cron expressions (and `@daily`/`@hourly`/etc. macros) and show the next 5 scheduled run times. |

## Actions

- **Enter**: Copy selected result to clipboard and show a macOS notification.
- **Cmd+Enter**: Paste selected result directly into the frontmost application.
- **Cmd+L**: Preview the full result in Alfred Large Type.

## Project Structure

```text
alfred-dev-tools/
├── build.sh               # Validates info.plist and packages DevTools.alfredworkflow
├── README.md
├── workflow/
│   ├── devtools.py        # Python 3 Script Filter backend
│   └── info.plist         # Alfred 6 workflow definition
└── tests/
    └── test_devtools.py   # Unit tests
```

## Build & Install

1. Package the workflow:
   ```bash
   ./build.sh
   ```
2. Double-click `DevTools.alfredworkflow` (or run `open DevTools.alfredworkflow`) to import it into Alfred 6.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
