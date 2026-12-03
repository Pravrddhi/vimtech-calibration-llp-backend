"""Pagination settings for master equipment results."""

from rest_framework.pagination import PageNumberPagination


class MasterEquipmentPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
