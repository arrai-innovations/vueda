from tests.inline.viewsets import InlineAddressViewSet
from tests.inline.viewsets import InlineAttachmentViewSet
from tests.inline.viewsets import InlineContactViewSet
from tests.inline.viewsets import InlineLineParentViewSet
from tests.inline.viewsets import InlineParentAddressViewSet
from tests.inline.viewsets import InlineParentAttachmentsViewSet
from tests.inline.viewsets import InlineParentBadgeViewSet
from tests.inline.viewsets import InlineParentBulkViewSet
from tests.inline.viewsets import InlineParentContactViewSet
from tests.inline.viewsets import InlineParentDeclaredContactViewSet
from tests.inline.viewsets import InlineParentLinesViewSet
from tests.inline.viewsets import InlineParentMemoViewSet
from tests.inline.viewsets import InlineParentNoteDefaultViewSet
from tests.inline.viewsets import InlineParentNoteNullableViewSet
from tests.inline.viewsets import InlineParentNoteViewSet
from tests.inline.viewsets import InlineParentNotNullContactViewSet
from tests.inline.viewsets import InlineParentTagsViewSet
from tests.inline.viewsets import InlineTagViewSet
from vueda.core.routers import VuedaRouter


# The parent has one route for each relation, named `inline.parent-<relation>-list` and `-detail`.
inline_router = VuedaRouter()
inline_router.register("parents_lines", InlineParentLinesViewSet, basename="inline.parent-lines")
inline_router.register("parents_tags", InlineParentTagsViewSet, basename="inline.parent-tags")
inline_router.register("parents_note", InlineParentNoteViewSet, basename="inline.parent-note")
inline_router.register("parents_note_default", InlineParentNoteDefaultViewSet, basename="inline.parent-note-default")
inline_router.register("parents_note_nullable", InlineParentNoteNullableViewSet, basename="inline.parent-note-nullable")
inline_router.register("parents_memo", InlineParentMemoViewSet, basename="inline.parent-memo")
inline_router.register("parents_badge", InlineParentBadgeViewSet, basename="inline.parent-badge")
inline_router.register("parents_contact", InlineParentContactViewSet, basename="inline.parent-contact")
inline_router.register("parents_address", InlineParentAddressViewSet, basename="inline.parent-address")
inline_router.register(
    "parents_declared_contact", InlineParentDeclaredContactViewSet, basename="inline.parent-declared-contact"
)
inline_router.register(
    "parents_not_null_contact", InlineParentNotNullContactViewSet, basename="inline.parent-not-null-contact"
)
inline_router.register("parents_bulk", InlineParentBulkViewSet, basename="inline.parent-bulk")
inline_router.register("lines_parent", InlineLineParentViewSet, basename="inline.line-parent")
inline_router.register("contacts", InlineContactViewSet)
inline_router.register("addresses", InlineAddressViewSet)
inline_router.register("tags", InlineTagViewSet)
inline_router.register("attachments", InlineAttachmentViewSet)
inline_router.register("parents_attachments", InlineParentAttachmentsViewSet, basename="inline.parent-attachments")

urlpatterns = inline_router.urls
