# Definition of Done

Team-owned standard for development and delivery: it defines when a change is
complete, not a quality target for the running product. It applies to every
change and release. A non-applicable item is stated in the change summary; it
is not silently skipped.

1. **Anchored.** Behavior traces to a requirement or an ADR and uses the
   concepts in `docs/model.md` consistently. New behavior updates the relevant
   artifact in the same change.
2. **Docs current.** Requirements, test inventory, setup instructions and
   README stay aligned with observable behavior and file layout.
3. **Repository contract.** The change follows the applicable practices in the
   [repository development contract](development-contract.md), including its
   test-first and verification requirements.
4. **Language.** Repository code, comments and documentation are in English.
5. **Security review.** Assess each change for effects on credentials, request
   data, authentication, and exposure. Verify relevant safeguards and record
   unresolved risks; do not confuse this review criterion with a product
   security requirement.
6. **Review.** Review the complete change, including new files; verify
   executable behavior and report checks and limitations accurately.