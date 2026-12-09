import { CalendarDate, CalendarDateTime, resetLocalTimeZone, setLocalTimeZone } from "@internationalized/date";
import { parseISODateValue, serializeISODateValue } from "@vueda/utils/isoDateValue.js";
import { DateTime, Settings } from "luxon";

const TIME_ZONE = "America/Edmonton";

describe("lib/utils/isoDateValue.js", () => {
    let previousLuxonZone;

    beforeEach(() => {
        setLocalTimeZone(TIME_ZONE);
        previousLuxonZone = Settings.defaultZone;
        Settings.defaultZone = TIME_ZONE;
    });

    afterEach(() => {
        resetLocalTimeZone();
        Settings.defaultZone = previousLuxonZone;
    });

    describe("parseISODateValue", () => {
        it("returns undefined for an empty value", () => {
            expect(parseISODateValue(null)).toBeUndefined();
            expect(parseISODateValue(undefined)).toBeUndefined();
            expect(parseISODateValue("")).toBeUndefined();
        });

        it("returns undefined for a value that does not parse", () => {
            expect(parseISODateValue("not a date")).toBeUndefined();
            expect(parseISODateValue("2026-13-45T99:00:00Z")).toBeUndefined();
        });

        it("parses a date-only value as a CalendarDate", () => {
            const value = parseISODateValue("2025-03-30");
            expect(value).toBeInstanceOf(CalendarDate);
            expect(value.toString()).toBe("2025-03-30");
        });

        it("parses a datetime without an offset as the same wall-clock time", () => {
            const value = parseISODateValue("2025-03-30T14:30");
            expect(value).toBeInstanceOf(CalendarDateTime);
            expect(value.toString()).toBe("2025-03-30T14:30:00");
        });

        it("converts a datetime with Z to the local time zone", () => {
            const value = parseISODateValue("2026-01-15T14:00:00Z");
            expect(value).toBeInstanceOf(CalendarDateTime);
            expect(value.toString()).toBe("2026-01-15T07:00:00");
        });

        it("converts a datetime with a numeric offset to the local time zone", () => {
            const value = parseISODateValue("2026-01-15T14:00:00-04:00");
            expect(value).toBeInstanceOf(CalendarDateTime);
            expect(value.toString()).toBe("2026-01-15T11:00:00");
        });

        it("parses a datetime with fractional seconds and an offset", () => {
            const value = parseISODateValue("2026-07-01T18:30:15.123456+00:00");
            expect(value.toString()).toBe("2026-07-01T12:30:15.123");
        });

        it.each(["2026-01-15T14:00:00Z", "2026-07-01T09:45:00+05:30"])(
            "shows %s at the same date and time as the read view",
            (raw) => {
                const value = parseISODateValue(raw);
                const shown = DateTime.fromISO(raw);
                expect([value.year, value.month, value.day, value.hour, value.minute]).toEqual([
                    shown.year,
                    shown.month,
                    shown.day,
                    shown.hour,
                    shown.minute,
                ]);
            },
        );
    });

    describe("serializeISODateValue", () => {
        it("returns null for an empty value", () => {
            expect(serializeISODateValue(null)).toBeNull();
            expect(serializeISODateValue(undefined)).toBeNull();
        });

        it("writes a CalendarDate as YYYY-MM-DD", () => {
            expect(serializeISODateValue(new CalendarDate(2025, 3, 30))).toBe("2025-03-30");
        });

        it("writes a CalendarDateTime as the UTC instant for the local time zone", () => {
            expect(serializeISODateValue(new CalendarDateTime(2026, 1, 15, 7, 0))).toBe("2026-01-15T14:00:00.000Z");
        });

        it("uses the local daylight saving offset for the given date", () => {
            expect(serializeISODateValue(new CalendarDateTime(2026, 7, 1, 7, 0))).toBe("2026-07-01T13:00:00.000Z");
        });
    });

    describe("Round trip", () => {
        it.each(["2026-01-15T14:00:00Z", "2026-01-15T14:00:00-07:00", "2026-07-01T09:45:00+05:30"])(
            "writes %s back as the same instant",
            (raw) => {
                const written = serializeISODateValue(parseISODateValue(raw));
                expect(new Date(written).getTime()).toBe(new Date(raw).getTime());
            },
        );

        it("writes a date-only value back unchanged", () => {
            expect(serializeISODateValue(parseISODateValue("2025-03-30"))).toBe("2025-03-30");
        });
    });
});
