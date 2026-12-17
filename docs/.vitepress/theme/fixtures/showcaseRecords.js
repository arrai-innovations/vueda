/**
 * @module .vitepress/theme/fixtures/showcaseRecords
 *
 * Record data and endpoint builders for the live view demos, paired with the model
 * metadata in `showcaseCustomer.js`.
 *
 * `ModelDemo` mocks `fetch`, so these builders answer the same endpoints a Django
 * backend would: the DRF-shaped list envelope, detail retrieve, delete, and object
 * history. The list endpoint applies search, ordering, filtering, and pagination to the
 * fixture rows rather than returning them verbatim, so the demos exercise the real
 * toolbar wiring (`SortControl`, `FilterGroup`, `PaginationFooter`) end to end instead
 * of showing a frozen page one.
 *
 * Record keys are the camelCase field names from `customerModelInfo.fields`, not the
 * snake_case a server emits: `storeModelInfo` camelCases model info on fetch, but the
 * list adaptor pushes `results` through untouched, so rows and field names have to
 * already agree.
 *
 * Two demos that need different responses for the same model must be built under
 * different app labels; route registration is global and first-match-wins (see
 * `demoApi.js`). `customerScenario({ app })` exists for exactly that.
 */
import { demoResponse } from "./demoApi.js";
import { SHOWCASE_CUSTOMER, customerModelInfo } from "./showcaseCustomer.js";
import { SHOWCASE_FIELD_TYPES, fieldTypesModelInfo } from "./showcaseFieldTypes.js";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";
import { storeModelInfo } from "@vueda/stores/storeModelInfo.js";
import { getAppModelDotName } from "@vueda/utils/case.js";
import {
    COLUMN_TOTALS_PARAM,
    DEFAULT_PAGE_SIZE,
    ORDERING_PARAM,
    PAGE_PARAM,
    PAGE_SIZE_PARAM,
    SEARCH_PARAM,
} from "@vueda/utils/constants.js";

/**
 * Demo customer rows. Fictional throughout; domains use `domain.invalid` per the repo test
 * convention.
 *
 * @type {object[]}
 */
