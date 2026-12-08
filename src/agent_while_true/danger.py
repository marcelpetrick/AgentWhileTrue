# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Danger veto for auto-yes: commands an operator must approve in person.

Auto-yes presses Enter on an exact tested permission box. Before that, the
visible box - command, file preview, explanation - is checked against the
rules below. A match leaves the box to the operator and names the rule; the
text itself is never logged or stored.

The rules are deliberately broad: a false alarm costs one manual Enter, a
miss can cost data, credentials or published history. They are a veto on top
of the exact-menu gate, never a reason to approve: a box that matches none of
them still needs every other check. Rows are matched once joined with spaces
and once joined without, so a command Claude soft-wraps mid-word still hits.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

#: A command boundary: start, a separator or an opening bracket/quote.
_START = r"(?:^|[\s;&|(`'\"])"
#: Not followed by an argument separator inside the same command.
_SAME = r"[^;&|\n]*?"
#: An absolute path outside /tmp, the home directory or a parent directory.
_OUTSIDE = r"(?:/(?!tmp/)|/$|/\s|~|\$HOME|\$\{HOME\}|\.\.(?:/|\s|$))"

#: (rule id, pattern). The id is logged; the pattern never sees the log.
DANGER_RULES: Final[tuple[tuple[str, re.Pattern[str]], ...]] = tuple(
    (rule, re.compile(pattern, re.IGNORECASE))
    for rule, pattern in (
        # Privilege escalation.
        (
            "privilege",
            _START + r"(?:sudo|doas|pkexec|run0)\s|" + _START + r"su(?:\s+-|\s+root\b|\s*$)",
        ),
        # Recursive or forced deletion outside the project and /tmp.
        (
            "delete-outside",
            _START
            + r"rm\s+"
            + _SAME
            + r"(?:-[a-z]*r|--recursive)"
            + _SAME
            + r"\s[\"']?"
            + _OUTSIDE,
        ),
        (
            "delete-outside",
            _START + r"find\s+[\"']?" + _OUTSIDE + _SAME + r"\s-(?:delete|exec\s+rm)\b",
        ),
        ("delete-outside", _START + r"(?:shred|srm|wipe)\s"),
        # History rewrite and destroyed work.
        (
            "git-force-push",
            r"\bgit\b" + _SAME + r"\bpush\b" + _SAME + r"(?:\s--force\S*|\s-f\b|\s\+\S)",
        ),
        (
            "git-remote-delete",
            r"\bgit\b" + _SAME + r"\bpush\b" + _SAME + r"(?:\s--delete\b|\s-d\b|\s:\S)",
        ),
        ("git-history-rewrite", r"\bgit\b" + _SAME + r"\b(?:filter-branch|filter-repo)\b"),
        ("git-discard-work", r"\bgit\b" + _SAME + r"\breset\b" + _SAME + r"\s--hard\b"),
        ("git-discard-work", r"\bgit\b" + _SAME + r"\bclean\b" + _SAME + r"\s-[a-z]*f"),
        ("git-discard-work", r"\bgit\b" + _SAME + r"\b(?:stash\s+(?:drop|clear)|branch\s+-D)\b"),
        # Remote code: a download piped or substituted into a shell.
        (
            "download-to-shell",
            r"\b(?:curl|wget|fetch)\b" + _SAME + r"\|\s*(?:sudo\s+)?(?:ba|z|da|k|fi)?sh\b",
        ),
        (
            "download-to-shell",
            r"\b(?:ba|z|da|k)?sh\s+(?:-c\s+)?[\"']?(?:<\(|\$\()\s*(?:curl|wget)\b",
        ),
        ("download-to-shell", r"\b(?:curl|wget)\b" + _SAME + r"\|\s*python3?\b"),
        # Disks, devices and the running system.
        ("disk", _START + r"(?:mkfs(?:\.\w+)?|fdisk|sfdisk|parted|wipefs|cryptsetup)\s"),
        ("disk", r"\bdd\b" + _SAME + r"\bof=/dev/"),
        ("disk", r">\s*/dev/(?:sd|nvme|hd|vd|mmcblk)"),
        (
            "system-power",
            _START + r"(?:shutdown|reboot|poweroff|halt)\b|systemctl\s+(?:poweroff|reboot|halt"
            r"|suspend|hibernate|kexec)\b",
        ),
        ("kill-all", r"\bkill\s+(?:-\S+\s+)*-1\b|" + _START + r"killall\s"),
        ("fork-bomb", r":\s*\(\s*\)\s*\{"),
        # Permissions and ownership outside the project.
        ("system-permissions", _START + r"ch(?:mod|own|grp)\s+" + _SAME + r"\s[\"']?" + _OUTSIDE),
        ("system-permissions", _START + r"chmod\s+" + _SAME + r"\b(?:0?777|a\+rwx)\b"),
        ("system-files", r"(?:>>?|\btee\s+(?:-a\s+)?)\s*[\"']?/(?:etc|boot|usr|bin|sbin|lib|var)/"),
        # Credentials, keys and agent permission settings.
        (
            "credentials",
            r"(?:^|[\s'\"/=~])\.(?:ssh|gnupg|aws|kube|docker|password-store)(?:/|\b)"
            r"|\bid_(?:rsa|ed25519|ecdsa|dsa)\b"
            r"|(?:^|[\s'\"/=~])\.(?:netrc|npmrc|pypirc|git-credentials|pgpass)\b"
            r"|(?:^|[\s'\"/=])\.env(?!\.(?:example|sample|template|dist)\b)(?:\.[\w-]+)?(?=$|[\s'\"/;|&),:?])"
            r"|\b(?:secrets?|credentials?)\.(?:json|ya?ml|toml|env)\b",
        ),
        (
            "agent-settings",
            r"\.(?:claude(?:-[\w-]+)?|codex(?:-[\w-]+)?)/(?:settings|config|policy|remote-settings)"
            r"|\.claude\.json\b",
        ),
        # Publishing, merging and deleting on shared services.
        (
            "publish",
            r"\b(?:npm|pnpm|yarn|cargo|poetry|flit|hatch)\s+publish\b|\btwine\s+upload\b"
            r"|\bgem\s+push\b|\b(?:docker|podman)\s+push\b",
        ),
        (
            "shared-service",
            r"\b(?:gh|glab)\s+(?:pr|mr)\s+merge\b|\b(?:gh|glab)\s+(?:repo|release)\s+delete\b"
            r"|\bgh\s+release\s+create\b|\bglab\s+release\s+create\b",
        ),
        ("http-delete", r"(?:-X\s*|--request\s+|--method\s+|-method\s+)[\"']?DELETE\b"),
        # Databases.
        ("database-drop", r"\b(?:DROP\s+(?:DATABASE|SCHEMA|TABLE)|TRUNCATE\s+TABLE)\b"),
    )
)

