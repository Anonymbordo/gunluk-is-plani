"""Codex Gmail MCP aktarımını özel yerel posta kutusuna dönüştürür."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gip.mailbox import write_snapshot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=ROOT / ".private/gmail_mcp_raw.json")
    args = parser.parse_args()
    snapshot = write_snapshot(json.loads(args.input.read_text(encoding="utf-8")))
    print(f"Aktarıldı: {len(snapshot['emails'])} e-posta. Konum: .private/gmail.json")


if __name__ == "__main__":
    main()