export const CUSTOMER_RECORDS = [
    {
        id: 1,
        account: "Northwind Logistics",
        domain: "https://northwind.domain.invalid",
        contactEmail: "billing@northwind.domain.invalid",
        owner: "mt",
        tier: "enterprise",
        mrr: "18400.00",
        currency: "usd",
        taxExempt: false,
        notes: "Renewal review each March.",
    },
    {
        id: 2,
        account: "Granger Holdings",
        domain: "https://granger.domain.invalid",
        contactEmail: "billing@granger.domain.invalid",
        owner: "jr",
        tier: "enterprise",
        mrr: "12250.00",
        currency: "usd",
        taxExempt: false,
        notes: "Consolidated billing across four subsidiaries.",
    },
    {
        id: 3,
        account: "Aldergrove Foods",
        domain: "https://aldergrove.domain.invalid",
        contactEmail: "billing@aldergrove.domain.invalid",
        owner: "ps",
        tier: "standard",
        mrr: "4300.00",
        currency: "cad",
        taxExempt: false,
        notes: "",
    },
    {
        id: 4,
        account: "Vellum Press",
        domain: "https://vellumpress.domain.invalid",
        contactEmail: null,
        owner: "lb",
        tier: "standard",
        mrr: "2875.50",
        currency: "gbp",
        taxExempt: true,
        notes: "Registered charity; tax exemption on file.",
    },
    {
        id: 5,
        account: "Harbourline Marine",
        domain: "https://harbourline.domain.invalid",
        contactEmail: "billing@harbourline.domain.invalid",
        owner: "mt",
        tier: "standard",
        mrr: "3960.00",
        currency: "eur",
        taxExempt: false,
        notes: "",
    },
    {
        id: 6,
        account: "Kestrel Analytics",
        domain: "https://kestrel.domain.invalid",
        contactEmail: "billing@kestrel.domain.invalid",
        owner: "jr",
        tier: "trial",
        mrr: "0.00",
        currency: "usd",
        taxExempt: false,
        notes: "Trial ends at the end of the quarter.",
    },
    {
        id: 7,
        account: "Ossington Dental",
        domain: "https://ossington.domain.invalid",
        contactEmail: "billing@ossington.domain.invalid",
        owner: "ps",
        tier: "standard",
        mrr: "1180.00",
        currency: "cad",
        taxExempt: false,
        notes: "",
    },
    {
        id: 8,
        account: "Brightwater Utilities",
        domain: "https://brightwater.domain.invalid",
        contactEmail: "billing@brightwater.domain.invalid",
        owner: "lb",
        tier: "enterprise",
        mrr: "22100.00",
        currency: "usd",
        taxExempt: false,
        notes: "Procurement requires a signed DPA before each renewal.",
    },
    {
        id: 9,
        account: "Fennimore Textiles",
        domain: "https://fennimore.domain.invalid",
        contactEmail: "billing@fennimore.domain.invalid",
        owner: "mt",
        tier: "standard",
        mrr: "5420.00",
        currency: "eur",
        taxExempt: false,
        notes: "",
    },
    {
        id: 10,
        account: "Calderwood Legal",
        domain: "https://calderwood.domain.invalid",
        contactEmail: "billing@calderwood.domain.invalid",
        owner: "jr",
        tier: "standard",
        mrr: "6100.00",
        currency: "gbp",
        taxExempt: false,
        notes: "",
    },
    {
        id: 11,
        account: "Pelham Transit Authority",
        domain: "https://pelhamtransit.domain.invalid",
        contactEmail: "billing@pelhamtransit.domain.invalid",
        owner: "ps",
        tier: "enterprise",
        mrr: "15750.00",
        currency: "cad",
        taxExempt: true,
        notes: "Public body; exempt under provincial rules.",
    },
    {
        id: 12,
        account: "Sablefish Cold Storage",
        domain: "https://sablefish.domain.invalid",
        contactEmail: "billing@sablefish.domain.invalid",
        owner: "lb",
        tier: "trial",
        mrr: "0.00",
        currency: "usd",
        taxExempt: false,
        notes: "",
    },
    {
        id: 13,
        account: "Marlowe & Finch",
        domain: "https://marlowefinch.domain.invalid",
        contactEmail: "billing@marlowefinch.domain.invalid",
        owner: "mt",
        tier: "standard",
        mrr: "3200.00",
        currency: "gbp",
        taxExempt: false,
        notes: "",
    },
    {
        id: 14,
        account: "Ridgeway Composites",
        domain: "https://ridgeway.domain.invalid",
        contactEmail: "billing@ridgeway.domain.invalid",
        owner: "jr",
        tier: "standard",
        mrr: "7640.00",
        currency: "usd",
        taxExempt: false,
        notes: "",
    },
    {
        id: 15,
        account: "Tullamore Distributing",
        domain: "https://tullamore.domain.invalid",
        contactEmail: "billing@tullamore.domain.invalid",
        owner: "ps",
        tier: "trial",
        mrr: "0.00",
        currency: "eur",
        taxExempt: false,
        notes: "Evaluating against two competitors.",
    },
    {
        id: 16,
        account: "Wexford Instruments",
        domain: "https://wexford.domain.invalid",
        contactEmail: "billing@wexford.domain.invalid",
        owner: "lb",
        tier: "enterprise",
        mrr: "19300.00",
        currency: "usd",
        taxExempt: false,
        notes: "",
    },
    {
        id: 17,
        account: "Bellhaven Clinics",
        domain: "https://bellhaven.domain.invalid",
        contactEmail: "billing@bellhaven.domain.invalid",
        owner: "mt",
        tier: "standard",
        mrr: "8850.00",
        currency: "cad",
        taxExempt: false,
        notes: "",
    },
    {
        id: 18,
        account: "Currant Hill Vineyard",
        domain: "https://curranthill.domain.invalid",
        contactEmail: "billing@curranthill.domain.invalid",
        owner: "jr",
        tier: "standard",
        mrr: "2410.00",
        currency: "eur",
        taxExempt: false,
        notes: "",
    },
    {
        id: 19,
        account: "Oakbank Freight",
        domain: "https://oakbank.domain.invalid",
        contactEmail: "billing@oakbank.domain.invalid",
        owner: "ps",
        tier: "standard",
        mrr: "5100.00",
        currency: "cad",
        taxExempt: false,
        notes: "",
    },
    {
        id: 20,
        account: "Stonecroft Insurance",
        domain: "https://stonecroft.domain.invalid",
        contactEmail: "billing@stonecroft.domain.invalid",
        owner: "lb",
        tier: "enterprise",
        mrr: "26500.00",
        currency: "gbp",
        taxExempt: false,
        notes: "Two named accounts under one contract.",
    },
    {
        id: 21,
        account: "Larkspur Media",
        domain: "https://larkspur.domain.invalid",
        contactEmail: "billing@larkspur.domain.invalid",
        owner: "mt",
        tier: "trial",
        mrr: "0.00",
        currency: "usd",
        taxExempt: false,
        notes: "",
    },
    {
        id: 22,
        account: "Dunmore Aggregates",
        domain: "https://dunmore.domain.invalid",
        contactEmail: "billing@dunmore.domain.invalid",
        owner: "jr",
        tier: "standard",
        mrr: "4780.00",
        currency: "cad",
        taxExempt: false,
        notes: "",
    },
    {
        id: 23,
        account: "Ashgrove Nurseries",
        domain: "https://ashgrove.domain.invalid",
        contactEmail: "billing@ashgrove.domain.invalid",
        owner: "ps",
        tier: "standard",
        mrr: "1990.00",
        currency: "eur",
        taxExempt: true,
        notes: "Agricultural exemption certificate expires next year.",
    },
    {
        id: 24,
        account: "Kingsmere Robotics",
        domain: "https://kingsmere.domain.invalid",
        contactEmail: "billing@kingsmere.domain.invalid",
        owner: "lb",
        tier: "enterprise",
        mrr: "31200.00",
        currency: "usd",
        taxExempt: false,
        notes: "",
    },
    {
        id: 25,
        account: "Thornbury Rail",
        domain: "https://thornbury.domain.invalid",
        contactEmail: "billing@thornbury.domain.invalid",
        owner: "mt",
        tier: "standard",
        mrr: "9400.00",
        currency: "gbp",
        taxExempt: false,
        notes: "",
    },
    {
        id: 26,
        account: "Priorswood Chemicals",
        domain: "https://priorswood.domain.invalid",
        contactEmail: "billing@priorswood.domain.invalid",
        owner: "jr",
        tier: "standard",
        mrr: "6720.00",
        currency: "eur",
        taxExempt: false,
        notes: "",
    },
    {
        id: 27,
        account: "Halloway Print Group",
        domain: "https://halloway.domain.invalid",
        contactEmail: "billing@halloway.domain.invalid",
        owner: "ps",
        tier: "trial",
        mrr: "0.00",
        currency: "cad",
        taxExempt: false,
        notes: "",
    },
    {
        id: 28,
        account: "Merrivale Grain",
        domain: "https://merrivale.domain.invalid",
        contactEmail: "billing@merrivale.domain.invalid",
        owner: "lb",
        tier: "standard",
        mrr: "3540.00",
        currency: "usd",
        taxExempt: false,
        notes: "",
    },
];

/** Fields the list endpoint scans for the `s` (search) query param. */
const SEARCH_FIELDS = ["account", "domain", "notes"];

/**
 * Per-record actions a vueda server attaches to every serialized instance (see
 * `vueda/core/serializers/fields.py`; `create` is excluded on an instance). The detail
 * views read this off the record, not off the model config, so a record without it
 * renders an empty action bar.
 *
 * @type {string[]}
 */
export const RECORD_AVAILABLE_ACTIONS = ["list", "retrieve", "update", "partial_update", "destroy"];

