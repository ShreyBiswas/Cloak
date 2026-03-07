import json
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python -m redaction \"<prompt>\" | python -m redaction -", file=sys.stderr)
        sys.exit(1)

    if sys.argv[1] == "-":
        prompt = sys.stdin.read().strip()
    else:
        prompt = sys.argv[1]

    if not prompt:
        print("Error: empty prompt", file=sys.stderr)
        sys.exit(1)

    from .aliases import build_alias_map
    from .detect import detect_pii
    from .redact import build_redacted_request

    print("Detecting PII...", flush=True)
    entries = detect_pii(prompt)
    print(f"Found {len(entries)} PII entries.", flush=True)

    alias_map = build_alias_map(entries)
    redacted_request = build_redacted_request(prompt, alias_map)

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    alias_map_path = output_dir / "alias_map.json"
    alias_map_path.write_text(
        json.dumps(alias_map.model_dump(), indent=2), encoding="utf-8"
    )

    redacted_request_path = output_dir / "redacted_request.json"
    redacted_request_path.write_text(
        json.dumps(redacted_request.model_dump(), indent=2), encoding="utf-8"
    )

    print(f"\nAlias map written to: {alias_map_path}")
    print(f"Redacted request written to: {redacted_request_path}")
    print(f"\nRedacted text: {redacted_request.redacted_text}")
    print(f"Aliases used: {redacted_request.alias_names}")


if __name__ == "__main__":
    main()
