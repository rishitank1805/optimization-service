from uuid import UUID

from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from . import engine
from .client import authorize_site_access
from .serializers import OptimizationRequestSerializer


@api_view(["POST"])
@permission_classes([])
def optimize_dispatch(request: Request, site: UUID) -> Response:
    authorize_site_access(request, site, write=True)
    serializer = OptimizationRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        return Response(engine.optimize_dispatch(**serializer.validated_data))
    except (ValueError, ArithmeticError) as error:
        raise ValidationError(str(error)) from error
