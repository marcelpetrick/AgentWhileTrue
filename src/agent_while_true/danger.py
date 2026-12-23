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
them still needs every other check. The rows are matched in several renderings
(see ``_renderings``), so a command wrapped mid-word or continued still hits.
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


def _options(program: str) -> str:
    """Options, each with an optional value, between ``program`` and its subcommand.

    Another ``program`` is no value: the match would start there as well.
    """
    return rf"(?:\s+-{_WORD}(?:\s+(?!-|(?:{program})\b){_WORD})?)*"


#: Up to a parent directory, also behind an otherwise accepted prefix.
_PARENT = r"(?:[^\s;&|]*/)?\.\.(?:[/\s\"';&|)]|$)"
#: An absolute path outside /tmp, the home directory or a parent directory.
_OUTSIDE = rf"(?:/(?!tmp/)|~|\$\{{?HOME|{_PARENT})"
#: The same for deleting single files. The project root is unknown here, so an
#: absolute path below /home/ may be the project's own.
_OUTSIDE_FILE = rf"(?:/(?!tmp/|home/|dev/null\b)|~|\$\{{?HOME|{_PARENT})"
#: A change to a folder outside /tmp and the project, as far as that is known.
_CD_OUTSIDE = (
    _START + rf"(?:cd|pushd)(?:\s+-{_WORD})*+\s+[\"']?(?!/tmp[\"']?(?:[\s;&|)]|$))" + _OUTSIDE_FILE
)
_FIND_OUTSIDE = _COMMAND + rf"find\s+(?:-{_WORD}\s+)*+[\"']?" + _OUTSIDE
#: A loop over files outside, the files named in its list.
_FOR = _past(_START + r"for\s+\w+\s+in(?=\s)") + r"\s[\"']?"
#: The same with the files read from a search.
_WHILE = rf"(?>{_past(_FIND_OUTSIDE, r'[^;&\n]')}\|\s*while\b)"
#: What follows a command inside a loop, but not one after it.
_IN_LOOP = r"(?=\s.*\bdone\b)"
#: A folder of the operating system, also reached from below by a relative path.
_SYSTEM = r"[\"']?(?:(?:\.\./)+|/)(?:etc|boot|usr|bin|sbin|lib(?:64)?|var|opt|root)\b"

_GIT = _past(r"\bgit\b")
_PUSH = _GIT + _past(r"\bpush\b")
_COPY = _COMMAND + r"(?:cp|install|ln|rsync)(?=\s)"

_PUBLISHERS = "npm|pnpm|yarn|cargo|poetry|flit|hatch|uv"
_CONTAINERS = "docker|podman"
_CONTAINER_GROUP = r"(?:\s+(?:image|manifest|compose)" + _options(_CONTAINERS) + ")?"
_FORGES = "gh|glab"
_FORGE = rf"\b(?:{_FORGES})" + _options(_FORGES) + r"\s+"

#: What may stand before a dotfile's name, ``@`` and ``<`` of an upload included.
_NAME_START = r"(?:^|[\s'\"/=~@<>(:{,`])"
#: The rest of ``$NAME``, ``${NAME}`` or ``${NAME:-default}``, perhaps quoted.
_VARIABLE_END = r"(?::[^\s}:]*)?\}?[\"']?"
#: The agents' profile folders, by name or by the variable that moves them.
_CODEX_HOME = rf"(?:\.codex(?:-[\w-]+)?[\"']?|\$\{{?CODEX_HOME{_VARIABLE_END})"
_CLAUDE_HOME = rf"(?:\.claude(?:-[\w-]+)?[\"']?|\$\{{?CLAUDE_CONFIG_DIR{_VARIABLE_END})"


def _inside(home: str) -> str:
    """A change into ``home`` itself, up to the start of a file name used there."""
    folder = rf"(?:cd|pushd)(?:\s+-{_WORD})*+\s+[\"']?[^\s;&|]*?{home}/?[\"']?(?=[\s;&|)]|$)"
    return _past(_START + folder, ".") + r"[\s\"'/=@<>]"


