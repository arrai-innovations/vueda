/**
 * @module utils/isoDateValue
 * @description Converts between the ISO 8601 strings that the server sends for date and datetime fields and the
 * `@internationalized/date` values that the date picker widgets edit.
 */
import {
    getLocalTimeZone,
    parseAbsolute,
    parseDate,
    parseDateTime,
    toCalendarDateTime,
    toZoned,
} from "@internationalized/date";

/** Matches a trailing `Z` or numeric UTC offset, such as `-07:00`, on an ISO 8601 datetime string. */
const OFFSET_PATTERN = /(?:[zZ]|[+-]\d{2}(?::?\d{2})?)$/;

/**
 * Parses an ISO 8601 date or datetime string into a value for a date picker.
 *
 * A datetime with `Z` or a numeric offset becomes a `CalendarDateTime` that shows the same instant in the browser's
 * time zone. A datetime without an offset keeps its wall-clock date and time. A string without `T` parses as a
 * date only.
 *
 * @param {string|null|undefined} raw - The serialized field value.
 * @returns {import('@internationalized/date').CalendarDate|import('@internationalized/date').CalendarDateTime|undefined}
 * The parsed value. The result is `undefined` when `raw` is empty or does not parse.
 */
export function parseISODateValue(raw) {
    if (!raw) {
        return undefined;
    }
    try {
        if (!raw.includes("T")) {
            return parseDate(raw);
        }
        if (OFFSET_PATTERN.test(raw)) {
            return toCalendarDateTime(parseAbsolute(raw, getLocalTimeZone()));
        }
        return parseDateTime(raw);
    } catch {
        return undefined;
    }
}

/**
 * Serializes a date picker value into an ISO 8601 string for the server.
 *
 * A `CalendarDateTime` is read in the browser's time zone and written as the matching UTC instant with a `Z`
 * suffix, so a server that stores aware datetimes reads the instant that the user saw. A `CalendarDate` is written
 * as `YYYY-MM-DD`.
 *
 * @param {import('@internationalized/date').CalendarDate|import('@internationalized/date').CalendarDateTime|null|undefined} value
 * - The picker value.
 * @returns {string|null} The serialized value. The result is `null` when `value` is empty.
 */
export function serializeISODateValue(value) {
    if (!value) {
        return null;
    }
    if ("hour" in value) {
        return toZoned(value, getLocalTimeZone()).toAbsoluteString();
    }
    return value.toString();
}