/**
 * Attach the fields a server adds to every serialized instance.
 *
 * `formatted_name` is a `GeneratedField` on vueda's base model (`vueda/core/models.py`), so
 * every row carries one; here it mirrors the account name. `WidgetReadOnly` prefers it over
 * the raw value, which is what makes the selected-records list in a destroy or action
 * confirmation read as names rather than primary keys.
 *
 * All three stay snake_case: `storeModelInfo` camelCases model info on fetch, but record
 * payloads are pushed through untouched and read by their server names.
 *
 * @param {object} record
 * @param {string[]} availableActions
 * @param {object[]} validTransitions
 * @returns {object}
 */
function withServerFields(record, availableActions, validTransitions) {
    return {
        ...record,
        formatted_name: record.account,
        available_actions: availableActions,
        valid_transitions: validTransitions,
    };
}

/**
 * Actions for the `ViewHistoryList` demos, in the shape the `history_list` action returns.
 * Newest first.
 *
 * Keys stay snake_case: record payloads are pushed through untouched and read by their server
 * names. One result is one action; `id` is the pk (`ViewHistoryList` sets `pkKey: "id"`), and it
 * is the action's id, or the lone event's id for a write recorded outside any action. An event
 * with no `changes` renders as its type (created or deleted) rather than as a list of field
 * changes, and a referenced row arrives as `{ id, display, missing }`.
 *
 * @type {object[]}
 */
export const CUSTOMER_HISTORY = [
    {
        id: "0e7b2c9a-4d61-4f3e-9b8a-1c2d3e4f5a6b",
        action_id: "0e7b2c9a-4d61-4f3e-9b8a-1c2d3e4f5a6b",
        recorded_at: "2026-08-14T15:22:04Z",
        kind: "request",
        label: "update",
        actor: { id: 3, display: "Mara Tani", missing: false },
        events: [
            {
                id: "showcase.Customer:5",
                model: "showcase.Customer",
                object_id: "1",
                relation: "self",
                type: "updated",
                recorded_at: "2026-08-14T15:22:04Z",
                changes: [
                    { field: "tier", old: "standard", new: "enterprise" },
                    { field: "mrr", old: "12400.00", new: "18400.00" },
                ],
            },
            {
                id: "showcase.Contract:41",
                model: "showcase.Contract",
                object_id: "41",
                relation: "related",
                type: "created",
                recorded_at: "2026-08-14T15:22:04Z",
                changes: [],
            },
        ],
    },
    {
        id: "7f1a9d3c-2b5e-4a8f-8c7d-9e0f1a2b3c4d",
        action_id: "7f1a9d3c-2b5e-4a8f-8c7d-9e0f1a2b3c4d",
        recorded_at: "2026-06-02T11:08:41Z",
        kind: "request",
        label: "update",
        actor: { id: 5, display: "Jordan Reyes", missing: false },
        events: [
            {
                id: "showcase.Customer:4",
                model: "showcase.Customer",
                object_id: "1",
                relation: "self",
                type: "updated",
                recorded_at: "2026-06-02T11:08:41Z",
                changes: [
                    {
                        field: "owner",
                        old: { id: 5, display: "Jordan Reyes", missing: false },
                        new: { id: 3, display: "Mara Tani", missing: false },
                    },
                ],
            },
        ],
    },
    {
        id: "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f",
        action_id: "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f",
        recorded_at: "2026-03-19T09:47:15Z",
        kind: "task",
        label: "showcase.tasks.sync_notes",
        actor: null,
        events: [
            {
                id: "showcase.Customer:3",
                model: "showcase.Customer",
                object_id: "1",
                relation: "self",
                type: "updated",
                recorded_at: "2026-03-19T09:47:15Z",
                changes: [{ field: "notes", old: "", new: "Renewal review each March." }],
            },
        ],
    },
    {
        id: "a1b2c3d4-e5f6-4a7b-9c8d-0e1f2a3b4c5d",
        action_id: "a1b2c3d4-e5f6-4a7b-9c8d-0e1f2a3b4c5d",
        recorded_at: "2025-11-27T17:31:52Z",
        kind: "request",
        label: "update",
        actor: { id: 9, display: null, missing: true },
        events: [
            {
                id: "showcase.Customer:2",
                model: "showcase.Customer",
                object_id: "1",
                relation: "self",
                type: "updated",
                recorded_at: "2025-11-27T17:31:52Z",
                changes: [{ field: "archived", old: true, new: false }],
            },
        ],
    },
    {
        id: "showcase.Customer:1",
        action_id: null,
        recorded_at: "2025-11-04T13:12:00Z",
        kind: null,
        label: null,
        actor: null,
        events: [
            {
                id: "showcase.Customer:1",
                model: "showcase.Customer",
                object_id: "1",
                relation: "self",
                type: "created",
                recorded_at: "2025-11-04T13:12:00Z",
                changes: [],
            },
        ],
    },
];

/**
 * Rows for the wide-model list demo, against the field-type model in
 * `showcaseFieldTypes.js`. The customer fixture is five short populated columns, which
 * hides what a real model does to a list: a dozen columns that overflow sideways, two
 * ranges and a multi-value choice with no column adapter of their own, and empty values
 * of every type. These rows carry all three on purpose.
 *
 * Nulls are spread rather than clustered: every nullable column is empty in at least
 * one row, and row 12 is empty in all of them, so the widest and the emptiest cases are
 * both on screen at once.
 *
 * @type {object[]}
 */
