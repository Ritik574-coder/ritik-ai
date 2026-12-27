# Timestamp of the 26 December 2026 release day, in UTC. Override for later releases.
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1798243200}"
export LC_ALL=C
case "$SOURCE_DATE_EPOCH" in
  *[!0-9]*|'') echo "Use a nonnegative Unix timestamp for SOURCE_DATE_EPOCH." >&2; exit 2 ;;
esac
