/**
 * The clock and time zone every Vitest test runs with (docs/testing: the
 * clock is injected). CI runs in UTC and most of us in Argentina, so a test
 * that reads "today" would pass on one machine and fail on the other, or fail
 * only between 21:00 and 00:00 in Argentina (00:00-03:00 UTC).
 *
 * TEST_TZ and TEST_NOW run the suite in another zone or at another moment,
 * to check a test against midnight, a new year or February 29.
 */

/** The shop's zone: Argentina has no daylight saving time. */
export const TEST_TIME_ZONE = process.env.TEST_TZ ?? "America/Argentina/Buenos_Aires";

/** Noon in Argentina on a weekday, far from midnight in Argentina and in UTC. */
export const TEST_NOW = new Date(process.env.TEST_NOW ?? "2027-01-15T15:00:00Z");
