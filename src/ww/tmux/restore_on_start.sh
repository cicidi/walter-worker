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
# walter-worker for restored when walter-worker-ui is open. Create such a
# session of the save $1 first, with one placeholder window under a number that
# the save does not use. tmux-resurrect then makes all windows of the save, and
# starts their programs, which it does not do in a pane that is there before.
# With more than one pane open, a terminal may open walter-worker-ui at any
# moment, so the other names in the save count too. With one pane they do not:
# tmux-resurrect closes a plain session 0 only when it finds nothing else.
# Prints the placeholder, the session and its active window in the save.
create_shadowed_sessions() {
  awk -F '\t' -v panes="$(tmux list-panes -a | wc -l)" '
    $1 == "pane" { if ($3 >= spare[$2]) spare[$2] = $3 + 1; if ($4 == 1) active[$2] = $3 }
    END {
      for (s in spare) {
        longer = 0
        if (panes > 1) for (other in spare) if (other != s && index(other, s) == 1) longer = 1
        print s "\t" spare[s] "\t" longer "\t" active[s]
      }
    }' "$1" |
    while IFS=$tab read -r session spare longer active; do
      tmux has-session -t "=$session" && continue
      [ "$longer" = 1 ] || tmux has-session -t "$session" || continue
      window=$(tmux new-session -d -P -F '#{window_id}' -s "$session") || continue
      tmux move-window -s "$window" -t "=$session:$spare"
      printf '%s\t%s\t%s\n' "$window" "$session" "$active"
    done
}

# Close the placeholders, but never the only window of a session.
close_placeholders() {
  while IFS=$tab read -r window session active; do
    [ "$(tmux list-windows -t "=$session" | wc -l)" -gt 1 ] || continue
    tmux select-window -t "=$session:$active"
    tmux kill-window -t "$window"
  done
}

# Whether a session of the save $1 is not there.
session_missing() {
  awk -F '\t' '$1 == "pane" && !seen[$2]++ { print $2 }' "$1" |
    while IFS= read -r session; do
      tmux has-session -t "=$session" || echo missing
    done | grep -q missing
}

restore_once() {
  placeholders=$(create_shadowed_sessions "$save")
  ln -sfn "$save" last
  "$plugin/scripts/restore.sh"
  [ -z "$placeholders" ] || close_placeholders <<<"$placeholders"
}

restore() {
  # By now the whole tmux.conf is read, and with it a @resurrect-dir of the user.
  sleep 2
  folder=$(saves_folder)
  [ "$folder" = "$early_folder" ] || save=$(readlink "$folder/last")
  cd "$folder" && [ -f "$save" ] || return
  restore_once
  # A terminal can open walter-worker-ui after the check above and before
  # walter-worker is made. Once more, then, but not for ever.
  if session_missing "$save"; then restore_once; fi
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
