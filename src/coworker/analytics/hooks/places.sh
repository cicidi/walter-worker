# shellcheck shell=sh disable=SC2034
# Where walter-worker keeps its files, and what its variables hold: src/coworker/places.py for a shell
# (walter-worker DSGN-L). tests/python/test_places.py compares the two.
#
# Source it, call a function, read the variable it sets. That starts no process, because hooks run on every
# tool call. Nothing here prints, and every function returns 0, so it is safe under set -eu. Plain sh, for
# setup/coworker-installer.sh; it also runs in the bash 3.2 of macOS.

# Is $1 a link to ~/.ww? ~/.ww itself is one when a move was stopped before its swap.
_ww_leads_to_new() {
  [ -L "$1" ] || return 1
  _ww_link=$(readlink "$1" 2>/dev/null) || return 1
  [ "$_ww_link" = .ww ] || [ "$_ww_link" = "$_ww_new" ]
}

_ww_is_there() {
  { [ -e "$1" ] || [ -L "$1" ]; } && ! _ww_leads_to_new "$1"
}

# Sets ww_dir, the folder that counts, and ww_why_old: one line that says why ~/.coworker counts although a
# ~/.ww is there, else empty. It creates nothing; before a write call ww_make_folder instead.
ww_folder() {
  _ww_home=${HOME:-}
  _ww_new=${_ww_home%/}/.ww
  _ww_old=${_ww_home%/}/.coworker
  ww_dir=$_ww_new
  ww_why_old=
  if [ -f "$_ww_new/.walter-worker" ]; then
    return 0
  fi
  if _ww_is_there "$_ww_new"; then
    ww_dir=$_ww_old
    [ "$_ww_new" -ef "$_ww_old" ] ||
      ww_why_old="$_ww_old is used, because $_ww_new has no file .walter-worker and so is not walter-worker's"
  elif _ww_is_there "$_ww_old"; then
    ww_dir=$_ww_old
  fi
  return 0
}

# ww_folder, and the folder is made when it is missing: with its marker, and with ~/.coworker as a link to ~/.ww.
# The link comes first, so another session that asks or makes at any moment in between ends in the same folder.
# A ~/.coworker that exists is never replaced.
ww_make_folder() {
  ww_folder
  if [ -d "$ww_dir" ] && ! _ww_leads_to_new "$ww_dir"; then
    return 0
  fi
  mkdir -p "${_ww_home%/}/" 2>/dev/null || :
  if [ "$ww_dir" = "$_ww_new" ]; then
    if _ww_leads_to_new "$_ww_new"; then rm -f "$_ww_new" 2>/dev/null || :; fi
    ln -sn .ww "$_ww_old" 2>/dev/null || :
    # A folder made there in the meantime got the link inside it.
    if [ ! -L "$_ww_old" ] && _ww_leads_to_new "$_ww_old/.ww"; then rm -f "$_ww_old/.ww" 2>/dev/null || :; fi
  fi
  if _ww_leads_to_new "$_ww_old"; then # also when an earlier run was stopped before the marker
    ww_dir=$_ww_new
    ww_why_old=
  elif _ww_is_there "$_ww_old"; then
    ww_dir=$_ww_old
    return 0
  fi
  mkdir -p "$ww_dir" 2>/dev/null || :
  touch "$ww_dir/.walter-worker" 2>/dev/null || :
  return 0
}

# ww_env WW_<NAME> [default]: sets ww_value to WW_<NAME>, else COWORKER_<NAME>, else the default.
# An empty variable is no value.
ww_env() {
  eval "ww_value=\${$1:-\${COWORKER_${1#WW_}:-}}"
  ww_value=${ww_value:-${2:-}}
}
