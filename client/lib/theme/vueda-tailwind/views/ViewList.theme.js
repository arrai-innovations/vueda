/**
 * @module theme/vueda-tailwind/views/ViewList.theme
 *
 * Per-component theme registration for ViewList. Imported as a side effect by
 * its consuming SFC, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire views family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * ViewList arranges the model list page controls around search, filters,
     * bulk actions, grid content, totals, and pagination.
     */
    ViewList: {
        /**
         * Class forwarded to the `selected_` checkbox column on the embedded {@api theme-key:ObjectsGrid}. Collapses
         * the column to `w-0` at the `lg+` table breakpoint so card layouts keep room for the selection toggle while
         * the table layout absorbs it into the row chrome. The breakpoint is hard-coded rather than derived from the
         * `tableBreakpoint` prop because Tailwind purges classes it cannot see at build time; keep this aligned with
         * the prop default.
         */
        selectedCheckbox: {
            class: ["lg:w-0"],
        },
        /**
         * Class forwarded to the {@api theme-key:InputGroupInput} inside the search slot. Caps the input at 30ch on
         * `lg+` so the search field does not consume the entire control bar on wide viewports.
         */
        searchInput: {
            class: ["lg:max-w-[30ch]"],
        },
        /**
         * Per-button class applied to bulk-action `LinkModelView` entries inside the bulk-actions strip. `grow` on
         * narrow viewports lets each button claim its share of the row width; `sm:grow-0` reverts to natural width once
         * the row can hold the buttons inline.
         */
        bulkActionButton: {
            class: ["grow sm:grow-0"],
        },
        /**
         * Per-button class applied to targetless-action entries rendered in the {@api theme-key:PageTitle.buttons}
         * cluster. Empty by default; the buttons inherit the {@api theme-key:PageTitle} cluster layout and only need an
         * override when a consumer wants action-specific chrome.
         */
        targetlessActionButton: {
            class: [],
        },
        /**
         * Left cluster of the under-actions bar: the add-filter trigger (teleported in from
         * {@api theme-key:FilterGroup}), the Sort trigger, and in the card layout the
         * {@api theme-key:BulkActionsMenu} trigger, opposite the right-aligned
         * {@api theme-key:ViewList.listControlBar}. Wraps so the triggers fold onto a second row instead of
         * overflowing a narrow screen.
         */
        filterControls: {
            class: ["flex flex-wrap items-center gap-2"],
        },
        /**
         * Teleport landing zone for the FilterGroup add-filter trigger. `contents` so the teleported trigger
         * participates directly in the {@api theme-key:ViewList.filterControls} flex row rather than nesting in an
         * extra box.
         */
        filterTriggerZone: {
            class: ["contents"],
        },
        /**
         * Class forwarded to the embedded {@api theme-key:ObjectsGrid.root}. Removes the grid's own radius and hairline
         * edge, so that the table meets the edges of the content area and the strips above and below frame it. Both
         * classes are marked important. The grid's own radius and hairline classes have the same specificity as the
         * plain forms, so stylesheet order would otherwise pick the winner.
         */
        objectsGrid: {
            class: ["w-full !rounded-none !shadow-none"],
        },
        /**
         * Class forwarded to the embedded {@api theme-key:PaginationFooter.root}. Removes the bottom radius of
         * {@api theme-key:NavigationPaginationBar.root}, because no card surrounds the bar in this view. The class is
         * marked important so that it applies regardless of stylesheet order.
         */
        paginationFooter: {
            class: ["!rounded-none"],
        },
        /**
         * Strip beneath the title row that holds the search input and the column menu trigger. Card-toned with a
         * bottom hairline; shares the page-chrome rhythm with the title row above and the
         * {@api theme-key:NavigationPaginationBar} below, so the chrome reads as a matched frame around the grid.
         */
        underActionsBar: {
            class: ["w-full flex items-center flex-wrap gap-3 px-5 py-3", "border-b-hairline bg-card text-foreground"],
        },
        /**
         * Bulk-actions strip that surfaces in the table layout once one or more rows are selected. 6 %-mix primary
         * fill and 12 px / 500 type so it reads as an active selection band, not a passive section. Sits in the
         * sticky-stack bottom zone just above the {@api theme-key:PaginationFooter}; the top hairline separates it
         * from the grid above, mirroring the pagination strip's rhythm so the chrome below the grid reads as a
         * matched pair.
         */
        bulkActionsBar: {
            class: [
                "w-full flex items-center flex-wrap gap-[10px] px-5 py-[10px]",
                "border-t-hairline bg-primary/[0.06] text-foreground text-[12px] font-medium",
            ],
        },
        /**
         * Selection read-out at the leading edge of the bulk-actions strip ("✓ N selected"). Inline flex row that holds
         * the check glyph, the count, and the trailing word; sits before {@api theme-key:ViewList.actionButtonGroupBar}
         * so the count anchors the band.
         */
        selectionCount: {
            class: ["flex items-center gap-2"],
        },
        /**
         * Check glyph leading the selection read-out. Tinted `--primary` so the confirm mark carries the accent while
         * the surrounding count text stays in the strip's `--foreground` tone.
         */
        selectionCountIcon: {
            class: ["text-primary-text"],
        },
        /**
         * The numeric count inside the selection read-out. `font-semibold` lifts it one weight above the strip's 500
         * body so the figure reads first; `tabular-nums` keeps its width stable as the selection grows.
         */
        selectionCountValue: {
            class: ["font-semibold tabular-nums"],
        },
        /**
         * Button cluster inside the bulk-actions strip. Wraps so a large action menu folds across rows rather than
         * overflowing the strip; `sm:w-fit sm:max-w-max` snaps the cluster to its content width once the viewport can
         * hold all buttons inline.
         */
        actionButtonGroupBar: {
            class: ["flex flex-wrap gap-1 2xl:gap-2 w-full sm:w-fit sm:max-w-max"],
        },
        /**
         * Right-aligned control cluster inside {@api theme-key:ViewList.underActionsBar} (search input + column menu
         * trigger), with its controls vertically centered on each other. From `sm` up, `ml-auto` pushes the cluster to
         * the end of the strip so the title row above and this row align on the right. Below `sm` the strip wraps the
         * cluster onto its own row, where a right-pushed cluster would leave a ragged gap on the left, so it grows to
         * the full row instead. `grow` and `ml-auto` do not combine: an auto margin absorbs the free space before
         * `flex-grow` can claim it, which is why the two swap at the breakpoint rather than stack.
         */
        listControlBar: {
            class: ["flex flex-row items-center gap-1 2xl:gap-2 grow sm:grow-0 sm:ml-auto"],
        },
        /**
         * Cell class for the column-totals row appended below the body rows when any column declares a total. The 2 px
         * top border separates the totals row from the data rows above it; the cell otherwise inherits
         * {@api theme-key:ObjectsGridBodyCell} chrome.
         */
        columnTotalCell: {
            class: "border-t-2",
        },
    },
});