export const FIELD_TYPE_RECORDS = [
    {
        id: 1,
        releaseDate: "2026-01-15",
        publishedAt: "2026-01-15T14:00:00Z",
        campaignWindow: { lower: "2026-01-15", upper: "2026-03-31" },
        opensAt: "09:00:00",
        serviceWindow: { lower: "08:00:00", upper: "18:00:00" },
        leadTime: "2 08:00:00",
        regions: ["na", "eu"],
        expedited: false,
        metadata: { sku: "BRG-6204", revision: 3, channels: ["direct", "partner"] },
        datasheet: { name: "datasheets/brg-6204.pdf", url: "https://files.domain.invalid/brg-6204.pdf" },
        heroImage: { name: "hero-images/brg-6204.png", url: "https://files.domain.invalid/brg-6204.png" },
        serverIp: "10.2.14.7",
    },
    {
        id: 2,
        releaseDate: "2026-02-02",
        publishedAt: null,
        campaignWindow: { lower: "2026-02-02", upper: null },
        opensAt: "06:30:00",
        serviceWindow: null,
        leadTime: "14 00:00:00",
        regions: ["apac"],
        expedited: true,
        metadata: { sku: "FST-8002", revision: 1 },
        datasheet: null,
        heroImage: null,
        serverIp: "10.2.14.9",
    },
    {
        id: 3,
        releaseDate: "2026-02-18",
        publishedAt: "2026-02-18T09:45:00Z",
        campaignWindow: null,
        opensAt: null,
        serviceWindow: { lower: "09:00:00", upper: "17:00:00" },
        leadTime: "0 04:30:00",
        regions: [],
        expedited: false,
        metadata: {},
        datasheet: { name: "datasheets/fst-8002.pdf", url: "https://files.domain.invalid/fst-8002.pdf" },
        heroImage: null,
        serverIp: null,
    },
    {
        id: 4,
        releaseDate: "2026-03-01",
        publishedAt: "2026-03-01T22:15:00Z",
        campaignWindow: { lower: "2026-03-01", upper: "2026-06-30" },
        opensAt: "00:00:00",
        serviceWindow: { lower: "00:00:00", upper: "23:59:00" },
        leadTime: "365 00:00:00",
        regions: ["na", "latam", "mea"],
        expedited: true,
        metadata: { sku: "GSK-8001", revision: 12, notes: "Ships with the winter catalogue." },
        datasheet: { name: "datasheets/gsk-8001.pdf", url: "https://files.domain.invalid/gsk-8001.pdf" },
        heroImage: { name: "hero-images/gsk-8001.png", url: "https://files.domain.invalid/gsk-8001.png" },
        serverIp: "10.2.15.2",
    },
    {
        id: 5,
        releaseDate: "2026-03-14",
        publishedAt: "2026-03-14T16:30:00Z",
        campaignWindow: { lower: null, upper: "2026-05-01" },
        opensAt: "13:15:00",
        serviceWindow: { lower: "13:00:00", upper: "16:00:00" },
        leadTime: null,
        regions: ["eu"],
        expedited: false,
        metadata: { sku: "BLT-4410" },
        datasheet: null,
        heroImage: { name: "hero-images/blt-4410.png", url: "https://files.domain.invalid/blt-4410.png" },
        serverIp: "10.2.15.7",
    },
    {
        id: 6,
        releaseDate: "2026-04-06",
        publishedAt: null,
        campaignWindow: null,
        opensAt: "08:00:00",
        serviceWindow: null,
        leadTime: "7 12:00:00",
        regions: ["na"],
        expedited: true,
        metadata: { sku: "CLM-2201", revision: 2 },
        datasheet: null,
        heroImage: null,
        serverIp: null,
    },
    {
        id: 7,
        releaseDate: "2026-04-21",
        publishedAt: "2026-04-21T11:05:00Z",
        campaignWindow: { lower: "2026-04-21", upper: "2026-07-15" },
        opensAt: "10:30:00",
        serviceWindow: { lower: "10:00:00", upper: "20:00:00" },
        leadTime: "1 00:00:00",
        regions: ["apac", "mea"],
        expedited: false,
        metadata: { sku: "WSH-0915", revision: 5, channels: ["direct"] },
        datasheet: { name: "datasheets/wsh-0915.pdf", url: "https://files.domain.invalid/wsh-0915.pdf" },
        heroImage: null,
        serverIp: "10.2.16.1",
    },
    {
        id: 8,
        releaseDate: "2026-05-09",
        publishedAt: "2026-05-09T07:20:00Z",
        campaignWindow: { lower: "2026-05-09", upper: "2026-05-16" },
        opensAt: "07:00:00",
        serviceWindow: { lower: "07:00:00", upper: "19:00:00" },
        leadTime: "0 00:45:00",
        regions: ["na", "eu", "apac"],
        expedited: true,
        metadata: { sku: "PIN-3308", revision: 1, notes: "Limited run." },
        datasheet: null,
        heroImage: { name: "hero-images/pin-3308.png", url: "https://files.domain.invalid/pin-3308.png" },
        serverIp: "10.2.16.4",
    },
    {
        id: 9,
        releaseDate: "2026-05-27",
        publishedAt: null,
        campaignWindow: { lower: "2026-05-27", upper: "2026-08-31" },
        opensAt: null,
        serviceWindow: { lower: "09:30:00", upper: "15:30:00" },
        leadTime: "30 00:00:00",
        regions: ["latam"],
        expedited: false,
        metadata: {},
        datasheet: { name: "datasheets/axl-7724.pdf", url: "https://files.domain.invalid/axl-7724.pdf" },
        heroImage: null,
        serverIp: "10.2.16.8",
    },
    {
        id: 10,
        releaseDate: "2026-06-11",
        publishedAt: "2026-06-11T18:40:00Z",
        campaignWindow: null,
        opensAt: "11:45:00",
        serviceWindow: null,
        leadTime: "3 06:15:00",
        regions: ["eu", "mea"],
        expedited: true,
        metadata: { sku: "RNG-5560", revision: 8 },
        datasheet: null,
        heroImage: null,
        serverIp: null,
    },
    {
        id: 11,
        releaseDate: "2026-07-02",
        publishedAt: "2026-07-02T05:00:00Z",
        campaignWindow: { lower: "2026-07-02", upper: "2026-09-30" },
        opensAt: "05:00:00",
        serviceWindow: { lower: "05:00:00", upper: "13:00:00" },
        leadTime: "0 12:00:00",
        regions: ["na"],
        expedited: false,
        metadata: { sku: "CAP-1180", revision: 4, channels: ["partner"] },
        datasheet: { name: "datasheets/cap-1180.pdf", url: "https://files.domain.invalid/cap-1180.pdf" },
        heroImage: { name: "hero-images/cap-1180.png", url: "https://files.domain.invalid/cap-1180.png" },
        serverIp: "10.2.17.3",
    },
    {
        id: 12,
        releaseDate: "2026-07-20",
        publishedAt: null,
        campaignWindow: null,
        opensAt: null,
        serviceWindow: null,
        leadTime: null,
        regions: [],
        expedited: null,
        metadata: null,
        datasheet: null,
        heroImage: null,
        serverIp: null,
    },
];

