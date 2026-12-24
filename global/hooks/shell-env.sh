#!/bin/sh
# SessionStart hook. Agents write bash, macOS runs zsh. Three zsh defaults silently break their commands:
#   grep --include=*.py .     zsh aborts the whole line with "no matches found"
#   S="ssh -p 1 host"; $S ls  zsh looks for one program called "ssh -p 1 host"
#   echo =====                zsh looks for a program called "====" and aborts
# Claude Code sources $CLAUDE_ENV_FILE before every Bash call, also in subagents. The user's own shell is untouched.
[ -n "$CLAUDE_ENV_FILE" ] && echo 'if [ -n "$ZSH_VERSION" ]; then setopt NO_NOMATCH SH_WORD_SPLIT GLOB_SUBST NO_EQUALS; fi' >> "$CLAUDE_ENV_FILE"
exit 0
