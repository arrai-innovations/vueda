import {
    ignoredArrayItems,
    recordSubmittedRows,
    toDisplayedPaths,
    toListIndexPaths,
} from "@vueda/utils/submittedPaths.js";
import { reactive } from "vue";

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

    describe("toListIndexPaths", () => {
        const values = {
            rows: [
                { q: "a", children: [{ q: "x" }] },
                { q: "b", children: [{ q: "y" }, { q: "z" }] },
            ],
            meta: { 1: { q: "m" } },
            name: "n",
        };

        it("writes a row index under a list as a bracketed index", () => {
            expect(toListIndexPaths({ "rows.1.q": ["bad"], "rows.0": ["row"] }, values)).toEqual({
                "rows[1].q": ["bad"],
                "rows[0]": ["row"],
            });
        });

        it("writes the index at each nesting level", () => {
            expect(toListIndexPaths({ "rows.1.children.1.q": ["bad"] }, values)).toEqual({
                "rows[1].children[1].q": ["bad"],
            });
        });

        it("writes a nested index under a row that already uses a bracketed index", () => {
            expect(toListIndexPaths({ "rows[1].children.0.q": ["bad"] }, values)).toEqual({
                "rows[1].children[0].q": ["bad"],
            });
        });

        it("writes an index past the end of the list, and keeps the dot form under the missing row", () => {
            // The values have no row 5, so nothing shows whether its `children` is a list.
            expect(toListIndexPaths({ "rows.5.q": ["bad"], "rows.5.children.0.q": ["nested"] }, values)).toEqual({
                "rows[5].q": ["bad"],
                "rows[5].children.0.q": ["nested"],
            });
        });

        it("keeps each index as the server sent it", () => {
            expect(
                toListIndexPaths({ "rows.1.children.1.q": ["bad"], "rows[0].children.0.q": ["ok"] }, values),
            ).toEqual({
                "rows[1].children[1].q": ["bad"],
                "rows[0].children[0].q": ["ok"],
            });
        });

        it("keeps an error on the list itself", () => {
            expect(toListIndexPaths({ "rows.non_field_errors": ["bad"], rows: ["empty"] }, values)).toEqual({
                "rows.non_field_errors": ["bad"],
                rows: ["empty"],
            });
        });

        it("keeps a numeric key under a value that is not a list", () => {
            expect(
                toListIndexPaths({ "meta.1.q": ["bad"], "name.0": ["bad"], "missing.0.q": ["bad"] }, values),
            ).toEqual({
                "meta.1.q": ["bad"],
                "name.0": ["bad"],
                "missing.0.q": ["bad"],
            });
        });

        it("keeps a key that is not a canonical integer", () => {
            expect(toListIndexPaths({ "rows.01.q": ["bad"], "rows.-1.q": ["bad"] }, values)).toEqual({
                "rows.01.q": ["bad"],
                "rows.-1.q": ["bad"],
            });
        });

        it("returns the same keys when it runs twice", () => {
            const once = toListIndexPaths({ "rows.1.children.1.q": ["bad"], "rows[0].q": ["ok"] }, values);
            expect(toListIndexPaths(once, values)).toEqual(once);
        });
    });

    describe("recordSubmittedRows", () => {
        const rows = () => [
            { id: 1, q: "a" },
            { id: 2, q: "b" },
            { id: 3, q: "c" },
            { id: 4, q: "d" },
        ];
        // Removes an item the way `useForm`'s `removeArrayItem` does: a new array that keeps the other row objects.
        const remove = (values, name, index) => {
            values[name] = values[name].filter((_, i) => i !== index);
        };

        it("keeps every path when the lists do not change", () => {
            const values = reactive({ name: "n", rows: rows() });
            const submitted = recordSubmittedRows(values, {});
            expect(submitted.toCurrentPaths({ name: ["bad"], "rows[2].q": ["bad"], rows: ["bad"] })).toEqual({
                name: ["bad"],
                "rows[2].q": ["bad"],
                rows: ["bad"],
            });
            expect(submitted.anyRemoved()).toBe(false);
        });

        it("records only the lists under the submitted field paths", () => {
            const values = reactive({ name: "n", rows: rows(), address: { city: "c", lines: rows() } });
            const submitted = recordSubmittedRows(values, {}, ["name", "address.lines"]);
            remove(values, "rows", 0);
            expect(submitted.anyRemoved()).toBe(false);
            values.address.lines = values.address.lines.slice(1);
            expect(submitted.anyRemoved()).toBe(true);
        });

        it("moves feedback to the submitted row after a row above it is removed", () => {
            const values = reactive({ rows: rows() });
            const submitted = recordSubmittedRows(values, {});
            remove(values, "rows", 1);
            expect(submitted.toCurrentPaths({ "rows[2].q": ["bad"], "rows[3]": ["bad row"] })).toEqual({
                "rows[1].q": ["bad"],
                "rows[2]": ["bad row"],
            });
            expect(submitted.anyRemoved()).toBe(true);
        });

        it("drops feedback for a row that was removed during the save", () => {
            const values = reactive({ name: "n", rows: rows() });
            const submitted = recordSubmittedRows(values, {});
            remove(values, "rows", 1);
            expect(submitted.toCurrentPaths({ name: ["bad"], "rows[1].q": ["bad"] })).toEqual({ name: ["bad"] });
        });

        it("skips the ignored rows, which the request leaves out", () => {
            const values = reactive({ rows: rows() });
            const submitted = recordSubmittedRows(values, { "rows[0]": true, "rows[2]": true, "rows[3]": false });
            expect(submitted.toCurrentPaths({ "rows[1].q": ["bad"] })).toEqual({ "rows[3].q": ["bad"] });
        });

        it("keeps the record made when the request was built after a row is marked or cleared", () => {
            const values = reactive({ rows: rows() });
            const ignored = reactive({ "rows[0]": true });
            const submitted = recordSubmittedRows(values, ignored);
            delete ignored["rows[0]"];
            ignored["rows[1]"] = true;
            expect(submitted.toCurrentPaths({ "rows[0].q": ["bad"] })).toEqual({ "rows[1].q": ["bad"] });
        });

        it("follows a row that moved to a new position", () => {
            const values = reactive({ rows: rows() });
            const submitted = recordSubmittedRows(values, {});
            values.rows = [values.rows[3], values.rows[0], values.rows[1], values.rows[2]];
            expect(submitted.toCurrentPaths({ "rows[3].q": ["bad"] })).toEqual({ "rows[0].q": ["bad"] });
        });

        it("maps each nested list by the rows of that list", () => {
            const values = reactive({
                rows: [
                    { id: 1, lines: [{ n: 1 }, { n: 2 }] },
                    { id: 2, lines: [{ n: 3 }, { n: 4 }, { n: 5 }] },
                ],
            });
            const submitted = recordSubmittedRows(values, { "rows[1].lines[0]": true });
            remove(values.rows[1], "lines", 1);
            expect(
                submitted.toCurrentPaths({
                    "rows[1].lines[0].n": ["removed"],
                    "rows[1].lines[1].n": ["bad"],
                    "rows[0].lines[1].n": ["other"],
                }),
            ).toEqual({ "rows[1].lines[1].n": ["bad"], "rows[0].lines[1].n": ["other"] });
            expect(submitted.anyRemoved()).toBe(true);
        });

        it("drops feedback for a nested row whose parent row was removed", () => {
            const values = reactive({ rows: [{ lines: [{ n: 1 }] }, { lines: [{ n: 2 }] }] });
            const submitted = recordSubmittedRows(values, {});
            remove(values, "rows", 0);
            expect(submitted.toCurrentPaths({ "rows[0].lines[0].n": ["bad"], "rows[1].lines[0].n": ["kept"] })).toEqual(
                { "rows[0].lines[0].n": ["kept"] },
            );
        });

        it("finds a list inside a nested object", () => {
            const values = reactive({ group: { rows: rows() } });
            const submitted = recordSubmittedRows(values, {});
            remove(values.group, "rows", 0);
            expect(submitted.toCurrentPaths({ "group.rows[1].q": ["bad"] })).toEqual({ "group.rows[0].q": ["bad"] });
        });

        it("drops row feedback after a reset replaces every row", () => {
            const values = reactive({ name: "n", rows: rows() });
            const submitted = recordSubmittedRows(values, {});
            values.rows = rows();
            expect(submitted.toCurrentPaths({ name: ["bad"], "rows[1].q": ["bad"] })).toEqual({ name: ["bad"] });
            expect(submitted.anyRemoved()).toBe(true);
        });

        it("moves an index in a list of plain values past the ignored items only", () => {
            const values = reactive({ tags: ["a", "b", "c"] });
            const submitted = recordSubmittedRows(values, { "tags[0]": true });
            values.tags = ["b", "c"];
            expect(submitted.toCurrentPaths({ "tags[1]": ["bad"] })).toEqual({ "tags[2]": ["bad"] });
            expect(submitted.anyRemoved()).toBe(false);
        });

        it("keeps a path whose index the request did not hold, and a path in the object-key shape", () => {
            const values = reactive({ rows: rows() });
            const submitted = recordSubmittedRows(values, {});
            expect(submitted.toCurrentPaths({ "rows[9].q": ["bad"], "rows.1.q": ["bad"] })).toEqual({
                "rows[9].q": ["bad"],
                "rows.1.q": ["bad"],
            });
        });

        describe("toSavedPath", () => {
            const saved = () => [{ id: 1, q: "a" }, { id: 2, q: "b" }, { q: "new" }];

            it("moves a row past the rows that the request left out", () => {
                const values = reactive({ name: "n", rows: saved() });
                const submitted = recordSubmittedRows(values, { "rows[0]": true });
                values.rows = [
                    { id: 2, q: "b" },
                    { id: 3, q: "new" },
                ];
                expect(submitted.toSavedPath("rows[1].q")).toBe("rows[0].q");
                expect(submitted.toSavedPath("rows[2].q")).toBe("rows[1].q");
                expect(submitted.toSavedPath("rows[0].q")).toBeNull();
                expect(submitted.toSavedPath("name")).toBe("name");
            });

            it("finds a saved row by id, and no new row, when the server returned another order", () => {
                const values = reactive({ rows: saved() });
                const submitted = recordSubmittedRows(values, {});
                values.rows = [
                    { id: 3, q: "new" },
                    { id: 1, q: "a" },
                    { id: 2, q: "b" },
                ];
                expect(submitted.toSavedPath("rows[0].q")).toBe("rows[1].q");
                expect(submitted.toSavedPath("rows[2].q")).toBeNull();
            });

            it("returns null for a row that the server did not return", () => {
                const values = reactive({ rows: saved() });
                const submitted = recordSubmittedRows(values, {});
                values.rows = [{ id: 1, q: "a" }];
                expect(submitted.toSavedPath("rows[1].q")).toBeNull();
                expect(submitted.toSavedPath("rows[2].q")).toBeNull();
            });

            it("keeps the path while the form still holds the submitted rows", () => {
                const values = reactive({ rows: saved() });
                const submitted = recordSubmittedRows(values, { "rows[0]": true });
                expect(submitted.toSavedPath("rows[2].q")).toBe("rows[2].q");
            });

            it("moves a nested row with its parent row", () => {
                const values = reactive({ rows: [{ id: 1 }, { id: 2, lines: [{ id: 5 }, { id: 6 }] }] });
                const submitted = recordSubmittedRows(values, { "rows[0]": true, "rows[1].lines[0]": true });
                values.rows = [{ id: 2, lines: [{ id: 6 }] }];
                expect(submitted.toSavedPath("rows[1].lines[1].n")).toBe("rows[0].lines[0].n");
            });

            it("keeps a path in a list that the request did not send", () => {
                const values = reactive({ rows: saved() });
                const submitted = recordSubmittedRows(values, {}, ["name"]);
                values.rows = [];
                expect(submitted.toSavedPath("rows[1].q")).toBe("rows[1].q");
            });
        });

        it("returns missing feedback unchanged", () => {
            expect(recordSubmittedRows(reactive({}), {}).toCurrentPaths(undefined)).toBeUndefined();
        });
    });
});
