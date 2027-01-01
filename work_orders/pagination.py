"""Pagination settings for work order APIs."""

from rest_framework.pagination import PageNumberPagination


class WorkOrderPagination(PageNumberPagination):
    """Return bounded, page-number-based work order result pages."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