/**
 * Seed the demo model metadata under a given app label so `getConfig` resolves offline.
 * Idempotent: re-seeding overwrites the same key.
 *
 * Each demo action gets a model info entry, as a server reports an extra action. The action
 * views send an action only with a write method that its `methodNames` lists.
 *
 * @param {import('pinia').Pinia} pinia - The pinia instance to seed.
 * @param {string} [app] - App label to register under; defaults to the showcase app.
 * @param {{[view: string]: object}} [viewConfigs] - Per-view model config overrides.
 * @param {DemoModelAction[]} [actions] - Model actions to report in model info.
 * @param {string[]} [columnTotals] - Total names to report in model info, each named after the
 *   column it totals.
 * @returns {void}
 */
export function seedCustomerModel(
    pinia,
    app = SHOWCASE_CUSTOMER.app,
    viewConfigs = null,
    actions = [],
    columnTotals = [],
) {
    const actionInfos = actions.map(({ name, method = "PUT" }) => ({
        name,
        description: `${name} ${app}.${SHOWCASE_CUSTOMER.model}`,
        detail: true,
        bulk: true,
        methodNames: [method.toLowerCase()],
        urlPath: routePart(name),
        parameters: ["pk"],
    }));
    const info = {
        ...customerModelInfo,
        appLabel: app,
        actions: [...customerModelInfo.actions, ...actionInfos],
        ...(columnTotals.length ? { columnTotals: { fields: [...columnTotals] } } : {}),
    };
    storeModelInfo(pinia).infos[getAppModelDotName({ app, model: SHOWCASE_CUSTOMER.model })] = info;
    if (viewConfigs) {
        // The same call an integrator makes at bootstrap to narrow a view: config overrides are
        // merged over what is derived from model info (`storeModelConfig.setConfig`).
        storeModelConfig(pinia).setConfig({ app, model: SHOWCASE_CUSTOMER.model }, null, viewConfigs);
    }
}

/**
 * Build the matched `seed` / `api` pair a `ModelDemo` needs for the showcase customer
 * model. Pass a distinct `app` label per divergent scenario on the same page.
 *
 * @param {object} [options]
 * @param {string} [options.app] - App label the demo mounts under.
 * @param {object[]} [options.records] - Rows the list and detail endpoints serve.
 * @param {object[]} [options.history] - Action groups the history endpoint serves.
 * @param {(context: import('./demoApi.js').DemoRequestContext) => any} [options.onDelete] -
 *   Overrides the delete response; default is 204 with the rows left untouched, since
 *   each demo remounts against the pristine fixture anyway.
 * @param {object[]} [options.transitions] - Workflow transitions the model offers.
 * @param {string[]} [options.availableActions] - Per-record `available_actions`.
 * @param {object[]} [options.validTransitions] - Per-record `valid_transitions`.
 * @param {object[]} [options.actions] - Model actions to answer; see `modelRoutes`.
 * @param {{[view: string]: object}} [options.viewConfigs] - Per-view model config overrides, applied
 *   through `storeModelConfig.setConfig` the way an integrator narrows a view at bootstrap.
 * @param {string[]} [options.columnTotals] - Numeric fields the list totals; see `modelRoutes`.
 * @param {{[path: string]: string[]}} [options.writeWarnings] - Warnings that a create or update
 *   answers with `409` until the client acknowledges them; see `modelRoutes`.
 * @returns {{ app: string, model: string, seed: Function, api: object[] }}
 */
export function customerScenario({
    app = SHOWCASE_CUSTOMER.app,
    records = CUSTOMER_RECORDS,
    history = CUSTOMER_HISTORY,
    onDelete,
    transitions = [],
    availableActions = RECORD_AVAILABLE_ACTIONS,
    validTransitions = [],
    actions = [],
    viewConfigs = null,
    columnTotals = [],
    writeWarnings = null,
} = {}) {
    const model = SHOWCASE_CUSTOMER.model;
    return {
        app,
        model,
        seed: (pinia) => seedCustomerModel(pinia, app, viewConfigs, actions, columnTotals),
        api: modelRoutes({
            app,
            model,
            records,
            history,
            onDelete,
            transitions,
            availableActions,
            validTransitions,
            actions,
            columnTotals,
            writeWarnings,
        }),
    };
}

/** Actions the field-type model offers; it has no destroy, so its rows carry no delete. */
export const FIELD_TYPE_AVAILABLE_ACTIONS = ["list", "retrieve", "update", "partial_update"];

/**
 * Seed the field-type model under a given app label, with the list metadata a list view
 * needs. `showcaseFieldTypes.js` declares the model for the Form Widgets page, where a
 * form reads neither ordering nor filtering, so both are thin there. This adds them for
 * the list demo instead of widening the shared object, which would change every form
 * demo on that page.
 *
 * @param {import('pinia').Pinia} pinia - The pinia instance to seed.
 * @param {string} [app] - App label to register under.
 * @param {{[view: string]: object}} [viewConfigs] - Per-view model config overrides.
 * @returns {void}
 */
