#!/bin/bash
# Запускает задачу в отдельном окне Terminal.app через claude или codex.
#
#   ./run-agent.sh <claude|codex> <имя-задачи> [low|medium|high|xhigh|max]
#
# Третий аргумент — уровень усилий (effort), по умолчанию medium.
# Для codex max превращается в xhigh (у codex нет max).
# Текст задачи берётся из tasks/<имя-задачи>.md.
# Агент работает в папке work/, отчёт пишет в reports/<имя-задачи>.md,
# по завершении появляется reports/<имя-задачи>.done (с кодом выхода).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
AGENT="${1:-}"
TASK="${2:-}"
EFFORT="${3:-medium}"

if [[ "$AGENT" != "claude" && "$AGENT" != "codex" ]] || [[ -z "$TASK" ]]; then
  echo "Использование: $0 <claude|codex> <имя-задачи> [low|medium|high|xhigh|max]" >&2
  exit 1
fi
case "$EFFORT" in
  low|medium|high|xhigh|max) ;;
  *) echo "Неизвестный effort: $EFFORT (нужно low|medium|high|xhigh|max)" >&2; exit 1 ;;
esac

TASK_FILE="$ROOT/tasks/$TASK.md"
[[ -f "$TASK_FILE" ]] || { echo "Нет файла задачи: $TASK_FILE" >&2; exit 1; }

mkdir -p "$ROOT/work" "$ROOT/reports" "$ROOT/.run"
rm -f "$ROOT/reports/$TASK.done"

PROMPT_FILE="$ROOT/.run/$TASK.prompt.md"
cat > "$PROMPT_FILE" <<EOF
Ты исполнитель задачи «$TASK» в проекте. Координатор — другой агент, он прочитает твой отчёт.

1. Сначала прочитай общий контекст проекта: $ROOT/CONTEXT.md
2. Рабочая папка для кода и файлов: $ROOT/work
3. Задача:

$(cat "$TASK_FILE")

4. В конце обязательно запиши отчёт в $ROOT/reports/$TASK.md:
   что сделано, где лежат результаты, что проверено, что не получилось и почему, что делать дальше.
EOF

# codex по умолчанию пишет только в рабочую папку — разрешаем ему ещё папку отчётов
if [[ "$AGENT" == "codex" ]]; then
  CODEX_EFFORT="$EFFORT"; [[ "$CODEX_EFFORT" == "max" ]] && CODEX_EFFORT="xhigh"
  # -s workspace-write обязателен: в режиме read-only codex отвергает --add-dir и сразу выходит с кодом 1
  AGENT_CMD="codex --search -s workspace-write -c model_reasoning_effort=\"$CODEX_EFFORT\" --add-dir \"$ROOT/reports\" --add-dir \"$(dirname "$ROOT")\""
else
  AGENT_CMD="claude --effort $EFFORT"
fi

LAUNCHER="$ROOT/.run/$TASK.sh"
cat > "$LAUNCHER" <<EOF
#!/bin/bash
cd "$ROOT/work"
printf '\\033]0;%s\\007' "$AGENT: $TASK"
echo "=== $AGENT: $TASK ==="
PROMPT="\$(cat "$PROMPT_FILE")"
$AGENT_CMD "\$PROMPT"
CODE=\$?
echo "exit \$CODE \$(date '+%F %T')" > "$ROOT/reports/$TASK.done"
echo
echo "=== Задача «$TASK» завершена (код \$CODE). Окно можно закрыть. ==="
EOF
chmod +x "$LAUNCHER"

if [[ "${DRY_RUN:-}" == "1" ]]; then
  echo "DRY_RUN: окно не открыто, лаунчер: $LAUNCHER"
  exit 0
fi
open -a Terminal "$LAUNCHER"
echo "Запущено: $AGENT ($EFFORT) → $TASK (отчёт: reports/$TASK.md)"
