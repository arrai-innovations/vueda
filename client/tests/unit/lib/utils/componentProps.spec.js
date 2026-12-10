import { getDeclaredPropNames, whenComponentLoaded } from "@vueda/utils/componentProps.js";
import { defineAsyncComponent } from "vue";

describe("lib/utils/componentProps.js", () => {
    describe("getDeclaredPropNames", () => {
        it("reads object and array props as camelCase names", () => {
            expect(getDeclaredPropNames({ props: { rowIndex: Number, "pk-key": String } })).toEqual(
                new Set(["rowIndex", "pkKey"]),
            );
            expect(getDeclaredPropNames({ props: ["row-index", "pk"] })).toEqual(new Set(["rowIndex", "pk"]));
        });

        it("includes props from extends and mixins", () => {
            const component = {
                extends: { props: { pk: Number } },
                mixins: [{ props: ["rowIndex"] }],
                props: { label: String },
            };
            expect(getDeclaredPropNames(component)).toEqual(new Set(["pk", "rowIndex", "label"]));
        });

        it("returns an empty set for a component that declares no props", () => {
            expect(getDeclaredPropNames({ name: "NoProps" })).toEqual(new Set());
        });

        it("reads the props of a functional component that declares them", () => {
            const functional = () => null;
            functional.props = ["rowIndex"];
            expect(getDeclaredPropNames(functional)).toEqual(new Set(["rowIndex"]));
        });

        it("returns null when every prop should pass or the props are unknown", () => {
            expect(getDeclaredPropNames(() => null)).toBeNull();
            expect(getDeclaredPropNames("WidgetTextInput")).toBeNull();
            expect(getDeclaredPropNames(null)).toBeNull();
        });

        it("reads an async component's props once it has loaded", async () => {
            const wrapper = defineAsyncComponent(async () => ({ props: { rowIndex: Number } }));
            expect(getDeclaredPropNames(wrapper)).toBeNull();
            await whenComponentLoaded(wrapper);
            expect(getDeclaredPropNames(wrapper)).toEqual(new Set(["rowIndex"]));
        });
    });

    describe("whenComponentLoaded", () => {
        it("returns null for a component that is not an async wrapper", () => {
            expect(whenComponentLoaded({ props: {} })).toBeNull();
            expect(whenComponentLoaded(null)).toBeNull();
        });

        it("returns null once an async wrapper has loaded", async () => {
            const wrapper = defineAsyncComponent(async () => ({ props: {} }));
            await whenComponentLoaded(wrapper);
            expect(whenComponentLoaded(wrapper)).toBeNull();
        });

        it("settles without rejecting when the loader fails", async () => {
            const wrapper = defineAsyncComponent(() => Promise.reject(new Error("load failed")));
            await expect(whenComponentLoaded(wrapper)).resolves.toBeUndefined();
        });
    });
});