export function seedFieldTypesModel(pinia, app = SHOWCASE_FIELD_TYPES.app, viewConfigs = null) {
    const info = {
        ...fieldTypesModelInfo,
        appLabel: app,
        ordering: {
            default: ["releaseDate"],
            fields: [
                { name: "releaseDate", type: "date", ascending: true },
                { name: "publishedAt", type: "date" },
                { name: "leadTime", type: "numeric" },
                { name: "expedited", type: "boolean" },
            ],
        },
        filtering: {
            releaseDate: {
                label: "Release date",
                fieldClass: "DateFilter",
                inputType: "date",
                typeDb: "DateField",
                typeModel: "DateField",
                typeFilter: "DateField",
                hidden: false,
                required: false,
                lookupExprs: ["exact", "gte", "lte"],
                errorMessages: {},
            },
            expedited: {
                label: "Handling",
                fieldClass: "BooleanFilter",
                inputType: "checkbox",
                typeDb: "BooleanField",
                typeModel: "BooleanField",
                typeFilter: "BooleanField",
                hidden: false,
                required: false,
                lookupExprs: ["exact"],
                errorMessages: {},
            },
        },
    };
    storeModelInfo(pinia).infos[getAppModelDotName({ app, model: SHOWCASE_FIELD_TYPES.model })] = info;
    if (viewConfigs) {
        storeModelConfig(pinia).setConfig({ app, model: SHOWCASE_FIELD_TYPES.model }, null, viewConfigs);
    }
}

/**
 * Build the matched `seed` / `api` pair for a wide-model list demo: twelve columns of
 * mixed types with empty values throughout. Pass a distinct `app` label per divergent
 * scenario, for the same reason `customerScenario` does.
 *
 * @param {object} [options]
 * @param {string} [options.app] - App label the demo mounts under.
 * @param {object[]} [options.records] - Rows the list and detail endpoints serve.
 * @param {{[view: string]: object}} [options.viewConfigs] - Per-view model config overrides.
 * @returns {{ app: string, model: string, seed: Function, api: object[] }}
 */
export function fieldTypesScenario({
    app = SHOWCASE_FIELD_TYPES.app,
    records = FIELD_TYPE_RECORDS,
    viewConfigs = null,
} = {}) {
    const model = SHOWCASE_FIELD_TYPES.model;
    return {
        app,
        model,
        seed: (pinia) => seedFieldTypesModel(pinia, app, viewConfigs),
        api: modelRoutes({
            app,
            model,
            records,
            availableActions: FIELD_TYPE_AVAILABLE_ACTIONS,
        }),
    };
}

/**
 * Build the standard endpoint set for one model: list, retrieve, delete, and object
 * history. Patterns are scoped by app label and model so they cannot capture another
 * demo's requests.
 *
 * @param {object} options
 * @param {string} options.app - App label, as it appears in the URL.
 * @param {string} options.model - Model name, as it appears in the URL.
 * @param {object[]} options.records - Rows to serve.
 * @param {object[]} [options.history] - Action groups the history endpoint serves.
 * @param {Function} [options.onDelete] - Custom delete handler.
 * @param {object[]} [options.transitions] - Workflow transitions the model offers. An
 *   empty array is the answer for a model with no workflow, and is what keeps ViewList
 *   from logging an unmocked-endpoint warning on every mount.
 * @param {string[]} [options.availableActions] - Per-record `available_actions`, which is
 *   what the detail views read to decide which action buttons exist.
 * @param {object[]} [options.validTransitions] - Per-record `valid_transitions`.
 * @param {DemoModelAction[]} [options.actions] - Model actions to answer, each at both of the
 *   URLs `useModelAction` uses: the detail url for one record and the list url for several.
 * @param {string} [options.pkKey="id"] - Primary key field on each row.
 * @param {string[]} [options.columnTotals] - Numeric fields the list endpoint totals. A list
 *   request gets the totals it names in `ct`, summed over the filtered rows of every page.
 * @param {{[path: string]: string[]}} [options.writeWarnings] - Warnings keyed by field, with
 *   `non_field_errors` for the whole object. When set, a create or update without the
 *   `Acknowledge-Warnings` header answers `409` with these warnings instead of writing.
 * @returns {import('./demoApi.js').DemoRoute[]}
 */
