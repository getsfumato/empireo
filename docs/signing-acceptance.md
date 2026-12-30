# Milestone 3 desktop acceptance

Run on a trusted desktop against a disposable development deployment. Record
versions, browser, authenticator model and pass/fail for each check in #164.
Never attach tokens, credential files, passkey material, pairing codes or private data.

1. Apply migrations through Alembic head. Configure the API, worker, hosted registry,
   Vitruvio Server and private staging as in [runtime-contract](runtime-contract.md).
   Use an isolated, protected repository with exclusive promotion enabled. Set
   the web origin, leave SSH fallback off and keep billing disabled. Verify the
   browser session and CLI use the same host. Use Vitruvio 0.52.0 or later.
2. Use two separate OS profiles and two test accounts. Sign into the browser and
   run `vitruvio empireo login` in each. As the owner, run
   `vitruvio auth passkey enroll`. Compare fingerprints in the terminal and browser.
   Back up the encrypted files and enroll a second independent authenticator with
   `vitruvio auth passkey add-passkey FINGERPRINT`. Authorize that signing key for
   the required governance scopes on the test brain.
3. Run `vitruvio empireo signer pair`. Check that the other account cannot use the
   code. Enter it as the owner. Check that reuse fails. Run
   `vitruvio empireo signer start` in a separate terminal. Keep the same host.
4. With the optional MCP tools and test consent enabled, submit a synthetic text
   document through `ingest_documents`, poll `ingestion_status` and call
   `request_signature`. Record the original target digest and the draft digest.
   Confirm that the target is unchanged, only the owner sees the pending request,
   and the alert appears once. Inspect `vitruvio empireo review CODE`.
5. Run `vitruvio empireo approve CODE --key FINGERPRINT`. Cancel the passkey
   prompt first. Verify the target is unchanged. Repeat, check the exact base,
   draft, snapshot, account and scopes, then confirm with the second authenticator.
   Allow loopback access only for the trusted site. Check that
   `signature_request_status` reports approval, the new head matches the draft,
   integrity and authenticity verify, and the passkey indicator is separate.
6. On another draft, run `vitruvio empireo reject CODE`. Verify no head change.
   Unpair during polling and verify the watcher stops. Re-pair, then revoke the
   CLI login in account settings. Verify subsequent polls and reviews fail.
7. Test a lost confirmation response using a disposable local proxy that drops
   only the response after commit. Follow `vitruvio auth passkey resume TICKET`.
   Confirm the same registration or signature is acknowledged without duplication.
   Never store request bodies. Check the browser network inspector locally for
   the absence of PRF output in API calls.
8. Remove test credentials and disposable resources. Report any skipped tests
   explicitly. Do not remove a passkey-bound key you need to use again.
