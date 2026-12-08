# Versioning and deprecation

The version is in the address: `/api/v1`. This is the policy.

**Additive changes at any time, without notice.** New endpoints, new optional request fields, new response fields, new event types, new error codes, new values in a list we describe as open. Write your client to **ignore fields it does not know** and to treat an unknown error `code` like a generic failure of its status.

**Breaking changes need a new version and 12 months' notice.** A breaking change is removing or renaming an endpoint, field, event or error code; making an optional field required; changing a field's type or meaning; or tightening a limit so that a request that worked stops working. Within `/v1` none of these happen without at least **12 months' written notice**, given by e-mail to the workspace owners who have keys, in the app's Developers screen, and in this documentation. The old behaviour keeps working until the date given.

**What stays out of the policy.** Security fixes and legal requirements (for example a consent rule) may act sooner; we say why. Rate limits may be raised at any time; lowering them is a breaking change.

**How a deprecation looks.** Responses of a deprecated endpoint carry a `Deprecation` header and a `Sunset` header with the end date, and the documentation marks it and names the replacement.

**Errors are the contract.** The `code` of an error is stable; its `message` is for people and may be reworded.
