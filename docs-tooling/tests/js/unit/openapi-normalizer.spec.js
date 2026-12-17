import { OpenApiNormalizer } from "../../../js/normalizers/openapi.js";
import { assertCanonical } from "../../../js/utils/validate-canonical.js";
import { describe, expect, it } from "vitest";

describe("OpenApiNormalizer", () => {
    it("produces canonical output that validates against the schema", async () => {
        const normalizer = new OpenApiNormalizer();
        const payload = {
            openapi: "3.0.3",
            info: { title: "Test API", version: "0.1.0" },
            paths: {
                "/widgets/{id}": {
                    get: {
                        operationId: "widgets_retrieve",
                        description: "Fetch a widget.",
                        parameters: [
                            {
                                name: "id",
                                in: "path",
                                required: true,
                                schema: { type: "string" },
                            },
                        ],
                        responses: {
                            200: {
                                description: "OK",
                                content: {
                                    "application/json": {
                                        schema: { $ref: "#/components/schemas/Widget" },
                                    },
                                },
                            },
                        },
                    },
                },
            },
            components: {
                schemas: {
                    Widget: {
                        type: "object",
                        description: "Widget object",
                        properties: {
                            id: { type: "string" },
                            name: { type: "string" },
                        },
                        required: ["id"],
                    },
                },
            },
        };

        const output = normalizer.normalize(payload);

        await assertCanonical(output);

        expect(output.source).toBe("openapi");
        expect(output.roots).toEqual(["rest:root"]);
        expect(output.nodes.some((node) => node.kind === "endpoint")).toBe(true);
        expect(output.nodes.some((node) => node.kind === "schema")).toBe(true);

        const endpoint = output.nodes.find((node) => node.kind === "endpoint");
        expect(endpoint.displayName).toBeUndefined();
        expect(endpoint.description).toBe("Fetch a widget.");
    });

    it("names a keyed map by its value type", () => {
        const normalizer = new OpenApiNormalizer();
        const output = normalizer.normalize({
            openapi: "3.0.3",
            info: { title: "Test API", version: "0.1.0" },
            paths: {},
            components: {
                schemas: {
                    Field: { type: "object", properties: { label: { type: "string" } } },
                    Info: {
                        type: "object",
                        properties: {
                            fields: { type: "object", additionalProperties: { $ref: "#/components/schemas/Field" } },
                            counts: { type: "object", additionalProperties: { type: "integer" } },
                            loose: { type: "object", additionalProperties: true },
                        },
                    },
                },
            },
        });

        const info = output.nodes.find((node) => node.kind === "schema" && node.name === "Info");
        const typeOf = (name) => info.members.find((member) => member.name === name).type.name;
        expect(typeOf("fields")).toBe("map<string, Field>");
        expect(typeOf("counts")).toBe("map<string, integer>");
        expect(typeOf("loose")).toBe("object");
    });

    it("maps deprecated operations to canonical lifecycle metadata", async () => {
        const normalizer = new OpenApiNormalizer();
        const payload = {
            openapi: "3.0.3",
            info: { title: "Test API", version: "0.1.0" },
            paths: {
                "/widgets/{id}": {
                    get: {
                        operationId: "widgets_retrieve",
                        deprecated: true,
                        responses: { 200: { description: "OK" } },
                    },
                },
            },
        };

        const output = normalizer.normalize(payload);

        await assertCanonical(output);

        const endpoint = output.nodes.find((node) => node.kind === "endpoint");
        expect(endpoint.lifecycle).toEqual({
            status: "deprecated",
            description: "this endpoint will be removed in the next major release.",
        });
    });

    it("stores summary in displayName and description separately", () => {
        const normalizer = new OpenApiNormalizer();
        const payload = {
            openapi: "3.0.3",
            info: { title: "Test API", version: "0.1.0" },
            paths: {
                "/widgets/{id}": {
                    get: {
                        operationId: "widgets_retrieve",
                        summary: "Retrieve a widget",
                        description: "Fetch a widget by its ID.",
                        responses: { 200: { description: "OK" } },
                    },
                },
            },
        };

        const output = normalizer.normalize(payload);
        const endpoint = output.nodes.find((node) => node.kind === "endpoint");
        expect(endpoint.displayName).toBe("Retrieve a widget");
        expect(endpoint.description).toBe("Fetch a widget by its ID.");
    });

    it("omits displayName when only description is present", () => {
        const normalizer = new OpenApiNormalizer();
        const payload = {
            openapi: "3.0.3",
            info: { title: "Test API", version: "0.1.0" },
            paths: {
                "/widgets/{id}": {
                    get: {
                        operationId: "widgets_retrieve",
                        description: "Fetch a widget.",
                        responses: { 200: { description: "OK" } },
                    },
                },
            },
        };

        const output = normalizer.normalize(payload);
        const endpoint = output.nodes.find((node) => node.kind === "endpoint");
        expect(endpoint.displayName).toBeUndefined();
        expect(endpoint.description).toBe("Fetch a widget.");
    });

    it("names a response by its code and the first line of its description", () => {
        const normalizer = new OpenApiNormalizer();
        const payload = {
            openapi: "3.0.3",
            info: { title: "Test API", version: "0.1.0" },
            paths: {
                "/widgets/{id}": {
                    patch: {
                        operationId: "widgets_partial_update",
                        responses: {
                            200: { description: "OK\n\nThe updated widget." },
                            404: { description: "Not Found" },
                        },
                    },
                },
            },
        };

        const output = normalizer.normalize(payload);
        const responses = output.nodes.filter((node) => node.kind === "response");
        const ok = responses.find((node) => node.id.endsWith(":response:200"));
        const notFound = responses.find((node) => node.id.endsWith(":response:404"));
        expect(ok.name).toBe("200 OK");
        expect(ok.description).toBe("The updated widget.");
        expect(notFound.name).toBe("404 Not Found");
        expect(notFound.description).toBeUndefined();
    });
});
