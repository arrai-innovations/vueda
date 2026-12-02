"""Page-number pagination with column totals and configurable query parameters."""

__all__ = ("VUEDAPageNumberPagination",)

import math

from django.conf import settings
from rest_framework.pagination import PageNumberPagination
from rest_framework.pagination import _positive_int
from rest_framework.response import Response


class VUEDAPageNumberPagination(PageNumberPagination):
    """Adds support for pagination metadata including column totals.

    The class also overrides the default pagination query parameters so they
    can be customized via settings.
    """

    def __init__(self):
        self.page_size = settings.REST_FRAMEWORK["PAGE_SIZE"]
        self.page_query_param = settings.PAGE_QUERY_PARAM
        self.page_size_query_param = settings.PAGE_SIZE_QUERY_PARAM
        self.max_page_size = settings.MAX_PAGE_SIZE

    def get_paginated_response(self, data):
        return Response(
            {
                "results": data,
                "columnTotals": getattr(self, "column_totals", {}),
                "perPage": self.get_page_size(self.request),
                "totalPages": self.page.paginator.num_pages,
                "totalRecords": self.page.paginator.count,
            }
        )

    def get_paginated_response_schema(self, schema):  # pragma: no cover
        total_records = 321
        total_pages = divmod(total_records, settings.MAX_PAGE_SIZE)
        if total_pages[1]:
            total_pages = total_pages[0] + 1
        else:
            total_pages = total_pages[0]
        return {
            "type": "object",
            "required": [
                "results",
                "columnTotals",
                "perPage",
                "totalPages",
                "totalRecords",
            ],
            "properties": {
                "results": schema,
                "columnTotals": {
                    "type": "object",
                    "description": (
                        "Aggregates for the column totals this request asked for, keyed by the total names "
                        "the viewset declares in `column_totals` and `model_column_totals` advertises. "
                        "Totals are opt-in: a request that names none gets `{}` here and costs no "
                        "aggregation query. A total is always a number: one whose filtered set is empty "
                        "is `0` rather than null, since the sum of nothing is zero. A duration total is a "
                        "number of seconds."
                    ),
                    "additionalProperties": {"type": "number"},
                    "example": {"hours": 8},
                },
                "perPage": {
                    "type": "integer",
                    "example": settings.MAX_PAGE_SIZE,
                },
                "totalPages": {
                    "type": "integer",
                    "example": total_pages,
                },
                "totalRecords": {
                    "type": "integer",
                    "example": total_records,
                },
            },
        }

    def get_example_response(self, items):
        """
        Return the body that a list request without query parameters gets when its rows serialize to
        ``items``, for an OpenAPI example.

        The keys and values are the ones that ``get_paginated_response`` sends for that request. The
        request asks for no column totals, so ``columnTotals`` is empty. The request gets the first page,
        so ``results`` holds only the items that fit on it, and ``totalRecords`` counts every item. An
        empty ``items`` still counts as one page, because the first page of an empty list exists.

        A subclass that changes the body that ``get_paginated_response`` sends overrides this method to
        match. When this method's keys differ from the keys of ``get_paginated_response_schema``, list
        examples keep drf-spectacular's envelope, whose counts are fixed sample numbers. A subclass that
        changes the page size of a request without the page size parameter overrides
        ``get_default_page_size``, which this method and ``get_page_size`` both use.
        """
        page_size = self.get_default_page_size()
        return {
            "results": items[:page_size],
            "columnTotals": {},
            "perPage": page_size,
            "totalPages": max(1, math.ceil(len(items) / page_size)),
            "totalRecords": len(items),
        }

    def get_default_page_size(self):
        """Return the page size of a request that does not send the page size parameter."""
        return _positive_int(self.page_size, strict=True, cutoff=self.max_page_size)

    def get_page_size(self, request):
        if self.page_size_query_param not in request.query_params:
            return self.get_default_page_size()

        return _positive_int(request.query_params[self.page_size_query_param], strict=True, cutoff=self.max_page_size)
