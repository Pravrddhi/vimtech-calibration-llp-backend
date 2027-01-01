"""Pagination settings for user management listing."""

from rest_framework.pagination import PageNumberPagination


class UserPagination(PageNumberPagination):
    """Return bounded, page-number-based user result pages."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
