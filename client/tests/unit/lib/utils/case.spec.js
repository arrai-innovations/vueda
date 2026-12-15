import { getSentenceTitle, getTransitionLabel, midSentenceCase, sentenceCase } from "@vueda/utils/case.js";
import { describe, expect, it } from "vitest";

describe("sentenceCase", () => {
    it("capitalizes the first letter and keeps the rest as written", () => {
        expect(sentenceCase("purchase order")).toBe("Purchase order");
        expect(sentenceCase("submit for approval")).toBe("Submit for approval");
    });

    it("keeps internal capitals and punctuation", () => {
        expect(sentenceCase("update SKU count")).toBe("Update SKU count");
        expect(sentenceCase("re-open")).toBe("Re-open");
        expect(sentenceCase("Purchase Order")).toBe("Purchase Order");
    });

    it("returns an empty string for an empty or missing name", () => {
        expect(sentenceCase("")).toBe("");
        expect(sentenceCase(undefined)).toBe("");
    });
});

describe("midSentenceCase", () => {
    it("lower-cases only the first letter", () => {
        expect(midSentenceCase("Re-open")).toBe("re-open");
        expect(midSentenceCase("Submit for Approval")).toBe("submit for Approval");
    });

    it("keeps a leading acronym", () => {
        expect(midSentenceCase("SKU recount")).toBe("SKU recount");
    });

    it("returns an empty string for an empty or missing name", () => {
        expect(midSentenceCase("")).toBe("");
        expect(midSentenceCase(undefined)).toBe("");
    });
});

describe("getSentenceTitle", () => {
    it("splits a code name into words and capitalizes the first", () => {
        expect(getSentenceTitle("partial_update")).toBe("Partial update");
        expect(getSentenceTitle("send_reminder_email")).toBe("Send reminder email");
        expect(getSentenceTitle("sendReminderEmail")).toBe("Send reminder email");
        expect(getSentenceTitle("history-list")).toBe("History list");
    });

    it("returns an empty string for an empty or missing name", () => {
        expect(getSentenceTitle("")).toBe("");
        expect(getSentenceTitle(undefined)).toBe("");
    });
});

describe("getTransitionLabel", () => {
    it("uses the display name with its punctuation", () => {
        expect(getTransitionLabel({ code: "re_open", name: "Re-open" })).toBe("Re-open");
    });

    it("capitalizes the first letter of the display name and keeps the rest", () => {
        expect(getTransitionLabel({ code: "send_to_qa", name: "send to QA" })).toBe("Send to QA");
    });

    it("splits the code into words when there is no display name", () => {
        expect(getTransitionLabel({ code: "re_open" })).toBe("Re open");
        expect(getTransitionLabel({ code: "re_open", name: "" })).toBe("Re open");
    });
});
