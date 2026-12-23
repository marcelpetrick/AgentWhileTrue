#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="$SCRIPT_DIR/claude-statusline-proxy.sh"
TARGET_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/agent-while-true"
TARGET="$TARGET_DIR/claude-statusline-proxy.sh"
SETTINGS="${CLAUDE_SETTINGS_FILE:-$HOME/.claude/settings.json}"

if [ "$#" -ne 0 ]; then
    printf 'usage: %s\n' "$0" >&2
    exit 2
fi
if ! command -v jq > /dev/null 2>&1; then
    printf '%s\n' 'jq is required to update Claude settings safely.' >&2
    exit 1
fi
if [ ! -f "$SETTINGS" ]; then
    printf 'Claude settings not found: %s\n' "$SETTINGS" >&2
    exit 1
fi
# Renaming over a link would replace it, detaching the file it points to.
SETTINGS="$(readlink -f -- "$SETTINGS")"
if ! jq -e 'type == "object"' "$SETTINGS" > /dev/null; then
    printf 'Claude settings are not a valid JSON object: %s\n' "$SETTINGS" >&2
    exit 1
fi
if ! jq -e '(.statusLine // {}) | type == "object"' "$SETTINGS" > /dev/null; then
    printf 'Claude statusLine settings are not a JSON object: %s\n' "$SETTINGS" >&2
    exit 1
fi
# The status-line command is shell text, so the path goes into it as one word.
# The UTF-8 locale keeps %q from spelling non-ASCII names in bash-only $'...'.
LC_ALL=C.UTF-8 printf -v quoted_target '%q' "$TARGET"
if [[ "$quoted_target" == "\$'"* ]]; then
    printf 'Bridge path cannot be quoted for the status-line command: %s\n' "$quoted_target" >&2
    exit 1
fi

install -d -m 700 -- "$TARGET_DIR"
install -m 755 -- "$SOURCE" "$TARGET"

current="$(jq -r '.statusLine.command // empty' "$SETTINGS")"
refresh="$(jq -r '.statusLine.refreshInterval // empty' "$SETTINGS")"
pid_marker="AGENT_WHILE_TRUE_CLAUDE_PID=\$PPID"
if [[ "$current" == *"$quoted_target"* ]] \
    && [[ "$current" == *"$pid_marker"* ]] \
    && [[ "$refresh" =~ ^[0-9]+$ ]] \
    && [ "$refresh" -ge 1 ] \
    && [ "$refresh" -le 60 ]; then
    printf 'Claude quota bridge is already configured: %s\n' "$TARGET"
    exit 0
fi

if [[ "$current" == *claude-statusline-proxy.sh* ]]; then
    # One whole shell word, backslash escapes included (how %q writes a chain),
    # followed by nothing but the proxy path. Quoted forms do not fit and are
    # refused instead of being cut at their first space.
    chain_assignment='(^|[[:space:]])[[:alnum:]_]+_STATUSLINE_CHAIN=((\\.|[^[:space:]\\])+)[[:space:]]+(\\.|[^[:space:]\\])*claude-statusline-proxy\.sh[[:space:]]*$'
    if [[ "$current" =~ $chain_assignment ]]; then
        replacement="$pid_marker AGENT_WHILE_TRUE_STATUSLINE_CHAIN=${BASH_REMATCH[2]} $quoted_target"
    elif [[ "$current" == *_STATUSLINE_CHAIN=* ]]; then
        printf '%s\n' 'Existing status-line chain is too complex to migrate safely.' >&2
        printf '%s\n' 'Restore its original command, then run this installer again.' >&2
        exit 1
    else
        replacement="$pid_marker $quoted_target"
    fi
elif [ -n "$current" ]; then
    printf -v quoted_current '%q' "$current"
    replacement="AGENT_WHILE_TRUE_CLAUDE_PID=\$PPID AGENT_WHILE_TRUE_STATUSLINE_CHAIN=$quoted_current $quoted_target"
else
    replacement="AGENT_WHILE_TRUE_CLAUDE_PID=\$PPID $quoted_target"
fi

backup="$SETTINGS.agent-while-true-backup.$(date +%Y%m%d-%H%M%S).$$"
cp -p -- "$SETTINGS" "$backup"
temporary="$(mktemp "$SETTINGS.tmp.XXXXXX")"
if ! jq --arg command "$replacement" \
    '.statusLine = ((.statusLine // {}) + {"type": "command", "command": $command})
     | .statusLine.refreshInterval = (
         if (.statusLine.refreshInterval | type) == "number"
            and .statusLine.refreshInterval >= 1
            and .statusLine.refreshInterval <= 60
         then .statusLine.refreshInterval else 60 end
       )' \
    "$SETTINGS" > "$temporary"; then
    rm -f -- "$temporary"
    exit 1
fi
chmod --reference="$SETTINGS" "$temporary"
mv -f -- "$temporary" "$SETTINGS"

printf 'Installed bridge: %s\n' "$TARGET"
printf 'Updated settings: %s\n' "$SETTINGS"
printf 'Backup: %s\n' "$backup"
printf '%s\n' 'Restart Claude Code if quota remains UNKNOWN after its next render.'
