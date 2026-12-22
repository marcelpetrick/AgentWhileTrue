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

#: A command boundary: start, a separator, an opening bracket/quote or the
#: backslash that skips an alias.
_START = r"(?<![^\s;&|(`'\"\\])"
#: The same, or the directory of a command called by path (``/usr/bin/sudo``).
_COMMAND = r"(?<![^\s;&|(`'\"\\/])"
#: One character inside the same command.
_SAME = r"[^;&|\n]"
#: A quoted argument, which may hold separators that end no command.
_QUOTED = r"\"(?:[^\"\\]|\\.)*\"|'[^']*'"
#: One shell word, quoted parts included.
_WORD = rf"(?:[^\s;&|\"']|{_QUOTED})++"


def _past(head: str, span: str = _SAME) -> str:
    """``head`` and whatever follows it, up to the next part of the pattern.

    The gap never crosses a second ``head``: the match would start there as
    well, and trying every earlier one makes a long box take minutes.
    """
    return rf"{head}(?:(?!{head})(?:{span}))*?"


#: Up to a parent directory, also behind an otherwise accepted prefix.
_PARENT = r"(?:[^\s;&|]*/)?\.\.(?:[/\s\"']|$)"
#: An absolute path outside /tmp, the home directory or a parent directory.
_OUTSIDE = rf"(?:/(?!tmp/)|~|\$\{{?HOME|{_PARENT})"
#: The same for deleting single files. The project root is unknown here, so an
#: absolute path below /home/ may be the project's own.
_OUTSIDE_FILE = rf"(?:/(?!tmp/|home/|dev/null\b)|~|\$\{{?HOME|{_PARENT})"
#: A folder of the operating system.
_SYSTEM = r"[\"']?/(?:etc|boot|usr|bin|sbin|lib(?:64)?|var)\b"

_GIT = _past(r"\bgit\b")
_PUSH = _GIT + _past(r"\bpush\b")
_COPY = _COMMAND + r"(?:cp|install|ln|rsync)(?=\s)"

_DOWNLOAD = r"\b(?:curl|wget|fetch)\b"
_SHELL = r"(?:ba|z|da|k|fi|a|c|tc)?sh"
#: A pipe up to the name of the program that reads it, which may be called by
#: path, with variables set, or through a wrapper such as ``env``.
_PIPE_INTO = (
    r"\|&?\s*(?:(?:[^\s;&|]*/)?(?:sudo|doas|env|command|exec|nohup|nice|time|timeout|stdbuf|xargs)"
    r"(?:\s+[^\s;&|]+)*?\s+|(?:\w+=[^\s;&|]*\s+)+)?(?:[^\s;&|]*/)?"
)

