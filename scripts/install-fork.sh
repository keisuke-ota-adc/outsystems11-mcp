#!/usr/bin/env bash
# Installs this fork's servicestudio-mcp-oml skill into the Claude Code skills
# directory, keeping a backup of the skill that was there so you can switch back.
# Works on macOS, Linux, and Git Bash on Windows.
#
# The fork and the official skill use the same folder name, so only one of them can
# be installed at a time. The installed official skill is moved to
# ~/.claude/skill-backups/servicestudio-mcp-oml/<timestamp> (outside the skills
# directory, so Claude Code doesn't load it). --restore puts the latest backup back.
# The MCP server is the one built into Service Studio for both, so the port and the
# MCP registration stay as they are.
# The fork also installs its companion skills (tidy-action-flow, refactor-action-flow and
# rename-actions) next to it. The official skill has no such folders, so they are simply
# replaced on install and removed on --restore.
#
# Usage:
#   bash scripts/install-fork.sh                   # clone the fork's main branch
#   bash scripts/install-fork.sh --source <path>   # copy from a local checkout
#   bash scripts/install-fork.sh --branch <name>   # clone another branch of the fork
#   bash scripts/install-fork.sh --restore         # remove the fork, restore the latest backup
#   bash scripts/install-fork.sh --status          # show what is installed; changes nothing
set -euo pipefail

REPO_URL="https://github.com/keisuke-ota-adc/outsystems11-mcp.git"
SKILL_NAME="servicestudio-mcp-oml"
COMPANION_SKILLS="tidy-action-flow refactor-action-flow rename-actions"
MARKER=".fork-version"
SKILLS_DIR="${SKILLS_DIR:-$HOME/.claude/skills}"
SOURCE_DIR=""
BRANCH="main"
MODE="install"

while [ $# -gt 0 ]; do
  case "$1" in
    --source) SOURCE_DIR="$2"; shift 2 ;;
    --branch) BRANCH="$2"; shift 2 ;;
    --restore) MODE="restore"; shift ;;
    --status) MODE="status"; shift ;;
    *) echo "Usage: $0 [--source <path>] [--branch <name>] [--restore] [--status]" >&2; exit 1 ;;
  esac
done

TARGET="$SKILLS_DIR/$SKILL_NAME"
BACKUP_ROOT="$(dirname "$SKILLS_DIR")/skill-backups/$SKILL_NAME"

installed_kind() {
  if [ ! -d "$TARGET" ]; then echo none
  elif [ -f "$TARGET/$MARKER" ]; then echo fork
  else echo other
  fi
}

latest_backup() {
  if [ -d "$BACKUP_ROOT" ]; then ls -1 "$BACKUP_ROOT" | sort | tail -n 1; fi
}

if [ "$MODE" = "status" ]; then
  case "$(installed_kind)" in
    none) echo "Installed: nothing at $TARGET" ;;
    fork) echo "Installed: the fork"; sed 's/^/  /' "$TARGET/$MARKER" ;;
    other) echo "Installed: a non-fork copy (the official skill, most likely) at $TARGET" ;;
  esac
  if [ -d "$BACKUP_ROOT" ] && [ -n "$(ls -A "$BACKUP_ROOT")" ]; then
    echo "Backups ($BACKUP_ROOT):"; ls -1 "$BACKUP_ROOT" | sort | sed 's/^/  /'
  else
    echo "Backups: none"
  fi
  exit 0
fi

if [ "$MODE" = "restore" ]; then
  kind="$(installed_kind)"
  if [ "$kind" = "other" ]; then echo "The installed skill is not the fork. Nothing to restore."; exit 0; fi
  for c in $COMPANION_SKILLS; do
    if [ -d "$SKILLS_DIR/$c" ]; then rm -rf "$SKILLS_DIR/$c"; echo "Removed the companion skill $c."; fi
  done
  latest="$(latest_backup)"
  if [ -z "$latest" ]; then
    if [ "$kind" = "fork" ]; then rm -rf "$TARGET"; echo "Removed the fork from $TARGET."; fi
    echo "No backup found. To install the official skill, run the official installer: scripts/install.sh in https://github.com/OutSystems/outsystems11-mcp"
    exit 0
  fi
  if [ "$kind" = "fork" ]; then rm -rf "$TARGET"; fi
  mv "$BACKUP_ROOT/$latest" "$TARGET"
  echo "Restored the backup $latest to $TARGET."
  echo "Start a new Claude Code session for the skill to load."
  exit 0
fi

TMP_DIR=""
cleanup() { if [ -n "$TMP_DIR" ]; then rm -rf "$TMP_DIR"; fi; }
trap cleanup EXIT

if [ -n "$SOURCE_DIR" ]; then
  REPO_DIR="$(cd "$SOURCE_DIR" && pwd)"
else
  command -v git >/dev/null 2>&1 || { echo "Error: git is required but not found on PATH." >&2; exit 1; }
  TMP_DIR="$(mktemp -d)"
  echo "Cloning $REPO_URL ($BRANCH)..."
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$TMP_DIR/repo"
  REPO_DIR="$TMP_DIR/repo"
fi

if [ ! -d "$REPO_DIR/$SKILL_NAME" ]; then
  echo "Error: '$SKILL_NAME' not found under $REPO_DIR" >&2
  exit 1
fi

mkdir -p "$SKILLS_DIR"
case "$(installed_kind)" in
  other)
    stamp="$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$BACKUP_ROOT"
    mv "$TARGET" "$BACKUP_ROOT/$stamp"
    echo "Backed up the installed skill to $BACKUP_ROOT/$stamp"
    ;;
  fork) rm -rf "$TARGET" ;;
esac
cp -R "$REPO_DIR/$SKILL_NAME" "$TARGET"
for c in $COMPANION_SKILLS; do
  if [ -d "$REPO_DIR/$c" ]; then
    rm -rf "$SKILLS_DIR/$c"
    cp -R "$REPO_DIR/$c" "$SKILLS_DIR/$c"
    echo "Installed the companion skill $c to $SKILLS_DIR/$c."
  fi
done

commit="$(git -C "$REPO_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
branch_name="$(git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
{
  echo "repository: $REPO_URL"
  echo "branch: $branch_name"
  echo "commit: $commit"
  echo "installed: $(date '+%Y-%m-%d %H:%M:%S')"
} > "$TARGET/$MARKER"

echo "Installed the fork's '$SKILL_NAME' to $TARGET (commit $commit)."
echo "Start a new Claude Code session for the skill to load. To switch back: bash scripts/install-fork.sh --restore"
