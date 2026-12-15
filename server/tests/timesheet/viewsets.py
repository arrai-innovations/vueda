from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db.models import Max
from django.db.models import Prefetch
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from tests.timesheet import filtersets
from tests.timesheet import models
from tests.timesheet import serializers
from vueda.core import viewsets
from vueda.core.decorators import action
from vueda.core.viewsets import VuedaViewSet


class TimesheetViewSet(VuedaViewSet):
    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetSerializer
    filterset_class = filtersets.TimesheetFilterSet
    permit_list_expands = ["employee", "supervisor"]

    def check_object_permissions(self, request, obj):
        """
        Denies a write the configured permission classes alone would allow, for groups no other
        test puts a user in, so this stays inert everywhere ``TimesheetViewSet`` is otherwise used.

        Exists to prove that object-action discovery (``check_action_permission``) honours a
        viewset's own override of this hook, not just its permission classes -- the same
        assumption the endpoint itself relies on when enforcing the real request. The two groups
        below raise the two exceptions discovery must treat as an ordinary refusal rather than let
        escape and fail the whole response (issue #306): DRF's own ``PermissionDenied``, and
        Django's ``PermissionDenied``, a separate class of the same name that a viewset override
        can just as easily raise.
        """
        super().check_object_permissions(request, obj)
        if request.method in ("PUT", "PATCH") and request.user.groups.filter(name="Timesheet Override Denied").exists():
            raise PermissionDenied()
        if request.method == "DELETE" and request.user.groups.filter(name="Timesheet Django Override Denied").exists():
            raise DjangoPermissionDenied()


class TimesheetWithAliasedSupervisorViewSet(viewsets.VuedaViewSet):
    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetWithAliasedSupervisorSerializer
    permission_classes = [IsAuthenticated]
    permit_list_expands = ["manager"]


class TimesheetWithPrefetchedEntriesViewSet(viewsets.VuedaViewSet):
    # Declares its own string prefetch for "timesheet_entries", the relation that "entries" (below)
    # also expands. The plan's Prefetch loads the entries and runs before the string, which reuses
    # its rows.
    queryset = models.Timesheet.objects.prefetch_related("timesheet_entries")
    serializer_class = serializers.TimesheetWithPrefetchedEntriesSerializer
    permission_classes = [IsAuthenticated]
    permit_list_expands = ["entries"]


class TimesheetWithAliasedEntriesViewSet(viewsets.VuedaViewSet):
    # Plain queryset with no hand-declared prefetch, so the response is served entirely by the
    # plan build_prefetch_plan derives -- covers the to-many branch's query count and its
    # formatted_name pre-annotation, and (via the "entries"/"entries_again" aliases sharing one
    # relation) the plan colliding with itself.
    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetWithAliasedEntriesSerializer
    permission_classes = [IsAuthenticated]
    permit_list_expands = ["entries", "entries_again"]


class TimesheetWithDeeperPrefetchedEntriesViewSet(viewsets.VuedaViewSet):
    # Declares a string prefetch that passes through -- but does not equal -- "entries"'s own
    # "timesheet_entries" path. Django fetches "timesheet_entries" as an intermediate level of that
    # lookup, so the plan's Prefetch runs first, and the deeper lookup reuses its rows.
    queryset = models.Timesheet.objects.prefetch_related("timesheet_entries__timesheet")
    serializer_class = serializers.TimesheetWithPrefetchedEntriesSerializer
    permission_classes = [IsAuthenticated]
    permit_list_expands = ["entries"]


class TimesheetWithToAttrPrefetchedEntriesViewSet(viewsets.VuedaViewSet):
    # Hand-declares its own "timesheet_entries" prefetch under to_attr, a distinct cache key from
    # the plan's own "entries" lookup -- reproducing the case where a lookup-path comparison drops
    # the plan entry even though the two lookups do not collide.
    queryset = models.Timesheet.objects.prefetch_related(
        Prefetch("timesheet_entries", queryset=models.TimesheetEntry.objects.all(), to_attr="raw_timesheet_entries")
    )
    serializer_class = serializers.TimesheetWithPrefetchedEntriesSerializer
    permission_classes = [IsAuthenticated]
    permit_list_expands = ["entries"]


