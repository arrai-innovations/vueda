import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import { normalizeClass, reactive } from "vue";

const LOADING_PATHS = ["aggregate", "family", "component", "lazy"];

// The built-in merger removes `bg-secondary` in favor of `bg-amber-500` and keeps
// both `app-tone-*` classes. The application merger does the opposite, so the
// resolved classes show which merger ran.
const OVERRIDE_CLASSES = "bg-amber-500 app-tone-calm app-tone-loud";
const applicationMerger = (classes) => {
    const tokens = classes.split(" ");
    const tone = tokens.findLast((token) => token.startsWith("app-tone-"));
    return tokens.filter((token) => !token.startsWith("app-tone-") || token === tone).join(" ");
};

async function loadTheme(path) {
    const { setTheme, patchTheme } = await import("@vueda/use/themeRegistry.js");
    if (path === "aggregate") {
        const { default: theme } = await import("@vueda/theme/vueda-tailwind/index.js");
        setTheme(theme);
    } else if (path === "family") {
        await import("@vueda/theme/vueda-tailwind/controls/index.js");
    } else if (path === "component") {
        await import("@vueda/controls/button/Button.vue");
    } else {
        patchTheme({ Button: () => import("@vueda/theme/vueda-tailwind/controls/Button.theme.js") });
    }
}

async function resolveButtonClasses(overrideClasses) {
    const { useTheme } = await import("@vueda/use/useTheme.js");
    const theme = useTheme("Button", reactive({ themeOverride: { Button: { root: { class: overrideClasses } } } }), {
        tone: "neutral",
        emphasis: "fill",
    });
    // The first read starts the entry's loader on the lazy path.
    theme("root");
    await flushPromises();
    return normalizeClass(theme("root")).split(" ");
}

// Each case starts with fresh module evaluation, as an application does. This
// catches registration that accidentally works only after an aggregate import.
// The aggregate path evaluates the whole theme, which can take longer than the
// default 5s timeout when the full suite runs in parallel. This timeout only
// guards against hangs. It does not measure load cost.
describe("lib/theme/vueda-tailwind/**/*.js", { timeout: 30_000 }, () => {
    beforeEach(() => vi.resetModules());

    for (const path of LOADING_PATHS) {
        scopedIt(`registers the merger through the ${path} loading path`, async () => {
            await loadTheme(path);
            const classes = await resolveButtonClasses("bg-amber-500");
            expect(classes).toContain("bg-amber-500");
            expect(classes).not.toContain("bg-secondary");
        });

        scopedIt(`keeps an application merger registered before the ${path} loading path`, async () => {
            const { setClassMerger } = await import("@vueda/use/themeRegistry.js");
            setClassMerger(applicationMerger);
            await loadTheme(path);
            const classes = await resolveButtonClasses(OVERRIDE_CLASSES);
            expect(classes).toContain("app-tone-loud");
            expect(classes).not.toContain("app-tone-calm");
            // Only the built-in merger treats these two as a conflict.
            expect(classes).toEqual(expect.arrayContaining(["bg-secondary", "bg-amber-500"]));
        });

        scopedIt(`keeps plain combining that the application selects before the ${path} loading path`, async () => {
            const { setClassMerger } = await import("@vueda/use/themeRegistry.js");
            setClassMerger(null);
            await loadTheme(path);
            const classes = await resolveButtonClasses(OVERRIDE_CLASSES);
            expect(classes).toEqual(
                expect.arrayContaining(["bg-secondary", "bg-amber-500", "app-tone-calm", "app-tone-loud"]),
            );
        });
    }

    scopedIt("uses an application merger registered after the aggregate import", async () => {
        await loadTheme("aggregate");
        const { setClassMerger } = await import("@vueda/use/themeRegistry.js");
        setClassMerger(applicationMerger);
        const classes = await resolveButtonClasses(OVERRIDE_CLASSES);
        expect(classes).toContain("app-tone-loud");
        expect(classes).not.toContain("app-tone-calm");
        expect(classes).toEqual(expect.arrayContaining(["bg-secondary", "bg-amber-500"]));
    });

    scopedIt("removes the built-in merger when the application passes null after the aggregate import", async () => {
        await loadTheme("aggregate");
        const { setClassMerger } = await import("@vueda/use/themeRegistry.js");
        setClassMerger(null);
        const classes = await resolveButtonClasses(OVERRIDE_CLASSES);
        expect(classes).toEqual(
            expect.arrayContaining(["bg-secondary", "bg-amber-500", "app-tone-calm", "app-tone-loud"]),
        );
    });

    scopedIt("applies the merger to the async fallback for a composed loader", async () => {
        const { patchTheme } = await import("@vueda/use/themeRegistry.js");
        const { useTheme } = await import("@vueda/use/useTheme.js");
        patchTheme({
            Button: () => import("@vueda/theme/vueda-tailwind/controls/Button.theme.js"),
            Probe: { root: { composes: ["Button.root"], class: "bg-amber-500" } },
        });
        const theme = useTheme("Probe", reactive({}), { tone: "neutral", emphasis: "fill" });
        expect(theme("root")).toBe("");
        await flushPromises();
        const classes = normalizeClass(theme("root")).split(" ");
        expect(classes).toContain("bg-amber-500");
        expect(classes).not.toContain("bg-secondary");
    });

    scopedIt("replaces the neutral Button background through theme-override", async () => {
        const { default: Button } = await import("@vueda/controls/button/Button.vue");
        const wrapper = mount(Button, {
            props: {
                tone: "neutral",
                emphasis: "fill",
                themeOverride: { Button: { root: { class: "bg-amber-500 text-heading text-foreground" } } },
            },
        });
        expect(wrapper.classes()).toEqual(expect.arrayContaining(["bg-amber-500", "text-heading", "text-foreground"]));
        expect(wrapper.classes()).not.toContain("bg-secondary");
        wrapper.unmount();
    });

    scopedIt("replaces composed defaults through a global patch after registration", async () => {
        const { default: Button } = await import("@vueda/controls/button/Button.vue");
        const { patchTheme } = await import("@vueda/use/themeRegistry.js");
        patchTheme({ Button: { root: { class: "bg-amber-500" } } });
        const wrapper = mount(Button);
        expect(wrapper.classes()).toContain("bg-amber-500");
        expect(wrapper.classes()).not.toContain("bg-secondary");
        wrapper.unmount();
    });

    scopedIt("keeps plain class additive outside the theme merger", async () => {
        const { default: Button } = await import("@vueda/controls/button/Button.vue");
        const wrapper = mount(Button, { props: { class: "bg-amber-500" } });
        expect(wrapper.classes()).toEqual(expect.arrayContaining(["bg-secondary", "bg-amber-500"]));
        wrapper.unmount();
    });
});
