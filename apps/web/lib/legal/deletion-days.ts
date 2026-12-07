/**
 * How long "delete my account" (and a workspace's deletion) waits before it happens, so the person can change their mind. The database owns it: `app.deletion_cooling_off()` (7 days since 20261202090200, it was 14). Texts say
 * `{deletion_days}`, never the number and never `{trial_days}` (the summary reused the trial's length and promised 14). A test reads the migrations and fails if they differ.
 */
export const DELETION_DAYS = 7;
