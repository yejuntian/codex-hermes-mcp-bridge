from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, skills
from .codex_config import install as install_codex_config
from .codex_config import uninstall as uninstall_codex_config
from .compatibility import doctor
from .config import BridgePaths


def _print(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Isolated Codex-Hermes MCP bridge")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("core-mcp", help="run the isolated core MCP server")
    sub.add_parser("tools-mcp", help="run the optional Hermes tool adapter MCP server")
    sub.add_parser("doctor", help="check isolation and compatibility")

    config_install = sub.add_parser("config-install", help="add bridge-owned MCP config")
    config_install.add_argument("--bin", default=str(Path.home() / ".local" / "bin" / "codex-hermes-bridge"))
    config_install.add_argument("--tools-bin", default="")
    config_install.add_argument("--dry-run", action="store_true")
    config_remove = sub.add_parser("config-remove", help="remove only bridge-owned MCP config")
    config_remove.add_argument("--dry-run", action="store_true")
    config_remove.add_argument("--bin", default=str(Path.home() / ".local" / "bin" / "codex-hermes-bridge"))
    config_remove.add_argument("--tools-bin", default=str(Path.home() / ".local" / "bin" / "codex-hermes-tools"))

    proposal = sub.add_parser("proposal", help="review staged Skill proposals")
    proposal_sub = proposal.add_subparsers(dest="proposal_command", required=True)
    proposal_list = proposal_sub.add_parser("list")
    proposal_list.add_argument("--state", choices=("pending", "approved", "rejected", "all"), default="pending")
    proposal_show = proposal_sub.add_parser("show")
    proposal_show.add_argument("id")
    proposal_approve = proposal_sub.add_parser("approve")
    proposal_approve.add_argument("id")
    proposal_approve.add_argument("--note", default="")
    proposal_reject = proposal_sub.add_parser("reject")
    proposal_reject.add_argument("id")
    proposal_reject.add_argument("--note", default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    paths = BridgePaths.from_env()
    try:
        if args.command == "core-mcp":
            from .core_server import run

            run()
        elif args.command == "tools-mcp":
            from .hermes_adapter import run

            run()
        elif args.command == "doctor":
            result = doctor(paths)
            _print(result)
            return 0 if result["healthy"] else 2
        elif args.command == "config-install":
            tools_bin = Path(args.tools_bin).expanduser().resolve() if args.tools_bin else None
            _print(install_codex_config(paths, Path(args.bin).expanduser().resolve(), args.dry_run, tools_bin))
        elif args.command == "config-remove":
            _print(
                uninstall_codex_config(
                    paths,
                    args.dry_run,
                    Path(args.bin).expanduser().resolve(),
                    Path(args.tools_bin).expanduser().resolve(),
                )
            )
        elif args.command == "proposal":
            if args.proposal_command == "list":
                _print(skills.list_proposals(paths, args.state))
            elif args.proposal_command == "show":
                _print(skills.get_proposal(paths, args.id))
            elif args.proposal_command == "approve":
                _print(skills.review(paths, args.id, "approve", args.note))
            elif args.proposal_command == "reject":
                _print(skills.review(paths, args.id, "reject", args.note))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        _print({"error": f"{type(exc).__name__}: {exc}"})
        return 2


if __name__ == "__main__":
    sys.exit(main())
