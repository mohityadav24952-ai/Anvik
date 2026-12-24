# Database connections and schema

## Connection pool exhaustion
Errors about no free database connection mean requests wait for the pool. First check whether the pool size was reduced. If the size is normal, look for a release that takes connections and never returns them: errors then grow after the release and a restart helps only for a while. Restore the pool size or roll back the leaking release.

## Missing column or table
Errors such as no such column, or table has no column, after a release mean code and schema do not match. Check for a pending migration. Run the migration when it only adds something. Otherwise roll back the release.