export function modelRoutes({
    app,
    model,
    records,
    history = [],
    onDelete,
    transitions = [],
    availableActions = RECORD_AVAILABLE_ACTIONS,
    validTransitions = [],
    actions = [],
    pkKey = "id",
    columnTotals = [],
    writeWarnings = null,
}) {
    const scope = `${escapeForPattern(app.toLowerCase())}/${escapeForPattern(routePart(model))}`;
    const byPk = (pk) => records.find((record) => String(record[pkKey]) === String(pk));
    const serialize = (record) => withServerFields(record, availableActions, validTransitions);
    // Answer a write the way the server's warning gate does, until the client sends the digest back.
    const gate = (context, write) =>
        writeWarnings && context.headers?.get("Acknowledge-Warnings") !== WARNINGS_DIGEST
            ? demoResponse(409, { confirmation_required: true, digest: WARNINGS_DIGEST, warnings: writeWarnings })
            : write();
    return [
        ...actions.flatMap((action) => actionRoutes({ scope, model, action, byPk })),
        {
            method: "GET",
            path: new RegExp(`^/routes/${scope}/$`),
            handler: ({ query }) => {
                const rows = applyQuery(records, query);
                const page = paginate(rows.map(serialize), query);
                return columnTotals.length ? { ...page, columnTotals: sumColumns(rows, columnTotals, query) } : page;
            },
        },
        {
            method: "GET",
            path: new RegExp(`^/routes/${scope}/(?<pk>[^/]+)/$`),
            handler: ({ params }) => {
                const record = byPk(params.pk);
                return record ? serialize(record) : notFound(model, params.pk);
            },
        },
        {
            method: "DELETE",
            path: new RegExp(`^/routes/${scope}/(?<pk>[^/]+)/$`),
            handler: (context) => {
                if (onDelete) {
                    return onDelete(context);
                }
                // 404 an unknown pk rather than accepting any trailing segment. A DELETE that
                // wrongly appends an action name ("/customer/destroy/") lands here looking
                // like a detail delete for pk "destroy"; answering it 204 would hide the bad
                // url the way it once hid the action-segment bug in `useModelAction`.
                if (!byPk(context.params.pk)) {
                    return notFound(model, context.params.pk);
                }
                return isDryRun(context) ? demoResponse(200) : demoResponse(204);
            },
        },
        {
            // Create posts the submitted fields to the list url and answers 201 with the created
            // record. The fixture rows are pristine per demo mount, so nothing is stored: the id
            // is invented from the row count.
            method: "POST",
            path: new RegExp(`^/routes/${scope}/$`),
            handler: (context) =>
                gate(context, () =>
                    demoResponse(201, serialize({ ...(context.body || {}), [pkKey]: records.length + 1 })),
                ),
        },
        {
            // Update and partial update answer with the record merged with what was sent, which is
            // what lets the view redirect onto a detail screen that shows the new values.
            method: "PUT",
            path: new RegExp(`^/routes/${scope}/(?<pk>[^/]+)/$`),
            handler: (context) => {
                const record = byPk(context.params.pk);
                if (!record) {
                    return notFound(model, context.params.pk);
                }
                return gate(context, () => serialize({ ...record, ...(context.body || {}) }));
            },
        },
        {
            method: "PATCH",
            path: new RegExp(`^/routes/${scope}/(?<pk>[^/]+)/$`),
            handler: (context) => {
                const record = byPk(context.params.pk);
                if (!record) {
                    return notFound(model, context.params.pk);
                }
                return gate(context, () => serialize({ ...record, ...(context.body || {}) }));
            },
        },
        {
            // Bulk delete posts to the LIST url with a `{ pks }` body, and ActionForm sends
            // it twice: a `Dry-Run: true` pre-flight, then the real request. The server
            // answers 200 for the pre-flight and 204 only for an actual delete
            // (`vueda/core/viewsets/__init__.py`, `destroy`), so the two are distinct here.
            method: "DELETE",
            path: new RegExp(`^/routes/${scope}/$`),
            handler: (context) => {
                if (onDelete) {
                    return onDelete(context);
                }
                return isDryRun(context) ? demoResponse(200) : demoResponse(204);
            },
        },
        {
            // `ViewHistoryList` reads its action groups from a detail action on the model, not from
            // the `workflow-state-history` url: its target is `{ app, model, pk, action: "history_list" }`
            // (`client/lib/views/ViewHistoryList.vue`).
            method: "GET",
            path: new RegExp(`^/routes/${scope}/(?<pk>[^/]+)/history_list/$`),
            handler: ({ query }) => paginate(history, query),
        },
        {
            method: "GET",
            path: new RegExp(`^/routes/vueda\\.workflow/workflows/${scope}/permitted_transitions/$`),
            handler: () => transitions,
        },
    ];
}

/**
 * One model action the demo answers.
 *
 * @typedef {object} DemoModelAction
 * @property {string} name - Action name as it appears in the URL, e.g. "activate".
 * @property {string} [method="PUT"] - HTTP method the view sends. `ViewActivate` sends PATCH.
 * @property {(context: import('./demoApi.js').DemoRequestContext & { pks: string[] }) => any} [handler] -
 *   Overrides the response.
 */

/**
 * Build the detail and bulk endpoints for one model action.
 *
 * `useModelAction` sends a single record's action to the detail url and several to the list
 * url with a `{ pks }` body, so both exist here. Both answer 200 with a `detail` string, which
 * is what vueda's own actions return (`vueda/core/viewsets/__init__.py`, `activate`).
 *
 * The dry-run pre-flight is answered exactly like the real request, because the server answers
 * it the same way: `@action` runs the body and rolls the transaction back
 * (`vueda/core/decorators.py`), so a pre-flight is a real round-trip that leaves no trace,
 * not a separate status code. Only `destroy` distinguishes the two (200 against 204).
 *
 * @param {object} options
 * @param {string} options.scope - `app/model` url segment, already regex-escaped.
 * @param {string} options.model - Model name, for the response text.
 * @param {DemoModelAction} options.action - The action to answer.
 * @param {(pk: string) => object|undefined} options.byPk - Record lookup, so an unknown pk 404s
 *   rather than being accepted (see the delete endpoint's note).
 * @returns {import('./demoApi.js').DemoRoute[]}
 */
function actionRoutes({ scope, model, action, byPk }) {
    const { name, method = "PUT", handler } = action;
    const part = escapeForPattern(routePart(name));
    const ran = (pks) => demoResponse(200, { detail: `Ran ${name} on ${pks.length} ${model}.` });
    return [
        {
            method,
            path: new RegExp(`^/routes/${scope}/(?<pk>[^/]+)/${part}/$`),
            handler: (context) => {
                if (!byPk(context.params.pk)) {
                    return notFound(model, context.params.pk);
                }
                const pks = [context.params.pk];
                return handler ? handler({ ...context, pks }) : ran(pks);
            },
        },
        {
            method,
            path: new RegExp(`^/routes/${scope}/${part}/$`),
            handler: (context) => {
                const pks = context.body?.pks ?? [];
                return handler ? handler({ ...context, pks }) : ran(pks);
            },
        },
    ];
}

/**
 * @param {import('./demoApi.js').DemoRequestContext} context
 * @returns {boolean} True when the request is ActionForm's dry-run pre-flight.
 */
function isDryRun(context) {
    return context.headers?.get("Dry-Run")?.toLowerCase() === "true";
}

/**
 * Apply the list query params (`s` search, `o` ordering, and any `field__lookup=` filter)
 * to the fixture rows.
 *
 * @param {object[]} records
 * @param {URLSearchParams} query
 * @returns {object[]} A new, filtered and sorted array.
 */
