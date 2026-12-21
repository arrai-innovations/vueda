from tests.workflow_keys.viewsets import CompositeKeyTicketViewSet
from tests.workflow_keys.viewsets import IntegerKeyTicketViewSet
from tests.workflow_keys.viewsets import TextKeyTicketViewSet
from tests.workflow_keys.viewsets import UUIDKeyTicketViewSet
from vueda.core.routers import VuedaRouter


workflow_keys_router = VuedaRouter()
workflow_keys_router.register("integer-key-tickets", IntegerKeyTicketViewSet)
workflow_keys_router.register("text-key-tickets", TextKeyTicketViewSet)
workflow_keys_router.register("uuid-key-tickets", UUIDKeyTicketViewSet)
workflow_keys_router.register("composite-key-tickets", CompositeKeyTicketViewSet)

urlpatterns = workflow_keys_router.urls
