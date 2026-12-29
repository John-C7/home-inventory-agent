# 059: Plan

1. `guard.py` finds the device by cookie or header, puts its name in the request, and treats the token like a phone.
2. `api.py`: `household_actor` signs with that name. Pairing with `app` answers with the key.
3. `devices.py`: names git can hold, unique, and renaming.
4. `sync.py`: `mask_sign_in` in every answer, and the hidden address accepted back.
5. **Your phone:** Rename. On a phone, Settings says how its changes are signed instead of asking for a name.

## Deviations
- The design refused deletes from a phone. They stay allowed: ADR-0031.