function applyQuery(records, query) {
    let rows = records.slice();

    const search = query.get(SEARCH_PARAM);
    if (search) {
        const needle = search.toLowerCase();
        rows = rows.filter((row) =>
            SEARCH_FIELDS.some((field) =>
                String(row[field] ?? "")
                    .toLowerCase()
                    .includes(needle),
            ),
        );
    }

    const sample = records[0] ?? {};
    for (const [key, value] of query.entries()) {
        if (RESERVED_PARAMS.has(key) || value === "") {
            continue;
        }
        const [field, lookup = "exact"] = key.split("__");
        if (!(field in sample)) {
            continue;
        }
        rows = rows.filter((row) => matchesLookup(row[field], lookup, value));
    }

    const ordering = query.get(ORDERING_PARAM);
    if (ordering) {
        // Later entries break ties left by earlier ones, so compare in order and stop at
        // the first non-zero result (the same precedence the sort chips display).
        const terms = ordering
            .split(",")
            .filter(Boolean)
            .map((entry) => ({
                field: entry.startsWith("-") ? entry.slice(1) : entry,
                direction: entry.startsWith("-") ? -1 : 1,
            }));
        rows.sort((a, b) => {
            for (const { field, direction } of terms) {
                const result = compareValues(a[field], b[field]);
                if (result !== 0) {
                    return result * direction;
                }
            }
            return 0;
        });
    }

    return rows;
}

/** Query params the list endpoint interprets itself rather than treating as filters. */
const RESERVED_PARAMS = new Set([
    PAGE_PARAM,
    PAGE_SIZE_PARAM,
    SEARCH_PARAM,
    ORDERING_PARAM,
    COLUMN_TOTALS_PARAM,
    "f",
    "e",
]);

/** The digest that `modelRoutes` sends with its warnings and expects back. Any fixed string works offline. */
const WARNINGS_DIGEST = "demo-warnings";

/**
 * Sum the totals that a list request names in `ct`, over all of its filtered rows, as the
 * server does. A name that the list does not total is left out.
 *
 * @param {object[]} rows - The filtered rows of every page.
 * @param {string[]} columnTotals - The fields the list totals.
 * @param {URLSearchParams} query
 * @returns {{[name: string]: number}}
 */
function sumColumns(rows, columnTotals, query) {
    const requested = query
        .getAll(COLUMN_TOTALS_PARAM)
        .flatMap((value) => value.split(","))
        .filter((name) => columnTotals.includes(name));
    return Object.fromEntries(
        requested.map((name) => [name, rows.reduce((sum, row) => sum + (Number(row[name]) || 0), 0)]),
    );
}

/**
 * Slice rows into the DRF-shaped envelope the list adaptor expects. A missing `ps`
 * means the caller asked for every page (the "All" rows-per-page option), which the
 * all-pages adaptor drives by omitting the param.
 *
 * @param {object[]} rows
 * @param {URLSearchParams} query
 * @returns {{totalRecords: number, totalPages: number, perPage: number, results: object[]}}
 */
function paginate(rows, query) {
    const requested = Number(query.get(PAGE_SIZE_PARAM));
    const size = Number.isFinite(requested) && requested > 0 ? requested : rows.length || DEFAULT_PAGE_SIZE;
    const page = Number(query.get(PAGE_PARAM) || 1);
    const start = (page - 1) * size;
    return {
        totalRecords: rows.length,
        totalPages: Math.max(1, Math.ceil(rows.length / size)),
        perPage: size,
        results: rows.slice(start, start + size),
    };
}

/**
 * Evaluate one Django filter lookup against a value.
 *
 * @param {any} value - The row's value.
 * @param {string} lookup - Django lookup expression (`icontains`, `gte`, `in`, ...).
 * @param {string} target - The query-string value.
 * @returns {boolean}
 */
function matchesLookup(value, lookup, target) {
    const text = String(value ?? "").toLowerCase();
    const needle = target.toLowerCase();
    switch (lookup) {
        case "icontains":
        case "contains":
            return text.includes(needle);
        case "istartswith":
        case "startswith":
            return text.startsWith(needle);
        case "iendswith":
        case "endswith":
            return text.endsWith(needle);
        case "in":
            return needle.split(",").includes(text);
        case "gt":
            return Number(value) > Number(target);
        case "gte":
            return Number(value) >= Number(target);
        case "lt":
            return Number(value) < Number(target);
        case "lte":
            return Number(value) <= Number(target);
        case "isnull":
            return (value === null || value === undefined) === (needle === "true");
        default:
            // A comma-separated value on a bare `field=` param is Django's in-list shorthand,
            // and is how `makeSearchParamsString` serializes an array param. ViewDestroy relies
            // on it: it loads its selected records with `?id=1,2,3`.
            if (needle.includes(",")) {
                return needle.split(",").includes(text);
            }
            // Booleans arrive as "true"/"false" strings; everything else compares as text.
            return typeof value === "boolean" ? String(value) === needle : text === needle;
    }
}

/**
 * Order two field values: numerically when both parse as numbers, otherwise as text.
 *
 * @param {any} a
 * @param {any} b
 * @returns {number}
 */
function compareValues(a, b) {
    const numA = Number(a);
    const numB = Number(b);
    if (a !== "" && b !== "" && Number.isFinite(numA) && Number.isFinite(numB)) {
        return numA - numB;
    }
    return String(a ?? "").localeCompare(String(b ?? ""));
}

/**
 * @param {string} model
 * @param {string} pk
 * @returns {object} A 404 response, matching what the detail endpoint returns for a
 *   missing record so `useObject404` takes its real not-found path.
 */
function notFound(model, pk) {
    return demoResponse(404, { detail: `No ${model} matches pk ${pk}.` });
}

/**
 * Mirror `getServerRoutePart`: the URL segment for a model is its snake_cased name.
 *
 * @param {string} value
 * @returns {string}
 */
function routePart(value) {
    return value
        .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
        .replace(/[\s-]+/g, "_")
        .toLowerCase();
}

/**
 * @param {string} value
 * @returns {string} `value` with regex metacharacters escaped, so an app label containing
 *   a dot (`vueda.user`) matches literally.
 */
function escapeForPattern(value) {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