#: (rule id, pattern). The id is logged; the pattern never sees the log.
DANGER_RULES: Final[tuple[tuple[str, re.Pattern[str]], ...]] = tuple(
    (rule, re.compile(pattern, re.IGNORECASE))
    for rule, pattern in (
        # Privilege escalation.
        (
            "privilege",
            _COMMAND + r"(?:sudo|doas|pkexec|run0)\s|" + _COMMAND + r"su(?:\s+-|\s+root\b|\s*$)",
        ),
        # Deletion outside the project and /tmp.
        (
            "delete-outside",
            _past(_COMMAND + r"rm(?=\s)") + _past(r"-(?>[a-z]*?r)") + r"\s[\"']?" + _OUTSIDE,
        ),
        (
            "delete-outside",
            _past(_COMMAND + r"(?:rm|unlink|rmdir)(?=\s)") + r"\s[\"']?" + _OUTSIDE_FILE,
        ),
        (
            "delete-outside",
            _past(_COMMAND + r"find\s+[\"']?" + _OUTSIDE)
            + r"\s-(?:delete|(?:exec|ok)(?:dir)?\s+(?:[^\s;&|]*/)?rm)\b",
        ),
        ("delete-outside", _COMMAND + r"(?:shred|srm|wipe)\s"),
        # History rewrite and destroyed work.
        ("git-force-push", _PUSH + r"\s(?:--force|--mirror\b|-[a-z]*f|\+\S)"),
        ("git-remote-delete", _PUSH + r"\s(?:--delete\b|-[a-z]*d|:\S)"),
        ("git-history-rewrite", _GIT + r"\b(?:filter-branch|filter-repo)\b"),
        # Only as git's own subcommand, after its global options: "rebase" is
        # also an everyday search word and branch name.
        (
            "git-history-rewrite",
            rf"\bgit(?:\s+-{_WORD}(?:\s+(?!-|git\b){_WORD})?)*\s+rebase\b(?!\s*--abort\b)",
        ),
        ("git-history-rewrite", _GIT + _past(r"\bpull\b") + r"\s(?:--rebase\b(?!=false)|-r\b)"),
        ("git-history-rewrite", _GIT + _past(r"\bcommit\b") + r"\s--amend\b"),
        ("git-discard-work", _GIT + _past(r"\breset\b") + r"\s--hard\b"),
        ("git-discard-work", _GIT + _past(r"\bclean\b") + r"\s-[a-z]*f"),
        ("git-discard-work", _GIT + r"\b(?:stash\s+(?:drop|clear)|branch\s+-D)\b"),
        # Remote code: a download piped or substituted into a shell. The gap may
        # hold separators: they appear in addresses and in pipes through "tee".
        ("download-to-shell", _past(_DOWNLOAD, ".") + _PIPE_INTO + rf"(?:{_SHELL}|python3?)\b"),
        (
            "download-to-shell",
            rf"(?:\b(?:{_SHELL}|python3?|eval|source)|{_START}\.)\s+"
            r"(?:-\S+\s+|/dev/stdin\s+|<<<\s*|<\s+){0,8}"
            r"[\"']?(?:<\(|\$\(|`)\s*(?:[^\s;&|]*/)?" + _DOWNLOAD,
        ),
        # Disks, devices and the running system.
        ("disk", _COMMAND + r"(?:mkfs(?:\.\w+)?|fdisk|sfdisk|parted|wipefs|cryptsetup)\s"),
        ("disk", _past(r"\bdd\b") + r"\bof=/dev/"),
        ("disk", r">\s*/dev/(?:sd|nvme|hd|vd|mmcblk)"),
        (
            # By path only below bin/: a project may hold a scripts/reboot.sh.
            "system-power",
            rf"(?:{_START}|(?<=bin/))(?:shutdown|reboot|poweroff|halt)\b"
            r"|systemctl\s+(?:poweroff|reboot|halt|suspend|hibernate|kexec)\b",
        ),
        ("kill-all", _past(r"\bkill\b") + r"\s-1\b|" + _COMMAND + r"(?:killall|pkill)\s"),
        ("fork-bomb", r":\s*\(\s*\)\s*\{"),
        # Permissions and ownership outside the project.
        (
            "system-permissions",
            _past(_COMMAND + r"ch(?:mod|own|grp)(?=\s)") + r"\s[\"']?" + _OUTSIDE,
        ),
        ("system-permissions", _past(_COMMAND + r"chmod(?=\s)") + r"\b(?:0?777|a\+rwx)\b"),
        ("system-files", r">\s*" + _SYSTEM),
        ("system-files", _past(rf"(?:\btee|{_COMMAND}mv)(?=\s)") + r"\s" + _SYSTEM),
        # Copying from a system folder only reads it, so the first operand is free.
        (
            "system-files",
            rf"{_COPY}(?:\s+-{_WORD})*+\s+(?!-){_WORD}(?:(?!{_COPY}){_SAME})*?\s{_SYSTEM}",
        ),
        (
            "system-files",
            _past(_COPY) + r"\s(?:-[a-z]*t\s*|--target-directory[\s=]\s*)" + _SYSTEM,
        ),
        (
            "system-files",
            _past(_COMMAND + r"(?:sed|perl)(?=\s)", rf"[^;&|\n\"']|{_QUOTED}")
            + _past(r"\s-(?:-in-place|(?>[a-z]*?i))", rf"[^;&|\n\"']|{_QUOTED}")
            + r"\s"
            + _SYSTEM,
        ),
        # Credentials, keys and agent permission settings.
        (
            "credentials",
            r"(?:^|[\s'\"/=~])\.(?:ssh|gnupg|aws|kube|docker|password-store)(?:/|\b)"
            r"|\bid_(?:rsa|ed25519|ecdsa|dsa)\b"
            r"|(?:^|[\s'\"/=~])\.(?:netrc|npmrc|pypirc|git-credentials|pgpass)\b"
            r"|(?:^|[\s'\"/=])\.env(?!\.(?:example|sample|template|dist)\b)(?:\.[\w-]+)?(?=$|[\s'\"/;|&),:?])"
            r"|\b(?:secrets?|credentials?)\.(?:json|ya?ml|toml|env)\b"
            # Codex's login, which its own settings folder holds.
            r"|(?:\.codex(?:-[\w-]+)?|\$\{?CODEX_HOME\}?)/auth\.json\b",
        ),
        (
            "agent-settings",
            r"\.(?:claude(?:-[\w-]+)?|codex(?:-[\w-]+)?)/(?:settings|config|policy|remote-settings)"
            r"|\.claude\.json\b",
        ),
        # Publishing, merging and deleting on shared services.
        (
            "publish",
            r"\b(?:npm|pnpm|yarn|cargo|poetry|flit|hatch|uv)\s+publish\b|\btwine\s+upload\b"
            r"|\bgem\s+push\b|\b(?:docker|podman)\s+push\b",
        ),
        (
            "shared-service",
            r"\b(?:gh|glab)\s+(?:pr|mr)\s+(?:merge|accept)\b|\b(?:gh|glab)\s+(?:repo|release)\s+delete\b"
            r"|\bgh\s+release\s+create\b|\bglab\s+release\s+create\b",
        ),
        (
            "shared-service",
            _past(r"\b(?:(?:gh|glab)\s+api|curl)\b") + r"/(?:pulls|merge_requests)/[^\s/]+/merge\b",
        ),
        ("http-delete", r"-(?:[a-z]*X[\s=]*|-?(?:request|method)[\s=]+)[\"']?DELETE\b"),
        # Databases.
        (
            "database-drop",
            r"\b(?:DROP\s+(?:DATABASE|SCHEMA|TABLE)|TRUNCATE\s+TABLE)\b|" + _COMMAND + r"dropdb\s",
        ),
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