_DOWNLOAD = r"\b(?:curl|wget|fetch)\b"
_SHELL = r"(?:ba|z|da|k|fi|a|c|tc)?sh"
#: The name a download is saved under: an option's or redirect's, or its address's.
_SAVED = (
    r"(?:://|>\s*|\s-(?:-output(?:-document)?|[a-z]*o)[\s=]*)[\"']?(?:[^\s;&|\"']*/)?"
    r"(?P<saved>[\w.${}-]++)(?!/)"
)
#: The same file given to an interpreter, or called by its path.
_RUN_SAVED = (
    rf"(?:{_COMMAND}(?:{_SHELL}|python3?|source|\.)\s+(?:-\S+\s+|<\s*)*[\"']?(?:[^\s;&|\"']*/)?"
    r"|[;&|]\s*[\"']?[^\s;&|\"']*/)(?P=saved)(?![\w.-])"
)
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
            _past(_FIND_OUTSIDE) + r"\s-(?:delete|(?:exec|ok)(?:dir)?\s+(?:[^\s;&|]*/)?rm)\b",
        ),
        (
            "delete-outside",
            _past(_FIND_OUTSIDE, r"[^;&\n]")
            + r"\|\s*(?:[^\s;&|]*/)?"
            + _past(r"\bxargs(?=\s)")
            + _COMMAND
            + r"(?:rm|unlink|rmdir)\b",
        ),
        (
            "delete-outside",
            rf"(?>{_past(_FIND_OUTSIDE)}\s-(?:exec|ok)(?:dir)?\s+(?:[^\s;&|]*/)?{_SHELL}\b)"
            rf"{_SAME}*?{_COMMAND}(?:rm|unlink|rmdir)\b",
        ),
        # In a loop the files' names stand apart from the command that deletes them.
        (
            "delete-outside",
            rf"(?:{_past(rf'(?>{_FOR}{_OUTSIDE_FILE})', '.')}|{_past(_WHILE, '.')})"
            rf"{_COMMAND}(?:rm|unlink|rmdir){_IN_LOOP}",
        ),
        (
            "delete-outside",
            _past(rf"(?>{_FOR}{_OUTSIDE})", ".")
            + _past(rf"{_COMMAND}rm{_IN_LOOP}")
            + r"\s-(?:-recursive\b|[a-z]*r)",
        ),
        # Every later command runs in the new folder, so separators do not end this.
        (
            "delete-outside",
            _past(_CD_OUTSIDE, ".") + _COMMAND + r"(?:rm|unlink|rmdir)(?=\s)",
        ),
        ("delete-outside", _COMMAND + r"(?:shred|srm|wipe)\s"),
        # History rewrite and destroyed work.
        ("git-force-push", _PUSH + r"\s[\"']?(?:--force|--mirror\b|-[a-z]*f|\+\S)"),
        ("git-remote-delete", _PUSH + r"\s[\"']?(?:--delete\b|-[a-z]*d|:\S)"),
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
        ("git-discard-work", _GIT + _past(r"\bclean\b") + r"\s-(?:-force\b|[a-z]*f)"),
        (
            "git-discard-work",
            rf"{_GIT}\bbranch(?={_SAME}*?\s-(?:-delete\b|[a-z]*d))"
            rf"(?={_SAME}*?\s-(?:-force\b|[a-z]*f))",
        ),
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
        ("download-to-shell", _past(_DOWNLOAD, ".") + _SAVED + ".*?" + _RUN_SAVED),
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
            _NAME_START + r"\.(?:ssh|gnupg|aws|kube|docker|password-store)(?:/|\b)"
            r"|\bid_(?:rsa|ed25519|ecdsa|dsa)\b"
            r"|" + _NAME_START + r"\.(?:netrc|npmrc|pypirc|git-credentials|pgpass)\b"
            r"|" + _NAME_START + r"\.env(?!(?:\.[\w-]+)*\.(?:example|sample|template|dist)\b)"
            r"(?:\.[\w-]*)*+"
            r"(?=$|[\s'\"/;|&),:?*{}<>`])"
            r"|\b(?:secrets?|credentials?)\.(?:json|ya?ml|toml|env)\b"
            # Codex's login, which its own settings folder holds.
            r"|" + _CODEX_HOME + r"/auth\.json\b",
        ),
        ("credentials", _inside(_CODEX_HOME) + r"auth\.json\b"),
        (
            "agent-settings",
            _inside(rf"(?:{_CLAUDE_HOME}|{_CODEX_HOME})")
            + r"(?:settings|config|policy|remote-settings)[\w-]*[.*]",
        ),
        ("agent-settings", _inside(_CODEX_HOME) + r"rules\b"),
        (
            "agent-settings",
            rf"(?:{_CLAUDE_HOME}|{_CODEX_HOME})/(?:settings|config|policy|remote-settings)"
            # Where Codex keeps the commands it no longer asks about.
            rf"|{_CODEX_HOME}/rules\b"
            r"|\.claude\.json\b",
        ),
        # Publishing, merging and deleting on shared services.
        (
            "publish",
            rf"\b(?:{_PUBLISHERS})(?:\s+\+[\w.-]+)?{_options(_PUBLISHERS)}\s+(?:un)?publish\b"
            rf"|\btwine{_options('twine')}\s+upload\b|\bgem\s+push\b"
            rf"|\b(?:{_CONTAINERS}){_options(_CONTAINERS)}{_CONTAINER_GROUP}\s+push\b",
        ),
        (
            "publish",
            _past(rf"\b(?:{_CONTAINERS})\b") + _past(r"\s(?:build|bake)(?=\s)") + r"\s--push\b",
        ),
        (
            "shared-service",
            rf"{_FORGE}(?:(?:pr|mr){_options(_FORGES)}\s+(?:merge|accept)"
            rf"|(?:repo|release){_options(_FORGES)}\s+delete"
            rf"|release{_options(_FORGES)}\s+create)\b",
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
#: Absolute, or above the project by a relative path, which may lead there too.
_SYSTEM_PATH = re.compile(
    r"(?:^|[\s'\"])(?:(?:\.\./)+|/)(?:etc|boot|usr|bin|sbin|lib|lib64|var|opt|root)/"
)

#: The box's left border is framing. An ASCII "|" is the shell's own pipe.
_BORDER = re.compile(r"^\s*[\u2502\u2503]\s?")
#: An escaped character, or a whole quoted argument. An apostrophe inside a
#: word ("don't") opens none, so a reason in prose does not shift the quotes.
_QUOTED_SPAN = re.compile(r"\\.|\"(?:[^\"\\]|\\.)*+\"|(?<!\w)'[^']*'")
_SEPARATORS = str.maketrans(";&|", "   ")
#: Command text the provider left out of the box ("[\u2026 34 lines]").
CUT_OFF = "command-cut-off"


def _unseparated(span: re.Match[str]) -> str:
    text = span.group()
    return text if text.startswith("\\") else text.translate(_SEPARATORS)


def _renderings(lines: Sequence[str]) -> tuple[str, ...]:
    """The box as one text, in each way its rows and quotes can be read.

    Joined with spaces, and without them so a command soft-wrapped mid-word is
    seen whole; with and without the backslash that continues a row; and with
    quoted separators blanked, because they end no command. A rule that matches
    any of them counts: a false alarm costs one manual Enter.
    """
    rows = [_BORDER.sub("", line).strip() for line in lines]
    rows = [row for row in rows if row]
    continued = [row.removesuffix("\\").rstrip() for row in rows]
    joined = [glue.join(part) for part in (rows, continued) for glue in (" ", "")]
    # Most boxes have neither, so equal renderings are searched once.
    return tuple(
        dict.fromkeys([*joined, *(_QUOTED_SPAN.sub(_unseparated, text) for text in joined)])
    )


def _first(lines: Sequence[str], rules: Sequence[tuple[str, re.Pattern[str]]]) -> str:
    texts = _renderings(lines)
    return next(
        (rule for rule, pattern in rules if any(pattern.search(text) for text in texts)), ""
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