class TimesheetEntryViewSet(VuedaViewSet):
    queryset = models.TimesheetEntry.objects.all()
    serializer_class = serializers.TimesheetEntrySerializer
    # The simple case: a total named after the column it renders under, summing the column of the
    # same name. `tests.store.viewsets.CartItemViewSet` covers the case the mapping exists for,
    # where the two are spelled differently.
    column_totals = {"hours": "hours"}


class TimesheetEntryBillableHoursViewSet(VuedaViewSet):
    """Totals `hours__ceil`, which rounds each entry up to a whole hour before the sum, the way a bill
    per started hour works.

    Django has no `ceil` transform until a project registers one, so the tests register `Ceil` on
    `DecimalField` around each request and each check."""

    queryset = models.TimesheetEntry.objects.all()
    serializer_class = serializers.TimesheetEntrySerializer
    column_totals = {"billable_hours": "hours__ceil"}


class TimesheetLastEntryYearTotalViewSet(VuedaViewSet):
    """Totals `last_entry__year`, a transform on an aggregate annotation (`Max` over the timesheet's
    entries).

    Summing `last_entry__year` directly would nest the `Max` inside the `Sum`. The total annotates
    the transformed path under a generated name instead, so the year of each timesheet's latest
    entry is worked out once per timesheet and then summed."""

    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetSerializer
    column_totals = {"last_entry_year": "last_entry__year"}

    def get_queryset(self):
        return super().get_queryset().annotate(last_entry=Max("timesheet_entries__date"))


class TimesheetDataViewSet(viewsets.VuedaReadOnlyViewSet):
    queryset = models.TimesheetData.objects.all()
    serializer_class = serializers.TimesheetDataSerializer
    ordering_fields = ["formatted_name"]


class TimesheetLockedExpandsViewSet(viewsets.VuedaViewSet):
    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetLockedExpandsSerializer
    permission_classes = [IsAuthenticated]


class TimesheetSplitWriteLocksViewSet(viewsets.VuedaViewSet):
    """A ``PUT`` cannot set ``employee`` and a ``PATCH`` cannot set ``supervisor``."""

    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetSplitWriteLocksSerializer
    permission_classes = [IsAuthenticated]


class TimesheetWildcardWriteViewSet(viewsets.VuedaViewSet):
    """No write permit list, so a write may expand every name in ``expandable_fields``."""

    queryset = models.Timesheet.objects.all()
    serializer_class = serializers.TimesheetWildcardWriteSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=True, methods=["patch"])
    def save_through_action(self, request, pk=None):
        """
        Save without the viewset's own check of ``e``, so the serializer's checks of ``e`` and ``nw`` are the only
        ones.
        """
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=False, methods=["post"])
    def validate_many_through_action(self, request):
        """Validate a list of rows with ``many=True``, so each row reads ``e`` and ``nw`` as a bulk write does."""
        serializer = self.get_serializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        return Response(status=204)

    @action(detail=False, methods=["post"])
    def create_many_through_action(self, request):
        """Create a list of rows with ``many=True``, as an integrator's own bulk endpoint would."""
        serializer = self.get_serializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class TimesheetPermittedWildcardWriteViewSet(TimesheetWildcardWriteViewSet):
    """An update may expand only ``employee`` and ``manager``, so a wildcard expands only those names.

    ``manager`` is an alias of ``supervisor`` and not a field of the body. ``PUT`` reads ``permit_update_expands``
    and ``PATCH`` reads ``permit_partial_update_expands``.
    """

    permit_update_expands = ["employee", "manager"]
    permit_partial_update_expands = ["employee", "manager"]
