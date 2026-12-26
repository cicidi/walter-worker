#!/usr/bin/env bash
# Restore the last save of tmux-resurrect once, when the tmux server starts.
# Called at the top of walter-worker's tmux.conf, before the status bar can save.
#
# It takes the place of tmux-continuum's own restore, which does nothing when
# more than one tmux program runs at the start (a terminal that opens all its
# tabs after a restart) and then saves the nearly empty server over the last save.

plugin=~/.coworker/tmux/plugins/tmux-resurrect
tab=$'\t'

# The folder of the saves, by tmux-resurrect's own rule.
saves_folder() (
  # shellcheck source=/dev/null
  . "$plugin/scripts/variables.sh"
  # shellcheck source=/dev/null
  . "$plugin/scripts/helpers.sh"
  resurrect_dir
)

# tmux-resurrect finds a session by the beginning of its name, so it takes
# walter-worker for restored when walter-worker-ui is open. Create the sessions
# of the save $1 first, each in the folder and with the window number of its
# first pane.
create_sessions() {
  awk -F '\t' '$1 == "pane" && !seen[$2]++ { print $2 "\t" $3 "\t" substr($8, 2) }' "$1" |
    while IFS=$tab read -r session window folder; do
      tmux has-session -t "=$session" 2>/dev/null && continue
      folder=${folder/\\ / } # tmux-resurrect writes the first space as "\ "
      first=$(tmux new-session -d -P -F '#{window_index}' -s "$session" -c "$folder") || continue
      [ "$first" = "$window" ] || tmux move-window -s "=$session:$first" -t "=$session:$window"
    done
}

restore() {
  # By now the whole tmux.conf is read, and with it a @resurrect-dir of the user.
  sleep 2
  folder=$(saves_folder)
  [ "$folder" = "$early_folder" ] || save=$(readlink "$folder/last")
  cd "$folder" && [ -f "$save" ] || return
  create_sessions "$save"
  ln -sfn "$save" last
  "$plugin/scripts/restore.sh"
}

[ -x "$plugin/scripts/restore.sh" ] || exit 0
# Only in the everyday server, not in one that another program starts
# (a team of Claude Code sessions has a server named claude-swarm-<pid>).
[ "$(basename "$(tmux display-message -p '#{socket_path}')")" = default ] || exit 0
# Only in a fresh server, not when tmux.conf is read again.
start=$(tmux display-message -p '#{start_time}')
[ $(($(date +%s) - start)) -le 10 ] || exit 0
[ -z "$(tmux show -gqv @restored-on-start)" ] || exit 0
tmux set -g @restored-on-start 1

# Hold the automatic save for one interval, and remember the last save now:
# a save made in the next two seconds must not take its place.
tmux set -g @continuum-save-last-timestamp "$(date +%s)"
early_folder=$(saves_folder)
save=$(readlink "$early_folder/last")

restore >/dev/null 2>&1 &
