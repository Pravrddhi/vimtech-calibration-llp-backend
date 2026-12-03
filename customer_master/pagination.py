"""Pagination settings for customer master listing."""

from rest_framework.pagination import PageNumberPagination


class CustomerPagination(PageNumberPagination):
    """Return bounded, page-number-based customer result pages."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
