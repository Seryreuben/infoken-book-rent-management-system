from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from accounts.permissions import IsActiveUser, IsLenderOrAdmin, IsStudent

from .serializers import (
    RejectRentalSerializer,
    RentalRequestSerializer,
    RentalSerializer,
    ReturnRentalSerializer,
    WalkInRentalSerializer,
)
from .services import (
    approve_rental,
    cancel_rental,
    create_walk_in_rental,
    get_dashboard_totals,
    get_rental_for_user,
    hand_over_rental,
    list_rentals,
    reject_rental,
    request_rental,
    return_rental,
)


class RentalListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStudent()]
        return [IsActiveUser()]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        rentals = list_rentals(
            request.user,
            status=request.query_params.get("status", ""),
            overdue=request.query_params.get("overdue", ""),
            search=request.query_params.get("search", ""),
        )
        page = paginator.paginate_queryset(rentals, request, view=self)
        return paginator.get_paginated_response(RentalSerializer(page, many=True).data)

    def post(self, request):
        serializer = RentalRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rental = request_rental(
            student=request.user,
            book_id=serializer.validated_data["book_id"],
            rental_days=serializer.validated_data["rental_days"],
        )
        return Response(RentalSerializer(rental).data, status=201)


class RentalWalkInView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request):
        serializer = WalkInRentalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rental = create_walk_in_rental(
            staff_user=request.user,
            student_id=serializer.validated_data["student_id"],
            copy_code=serializer.validated_data["copy_code"],
            rental_days=serializer.validated_data["rental_days"],
        )
        return Response(RentalSerializer(rental).data, status=201)


class RentalDetailView(APIView):
    permission_classes = [IsActiveUser]

    def get(self, request, pk):
        rental = get_rental_for_user(pk, request.user)
        return Response(RentalSerializer(rental).data)


class RentalApproveView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        rental = approve_rental(pk, request.user)
        return Response(RentalSerializer(rental).data)


class RentalRejectView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        serializer = RejectRentalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rental = reject_rental(pk, request.user, serializer.validated_data["reason"])
        return Response(RentalSerializer(rental).data)


class RentalCancelView(APIView):
    permission_classes = [IsActiveUser]

    def post(self, request, pk):
        rental = cancel_rental(pk, request.user)
        return Response(RentalSerializer(rental).data)


class RentalHandOverView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        rental = hand_over_rental(pk, request.user)
        return Response(RentalSerializer(rental).data)


class RentalReturnView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def post(self, request, pk):
        serializer = ReturnRentalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rental = return_rental(
            pk,
            request.user,
            damaged=serializer.validated_data["damaged"],
            condition_note=serializer.validated_data["condition_note"],
        )
        return Response(RentalSerializer(rental).data)


class DashboardView(APIView):
    permission_classes = [IsLenderOrAdmin]

    def get(self, request):
        return Response(get_dashboard_totals())
