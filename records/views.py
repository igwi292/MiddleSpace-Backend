from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response

from .models import Record
from .serializers import RecordSerializer, RecordStatusUpdateSerializer


class RecordListView(generics.ListAPIView):
    serializer_class = RecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        status_filter = self.request.query_params.get('status')
        qs = Record.all_objects.filter(store__owner=self.request.user).select_related('store')
        if status_filter == 'deleted':
            return qs.filter(is_deleted=True)
        if status_filter:
            return qs.filter(status=status_filter, is_deleted=False)
        return qs.filter(is_deleted=False)


class RecordStatusUpdateView(generics.GenericAPIView):
    serializer_class = RecordStatusUpdateSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'uuid'

    def get_queryset(self):
        return Record.all_objects.filter(store__owner=self.request.user)

    def patch(self, request, uuid):
        record = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data['status']
        if new_status == 'deleted':
            record.is_deleted = True
            record.deleted_at = timezone.now()
        else:
            record.status = new_status
            record.is_deleted = False
            record.deleted_at = None
        record.save()

        return Response(RecordSerializer(record).data)
