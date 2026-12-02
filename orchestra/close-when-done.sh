#!/bin/bash
# Ждёт отчёт агента и закрывает его окно Terminal.app.
#
#   ./close-when-done.sh <имя-задачи> [пауза-сек]
#
# Когда появляется reports/<имя-задачи>.md, скрипт ждёт, пока файл перестанет меняться
# (агент мог ещё дописывать), выжидает паузу (по умолчанию 60 с, чтобы агент закончил последнее
# сообщение), завершает процессы в tty этого окна и закрывает окно. Окно ищется по заголовку
# «<agent>: <имя-задачи>», который ставит run-agent.sh.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
TASK="${1:?имя задачи}"
GRACE="${2:-60}"
REPORT="$ROOT/reports/$TASK.md"

until [[ -f "$REPORT" ]]; do sleep 20; done
# ждём, пока отчёт перестанет расти
prev=""; while :; do cur=$(stat -f %m "$REPORT"); [[ "$cur" == "$prev" ]] && break; prev=$cur; sleep 30; done
sleep "$GRACE"

TTY=$(osascript -e "tell application \"Terminal\" to get tty of tab 1 of (first window whose name contains \"$TASK\")" 2>/dev/null)
if [[ -n "$TTY" ]]; then
  T=${TTY#/dev/}
  pkill -TERM -t "$T" 2>/dev/null; sleep 3; pkill -KILL -t "$T" 2>/dev/null; sleep 1
  osascript -e "tell application \"Terminal\" to close (every window whose name contains \"$TASK\") saving no" 2>/dev/null
  echo "closed $TASK ($TTY)"
else
  echo "window for $TASK not found (already closed?)"
fi
