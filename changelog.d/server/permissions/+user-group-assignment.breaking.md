- **`UserSerializer` limits which groups a user may add or remove**:
    - A write that sets `groups` succeeds only when the requesting user holds every permission that each added or removed group names. Those are the group's own permissions and the permissions of the workflow state rules that grant or deny something to the group. A superuser may change any group, and resending a user's current groups always passes. A refused change returns a `400` under `groups`.
      _Give a role that assigns groups the permissions of the groups that it assigns, or assign those groups as a superuser._