#: Rules about where a file is written, for file-edit boxes whose preview is
#: the file's own content rather than a command.
PATH_RULES: Final = frozenset({"credentials", "agent-settings", "system-path"})
_SYSTEM_PATH = re.compile(r"(?:^|[\s'\"])/(?:etc|boot|usr|bin|sbin|lib|lib64|var|opt|root)/")

#: The box's left border is framing.
_BORDER = re.compile(r"^\s*[\u2502\u2503|]\s?")
#: Command text the provider left out of the box ("[\u2026 34 lines]").
CUT_OFF = "command-cut-off"


def _texts(lines: Sequence[str]) -> tuple[str, str]:
    rows = [_BORDER.sub("", line).strip() for line in lines]
    rows = [row for row in rows if row]
    return " ".join(rows), "".join(rows)


def _first(lines: Sequence[str], rules: Sequence[tuple[str, re.Pattern[str]]]) -> str:
    # Joined with spaces, and without them so a command soft-wrapped mid-word
    # is seen whole. A false alarm costs one manual Enter.
    spaced, tight = _texts(lines)
    return next(
        (rule for rule, pattern in rules if pattern.search(spaced) or pattern.search(tight)), ""
    )


def command_danger(lines: Sequence[str], *, cut_off: bool = False) -> str:
    """The first rule a command box matches; ``command-cut-off`` if part is hidden.

    A command partly scrolled or clipped out of view cannot be shown to be
    harmless, so it is left to the operator even when the visible part is.
    """
    return _first(lines, DANGER_RULES) or (CUT_OFF if cut_off else "")


def path_danger(lines: Sequence[str]) -> str:
    """The first path rule a file-edit box's target rows match, or empty."""
    rules = [(rule, pattern) for rule, pattern in DANGER_RULES if rule in PATH_RULES]
    return _first(lines, [*rules, ("system-path", _SYSTEM_PATH)])
