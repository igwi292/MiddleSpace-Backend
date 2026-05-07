from django.urls import path

from .views import RecordListView, RecordStatusUpdateView

urlpatterns = [
    path('', RecordListView.as_view(), name='record-list'),
    path('<uuid:uuid>/', RecordStatusUpdateView.as_view(), name='record-status-update'),
]
