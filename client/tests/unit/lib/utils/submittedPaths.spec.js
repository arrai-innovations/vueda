import { ignoredArrayItems, toDisplayedPaths } from "@vueda/utils/submittedPaths.js";

describe("lib/utils/submittedPaths.js", () => {
    describe("ignoredArrayItems", () => {
        it("lists only the ignored paths that end in an array index", () => {
            expect(
                ignoredArrayItems({
                    "rows[0]": true,
                    "rows[2]": true,
                    "rows[1].children[0]": true,
                    name: true,
                    "rows[1].q": true,
                    "rows[3]": false,
                }),
            ).toEqual(["rows[0]", "rows[2]", "rows[1].children[0]"]);
        });

        it("returns an empty array when nothing is ignored", () => {
            expect(ignoredArrayItems({})).toEqual([]);
            expect(ignoredArrayItems(undefined)).toEqual([]);
        });
    });

    describe("toDisplayedPaths", () => {
        it("moves an index past one ignored row above it", () => {
            expect(toDisplayedPaths({ "rows[1].q": ["bad"] }, ["rows[0]"])).toEqual({ "rows[2].q": ["bad"] });
        });

        it("moves an index past each ignored row at or below its displayed position", () => {
            expect(toDisplayedPaths({ "rows[1].q": ["bad"] }, ["rows[2]", "rows[0]"])).toEqual({
                "rows[3].q": ["bad"],
            });
            expect(toDisplayedPaths({ "rows[0].q": ["bad"] }, ["rows[0]", "rows[1]"])).toEqual({
                "rows[2].q": ["bad"],
            });
        });

        it("leaves an index below every ignored row unchanged", () => {
            expect(toDisplayedPaths({ "rows[0].q": ["bad"] }, ["rows[1]"])).toEqual({ "rows[0].q": ["bad"] });
        });

        it("maps a path that ends in an index and a row's non-field errors", () => {
            expect(toDisplayedPaths({ "rows[1]": ["row"], "rows[1].non_field_errors": ["pair"] }, ["rows[0]"])).toEqual(
                { "rows[2]": ["row"], "rows[2].non_field_errors": ["pair"] },
            );
        });

        it("shifts a nested list only by the rows ignored in that nested list", () => {
            const ignored = ["rows[0]", "rows[1].children[0]"];
            expect(
                toDisplayedPaths(
                    {
                        "rows[0].children[0].q": ["nested"],
                        "rows[1].children[0].q": ["other parent"],
                    },
                    ignored,
                ),
            ).toEqual({
                // Submitted row 0 is displayed row 1, whose child 0 is ignored.
                "rows[1].children[1].q": ["nested"],
                // Submitted row 1 is displayed row 2, which has no ignored children.
                "rows[2].children[0].q": ["other parent"],
            });
        });

        it("leaves a nested list unchanged when only its parent list has ignored rows", () => {
            expect(toDisplayedPaths({ "rows[0].children[1].q": ["bad"] }, ["rows[1]"])).toEqual({
                "rows[0].children[1].q": ["bad"],
            });
        });

        it("leaves paths in other lists and paths with no index unchanged", () => {
            expect(toDisplayedPaths({ name: ["bad"], rows: ["empty"], "other[0].q": ["bad"] }, ["rows[0]"])).toEqual({
                name: ["bad"],
                rows: ["empty"],
                "other[0].q": ["bad"],
            });
        });

        it("returns the feedback unchanged when no rows are ignored", () => {
            const feedback = { "rows[1].q": ["bad"] };
            expect(toDisplayedPaths(feedback, [])).toBe(feedback);
        });
    });
});
